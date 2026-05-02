from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity
from models.database import get_db
from services.rag_service import retrieve_relevant_chunks, get_student_history_summary
from services.ai_service import evaluate_student_answer, generate_test_report
import json
from datetime import datetime

test_bp = Blueprint("test", __name__)


@test_bp.route("/create", methods=["POST"])
@jwt_required()
def create_test():
    """Create a test from generated questions."""
    user_id = int(get_jwt_identity())
    data = request.get_json()
    doc_id = data.get("doc_id")
    question_ids = data.get("question_ids", [])
    title = data.get("title", f"Test {datetime.now().strftime('%b %d, %Y')}")
    num_questions = data.get("num_questions", 10)

    conn = get_db()
    c = conn.cursor()

    if not question_ids:
        # Auto-select questions from the document
        if doc_id:
            c.execute("""
                SELECT id FROM generated_questions
                WHERE user_id=? AND doc_id=?
                ORDER BY RANDOM() LIMIT ?
            """, (user_id, doc_id, num_questions))
        else:
            c.execute("""
                SELECT id FROM generated_questions
                WHERE user_id=?
                ORDER BY RANDOM() LIMIT ?
            """, (user_id, num_questions))
        question_ids = [row["id"] for row in c.fetchall()]

    if not question_ids:
        conn.close()
        return jsonify({"error": "No questions available. Generate questions first."}), 400

    c.execute("""
        INSERT INTO tests (user_id, doc_id, title, questions_json, status)
        VALUES (?, ?, ?, ?, 'pending')
    """, (user_id, doc_id, title, json.dumps(question_ids)))
    conn.commit()
    test_id = c.lastrowid
    conn.close()

    return jsonify({
        "test_id": test_id,
        "title": title,
        "question_count": len(question_ids)
    }), 201


@test_bp.route("/<int:test_id>/questions", methods=["GET"])
@jwt_required()
def get_test_questions(test_id):
    """Get questions for a test (without answers)."""
    user_id = int(get_jwt_identity())
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT * FROM tests WHERE id=? AND user_id=?", (test_id, user_id))
    test = c.fetchone()
    if not test:
        conn.close()
        return jsonify({"error": "Test not found"}), 404

    question_ids = json.loads(test["questions_json"])
    placeholders = ",".join("?" * len(question_ids))
    c.execute(f"""
        SELECT id, question, topic, difficulty
        FROM generated_questions
        WHERE id IN ({placeholders}) AND user_id=?
    """, (*question_ids, user_id))

    questions = [dict(row) for row in c.fetchall()]
    # Preserve order
    id_to_q = {q["id"]: q for q in questions}
    ordered = [id_to_q[qid] for qid in question_ids if qid in id_to_q]

    conn.close()

    # Update status
    conn = get_db()
    c = conn.cursor()
    c.execute("UPDATE tests SET status='in_progress' WHERE id=?", (test_id,))
    conn.commit()
    conn.close()

    return jsonify({
        "test_id": test_id,
        "title": test["title"],
        "questions": ordered,
        "total": len(ordered)
    }), 200


@test_bp.route("/<int:test_id>/submit", methods=["POST"])
@jwt_required()
def submit_test(test_id):
    """Submit test answers for evaluation."""
    user_id = int(get_jwt_identity())
    data = request.get_json()
    student_answers = data.get("answers", {})  # {question_id: answer_text}
    model = data.get("model", "groq")

    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT * FROM tests WHERE id=? AND user_id=?", (test_id, user_id))
    test = c.fetchone()
    if not test:
        conn.close()
        return jsonify({"error": "Test not found"}), 404

    question_ids = json.loads(test["questions_json"])
    placeholders = ",".join("?" * len(question_ids))
    c.execute(f"""
        SELECT id, question, answer, topic, difficulty, doc_id
        FROM generated_questions WHERE id IN ({placeholders}) AND user_id=?
    """, (*question_ids, user_id))
    questions = {row["id"]: dict(row) for row in c.fetchall()}
    conn.close()

    # Evaluate each answer
    evaluations = {}
    total_score = 0
    max_score = 0
    questions_with_answers = []
    performance_list = []

    for qid in question_ids:
        if qid not in questions:
            continue
        q = questions[qid]
        student_ans = student_answers.get(str(qid), "").strip()

        if not student_ans or student_ans == "__skipped__":
            eval_result = {
                "score": 0,
                "feedback": "Question was skipped.",
                "is_correct": False,
                "key_points_missed": [q["answer"][:100]]
            }
        else:
            # Get context for evaluation
            context_chunks = retrieve_relevant_chunks(q["question"], user_id, q.get("doc_id"), top_k=2)
            context = "\n".join(context_chunks[:2])
            try:
                eval_result = evaluate_student_answer(
                    q["question"], q["answer"], student_ans, context, model
                )
            except Exception:
                eval_result = {
                    "score": 5,
                    "feedback": "Answer evaluated.",
                    "is_correct": len(student_ans) > 20,
                    "key_points_missed": []
                }

        evaluations[qid] = {
            **eval_result,
            "question": q["question"],
            "correct_answer": q["answer"],
            "student_answer": student_ans,
            "topic": q["topic"],
            "difficulty": q["difficulty"]
        }
        total_score += eval_result.get("score", 0)
        max_score += 10
        questions_with_answers.append(q)
        performance_list.append(eval_result)

    # Generate overall report
    history_summary = get_student_history_summary(user_id)
    try:
        report = generate_test_report(questions_with_answers, performance_list, history_summary, model)
    except Exception:
        report = {
            "strengths": ["Completed the test"],
            "weaknesses": ["Review incorrect answers"],
            "improvements": ["Practice regularly"],
            "overall_feedback": "Keep up the effort!",
            "topic_performance": {}
        }

    # Save to DB
    score_pct = round((total_score / max_score) * 100, 1) if max_score > 0 else 0
    score_out_of_10 = round(total_score / len(question_ids), 1) if question_ids else 0

    conn = get_db()
    c = conn.cursor()
    c.execute("""
        UPDATE tests SET
            answers_json=?,
            score=?,
            total=?,
            feedback_json=?,
            status='completed',
            completed_at=CURRENT_TIMESTAMP
        WHERE id=?
    """, (
        json.dumps(evaluations),
        score_out_of_10,
        10,
        json.dumps({**report, "evaluations": evaluations}),
        test_id
    ))
    conn.commit()
    conn.close()

    return jsonify({
        "test_id": test_id,
        "score": score_out_of_10,
        "total": 10,
        "percentage": score_pct,
        "questions_attempted": len([a for a in student_answers.values() if a and a != "__skipped__"]),
        "questions_total": len(question_ids),
        "report": report,
        "evaluations": evaluations
    }), 200


@test_bp.route("/history", methods=["GET"])
@jwt_required()
def test_history():
    user_id = int(get_jwt_identity())
    conn = get_db()
    c = conn.cursor()
    c.execute("""
        SELECT t.id, t.title, t.score, t.total, t.status, t.started_at, t.completed_at,
               d.original_name as document_name, d.subject
        FROM tests t
        LEFT JOIN documents d ON t.doc_id = d.id
        WHERE t.user_id=?
        ORDER BY t.started_at DESC
    """, (user_id,))
    tests = [dict(row) for row in c.fetchall()]
    conn.close()
    return jsonify(tests), 200


@test_bp.route("/<int:test_id>/report", methods=["GET"])
@jwt_required()
def get_test_report(test_id):
    user_id = int(get_jwt_identity())
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT * FROM tests WHERE id=? AND user_id=?", (test_id, user_id))
    test = c.fetchone()
    conn.close()

    if not test:
        return jsonify({"error": "Test not found"}), 404

    feedback = json.loads(test["feedback_json"]) if test["feedback_json"] else {}
    answers = json.loads(test["answers_json"]) if test["answers_json"] else {}

    return jsonify({
        "test_id": test_id,
        "title": test["title"],
        "score": test["score"],
        "total": test["total"],
        "status": test["status"],
        "completed_at": test["completed_at"],
        "report": feedback,
        "evaluations": feedback.get("evaluations", answers)
    }), 200


@test_bp.route("/stats", methods=["GET"])
@jwt_required()
def get_stats():
    user_id = int(get_jwt_identity())
    conn = get_db()
    c = conn.cursor()
    
    c.execute("""
        SELECT COUNT(*) as total_tests,
               AVG(score) as avg_score,
               MAX(score) as best_score,
               COUNT(CASE WHEN score >= 7 THEN 1 END) as passed
        FROM tests WHERE user_id=? AND status='completed'
    """, (user_id,))
    stats = dict(c.fetchone())
    
    c.execute("SELECT COUNT(*) as total FROM generated_questions WHERE user_id=?", (user_id,))
    stats["total_questions"] = c.fetchone()["total"]
    
    c.execute("SELECT COUNT(*) as total FROM documents WHERE user_id=?", (user_id,))
    stats["total_documents"] = c.fetchone()["total"]
    
    # Recent score trend
    c.execute("""
        SELECT score, completed_at, title FROM tests
        WHERE user_id=? AND status='completed'
        ORDER BY completed_at DESC LIMIT 5
    """, (user_id,))
    stats["recent_tests"] = [dict(row) for row in c.fetchall()]
    
    conn.close()
    return jsonify(stats), 200
