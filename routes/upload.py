from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity
import os
import uuid
from models.database import get_db
from services.rag_service import (
    extract_text_from_pdf, chunk_text, store_document_chunks, UPLOAD_DIR
)

upload_bp = Blueprint("upload", __name__)

ALLOWED_EXTENSIONS = {"pdf"}

def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


@upload_bp.route("/document", methods=["POST"])
@jwt_required()
def upload_document():
    user_id = int(get_jwt_identity())

    if "file" not in request.files:
        return jsonify({"error": "No file provided"}), 400

    file = request.files["file"]
    if not file.filename or not allowed_file(file.filename):
        return jsonify({"error": "Only PDF files are supported"}), 400

    doc_type = request.form.get("doc_type", "study")  # study or questionbank
    subject = request.form.get("subject", "")
    semester = request.form.get("semester", "")

    # Save file
    safe_name = f"{uuid.uuid4().hex}.pdf"
    user_dir = os.path.join(UPLOAD_DIR, str(user_id))
    os.makedirs(user_dir, exist_ok=True)
    filepath = os.path.join(user_dir, safe_name)
    file.save(filepath)

    # Extract text
    text = extract_text_from_pdf(filepath)
    if not text or len(text) < 100:
        os.remove(filepath)
        return jsonify({"error": "Could not extract text from PDF. Ensure it's not scanned/image-only."}), 422

    # Store doc record
    conn = get_db()
    c = conn.cursor()
    c.execute("""
        INSERT INTO documents (user_id, filename, original_name, doc_type, subject, semester)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (user_id, safe_name, file.filename, doc_type, subject, semester))
    conn.commit()
    doc_id = c.lastrowid
    conn.close()

    # Chunk and embed (async-like - done synchronously for simplicity)
    chunks = chunk_text(text)
    store_document_chunks(doc_id, user_id, chunks)

    return jsonify({
        "message": "Document uploaded and processed successfully",
        "doc_id": doc_id,
        "filename": file.filename,
        "doc_type": doc_type,
        "chunks": len(chunks),
        "subject": subject,
        "semester": semester
    }), 201


@upload_bp.route("/documents", methods=["GET"])
@jwt_required()
def list_documents():
    user_id = int(get_jwt_identity())
    conn = get_db()
    c = conn.cursor()
    c.execute("""
        SELECT id, original_name, doc_type, subject, semester, chunk_count, uploaded_at
        FROM documents WHERE user_id=? ORDER BY uploaded_at DESC
    """, (user_id,))
    docs = [dict(row) for row in c.fetchall()]
    conn.close()
    return jsonify(docs), 200


@upload_bp.route("/documents/<int:doc_id>", methods=["DELETE"])
@jwt_required()
def delete_document(doc_id):
    user_id = int(get_jwt_identity())
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT filename FROM documents WHERE id=? AND user_id=?", (doc_id, user_id))
    doc = c.fetchone()
    if not doc:
        conn.close()
        return jsonify({"error": "Document not found"}), 404
    
    # Delete chunks and document record
    c.execute("DELETE FROM chunks WHERE doc_id=? AND user_id=?", (doc_id, user_id))
    c.execute("DELETE FROM documents WHERE id=? AND user_id=?", (doc_id, user_id))
    conn.commit()
    conn.close()
    
    # Delete file
    filepath = os.path.join(UPLOAD_DIR, str(user_id), doc["filename"])
    if os.path.exists(filepath):
        os.remove(filepath)
    
    return jsonify({"message": "Document deleted"}), 200
