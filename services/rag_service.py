"""
RAG Service - handles PDF extraction, chunking, embedding, and retrieval.
Uses sentence-transformers (free, local) for embeddings.
"""
import os
import json
import re
import numpy as np
from typing import List, Tuple, Optional

# PDF extraction
try:
    import pdfplumber
    PDF_LIB = "pdfplumber"
except ImportError:
    PDF_LIB = None

# Embeddings - sentence-transformers
try:
    from sentence_transformers import SentenceTransformer
    _embedding_model = SentenceTransformer("all-MiniLM-L6-v2")
    EMBEDDINGS_AVAILABLE = True
except Exception:
    EMBEDDINGS_AVAILABLE = False
    _embedding_model = None

from models.database import get_db

UPLOAD_DIR = os.path.join(os.path.dirname(__file__), "..", "uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)


def extract_text_from_pdf(filepath: str) -> str:
    """Extract all text from a PDF file."""
    text = ""
    if PDF_LIB == "pdfplumber":
        import pdfplumber
        with pdfplumber.open(filepath) as pdf:
            for page in pdf.pages:
                page_text = page.extract_text()
                if page_text:
                    text += page_text + "\n\n"
    return text.strip()


def chunk_text(text: str, chunk_size: int = 500, overlap: int = 100) -> List[str]:
    """Split text into overlapping chunks."""
    # Split by paragraphs first
    paragraphs = [p.strip() for p in re.split(r'\n\s*\n', text) if p.strip()]
    
    chunks = []
    current_chunk = ""
    
    for para in paragraphs:
        if len(current_chunk) + len(para) <= chunk_size:
            current_chunk += " " + para if current_chunk else para
        else:
            if current_chunk:
                chunks.append(current_chunk.strip())
                # Overlap: keep last part
                words = current_chunk.split()
                overlap_words = words[-overlap//5:] if len(words) > overlap//5 else words
                current_chunk = " ".join(overlap_words) + " " + para
            else:
                current_chunk = para
    
    if current_chunk.strip():
        chunks.append(current_chunk.strip())
    
    # Ensure no chunk is too short
    return [c for c in chunks if len(c) > 50]


def get_embedding(text: str) -> Optional[List[float]]:
    """Get embedding vector for a text."""
    if not EMBEDDINGS_AVAILABLE or _embedding_model is None:
        return None
    try:
        embedding = _embedding_model.encode(text, convert_to_numpy=True)
        return embedding.tolist()
    except Exception:
        return None


def cosine_similarity(a: List[float], b: List[float]) -> float:
    """Compute cosine similarity between two vectors."""
    a, b = np.array(a), np.array(b)
    norm_a, norm_b = np.linalg.norm(a), np.linalg.norm(b)
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return float(np.dot(a, b) / (norm_a * norm_b))


def store_document_chunks(doc_id: int, user_id: int, chunks: List[str]):
    """Store chunks and their embeddings in the database."""
    conn = get_db()
    c = conn.cursor()
    
    for i, chunk in enumerate(chunks):
        embedding = get_embedding(chunk)
        embedding_json = json.dumps(embedding) if embedding else None
        
        c.execute("""
            INSERT INTO chunks (doc_id, user_id, chunk_index, content, embedding)
            VALUES (?, ?, ?, ?, ?)
        """, (doc_id, user_id, i, chunk, embedding_json))
    
    c.execute("UPDATE documents SET chunk_count = ? WHERE id = ?", (len(chunks), doc_id))
    conn.commit()
    conn.close()


def retrieve_relevant_chunks(query: str, user_id: int, doc_id: Optional[int] = None,
                              top_k: int = 5) -> List[str]:
    """Retrieve top-k most relevant chunks for a query."""
    conn = get_db()
    c = conn.cursor()
    
    if doc_id:
        c.execute("SELECT content, embedding FROM chunks WHERE user_id=? AND doc_id=?",
                  (user_id, doc_id))
    else:
        c.execute("SELECT content, embedding FROM chunks WHERE user_id=?", (user_id,))
    
    rows = c.fetchall()
    conn.close()
    
    if not rows:
        return []
    
    # If no embeddings, return first top_k chunks
    if not EMBEDDINGS_AVAILABLE:
        return [row["content"] for row in rows[:top_k]]
    
    query_embedding = get_embedding(query)
    if not query_embedding:
        return [row["content"] for row in rows[:top_k]]
    
    scored = []
    for row in rows:
        if row["embedding"]:
            chunk_emb = json.loads(row["embedding"])
            score = cosine_similarity(query_embedding, chunk_emb)
            scored.append((score, row["content"]))
        else:
            scored.append((0.0, row["content"]))
    
    scored.sort(key=lambda x: x[0], reverse=True)
    return [content for _, content in scored[:top_k]]


def get_all_chunks_text(user_id: int, doc_id: int) -> str:
    """Get all text from a document for question generation."""
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT content FROM chunks WHERE user_id=? AND doc_id=? ORDER BY chunk_index",
              (user_id, doc_id))
    rows = c.fetchall()
    conn.close()
    return "\n\n".join(row["content"] for row in rows)


def get_student_history_summary(user_id: int) -> str:
    """Build a RAG context string from the student's past test performance."""
    conn = get_db()
    c = conn.cursor()
    c.execute("""
        SELECT title, score, total, feedback_json, completed_at
        FROM tests
        WHERE user_id=? AND status='completed'
        ORDER BY completed_at DESC LIMIT 10
    """, (user_id,))
    tests = c.fetchall()
    conn.close()
    
    if not tests:
        return "No previous test history available."
    
    summary_parts = ["Student's past performance:"]
    for t in tests:
        pct = round((t["score"] / t["total"]) * 100) if t["total"] else 0
        feedback = json.loads(t["feedback_json"]) if t["feedback_json"] else {}
        weaknesses = feedback.get("weaknesses", [])
        summary_parts.append(
            f"- Test '{t['title']}': {t['score']}/{t['total']} ({pct}%) on {t['completed_at'][:10]}. "
            f"Weak areas: {', '.join(weaknesses[:3]) if weaknesses else 'none noted'}."
        )
    
    return "\n".join(summary_parts)
