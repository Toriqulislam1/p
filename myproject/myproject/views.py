from django.shortcuts import render
from django.http import JsonResponse, HttpResponse
from django.views.decorators.csrf import csrf_exempt
import json
import os
import tempfile
from pathlib import Path
from myproject import rag

# Ensure database and core services are active
BASE_DIR = Path(__file__).resolve().parent.parent

def home(request):
    """
    Renders the custom, premium home page (SPA interface).
    """
    return render(request, 'index.html')


# ==========================================
# 1. API - CHAT SESSIONS
# ==========================================

@csrf_exempt
def api_sessions(request):
    """
    GET: List all chat sessions
    POST: Create a new chat session
    """
    if request.method == 'GET':
        sessions = rag.get_sessions()
        return JsonResponse({"success": True, "sessions": sessions})
        
    elif request.method == 'POST':
        try:
            data = json.loads(request.body)
            session_id = data.get('id')
            title = data.get('title', 'New Chat')
            model = data.get('model', 'gemini-1.5-flash')
            system_prompt = data.get('system_prompt')
            
            if not session_id:
                return JsonResponse({"success": False, "error": "session_id is required"}, status=400)
                
            rag.create_session(session_id, title, model, system_prompt)
            return JsonResponse({"success": True, "message": "Session created"})
        except Exception as e:
            return JsonResponse({"success": False, "error": str(e)}, status=500)
            
    return JsonResponse({"success": False, "error": "Method not allowed"}, status=405)


@csrf_exempt
def api_session_detail(request, session_id):
    """
    GET: Get messages for session
    DELETE: Delete session
    """
    if request.method == 'GET':
        try:
            messages = rag.get_session_messages(session_id)
            return JsonResponse({"success": True, "messages": messages})
        except Exception as e:
            return JsonResponse({"success": False, "error": str(e)}, status=500)
            
    elif request.method == 'DELETE':
        try:
            rag.delete_session(session_id)
            return JsonResponse({"success": True, "message": "Session deleted"})
        except Exception as e:
            return JsonResponse({"success": False, "error": str(e)}, status=500)
            
    return JsonResponse({"success": False, "error": "Method not allowed"}, status=405)


@csrf_exempt
def api_clear_messages(request, session_id):
    """
    POST: Clear messages inside a session
    """
    if request.method == 'POST':
        try:
            rag.clear_session_messages(session_id)
            return JsonResponse({"success": True, "message": "Session cleared"})
        except Exception as e:
            return JsonResponse({"success": False, "error": str(e)}, status=500)
            
    return JsonResponse({"success": False, "error": "Method not allowed"}, status=405)


# ==========================================
# 2. API - CHAT / RAG INFERENCE
# ==========================================

@csrf_exempt
def api_chat(request):
    """
    POST: Submit query, perform retrieval (RAG) if active, and get Gemini reply
    """
    if request.method != 'POST':
        return JsonResponse({"success": False, "error": "Method not allowed"}, status=405)
        
    try:
        data = json.loads(request.body)
        session_id = data.get('session_id')
        query = data.get('query')
        use_rag = data.get('use_rag', True)
        engine = data.get('engine', 'gemini')
        model_name = data.get('model') or ('gemini-1.5-flash' if engine == 'gemini' else 'llama3')
        temperature = float(data.get('temperature', 0.7))
        
        # Check API Key: priority is frontend header, then environment variable
        api_key = request.headers.get('X-Gemini-Key') or os.environ.get('GEMINI_API_KEY')
        
        if not session_id or not query:
            return JsonResponse({"success": False, "error": "session_id and query are required"}, status=400)
            
        if engine == 'gemini' and not api_key:
            return JsonResponse({
                "success": False, 
                "error": "Gemini API key missing. Please enter your API key in settings or set GEMINI_API_KEY environment variable."
            }, status=400)
            
        result = rag.get_rag_response(
            session_id=session_id,
            query=query,
            api_key=api_key if engine == 'gemini' else None,
            use_rag=use_rag,
            model_name=model_name,
            temperature=temperature,
            engine=engine
        )
        
        if result.get("success"):
            return JsonResponse(result)
        else:
            return JsonResponse({"success": False, "error": result.get("error")}, status=500)
            
    except Exception as e:
        return JsonResponse({"success": False, "error": str(e)}, status=500)


# ==========================================
# 3. API - DOCUMENT UPLOAD & INDEXING
# ==========================================

@csrf_exempt
def api_documents(request):
    """
    GET: Get list of all indexed files
    POST: Upload and chunk document, add to vector database index
    """
    if request.method == 'GET':
        docs = rag.RAGManager.get_documents_list()
        return JsonResponse({"success": True, "documents": docs})
        
    elif request.method == 'POST':
        if 'file' not in request.FILES:
            return JsonResponse({"success": False, "error": "No file uploaded"}, status=400)
            
        file_obj = request.FILES['file']
        file_name = file_obj.name
        file_size = file_obj.size
        
        # Supported extensions
        ext = os.path.splitext(file_name)[1].lower()
        if ext not in ['.txt', '.pdf', '.md']:
            return JsonResponse({"success": False, "error": f"Unsupported file type '{ext}'. Supported: TXT, PDF, MD"}, status=400)
            
        try:
            # Save file to a temporary location to process
            with tempfile.NamedTemporaryFile(delete=False, suffix=ext) as temp_file:
                for chunk in file_obj.chunks():
                    temp_file.write(chunk)
                temp_file_path = temp_file.name
                
            # Extract text
            text_content = ""
            if ext == '.pdf':
                text_content = rag.extract_text_from_pdf(temp_file_path)
            else:
                with open(temp_file_path, 'r', encoding='utf-8', errors='ignore') as f:
                    text_content = f.read()
                    
            # Clean up temp file
            if os.path.exists(temp_file_path):
                os.remove(temp_file_path)
                
            if not text_content.strip():
                return JsonResponse({"success": False, "error": "No readable text found in document"}, status=400)
                
            # Chunk text
            chunks = rag.split_text_into_chunks(text_content, chunk_size=500, chunk_overlap=100)
            
            if not chunks:
                return JsonResponse({"success": False, "error": "Failed to divide document into chunks"}, status=400)
                
            # Index document and chunks in sqlite
            doc_id = rag.RAGManager.register_document(
                file_name=file_name,
                file_type=ext[1:].upper(),
                file_size=file_size,
                chunks=chunks
            )
            
            return JsonResponse({
                "success": True, 
                "message": f"Successfully indexed '{file_name}'!",
                "document": {
                    "id": doc_id,
                    "file_name": file_name,
                    "file_type": ext[1:].upper(),
                    "file_size": file_size,
                    "chunk_count": len(chunks)
                }
            })
            
        except Exception as e:
            return JsonResponse({"success": False, "error": str(e)}, status=500)
            
    return JsonResponse({"success": False, "error": "Method not allowed"}, status=405)


@csrf_exempt
def api_document_delete(request):
    """
    POST/DELETE: Remove document chunks from vector index
    """
    if request.method in ['POST', 'DELETE']:
        try:
            if request.method == 'POST':
                data = json.loads(request.body)
                file_name = data.get('file_name')
            else:
                file_name = request.GET.get('file_name')
                
            if not file_name:
                return JsonResponse({"success": False, "error": "file_name is required"}, status=400)
                
            rag.RAGManager.delete_document(file_name)
            return JsonResponse({"success": True, "message": f"Document '{file_name}' removed from index"})
        except Exception as e:
            return JsonResponse({"success": False, "error": str(e)}, status=500)
            
    return JsonResponse({"success": False, "error": "Method not allowed"}, status=405)


@csrf_exempt
def api_classifier_data(request):
    """
    GET: Fetch list of chunks with source documents & current labels.
    POST: Save classification label for a list of chunks.
    """
    if request.method == 'GET':
        try:
            conn = rag.get_db_conn()
            cursor = conn.cursor()
            cursor.execute("""
                SELECT c.id, c.content, d.file_name, l.label 
                FROM chunks c 
                JOIN documents d ON c.doc_id = d.id 
                LEFT JOIN chunk_labels l ON c.id = l.chunk_id
            """)
            rows = cursor.fetchall()
            conn.close()
            
            chunks_list = [dict(row) for row in rows]
            return JsonResponse({"success": True, "chunks": chunks_list})
        except Exception as e:
            return JsonResponse({"success": False, "error": str(e)}, status=500)
        
    elif request.method == 'POST':
        try:
            data = json.loads(request.body)
            labels_to_save = data.get("labels", [])
            
            conn = rag.get_db_conn()
            cursor = conn.cursor()
            for item in labels_to_save:
                chunk_id = int(item.get("chunk_id"))
                label = item.get("label")
                if chunk_id and label:
                    cursor.execute("""
                        INSERT INTO chunk_labels (chunk_id, label) VALUES (?, ?)
                        ON CONFLICT(chunk_id) DO UPDATE SET label=excluded.label
                    """, (chunk_id, label))
            conn.commit()
            conn.close()
            return JsonResponse({"success": True, "message": "Chunk labels saved successfully!"})
        except Exception as e:
            return JsonResponse({"success": False, "error": str(e)}, status=500)
            
    return JsonResponse({"success": False, "error": "Method not allowed"}, status=405)


@csrf_exempt
def api_classifier_train(request):
    """
    POST: Trains the custom AI Naive Bayes classifier on all labeled data.
    """
    if request.method != 'POST':
        return JsonResponse({"success": False, "error": "Method not allowed"}, status=405)
        
    try:
        conn = rag.get_db_conn()
        cursor = conn.cursor()
        cursor.execute("""
            SELECT c.content as text, l.label 
            FROM chunks c 
            JOIN chunk_labels l ON c.id = l.chunk_id
        """)
        rows = cursor.fetchall()
        conn.close()
        
        training_data = [{"text": r["text"], "label": r["label"]} for r in rows]
        
        if not training_data:
            return JsonResponse({
                "success": False, 
                "error": "No training data found. Please tag/label at least 2 document chunks before training."
            }, status=400)
            
        report = rag.TextClassifierAI.train(training_data)
        return JsonResponse(report)
    except Exception as e:
        return JsonResponse({"success": False, "error": str(e)}, status=500)


@csrf_exempt
def api_classifier_predict(request):
    """
    POST: Predicts category labels for user-submitted query text.
    """
    if request.method != 'POST':
        return JsonResponse({"success": False, "error": "Method not allowed"}, status=405)
        
    try:
        data = json.loads(request.body)
        text = data.get("text")
        if not text:
            return JsonResponse({"success": False, "error": "text is required"}, status=400)
            
        prediction = rag.TextClassifierAI.predict(text)
        if not prediction:
            return JsonResponse({
                "success": False, 
                "error": "Custom AI model is not trained yet. Please tag some text chunks and train the model first."
            }, status=400)
            
        return JsonResponse({"success": True, "result": prediction})
    except Exception as e:
        return JsonResponse({"success": False, "error": str(e)}, status=500)


# ==========================================
# AURA SELF-AI MODEL ENDPOINTS
# ==========================================

@csrf_exempt
def api_aura_train(request):
    """
    POST: Trains AuraLM on ALL uploaded document chunks in the knowledge base.
    """
    if request.method != 'POST':
        return JsonResponse({"success": False, "error": "Method not allowed"}, status=405)

    try:
        from myproject.aura_ai import AuraTrainer

        # Pull all chunk text from SQLite
        conn = rag.get_db_conn()
        cur  = conn.cursor()
        cur.execute("SELECT content FROM chunks ORDER BY doc_id, chunk_index")
        rows = cur.fetchall()
        conn.close()

        if not rows:
            return JsonResponse({
                "success": False,
                "error": "No documents found! Upload at least one .txt or .md file via the Knowledge Base first, then train."
            }, status=400)

        texts = [r["content"] for r in rows]
        report = AuraTrainer.train_from_texts(texts)
        return JsonResponse(report)

    except Exception as e:
        return JsonResponse({"success": False, "error": str(e)}, status=500)


@csrf_exempt
def api_aura_status(request):
    """
    GET: Returns current AuraLM model metadata (is_trained, vocab_size, etc.)
    """
    try:
        from myproject.aura_ai import AuraTrainer

        is_trained = AuraTrainer.is_trained()
        meta       = AuraTrainer.get_model_meta() if is_trained else {}

        # Count available training chunks
        conn = rag.get_db_conn()
        cur  = conn.cursor()
        cur.execute("SELECT COUNT(*) as n FROM chunks")
        chunk_count = cur.fetchone()["n"]
        cur.execute("SELECT COUNT(*) as n FROM documents")
        doc_count = cur.fetchone()["n"]
        conn.close()

        return JsonResponse({
            "success":      True,
            "is_trained":   is_trained,
            "doc_count":    doc_count,
            "chunk_count":  chunk_count,
            "vocab_size":   int(meta.get("vocab_size",    0)),
            "total_tokens": int(meta.get("total_tokens",  0)),
            "bigram_pairs": int(meta.get("bigram_pairs",  0)),
            "trigram_pairs":int(meta.get("trigram_pairs", 0)),
            "trained_at":   meta.get("trained_at", None),
        })
    except Exception as e:
        return JsonResponse({"success": False, "error": str(e)}, status=500)


@csrf_exempt
def api_aura_predict(request):
    """
    POST: Ask AuraLM a question directly (used by the AI Studio test panel).
    """
    if request.method != 'POST':
        return JsonResponse({"success": False, "error": "Method not allowed"}, status=405)

    try:
        from myproject.aura_ai import AuraLM

        data        = json.loads(request.body)
        query       = data.get("query", "").strip()
        temperature = float(data.get("temperature", 0.8))

        if not query:
            return JsonResponse({"success": False, "error": "query is required"}, status=400)

        response = AuraLM.respond(query=query, context_chunks=None, temperature=temperature)
        return JsonResponse({"success": True, "response": response})

    except Exception as e:
        return JsonResponse({"success": False, "error": str(e)}, status=500)

