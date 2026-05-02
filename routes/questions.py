from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity
from models.database import get_db
from services.rag_service import get_all_chunks_text, retrieve_relevant_chunks
from services.ai_service import generate_questions_from_text, modify_answer

questions_bp = Blueprint("questions", __name__)


@questions_bp.route("/generate", methods=["POST"])
@jwt_required()
def generate_questions():
    user_id = int(get_jwt_identity())
    data = request.get_json()
    doc_id = data.get("doc_id")
    num_questions = min(data.get("num_questions", 10), 20)
    model = data.get("model", "groq")

    if not doc_id:
        return jsonify({"error": "doc_id is required"}), 400

    # Verify ownership
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT id FROM documents WHERE id=? AND user_id=?", (doc_id, user_id))
    if not c.fetchone():
        conn.close()
        return jsonify({"error": "Document not found"}), 404

    # Get document text
    text = get_all_chunks_text(user_id, doc_id)
    if not text:
        conn.close()
        return jsonify({"error": "No content found in document"}), 422

    # Generate via AI
    try:
        questions = generate_questions_from_text(text, num_questions, model)
    except Exception as e:
        conn.close()
        return jsonify({"error": f"AI generation failed: {str(e)}"}), 500

    if not questions:
        conn.close()
        return jsonify({"error": "Could not generate questions from this document"}), 500

    # Store questions
    stored = []
    for q in questions:
        c.execute("""
            INSERT INTO generated_questions 
            (user_id, doc_id, question, answer, topic, difficulty)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (
            user_id, doc_id,
            q.get("question", ""),
            q.get("answer", ""),
            q.get("topic", "General"),
            q.get("difficulty", "medium")
        ))
        q_id = c.lastrowid
        stored.append({**q, "id": q_id})

    conn.commit()
    conn.close()

    return jsonify({
        "questions": stored,
        "count": len(stored)
    }), 201


@questions_bp.route("/list/<int:doc_id>", methods=["GET"])
@jwt_required()
def list_questions(doc_id):
    user_id = int(get_jwt_identity())
    conn = get_db()
    c = conn.cursor()
    c.execute("""
        SELECT id, question, answer, answer_short, answer_detailed, topic, difficulty, created_at
        FROM generated_questions WHERE user_id=? AND doc_id=?
        ORDER BY created_at DESC
    """, (user_id, doc_id))
    questions = [dict(row) for row in c.fetchall()]
    conn.close()
    return jsonify(questions), 200


@questions_bp.route("/all", methods=["GET"])
@jwt_required()
def list_all_questions():
    user_id = int(get_jwt_identity())
    conn = get_db()
    c = conn.cursor()
    c.execute("""
        SELECT gq.id, gq.question, gq.answer, gq.topic, gq.difficulty, gq.created_at,
               d.original_name as document_name, d.subject
        FROM generated_questions gq
        JOIN documents d ON gq.doc_id = d.id
        WHERE gq.user_id=?
        ORDER BY gq.created_at DESC
    """, (user_id,))
    questions = [dict(row) for row in c.fetchall()]
    conn.close()
    return jsonify(questions), 200


@questions_bp.route("/modify/<int:question_id>", methods=["POST"])
@jwt_required()
def modify_question_answer(question_id):
    user_id = int(get_jwt_identity())
    data = request.get_json()
    modification = data.get("modification", "")
    model = data.get("model", "groq")

    conn = get_db()
    c = conn.cursor()
    c.execute("""
        SELECT gq.*, d.id as d_id
        FROM generated_questions gq
        JOIN documents d ON gq.doc_id = d.id
        WHERE gq.id=? AND gq.user_id=?
    """, (question_id, user_id))
    q = c.fetchone()

    if not q:
        conn.close()
        return jsonify({"error": "Question not found"}), 404

    # Get context for this question
    context_chunks = retrieve_relevant_chunks(q["question"], user_id, q["doc_id"], top_k=3)
    context = "\n\n".join(context_chunks)

    try:
        modified = modify_answer(q["question"], q["answer"], modification, context, model)
    except Exception as e:
        conn.close()
        return jsonify({"error": f"Modification failed: {str(e)}"}), 500

    # Determine which field to update based on modification type
    mod_lower = modification.lower()
    field = "answer"
    if "short" in mod_lower or "brief" in mod_lower or "concise" in mod_lower:
        field = "answer_short"
        c.execute("UPDATE generated_questions SET answer_short=? WHERE id=?", (modified, question_id))
    elif "detail" in mod_lower or "elaborate" in mod_lower or "example" in mod_lower:
        field = "answer_detailed"
        c.execute("UPDATE generated_questions SET answer_detailed=? WHERE id=?", (modified, question_id))
    else:
        c.execute("UPDATE generated_questions SET answer=? WHERE id=?", (modified, question_id))

    conn.commit()
    conn.close()

    return jsonify({
        "modified_answer": modified,
        "field_updated": field
    }), 200


@questions_bp.route("/<int:question_id>", methods=["DELETE"])
@jwt_required()
def delete_question(question_id):
    user_id = int(get_jwt_identity())
    conn = get_db()
    c = conn.cursor()
    c.execute("DELETE FROM generated_questions WHERE id=? AND user_id=?", (question_id, user_id))
    conn.commit()
    conn.close()
    return jsonify({"message": "Question deleted"}), 200
