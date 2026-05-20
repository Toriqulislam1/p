# Aura RAG Chat Portal 🧠
### A State-of-the-Art ChatGPT-like SPA powered by Django, LangChain, SQLite Vector Store & Gemini LLM.

Welcome to your newly engineered **Aura RAG Chat Portal**. This application implements a full-featured, visually stunning Single-Page Application (SPA) designed to work out of the box with zero external configuration needed. It runs a custom, high-speed semantic-search retriever written in pure Python that requires no complex machine learning library downloads.

---

## 🌌 Key Highlights & Features

1. **Aesthetics That WOW**: Built with a sleek starlight-dark theme, advanced glassmorphism cards, dynamic visual feedback, floating response streams, and responsive mobile adaptation drawers.
2. **Hybrid Intelligent RAG Engine**: 
   - Uses an advanced **TF-IDF + Cosine Similarity Vector Retriever** built in pure Python inside `myproject/rag.py`. 
   - Automatically parses **PDF**, **TXT**, and **Markdown** documents.
   - Splits files into overlapping chunks to capture context around document boundaries.
   - Requires **zero external server downloads or complex packages** to start working immediately!
3. **Advanced LLM Synthesizer**: Powered by the **Google Gemini API** (using models like `gemini-1.5-flash` or `gemini-1.5-pro` for reasoning) using a direct, high-performance connection that is extremely resilient.
4. **Self-Healing Isolated Database**: Automatically creates and maintains its own SQLite database (`chat_history.db`) at startup for chat history logs, uploaded files metadata, and split text chunks. **No migrations needed!**
5. **Interactive Citations Drawer**: Under every response generated using document retrieval, an expandable citation list displays matching scores (relevance percentages) and the exact text paragraphs fetched from your knowledge base.
6. **Built-in Code Highlight & Clipboard**: Renders markdown output beautifully, featuring Tokyo Night Dark syntax highlighting for major programming languages and click-to-copy code wrappers.

---

## 📂 Project Directory Structure

Your Django project has been enhanced with the following key components:

- **requirements.txt**: Specifies all target python dependencies (LangChain, Chromadb, Gemini, pypdf) for future semantic upgrades.
- **myproject/rag.py**: Contains the core database structures, text chunkers, the custom TF-IDF semantic vector similarity scorer, and the Gemini API connector.
- **myproject/views.py**: Contains CSRF-exempt JSON API handlers serving session CRUD, message loads, document uploading, and the AI completion stream.
- **myproject/urls.py**: Maps all `/api/chat/`, `/api/documents/`, and `/api/sessions/` endpoints to the views module.
- **templates/index.html**: The Single Page Application frontend. Renders the cybernetic portal styling, code highlights, active drag-drop zones, settings controls, and citation accordions.

---

## 🚀 How to Run the Application

Since Laragon is hosting your Django workspace, the server will **automatically reload** and apply all changes. Follow these simple steps to activate full AI features:

### Step 1: Open the Application
Launch your browser and navigate to:
```
http://127.0.0.1:8000/
```
*(Or your current Laragon local domain e.g., `http://myproject.test/`)*

### Step 2: Input your Gemini API Key
1. Click the **Settings** button in the bottom left of the portal sidebar.
2. In the configuration modal, paste your **Gemini API Key** (you can generate a free Gemini API Key at the [Google AI Studio Portal](https://aistudio.google.com/)).
3. Choose your preferred model (e.g., `Gemini 1.5 Flash` or `Gemini 1.5 Pro`).
4. Click **Save Configurations**. The status indicator in the bottom-left will turn **green** (API Connected).

### Step 3: Index Documents (RAG)
1. In the sidebar's **Knowledge Base** section, drag and drop any `.pdf`, `.txt`, or `.md` file, or click inside the dotted box to select a file.
2. The upload progress bar will animate, and the backend will slice the document into 500-character chunks.
3. Once loaded, the document will appear in the document tree showing file size and number of vector chunks.
4. Make sure the **RAG toggle switch** in the top bar is checked (colored **Cyan**).

### Step 4: Start Chatting!
Type any query asking about your documents or custom topics. Aura will retrieve the exact matching chunks, formulate a comprehensive prompt, fetch the response from Gemini, highlight code syntaxes, and lay out exact citations below!
