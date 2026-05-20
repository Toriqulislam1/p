import os
import re
import json
import sqlite3
import math
from datetime import datetime
import urllib.request
import urllib.error
from pathlib import Path

# Paths
BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = BASE_DIR / 'chat_history.db'

# ==========================================
# 1. DATABASE SETUP (Self-Initializing)
# ==========================================

def get_db_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db_conn()
    cursor = conn.cursor()
    
    # 1. Create tables if they do not exist
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS sessions (
            id TEXT PRIMARY KEY,
            title TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            model_name TEXT DEFAULT 'gemini-1.5-flash',
            system_prompt TEXT DEFAULT 'You are Aura, a helpful AI Assistant with RAG capabilities.'
        )
    ''')
    
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS messages (
            id TEXT PRIMARY KEY,
            session_id TEXT NOT NULL,
            role TEXT NOT NULL,
            content TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            references_json TEXT,
            rag_used INTEGER DEFAULT 0,
            FOREIGN KEY (session_id) REFERENCES sessions(id) ON DELETE CASCADE
        )
    ''')
    
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS documents (
            id TEXT PRIMARY KEY,
            file_name TEXT NOT NULL UNIQUE,
            file_type TEXT NOT NULL,
            file_size INTEGER NOT NULL,
            uploaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            chunk_count INTEGER NOT NULL
        )
    ''')
    
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS chunks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            doc_id TEXT NOT NULL,
            chunk_index INTEGER NOT NULL,
            content TEXT NOT NULL,
            token_count INTEGER NOT NULL,
            FOREIGN KEY (doc_id) REFERENCES documents(id) ON DELETE CASCADE
        )
    ''')
    
    # 2. Dynamic schema self-healing: Auto-add columns if an older database exists
    cursor.execute("PRAGMA table_info(sessions)")
    sessions_cols = [row[1] for row in cursor.fetchall()]
    if 'model_name' not in sessions_cols:
        cursor.execute("ALTER TABLE sessions ADD COLUMN model_name TEXT DEFAULT 'gemini-1.5-flash'")
    if 'system_prompt' not in sessions_cols:
        cursor.execute("ALTER TABLE sessions ADD COLUMN system_prompt TEXT DEFAULT 'You are Aura, a helpful AI Assistant with RAG capabilities.'")
        
    cursor.execute("PRAGMA table_info(messages)")
    messages_cols = [row[1] for row in cursor.fetchall()]
    if 'references_json' not in messages_cols:
        cursor.execute("ALTER TABLE messages ADD COLUMN references_json TEXT")
    if 'rag_used' not in messages_cols:
        cursor.execute("ALTER TABLE messages ADD COLUMN rag_used INTEGER DEFAULT 0")
        
    # Indexing for fast RAG search
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_chunks_doc ON chunks(doc_id)')
    
    # Create AI Training Studio tables
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS chunk_labels (
            chunk_id INTEGER PRIMARY KEY,
            label TEXT NOT NULL
        )
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS classifier_model (
            id INTEGER PRIMARY KEY,
            weights_json TEXT NOT NULL
        )
    """)
    
    conn.commit()
    conn.close()

# Initialize database on module import
init_db()


# ==========================================
# 2. DOCUMENT PARSERS & CHUNKER
# ==========================================

def extract_text_from_pdf(file_path):
    """
    Extracts text from PDF. Tries using 'pypdf' if installed, 
    otherwise falls back to extracting readable string sequences.
    """
    try:
        from pypdf import PdfReader
        reader = PdfReader(file_path)
        text = ""
        for page in reader.pages:
            t = page.extract_text()
            if t:
                text += t + "\n"
        return text
    except ImportError:
        # Fallback raw parser - scanned files might fail but text-based PDFs will be partially read
        # In a real project, we prompt user to pip install pypdf
        with open(file_path, 'rb') as f:
            content = f.read()
            # Simple regex search for standard PDF strings as absolute fallback
            strings = re.findall(b'\((.*?)\)', content)
            text_parts = []
            for s in strings:
                try:
                    decoded = s.decode('utf-8', errors='ignore')
                    if len(decoded) > 5:
                        text_parts.append(decoded)
                except Exception:
                    pass
            return "\n".join(text_parts)

def split_text_into_chunks(text, chunk_size=500, chunk_overlap=100):
    """
    Splits text into overlapping chunks based on characters.
    Ensures sentence boundaries are respected where possible.
    """
    if not text:
        return []
    
    # Clean spacing
    text = re.sub(r'\s+', ' ', text).strip()
    
    chunks = []
    start = 0
    text_len = len(text)
    
    while start < text_len:
        end = start + chunk_size
        if end >= text_len:
            chunks.append(text[start:])
            break
            
        # Try to find a sentence ending (. ! ?) or paragraph break within the last 50 chars of the chunk
        chunk_slice = text[start:end]
        match = re.search(r'([.!?])\s+[^.!?]*$', chunk_slice)
        if match and match.start() > chunk_size - 100:
            end = start + match.start() + 1
            
        chunks.append(text[start:end].strip())
        start = end - chunk_overlap
        if start < 0:
            start = 0
            
    return chunks


# ==========================================
# 3. PURE PYTHON VECTOR RETRIEVAL ENGINE (TF-IDF + Cosine Similarity)
# ==========================================

class LocalRetriever:
    """
    A pure Python, dependency-free vector retrieval search engine.
    Uses TF-IDF tokenization and Cosine Similarity to find relevant chunks.
    Very fast, lightweight, and requires no external package downloads!
    """
    @staticmethod
    def tokenize(text):
        # Convert to lowercase and match word tokens
        return re.findall(r'[a-z0-9_]+', text.lower())

    @classmethod
    def get_tfidf_scores(cls, query, chunks):
        """
        Calculates cosine similarity / TF-IDF score for each chunk against the query.
        """
        query_tokens = cls.tokenize(query)
        if not query_tokens or not chunks:
            return []

        # 1. Calculate Document Frequencies (DF) for query tokens across all chunks
        # And represent chunks as Term Frequencies (TF)
        N = len(chunks)
        df = {}
        for token in query_tokens:
            df[token] = 0
            for chunk in chunks:
                if token in cls.tokenize(chunk['content']):
                    df[token] += 1

        # 2. Calculate Inverse Document Frequency (IDF)
        idf = {}
        for token, count in df.items():
            # smooth IDF
            idf[token] = math.log((N + 1) / (count + 1)) + 1.0

        # 3. Calculate query vector TF-IDF
        query_vector = {}
        query_norm = 0
        for token in query_tokens:
            tf = query_tokens.count(token) / len(query_tokens)
            tfidf = tf * idf[token]
            query_vector[token] = tfidf
            query_norm += tfidf ** 2
        query_norm = math.sqrt(query_norm)

        scored_chunks = []
        for chunk in chunks:
            chunk_tokens = cls.tokenize(chunk['content'])
            if not chunk_tokens:
                continue

            # Calculate chunk TF-IDF and score
            chunk_norm = 0
            dot_product = 0
            
            # Precompute TFs for all unique tokens in the chunk to normalize it correctly
            unique_chunk_tokens = set(chunk_tokens)
            chunk_tfs = {}
            for t in unique_chunk_tokens:
                chunk_tfs[t] = chunk_tokens.count(t) / len(chunk_tokens)
                # If chunk token is in our query, compute IDF contribution
                c_idf = idf.get(t, 1.0) # default idf
                chunk_norm += (chunk_tfs[t] * c_idf) ** 2
            chunk_norm = math.sqrt(chunk_norm)

            for token in query_tokens:
                if token in chunk_tfs:
                    c_tf = chunk_tfs[token]
                    c_idf = idf[token]
                    c_tfidf = c_tf * c_idf
                    dot_product += query_vector[token] * c_tfidf

            # Cosine similarity
            similarity = 0.0
            if query_norm > 0 and chunk_norm > 0:
                similarity = dot_product / (query_norm * chunk_norm)
            
            # Boost score slightly if multiple query terms match
            matches = sum(1 for token in set(query_tokens) if token in chunk_tfs)
            match_ratio = matches / len(set(query_tokens))
            final_score = similarity * (0.8 + 0.2 * match_ratio)

            if final_score > 0.02: # threshold
                scored_chunks.append({
                    'chunk_id': chunk['id'],
                    'doc_id': chunk['doc_id'],
                    'file_name': chunk['file_name'],
                    'file_type': chunk['file_type'],
                    'content': chunk['content'],
                    'score': round(final_score, 4)
                })

        # Sort by score descending
        scored_chunks.sort(key=lambda x: x['score'], reverse=True)
        return scored_chunks


# ==========================================
# 4. CHAT & RAG ENGINE MANAGERS
# ==========================================

class RAGManager:
    @staticmethod
    def register_document(file_name, file_type, file_size, chunks):
        """
        Saves document metadata and text chunks to the SQLite database.
        """
        conn = get_db_conn()
        cursor = conn.cursor()
        doc_id = str(datetime.now().timestamp()).replace('.', '')
        
        try:
            # Delete if exists
            cursor.execute("DELETE FROM documents WHERE file_name = ?", (file_name,))
            
            # Insert document
            cursor.execute(
                "INSERT INTO documents (id, file_name, file_type, file_size, chunk_count) VALUES (?, ?, ?, ?, ?)",
                (doc_id, file_name, file_type, file_size, len(chunks))
            )
            
            # Insert chunks
            for idx, content in enumerate(chunks):
                token_est = len(content.split()) # Rough token estimate
                cursor.execute(
                    "INSERT INTO chunks (doc_id, chunk_index, content, token_count) VALUES (?, ?, ?, ?)",
                    (doc_id, idx, content, token_est)
                )
                
            conn.commit()
            return doc_id
        except Exception as e:
            conn.rollback()
            raise e
        finally:
            conn.close()

    @staticmethod
    def delete_document(file_name):
        conn = get_db_conn()
        cursor = conn.cursor()
        try:
            cursor.execute("DELETE FROM documents WHERE file_name = ?", (file_name,))
            conn.commit()
            return True
        except Exception as e:
            conn.rollback()
            raise e
        finally:
            conn.close()

    @staticmethod
    def get_documents_list():
        conn = get_db_conn()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM documents ORDER BY uploaded_at DESC")
        docs = [dict(row) for row in cursor.fetchall()]
        conn.close()
        return docs

    @classmethod
    def get_all_chunks(cls):
        conn = get_db_conn()
        cursor = conn.cursor()
        cursor.execute("""
            SELECT c.id, c.doc_id, c.content, d.file_name, d.file_type 
            FROM chunks c 
            JOIN documents d ON c.doc_id = d.id
        """)
        chunks = [dict(row) for row in cursor.fetchall()]
        conn.close()
        return chunks

    @classmethod
    def retrieve_context(cls, query, k=4):
        """
        Search document chunks for matches.
        """
        all_chunks = cls.get_all_chunks()
        if not all_chunks:
            return []
        
        # Search using custom local vector retriever
        matches = LocalRetriever.get_tfidf_scores(query, all_chunks)
        return matches[:k]


# ==========================================
# 5. GEMINI API SERVICE
# ==========================================

def call_cloud_llm_api(api_key, prompt, model="gemini-1.5-flash", temperature=0.7, system_instruction=None):
    """
    Dynamically routes LLM prompts to Google Gemini, OpenAI, or Anthropic
    based on the API Key format. Zero packages/SDKs required!
    """
    if not api_key:
        raise ValueError("API key is required. Please set it in Settings.")
        
    api_key = api_key.strip().strip("'").strip('"')
    
    # 1. Google Gemini Platform Routing
    if api_key.startswith("AIzaSy"):
        # Check for placeholder or mock keys
        if "..." in api_key or len(api_key) < 20:
            raise ValueError(
                "It looks like you are using a placeholder Gemini key! "
                "A valid Google Gemini API key must start with 'AIzaSy', have no dots, and be exactly 39 characters long. "
                "Please get a new key from Google AI Studio (https://aistudio.google.com/)."
            )
            
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model if 'gemini' in model else 'gemini-1.5-flash'}:generateContent?key={api_key}"
        data = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": temperature, "maxOutputTokens": 2048}
        }
        if system_instruction:
            data["systemInstruction"] = {"parts": [{"text": system_instruction}]}
            
        headers = {"Content-Type": "application/json"}
        req_body = json.dumps(data).encode("utf-8")
        req = urllib.request.Request(url, data=req_body, headers=headers, method="POST")
        
        try:
            with urllib.request.urlopen(req, timeout=30) as response:
                res_body = response.read().decode("utf-8")
                res_data = json.loads(res_body)
                
                try:
                    candidate = res_data["candidates"][0]
                    return candidate["content"]["parts"][0]["text"]
                except (KeyError, IndexError) as e:
                    return f"Error parsing API response: {str(e)}. Response: {res_body}"
        except urllib.error.HTTPError as e:
            err_body = e.read().decode("utf-8", errors='ignore')
            try:
                err_json = json.loads(err_body)
                err_msg = err_json.get("error", {}).get("message", err_body)
            except Exception:
                err_msg = err_body
            raise Exception(f"Gemini API Error (HTTP {e.code}): {err_msg}")
        except Exception as e:
            raise Exception(f"Failed to connect to Gemini API: {str(e)}")
            
    # 2. Anthropic Claude Platform Routing
    elif api_key.startswith("sk-ant-"):
        url = "https://api.anthropic.com/v1/messages"
        data = {
            "model": model if "claude" in model else "claude-3-5-sonnet-20240620",
            "max_tokens": 2048,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": temperature
        }
        if system_instruction:
            data["system"] = system_instruction
            
        headers = {
            "Content-Type": "application/json",
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01"
        }
        req_body = json.dumps(data).encode("utf-8")
        req = urllib.request.Request(url, data=req_body, headers=headers, method="POST")
        
        try:
            with urllib.request.urlopen(req, timeout=30) as response:
                res_body = response.read().decode("utf-8")
                res_data = json.loads(res_body)
                return res_data["content"][0]["text"]
        except urllib.error.HTTPError as e:
            err_body = e.read().decode("utf-8", errors='ignore')
            raise Exception(f"Anthropic Claude API Error (HTTP {e.code}): {err_body}")
        except Exception as e:
            raise Exception(f"Failed to connect to Claude API: {str(e)}")
            
    # 3. OpenAI ChatGPT Platform Routing
    elif api_key.startswith("sk-"):
        url = "https://api.openai.com/v1/chat/completions"
        data = {
            "model": model if any(m in model for m in ["gpt", "o1", "o3"]) else "gpt-4o-mini",
            "messages": [
                {"role": "system", "content": system_instruction or "You are Aura, a helpful AI Assistant."},
                {"role": "user", "content": prompt}
            ],
            "temperature": temperature
        }
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}"
        }
        req_body = json.dumps(data).encode("utf-8")
        req = urllib.request.Request(url, data=req_body, headers=headers, method="POST")
        
        try:
            with urllib.request.urlopen(req, timeout=30) as response:
                res_body = response.read().decode("utf-8")
                res_data = json.loads(res_body)
                return res_data["choices"][0]["message"]["content"]
        except urllib.error.HTTPError as e:
            err_body = e.read().decode("utf-8", errors='ignore')
            raise Exception(f"OpenAI ChatGPT API Error (HTTP {e.code}): {err_body}")
        except Exception as e:
            raise Exception(f"Failed to connect to OpenAI API: {str(e)}")
            
    else:
        raise ValueError(
            "Unsupported API Key format!\n"
            "- Google Gemini keys start with 'AIzaSy'\n"
            "- OpenAI keys start with 'sk-'\n"
            "- Anthropic Claude keys start with 'sk-ant-'\n"
            "Please paste a valid key in Settings."
        )


# ==========================================
# 6. LOCAL & OFFLINE LLM SERVICES
# ==========================================

def call_local_ollama_api(prompt, model="llama3", temperature=0.7, system_instruction=None):
    """
    Connects to locally running Ollama server. Zero dependencies!
    """
    url = "http://localhost:11434/api/generate"
    data = {
        "model": model,
        "prompt": prompt,
        "stream": False,
        "options": {
            "temperature": temperature
        }
    }
    if system_instruction:
        data["system"] = system_instruction
        
    headers = {
        "Content-Type": "application/json"
    }
    req_body = json.dumps(data).encode("utf-8")
    req = urllib.request.Request(url, data=req_body, headers=headers, method="POST")
    
    try:
        with urllib.request.urlopen(req, timeout=45) as response:
            res_body = response.read().decode("utf-8")
            res_data = json.loads(res_body)
            return res_data.get("response", "")
    except urllib.error.URLError as e:
        raise Exception(
            f"Unable to connect to Ollama server. Is Ollama running on your PC?\n"
            f"Please download/start Ollama from https://ollama.com and run 'ollama run {model}' in your command prompt."
        )
    except Exception as e:
        raise Exception(f"Ollama local error: {str(e)}")


def call_native_local_ai(prompt, query, context_chunks=None, temperature=0.8):
    """
    Routes to AuraLM — a 100% self-trained, pure-Python language model.
    Uses N-gram generation from the user's own documents.
    Zero external APIs, zero downloads, zero internet required.
    """
    from myproject.aura_ai import AuraLM
    return AuraLM.respond(query=query, context_chunks=context_chunks, temperature=temperature)


# ==========================================
# 7. CORE RESPONSE GENERATOR (RAG PIPELINE)
# ==========================================

def get_rag_response(session_id, query, api_key=None, use_rag=True, model_name="gemini-1.5-flash", temperature=0.7, engine="gemini"):
    """
    RAG Pipeline:
    1. Loads active chat history for conversational context.
    2. Searches Vector DB for relevant chunks if RAG is enabled.
    3. Synthesizes a response using the selected Engine (Gemini, Ollama, Native).
    4. Records the entire message log in SQLite database.
    """
    conn = get_db_conn()
    cursor = conn.cursor()
    
    # 1. Fetch Session System Prompt
    cursor.execute("SELECT system_prompt, model_name FROM sessions WHERE id = ?", (session_id,))
    session = cursor.fetchone()
    if not session:
        # Create default session if missing
        cursor.execute("INSERT INTO sessions (id, title) VALUES (?, ?)", (session_id, "New Conversation"))
        conn.commit()
        system_prompt = "You are Aura, a helpful AI Assistant with RAG capabilities."
        active_model = model_name
    else:
        system_prompt = session['system_prompt']
        active_model = session['model_name'] or model_name

    # 2. Fetch past 8 messages for history context
    cursor.execute("""
        SELECT role, content FROM messages 
        WHERE session_id = ? 
        ORDER BY created_at ASC LIMIT 8
    """, (session_id,))
    history_rows = cursor.fetchall()
    
    chat_history_str = ""
    for r in history_rows:
        chat_history_str += f"{r['role'].upper()}: {r['content']}\n"
    
    # 3. Retrieve Context from Vector Store if RAG is enabled
    context_chunks = []
    context_str = ""
    
    if use_rag:
        # Perform retrieval
        context_chunks = RAGManager.retrieve_context(query, k=4)
        if context_chunks:
            context_str = "\n".join([
                f"[Source: {c['file_name']}, Score: {c['score']}]\n{c['content']}\n"
                for c in context_chunks
            ])

    # 4. Construct Prompt
    if use_rag and context_chunks:
        prompt = f"""You are a smart AI Assistant with access to uploaded context files.
Use the retrieved context fragments below to answer the user's question. 
If the retrieved context does not contain relevant information, use your general knowledge, but clearly state that the uploaded documents did not contain the answer.

RETRIEVED CONTEXT FROM DOCUMENTS:
{context_str}

CONVERSATION HISTORY:
{chat_history_str}
USER: {query}
ASSISTANT:"""
    else:
        prompt = f"""{chat_history_str}USER: {query}\nASSISTANT:"""
    
    # Save user message to database
    user_msg_id = f"usr_{str(datetime.now().timestamp()).replace('.', '')}"
    cursor.execute(
        "INSERT INTO messages (id, session_id, role, content, rag_used) VALUES (?, ?, ?, ?, ?)",
        (user_msg_id, session_id, 'user', query, 1 if (use_rag and context_chunks) else 0)
    )
    conn.commit()

    # 5. Call LLM/Engine
    try:
        if engine == 'gemini':
            response_text = call_cloud_llm_api(
                api_key=api_key,
                prompt=prompt,
                model=active_model,
                temperature=temperature,
                system_instruction=system_prompt
            )
        elif engine == 'ollama':
            response_text = call_local_ollama_api(
                prompt=prompt,
                model=active_model,
                temperature=temperature,
                system_instruction=system_prompt
            )
        else: # engine == 'native'
            response_text = call_native_local_ai(
                prompt=prompt,
                query=query,
                context_chunks=context_chunks
            )
        
        # References JSON
        references_json = json.dumps(context_chunks) if context_chunks else None
        
        # Save Assistant response to database
        asst_msg_id = f"ast_{str(datetime.now().timestamp()).replace('.', '')}"
        cursor.execute(
            "INSERT INTO messages (id, session_id, role, content, references_json, rag_used) VALUES (?, ?, ?, ?, ?, ?)",
            (asst_msg_id, session_id, 'assistant', response_text, references_json, 1 if (use_rag and context_chunks) else 0)
        )
        conn.commit()
        
        # If it was the first message, rename session title
        cursor.execute("SELECT COUNT(*) as count FROM messages WHERE session_id = ?", (session_id,))
        msg_count = cursor.fetchone()['count']
        if msg_count <= 2:
            new_title = query[:30] + "..." if len(query) > 30 else query
            cursor.execute("UPDATE sessions SET title = ? WHERE id = ?", (new_title, session_id))
            conn.commit()
            
        return {
            "success": True,
            "message_id": asst_msg_id,
            "response": response_text,
            "references": context_chunks,
            "session_title": new_title if msg_count <= 2 else None
        }
        
    except Exception as e:
        # Rollback message insert or log error
        err_msg = str(e)
        return {
            "success": False,
            "error": err_msg
        }
    finally:
        conn.close()

# ==========================================
# 7. SESSION MANAGEMENT
# ==========================================

def get_sessions():
    conn = get_db_conn()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM sessions ORDER BY created_at DESC")
    sessions = [dict(row) for row in cursor.fetchall()]
    conn.close()
    return sessions

def create_session(session_id, title="New Conversation", model="gemini-1.5-flash", system_prompt=None):
    conn = get_db_conn()
    cursor = conn.cursor()
    try:
        cursor.execute(
            "INSERT INTO sessions (id, title, model_name, system_prompt) VALUES (?, ?, ?, ?)",
            (session_id, title, model, system_prompt or 'You are Aura, a helpful AI Assistant with RAG capabilities.')
        )
        conn.commit()
        return True
    except Exception as e:
        conn.rollback()
        raise e
    finally:
        conn.close()

def delete_session(session_id):
    conn = get_db_conn()
    cursor = conn.cursor()
    try:
        cursor.execute("DELETE FROM sessions WHERE id = ?", (session_id,))
        cursor.execute("DELETE FROM messages WHERE session_id = ?", (session_id,))
        conn.commit()
        return True
    except Exception as e:
        conn.rollback()
        raise e
    finally:
        conn.close()

def get_session_messages(session_id):
    conn = get_db_conn()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT * FROM messages 
        WHERE session_id = ? 
        ORDER BY created_at ASC
    """, (session_id,))
    messages = []
    for row in cursor.fetchall():
        msg = dict(row)
        if msg['references_json']:
            msg['references'] = json.loads(msg['references_json'])
        else:
            msg['references'] = []
        messages.append(msg)
    conn.close()
    return messages

def clear_session_messages(session_id):
    conn = get_db_conn()
    cursor = conn.cursor()
    try:
        cursor.execute("DELETE FROM messages WHERE session_id = ?", (session_id,))
        conn.commit()
        return True
    except Exception as e:
        conn.rollback()
        raise e
    finally:
        conn.close()


# ==========================================
# 8. TRAINABLE LOCAL MACHINE LEARNING MODEL
# ==========================================

class TextClassifierAI:
    """
    A 100% pure-Python, zero-dependency Trainable Naive Bayes Text Classification AI Model.
    Allows training a custom model on uploaded document text chunks with custom labels.
    """
    @classmethod
    def train(cls, training_data):
        """
        training_data: list of dicts, e.g. [{"text": "...", "label": "..."}]
        """
        if not training_data:
            return {"success": False, "error": "No training data provided."}
            
        vocabulary = set()
        word_counts = {} # label -> word -> count
        label_counts = {} # label -> total_documents
        label_word_totals = {} # label -> total_words
        total_docs = len(training_data)
        
        for doc in training_data:
            text = doc["text"].lower()
            label = doc["label"]
            
            # Simple word tokenizer (filtering short words/punctuation)
            words = [w for w in re.findall(r'\b\w{3,}\b', text)]
            
            label_counts[label] = label_counts.get(label, 0) + 1
            if label not in word_counts:
                word_counts[label] = {}
                label_word_totals[label] = 0
                
            for word in words:
                vocabulary.add(word)
                word_counts[label][word] = word_counts[label].get(word, 0) + 1
                label_word_totals[label] += 1
                
        # Calculate probabilities
        vocabulary_size = len(vocabulary)
        if vocabulary_size == 0:
            return {"success": False, "error": "Vocabulary is empty. Please add more descriptive training text."}
            
        model_weights = {
            "vocabulary": list(vocabulary),
            "label_priors": {label: count / total_docs for label, count in label_counts.items()},
            "word_probs": {},
            "vocabulary_size": vocabulary_size,
            "total_docs": total_docs,
            "label_counts": label_counts
        }
        
        # Word probability with Laplace smoothing
        for label in word_counts:
            model_weights["word_probs"][label] = {}
            total_words_in_label = label_word_totals[label]
            for word in vocabulary:
                count = word_counts[label].get(word, 0)
                prob = (count + 1) / (total_words_in_label + vocabulary_size)
                model_weights["word_probs"][label][word] = prob
                
        # Save model weights to DB
        conn = get_db_conn()
        cursor = conn.cursor()
        try:
            cursor.execute("DELETE FROM classifier_model")
            cursor.execute("INSERT INTO classifier_model (weights_json) VALUES (?)", (json.dumps(model_weights),))
            conn.commit()
            return {
                "success": True,
                "vocabulary_size": vocabulary_size,
                "classes": list(label_counts.keys()),
                "total_samples": total_docs,
                "class_distribution": label_counts
            }
        except Exception as e:
            conn.rollback()
            return {"success": False, "error": str(e)}
        finally:
            conn.close()
        
    @classmethod
    def predict(cls, text):
        """
        Predict label for a given text query.
        """
        conn = get_db_conn()
        cursor = conn.cursor()
        try:
            cursor.execute("SELECT weights_json FROM classifier_model LIMIT 1")
            row = cursor.fetchone()
            if not row:
                return None
                
            model_weights = json.loads(row["weights_json"])
            vocabulary = set(model_weights["vocabulary"])
            label_priors = model_weights["label_priors"]
            word_probs = model_weights["word_probs"]
            vocabulary_size = model_weights["vocabulary_size"]
            
            words = [w for w in re.findall(r'\b\w{3,}\b', text.lower())]
            if not words:
                return {
                    "prediction": list(label_priors.keys())[0],
                    "confidence": 1.0 / len(label_priors),
                    "all_scores": {l: 1.0 / len(label_priors) for l in label_priors}
                }
            
            best_label = None
            best_score = -float('inf')
            scores = {}
            
            for label, prior in label_priors.items():
                score = math.log(prior)
                total_words_in_label = len(word_probs.get(label, {}))
                
                for word in words:
                    if word in vocabulary:
                        prob = word_probs[label].get(word, 1 / (total_words_in_label + vocabulary_size))
                    else:
                        prob = 1 / (total_words_in_label + vocabulary_size)
                    score += math.log(prob)
                    
                scores[label] = score
                if score > best_score:
                    best_score = score
                    best_label = label
                    
            # Convert log probabilities to relative confidence
            max_score = max(scores.values())
            exp_scores = {}
            for l, s in scores.items():
                try:
                    exp_scores[l] = math.exp(s - max_score)
                except OverflowError:
                    exp_scores[l] = 0.0
            sum_exp = sum(exp_scores.values()) or 1.0
            confidences = {l: exp / sum_exp for l, exp in exp_scores.items()}
            
            return {
                "prediction": best_label,
                "confidence": confidences.get(best_label, 1.0),
                "all_scores": confidences
            }
        except Exception:
            return None
        finally:
            conn.close()
