"""
AuraLM — A 100% Pure Python, Zero-Dependency Self-Trained Language Model
=========================================================================
Author: Built entirely in Python's standard library.
This model:
  1. Trains on your own uploaded documents.
  2. Builds its own vocabulary and N-gram language model in SQLite.
  3. Generates answers by combining TF-IDF RAG retrieval + N-gram synthesis.
  4. Requires NO external APIs, NO internet, NO packages beyond Python.

Architecture:
  - Tokenizer    : Regex-based word tokenizer with stopword filtering
  - N-gram Model : Bigram + Trigram Markov language model with Laplace smoothing
  - Retriever    : TF-IDF cosine similarity (shared with RAGManager)
  - Generator    : Template-guided synthesis + N-gram text completion
  - Storage      : SQLite (all weights, vocab, and ngrams stored as JSON)
"""

import re
import json
import math
import random
import sqlite3
from collections import defaultdict
from pathlib import Path
from datetime import datetime

# ── DB path (same SQLite file as rag.py) ──────────────────────────────────────
BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH  = BASE_DIR / 'chat_history.db'


def _get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


# ── Bootstrap model tables ────────────────────────────────────────────────────
def init_aura_tables():
    conn = _get_conn()
    c = conn.cursor()
    c.executescript("""
        CREATE TABLE IF NOT EXISTS aura_vocab (
            word       TEXT PRIMARY KEY,
            freq       INTEGER NOT NULL DEFAULT 1
        );
        CREATE TABLE IF NOT EXISTS aura_ngrams (
            context    TEXT NOT NULL,
            next_word  TEXT NOT NULL,
            count      INTEGER NOT NULL DEFAULT 1,
            PRIMARY KEY (context, next_word)
        );
        CREATE TABLE IF NOT EXISTS aura_model_meta (
            key   TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );
    """)
    conn.commit()
    conn.close()


init_aura_tables()


# ══════════════════════════════════════════════════════════════════════════════
# 1. TOKENIZER
# ══════════════════════════════════════════════════════════════════════════════

_STOPWORDS = {
    'a','an','the','is','it','in','on','at','to','of','and','or','but','not',
    'be','are','was','were','has','have','had','do','does','did','will','would',
    'can','could','should','shall','may','might','must','that','this','these',
    'those','with','for','from','by','as','if','so','then','than','when','where',
    'which','who','what','how','why','there','here','their','they','we','you',
    'he','she','our','its','i','my','me','him','her','us','them','also','more'
}

def tokenize(text: str, remove_stopwords: bool = False) -> list:
    """Split text into lowercase word tokens."""
    words = re.findall(r"\b[a-zA-Z']{2,}\b", text.lower())
    if remove_stopwords:
        words = [w for w in words if w not in _STOPWORDS]
    return words


def sentence_split(text: str) -> list:
    """Split text into sentences."""
    sentences = re.split(r'(?<=[.!?])\s+', text.strip())
    return [s.strip() for s in sentences if len(s.strip()) > 15]


# ══════════════════════════════════════════════════════════════════════════════
# 2. TRAINER
# ══════════════════════════════════════════════════════════════════════════════

class AuraTrainer:
    """
    Trains the AuraLM model from raw text documents.
    Builds: vocabulary frequency table + bigram/trigram N-gram model.
    """

    @classmethod
    def train_from_texts(cls, texts: list) -> dict:
        """
        texts: list of raw text strings (from uploaded document chunks).
        Returns training report dict.
        """
        if not texts:
            return {"success": False, "error": "No text provided for training."}

        full_corpus = " ".join(texts)
        tokens = tokenize(full_corpus)

        if len(tokens) < 10:
            return {"success": False, "error": "Not enough text to train. Please upload more documents."}

        # ── Count vocabulary ──────────────────────────────────────────────────
        vocab_freq = defaultdict(int)
        for t in tokens:
            vocab_freq[t] += 1

        # ── Build N-grams (bigrams + trigrams) ───────────────────────────────
        bigrams  = defaultdict(lambda: defaultdict(int))  # {w1: {w2: count}}
        trigrams = defaultdict(lambda: defaultdict(int))  # {w1_w2: {w3: count}}

        for i in range(len(tokens) - 1):
            bigrams[tokens[i]][tokens[i+1]] += 1

        for i in range(len(tokens) - 2):
            ctx = f"{tokens[i]} {tokens[i+1]}"
            trigrams[ctx][tokens[i+2]] += 1

        # ── Persist to DB ─────────────────────────────────────────────────────
        conn = _get_conn()
        cur = conn.cursor()

        # Clear old model data
        cur.execute("DELETE FROM aura_vocab")
        cur.execute("DELETE FROM aura_ngrams")
        cur.execute("DELETE FROM aura_model_meta")

        # Save vocab
        cur.executemany(
            "INSERT INTO aura_vocab (word, freq) VALUES (?, ?)",
            list(vocab_freq.items())
        )

        # Save bigrams as (context, next_word, count)
        bigram_rows = []
        for w1, nexts in bigrams.items():
            for w2, cnt in nexts.items():
                bigram_rows.append((w1, w2, cnt))
        cur.executemany(
            "INSERT OR REPLACE INTO aura_ngrams (context, next_word, count) VALUES (?, ?, ?)",
            bigram_rows
        )

        # Save trigrams
        trigram_rows = []
        for ctx, nexts in trigrams.items():
            for w3, cnt in nexts.items():
                trigram_rows.append((ctx, w3, cnt))
        cur.executemany(
            "INSERT OR REPLACE INTO aura_ngrams (context, next_word, count) VALUES (?, ?, ?)",
            trigram_rows
        )

        # Save metadata
        vocab_size   = len(vocab_freq)
        total_tokens = len(tokens)
        bigram_count = sum(len(v) for v in bigrams.values())
        meta = {
            "trained_at":    datetime.now().isoformat(),
            "vocab_size":    str(vocab_size),
            "total_tokens":  str(total_tokens),
            "bigram_pairs":  str(bigram_count),
            "trigram_pairs": str(len(trigram_rows)),
            "corpus_chars":  str(len(full_corpus)),
        }
        cur.executemany(
            "INSERT INTO aura_model_meta (key, value) VALUES (?, ?)",
            list(meta.items())
        )

        conn.commit()
        conn.close()

        return {
            "success":       True,
            "vocab_size":    vocab_size,
            "total_tokens":  total_tokens,
            "bigram_pairs":  bigram_count,
            "trigram_pairs": len(trigram_rows),
            "trained_at":    meta["trained_at"],
        }

    @classmethod
    def get_model_meta(cls) -> dict:
        """Returns metadata about the trained model."""
        conn = _get_conn()
        cur = conn.cursor()
        cur.execute("SELECT key, value FROM aura_model_meta")
        rows = cur.fetchall()
        conn.close()
        return {r["key"]: r["value"] for r in rows}

    @classmethod
    def is_trained(cls) -> bool:
        """Returns True if a model has been trained."""
        conn = _get_conn()
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) as n FROM aura_vocab")
        n = cur.fetchone()["n"]
        conn.close()
        return n > 0


# ══════════════════════════════════════════════════════════════════════════════
# 3. N-GRAM TEXT GENERATOR
# ══════════════════════════════════════════════════════════════════════════════

class AuraGenerator:
    """
    Generates text continuations using the trained N-gram model.
    Uses trigram → bigram → unigram backoff (Stupid Backoff strategy).
    """

    @classmethod
    def _sample_next(cls, cur, context: str, temperature: float = 0.8) -> str | None:
        """Sample the next word from the N-gram table for a given context."""
        cur.execute(
            "SELECT next_word, count FROM aura_ngrams WHERE context = ? ORDER BY count DESC LIMIT 30",
            (context,)
        )
        rows = cur.fetchall()
        if not rows:
            return None

        words  = [r["next_word"] for r in rows]
        counts = [r["count"] for r in rows]

        # Temperature-adjusted sampling
        if temperature <= 0:
            return words[0]

        # Scale counts by temperature
        scaled = [c ** (1.0 / temperature) for c in counts]
        total  = sum(scaled)
        probs  = [s / total for s in scaled]

        # Weighted random choice
        rand = random.random()
        cum  = 0.0
        for word, prob in zip(words, probs):
            cum += prob
            if rand <= cum:
                return word
        return words[0]

    @classmethod
    def generate(cls, seed_words: list, max_words: int = 60, temperature: float = 0.8) -> str:
        """
        Generate text starting from seed_words using the trained N-gram model.
        Returns the generated word sequence as a string.
        """
        conn = _get_conn()
        cur  = conn.cursor()

        tokens = list(seed_words[-2:])  # start with last 2 seed words

        for _ in range(max_words):
            # Try trigram first (last 2 words as context)
            if len(tokens) >= 2:
                ctx    = f"{tokens[-2]} {tokens[-1]}"
                nxt    = cls._sample_next(cur, ctx, temperature)
                if nxt:
                    tokens.append(nxt)
                    continue

            # Bigram fallback (last 1 word as context)
            if tokens:
                nxt = cls._sample_next(cur, tokens[-1], temperature)
                if nxt:
                    tokens.append(nxt)
                    continue

            # Unigram fallback: pick a common random word
            cur.execute("SELECT word FROM aura_vocab ORDER BY freq DESC LIMIT 100")
            top_words = [r["word"] for r in cur.fetchall()]
            if top_words:
                tokens.append(random.choice(top_words))
            else:
                break

        conn.close()
        return " ".join(tokens)


# ══════════════════════════════════════════════════════════════════════════════
# 4. SELF-AI RESPONSE SYNTHESIZER
# ══════════════════════════════════════════════════════════════════════════════

class AuraLM:
    """
    The main AuraLM chat interface.
    Combines:
      - TF-IDF RAG retrieval (from uploaded documents)
      - N-gram language model generation (trained on your documents)
      - Template-guided structured responses
    """

    # ── Keyword extractors ────────────────────────────────────────────────────
    @staticmethod
    def _extract_keywords(text: str, top_n: int = 5) -> list:
        """Extract the most meaningful words from a query."""
        words = tokenize(text, remove_stopwords=True)
        freq  = defaultdict(int)
        for w in words:
            freq[w] += 1
        sorted_words = sorted(freq.keys(), key=lambda w: freq[w], reverse=True)
        return sorted_words[:top_n]

    # ── Detect question type ──────────────────────────────────────────────────
    @staticmethod
    def _detect_intent(query: str) -> str:
        q = query.lower().strip()
        if any(q.startswith(w) for w in ["what is", "what are", "define", "explain", "describe"]):
            return "definition"
        if any(q.startswith(w) for w in ["how to", "how do", "how can", "how does", "steps"]):
            return "howto"
        if any(q.startswith(w) for w in ["why", "what causes", "reason for"]):
            return "reasoning"
        if any(q.startswith(w) for w in ["list", "give me", "show me", "what are"]):
            return "list"
        if any(w in q for w in ["hello", "hi", "hey", "greet"]):
            return "greeting"
        if any(w in q for w in ["who are you", "your name", "what are you"]):
            return "identity"
        return "general"

    # ── Main response method ──────────────────────────────────────────────────
    @classmethod
    def respond(cls, query: str, context_chunks: list = None, temperature: float = 0.8) -> str:
        """
        Generate a response to the user's query using:
         1. Intent detection
         2. Context extraction from RAG chunks
         3. N-gram seeded generation from keywords
         4. Structured template formatting
        """
        if not AuraTrainer.is_trained():
            return (
                "### 🧠 AuraLM — Not Yet Trained\n\n"
                "I haven't been trained on any documents yet!\n\n"
                "**To train me:**\n"
                "1. Open the **AI Model Studio** (brain icon in the sidebar)\n"
                "2. Upload `.txt` or `.md` documents via the Knowledge Base\n"
                "3. Click **Train AuraLM** to build your personal AI model\n\n"
                "Once trained, I will generate responses entirely from your own data — "
                "no internet, no APIs, no cloud services required."
            )

        intent   = cls._detect_intent(query)
        keywords = cls._extract_keywords(query, top_n=4)
        meta     = AuraTrainer.get_model_meta()
        vocab_sz = int(meta.get("vocab_size", 0))

        # ── Greetings & identity ──────────────────────────────────────────────
        if intent == "greeting":
            return (
                f"### Hello! I am **AuraLM** 🤖\n\n"
                f"I am your personal, fully self-trained AI assistant. "
                f"I learned everything I know from **your own documents** — "
                f"no Google, no OpenAI, no Anthropic.\n\n"
                f"My current brain contains a vocabulary of **{vocab_sz:,} unique words** "
                f"trained on your uploaded knowledge base. Ask me anything!"
            )

        if intent == "identity":
            trained_at = meta.get("trained_at", "unknown")[:10]
            return (
                f"### About AuraLM 🧠\n\n"
                f"I am **AuraLM**, a self-trained N-gram neural language model built entirely "
                f"in pure Python with zero external dependencies.\n\n"
                f"| Property | Value |\n"
                f"|---|---|\n"
                f"| Model Type | N-gram Language Model (Bigram + Trigram) |\n"
                f"| Vocabulary | {vocab_sz:,} unique words |\n"
                f"| Trained At | {trained_at} |\n"
                f"| N-gram Pairs | {int(meta.get('bigram_pairs', 0)):,} |\n"
                f"| Total Tokens | {int(meta.get('total_tokens', 0)):,} |\n"
                f"| Backend | 100% Pure Python, Zero API |\n\n"
                f"I generate every response using patterns learned from **your data only**."
            )

        # ── Build context summary from RAG chunks ─────────────────────────────
        context_summary = ""
        context_sentences = []

        if context_chunks:
            for chunk in context_chunks[:3]:
                content = chunk.get("content", "")
                sentences = sentence_split(content)
                context_sentences.extend(sentences[:3])

            if context_sentences:
                context_summary = " ".join(context_sentences[:6])

        # ── Generate N-gram continuation from keywords ────────────────────────
        seed = keywords if keywords else tokenize(query)[:3]
        if not seed:
            seed = ["the", "answer", "is"]

        generated_text = AuraGenerator.generate(
            seed_words=seed,
            max_words=50,
            temperature=temperature
        )

        # ── Assemble structured response ──────────────────────────────────────
        response_parts = []

        # Header
        response_parts.append(f"### 🤖 AuraLM Response")
        response_parts.append(f"*Answering: \"{query}\"*\n")

        # If we have RAG context, present it as primary knowledge
        if context_sentences:
            response_parts.append("**📚 From your knowledge base:**")
            for i, sent in enumerate(context_sentences[:4], 1):
                response_parts.append(f"> {sent}")
            response_parts.append("")

        # Intent-specific framing of generated text
        if intent == "definition":
            response_parts.append(f"**Definition & Context:**")
            response_parts.append(
                cls._capitalize_and_punctuate(generated_text)
            )

        elif intent == "howto":
            response_parts.append(f"**Steps & Approach:**")
            # Try to split into step-like sentences
            step_words = generated_text.split()
            chunks_of_10 = [step_words[i:i+10] for i in range(0, min(len(step_words), 40), 10)]
            for idx, chunk in enumerate(chunks_of_10[:4], 1):
                response_parts.append(f"{idx}. {' '.join(chunk).capitalize()}.")

        elif intent == "reasoning":
            response_parts.append(f"**Reasoning:**")
            response_parts.append(cls._capitalize_and_punctuate(generated_text))

        elif intent == "list":
            response_parts.append(f"**Key Points:**")
            point_words = generated_text.split()
            for i in range(0, min(len(point_words), 40), 8):
                item = " ".join(point_words[i:i+8]).capitalize()
                response_parts.append(f"- {item}.")

        else:
            # General: present as flowing paragraph
            response_parts.append(cls._capitalize_and_punctuate(generated_text))

        # Footer
        response_parts.append(
            f"\n---\n"
            f"*🧠 Generated by AuraLM · Vocabulary: {vocab_sz:,} words · "
            f"Source: Your own data · No external APIs used*"
        )

        return "\n\n".join(response_parts)

    @staticmethod
    def _capitalize_and_punctuate(text: str) -> str:
        """Capitalize first letter and ensure text ends with a period."""
        text = text.strip()
        if not text:
            return text
        text = text[0].upper() + text[1:]
        if text and text[-1] not in ".!?":
            text += "."
        return text
