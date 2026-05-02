from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity
from models.database import get_db
from services.rag_service import retrieve_relevant_chunks, get_student_history_summary
from services.ai_service import chat_with_document

chat_bp = Blueprint("chat", __name__)


@chat_bp.route("/message", methods=["POST"])
@jwt_required()
def send_message():
    user_id = int(get_jwt_identity())
    data = request.get_json()
    message = data.get("message", "").strip()
    doc_id = data.get("doc_id")
    model = data.get("model", "groq")

    if not message:
        return jsonify({"error": "Message is required"}), 400

    conn = get_db()
    c = conn.cursor()

    # Save user message
    c.execute("""
        INSERT INTO chat_history (user_id, doc_id, role, content, model_used)
        VALUES (?, ?, 'user', ?, ?)
    """, (user_id, doc_id, message, model))
    conn.commit()

    # Get recent history
    c.execute("""
        SELECT role, content FROM chat_history
        WHERE user_id=? AND doc_id IS ?
        ORDER BY created_at DESC LIMIT 10
    """, (user_id, doc_id))
    history = list(reversed([dict(row) for row in c.fetchall()]))
    conn.close()

    # Retrieve relevant chunks
    context_chunks = retrieve_relevant_chunks(message, user_id, doc_id, top_k=4)
    history_summary = get_student_history_summary(user_id)

    try:
        response = chat_with_document(message, context_chunks, history, history_summary, model)
    except Exception as e:
        response = f"I'm having trouble connecting to the AI model. Please check your API key. Error: {str(e)}"

    # Save assistant response
    conn = get_db()
    c = conn.cursor()
    c.execute("""
        INSERT INTO chat_history (user_id, doc_id, role, content, model_used)
        VALUES (?, ?, 'assistant', ?, ?)
    """, (user_id, doc_id, response, model))
    conn.commit()
    conn.close()

    return jsonify({
        "response": response,
        "model": model,
        "context_used": len(context_chunks) > 0
    }), 200


@chat_bp.route("/history", methods=["GET"])
@jwt_required()
def get_history():
    user_id = int(get_jwt_identity())
    doc_id = request.args.get("doc_id", type=int)

    conn = get_db()
    c = conn.cursor()

    if doc_id:
        c.execute("""
            SELECT id, role, content, model_used, created_at
            FROM chat_history WHERE user_id=? AND doc_id=?
            ORDER BY created_at ASC LIMIT 50
        """, (user_id, doc_id))
    else:
        c.execute("""
            SELECT id, role, content, model_used, created_at
            FROM chat_history WHERE user_id=?
            ORDER BY created_at ASC LIMIT 50
        """, (user_id,))

    messages = [dict(row) for row in c.fetchall()]
    conn.close()
    return jsonify(messages), 200


@chat_bp.route("/clear", methods=["DELETE"])
@jwt_required()
def clear_history():
    user_id = int(get_jwt_identity())
    doc_id = request.args.get("doc_id", type=int)

    conn = get_db()
    c = conn.cursor()
    if doc_id:
        c.execute("DELETE FROM chat_history WHERE user_id=? AND doc_id=?", (user_id, doc_id))
    else:
        c.execute("DELETE FROM chat_history WHERE user_id=?", (user_id,))
    conn.commit()
    conn.close()
    return jsonify({"message": "Chat history cleared"}), 200
