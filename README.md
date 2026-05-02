# 🧠 StudyMind AI — Smart Study Planner

> Final Year Project — AI-powered study planner with RAG memory, dual AI models, PDF Q&A generation, voice-input tests, and performance analytics.

---

## 📋 Table of Contents
- [Features](#features)
- [Architecture](#architecture)
- [Tech Stack](#tech-stack)
- [Setup Guide](#setup-guide)
- [API Reference](#api-reference)
- [Project Structure](#project-structure)
- [How RAG Works](#how-rag-works)
- [AI Models](#ai-models)

---

## ✨ Features

### 📄 Document Management
- Upload study material PDFs and/or question bank PDFs
- Automatic text extraction and chunking (500-token chunks, 100-token overlap)
- Vector embeddings stored locally using `sentence-transformers` (all-MiniLM-L6-v2)
- Organize by subject and semester

### 🤖 AI Question Generation
- Automatically generates Q&A pairs directly from PDF content
- Answers extracted verbatim from the source document
- Configurable: 5–20 questions per document
- Covers easy / medium / hard difficulty with topic tagging
- **Answer modification**: Ask AI to make answers shorter, longer, or add examples

### 📝 Smart Test Engine
- Auto-selects questions from your document or question bank
- Type answers OR use **voice input** (Web Speech API)
- Skip questions and come back
- Real-time progress indicator
- AI evaluates each answer against the correct answer + PDF context

### 📊 Detailed Scoring & Feedback
- Per-question scores (0–10)
- Overall percentage + grade
- **Strengths** — what you know well
- **Weaknesses** — topics to revisit
- **Improvement suggestions** — actionable next steps
- Full question-by-question review with AI feedback

### 💬 RAG Chatbot
- Ask questions about any uploaded document
- Context-aware answers pulled from PDF chunks via cosine similarity
- Maintains conversation history per document
- Switch between Groq and HuggingFace mid-conversation

### 🧠 Long-term RAG Memory
- Every student's test history stored in SQLite
- AI references past performance when generating feedback
- Tracks weaknesses across semesters and years
- Performance trends visible in dashboard

### 👤 Authentication
- Simple email/password signup and login
- JWT-based sessions (no cookies needed)
- Per-user document isolation
- Color-coded avatars

---

## 🏗️ Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                      FRONTEND (HTML/JS)                      │
│  Auth → Dashboard → Documents → Questions → Test → Chat     │
└────────────────────────┬────────────────────────────────────┘
                         │ REST API (localhost:5000)
┌────────────────────────▼────────────────────────────────────┐
│                    FLASK BACKEND                             │
│                                                             │
│  /api/auth    → JWT auth (register, login, me)              │
│  /api/upload  → PDF upload, text extraction, chunking       │
│  /api/questions → Generate, list, modify Q&A                │
│  /api/test    → Create, conduct, submit, score tests        │
│  /api/chat    → RAG-powered chatbot                         │
└────────┬──────────────────┬───────────────────┬────────────┘
         │                  │                   │
┌────────▼───────┐ ┌────────▼───────┐ ┌─────────▼──────────┐
│   SQLite DB    │ │ RAG Service    │ │   AI Service        │
│                │ │                │ │                     │
│  users         │ │ pdfplumber     │ │  Groq API           │
│  documents     │ │ text chunking  │ │  (llama3-8b-8192)   │
│  chunks+embeds │ │ sentence-trans │ │                     │
│  questions     │ │ cosine sim     │ │  HuggingFace        │
│  tests         │ │ top-k retrieval│ │  (flan-t5-base)     │
│  chat_history  │ └────────────────┘ └─────────────────────┘
└────────────────┘
```

---

## 🛠️ Tech Stack

| Layer | Technology |
|-------|-----------|
| Frontend | Vanilla HTML/CSS/JS (React via CDN) |
| Backend | Python 3.10+, Flask |
| Auth | Flask-JWT-Extended, bcrypt |
| Database | SQLite (via Python sqlite3) |
| PDF Parsing | pdfplumber |
| Embeddings | sentence-transformers (all-MiniLM-L6-v2) |
| Vector Search | Cosine similarity (numpy) |
| AI Model 1 | Groq API — llama3-8b-8192 (free tier) |
| AI Model 2 | HuggingFace Transformers — flan-t5-base (local, free) |
| Voice Input | Web Speech API (browser built-in) |

---

## 🚀 Setup Guide

### Prerequisites
- Python 3.10 or higher
- A free Groq API key → https://console.groq.com (takes 30 seconds)
- A modern browser (Chrome recommended for voice input)

### Step 1 — Clone / Download
```bash
# If using git:
git clone <your-repo-url>
cd smart-study-planner

# Or just extract the zip and cd into the folder
```

### Step 2 — Run Setup Script

**Linux / Mac:**
```bash
chmod +x setup.sh
./setup.sh
```

**Windows:**
```
Double-click setup.bat
```

### Step 3 — Set Your Groq API Key

**Linux / Mac:**
```bash
export GROQ_API_KEY="gsk_your_key_here"
```

**Windows:**
```cmd
set GROQ_API_KEY=gsk_your_key_here
```

Or create a `.env` file in the `backend/` folder:
```
GROQ_API_KEY=gsk_your_key_here
JWT_SECRET=any-random-string-you-choose
```

Then install python-dotenv and add to `app.py`:
```python
from dotenv import load_dotenv
load_dotenv()
```

### Step 4 — Start the Backend
```bash
cd backend
source venv/bin/activate      # Windows: venv\Scripts\activate
python app.py
```

You should see:
```
 * Running on http://127.0.0.1:5000
```

### Step 5 — Open the Frontend
Simply open `frontend/index.html` in your browser.

> ⚠️ If your browser blocks fetch to localhost, serve the frontend with:
> ```bash
> cd frontend && python3 -m http.server 3000
> ```
> Then open http://localhost:3000

---

## 📡 API Reference

### Auth
| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/auth/register` | `{name, email, password}` |
| POST | `/api/auth/login` | `{email, password}` → `{token, user}` |
| GET  | `/api/auth/me` | Get current user (JWT required) |

### Documents
| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/upload/document` | Multipart form: file + subject + semester + doc_type |
| GET  | `/api/upload/documents` | List user's documents |
| DELETE | `/api/upload/documents/:id` | Delete document + chunks |

### Questions
| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/questions/generate` | `{doc_id, num_questions, model}` |
| GET  | `/api/questions/all` | All questions across documents |
| GET  | `/api/questions/list/:doc_id` | Questions for a document |
| POST | `/api/questions/modify/:id` | `{modification, model}` |
| DELETE | `/api/questions/:id` | Delete question |

### Tests
| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/test/create` | `{doc_id?, question_ids?, num_questions, title}` |
| GET  | `/api/test/:id/questions` | Get test questions (no answers) |
| POST | `/api/test/:id/submit` | `{answers: {q_id: answer}, model}` |
| GET  | `/api/test/history` | All completed tests |
| GET  | `/api/test/:id/report` | Full report with evaluations |
| GET  | `/api/test/stats` | Dashboard statistics |

### Chat
| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/chat/message` | `{message, doc_id?, model}` |
| GET  | `/api/chat/history?doc_id=` | Chat history |
| DELETE | `/api/chat/clear?doc_id=` | Clear history |

---

## 📁 Project Structure

```
smart-study-planner/
├── backend/
│   ├── app.py                  # Flask app entry point
│   ├── requirements.txt        # Python dependencies
│   ├── routes/
│   │   ├── auth.py             # Register, login, JWT
│   │   ├── upload.py           # PDF upload & processing
│   │   ├── questions.py        # Q&A generation & modification
│   │   ├── test.py             # Test creation, submission, scoring
│   │   └── chat.py             # RAG chatbot
│   ├── models/
│   │   └── database.py         # SQLite schema & connection
│   └── services/
│       ├── rag_service.py      # PDF → chunks → embeddings → retrieval
│       └── ai_service.py       # Groq + HuggingFace wrappers
├── frontend/
│   └── index.html              # Complete single-file React app
├── data/                       # SQLite DB (auto-created)
├── uploads/                    # User PDFs (auto-created)
├── setup.sh                    # Linux/Mac setup
├── setup.bat                   # Windows setup
└── README.md
```

---

## 🔍 How RAG Works

**Retrieval-Augmented Generation** is the core of StudyMind's intelligence:

1. **Ingestion**: When you upload a PDF, `pdfplumber` extracts all text
2. **Chunking**: Text is split into ~500-character overlapping chunks
3. **Embedding**: Each chunk is encoded into a 384-dimensional vector using `all-MiniLM-L6-v2`
4. **Storage**: Vectors are stored as JSON in SQLite alongside the text
5. **Retrieval**: When generating questions or chatting, your query is also embedded, then cosine similarity finds the top-k most relevant chunks
6. **Generation**: The retrieved chunks are injected into the AI prompt as context, ensuring answers come from your actual document

**Long-term Memory**: Past test results are summarized and injected into every evaluation, so the AI knows your historical weaknesses and personalizes its feedback.

---

## 🤖 AI Models

### ⚡ Groq (Recommended)
- **Model**: `llama3-8b-8192`
- **Speed**: ~200 tokens/second (extremely fast)
- **Cost**: Free tier — 14,400 requests/day
- **Get key**: https://console.groq.com

### 🤗 HuggingFace Transformers (Local, No API Key)
- **Model**: `google/flan-t5-base`
- **Speed**: Slower (CPU inference)
- **Cost**: Completely free, runs locally
- **First run**: Downloads ~250MB model automatically
- **Best for**: Offline use or when Groq quota is exceeded

---

## 🎓 For Evaluators

This project demonstrates:
- **RAG Architecture**: Vector embeddings + cosine similarity retrieval
- **Dual AI Integration**: Cloud (Groq) and local (HuggingFace) models
- **Full-stack Development**: Flask REST API + React frontend
- **Persistent Memory**: Cross-session student performance tracking
- **NLP Pipeline**: PDF → Text → Chunks → Embeddings → Generation
- **Voice I/O**: Web Speech API integration
- **Professional UI/UX**: Dark theme, animations, responsive design
