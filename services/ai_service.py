"""
AI Service - supports Groq (cloud, fast) and HuggingFace Transformers (local, free).
Groq: llama-3.3-70b-versatile, mixtral-8x7b (free tier)
Transformers: google/flan-t5-base (local, no API key needed)
"""
import os
import json
import re
from typing import Optional, List

# ── Groq ──────────────────────────────────────────────────────────────────────
try:
    from groq import Groq
    GROQ_CLIENT = Groq(api_key=os.environ.get("GROQ_API_KEY", ""))
    GROQ_AVAILABLE = bool(os.environ.get("GROQ_API_KEY"))
except Exception:
    GROQ_AVAILABLE = False
    GROQ_CLIENT = None

GROQ_MODEL = "llama-3.3-70b-versatile"

# ── HuggingFace Transformers ───────────────────────────────────────────────────
_hf_pipeline = None
HF_AVAILABLE = False

def _load_hf_model():
    global _hf_pipeline, HF_AVAILABLE
    try:
        from transformers import pipeline
        _hf_pipeline = pipeline(
            "text2text-generation",
            model="google/flan-t5-base",
            max_new_tokens=512,
            device=-1  # CPU
        )
        HF_AVAILABLE = True
    except Exception as e:
        print(f"HF model not available: {e}")
        HF_AVAILABLE = False


def call_groq(system_prompt: str, user_prompt: str, max_tokens: int = 1500) -> str:
    """Call Groq API."""
    if not GROQ_AVAILABLE:
        raise ValueError("Groq API key not configured")
    
    response = GROQ_CLIENT.chat.completions.create(
        model=GROQ_MODEL,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt}
        ],
        max_tokens=max_tokens,
        temperature=0.3
    )
    return response.choices[0].message.content.strip()


def call_hf(prompt: str) -> str:
    """Call local HuggingFace model."""
    global _hf_pipeline
    if not HF_AVAILABLE:
        _load_hf_model()
    if not HF_AVAILABLE or _hf_pipeline is None:
        raise ValueError("HuggingFace model not available")
    
    result = _hf_pipeline(prompt, max_new_tokens=512)
    return result[0]["generated_text"].strip()


def call_ai(system_prompt: str, user_prompt: str, model: str = "groq",
            max_tokens: int = 1500) -> str:
    """Universal AI caller. Falls back to HF if Groq unavailable."""
    if model == "groq" and GROQ_AVAILABLE:
        return call_groq(system_prompt, user_prompt, max_tokens)
    elif model == "transformers" or not GROQ_AVAILABLE:
        full_prompt = f"{system_prompt}\n\n{user_prompt}"
        return call_hf(full_prompt)
    else:
        raise ValueError(f"Model '{model}' not available")


def generate_questions_from_text(text: str, num_questions: int = 10,
                                  model: str = "groq") -> List[dict]:
    """Generate Q&A pairs from study material text."""
    system = """You are an expert academic question generator. Generate questions and answers 
from the provided study material. Return ONLY valid JSON array, no markdown, no explanation.
Format: [{"question": "...", "answer": "...", "topic": "...", "difficulty": "easy|medium|hard"}]
Answers must be extracted directly from the provided text."""

    user = f"""Generate exactly {num_questions} questions and detailed answers from this text.
Mix easy, medium, and hard difficulty. Cover all major topics.

TEXT:
{text[:6000]}

Return JSON array only."""

    raw = call_ai(system, user, model, max_tokens=3000)
    
    # Clean and parse JSON
    raw = raw.strip()
    # Remove markdown fences if present
    raw = re.sub(r'^```json\s*', '', raw)
    raw = re.sub(r'^```\s*', '', raw)
    raw = re.sub(r'\s*```$', '', raw)
    
    try:
        questions = json.loads(raw)
        if not isinstance(questions, list):
            raise ValueError("Not a list")
        return questions[:num_questions]
    except Exception:
        # Fallback: try to extract JSON array from response
        match = re.search(r'\[.*\]', raw, re.DOTALL)
        if match:
            try:
                return json.loads(match.group())[:num_questions]
            except Exception:
                pass
        return []


def modify_answer(question: str, original_answer: str, modification: str,
                  context: str, model: str = "groq") -> str:
    """Modify an answer based on student's request."""
    system = """You are a helpful study assistant. Modify the given answer based on the student's request.
Always base your answer on the provided context from the study material."""

    user = f"""Question: {question}
Original Answer: {original_answer}
Context from PDF: {context[:2000]}

Student Request: {modification}

Provide the modified answer:"""

    return call_ai(system, user, model, max_tokens=800)


def evaluate_student_answer(question: str, correct_answer: str, student_answer: str,
                              context: str, model: str = "groq") -> dict:
    """Evaluate a student's answer and provide feedback."""
    system = """You are an academic evaluator. Evaluate the student's answer against the correct answer.
Return ONLY valid JSON with: score (0-10), feedback (string), is_correct (bool), key_points_missed (list).
No markdown, no explanation outside JSON."""

    user = f"""Question: {question}
Correct Answer: {correct_answer}
Context: {context[:1000]}
Student Answer: {student_answer}

Evaluate and return JSON only."""

    raw = call_ai(system, user, model, max_tokens=500)
    raw = raw.strip()
    raw = re.sub(r'^```json\s*', '', raw)
    raw = re.sub(r'```$', '', raw).strip()
    
    try:
        result = json.loads(raw)
        return result
    except Exception:
        # Fallback evaluation
        is_correct = any(word.lower() in student_answer.lower()
                        for word in correct_answer.split()[:5])
        return {
            "score": 7 if is_correct else 3,
            "feedback": "Your answer has been recorded.",
            "is_correct": is_correct,
            "key_points_missed": []
        }


def generate_test_report(questions_with_answers: list, student_performance: list,
                          history_summary: str, model: str = "groq") -> dict:
    """Generate comprehensive test report with strengths, weaknesses, improvements."""
    system = """You are an academic performance analyzer. Analyze the student's test performance.
Return ONLY valid JSON with keys: 
- strengths (list of strings)
- weaknesses (list of strings)  
- improvements (list of actionable strings)
- overall_feedback (string)
- topic_performance (dict: topic -> score percentage)
No markdown, just JSON."""

    qa_summary = []
    for i, (q, perf) in enumerate(zip(questions_with_answers, student_performance)):
        qa_summary.append(f"Q{i+1}: {q.get('question', '')[:100]} | Correct: {perf.get('is_correct', False)} | Score: {perf.get('score', 0)}/10")

    user = f"""Test Performance Summary:
{chr(10).join(qa_summary[:20])}

Student History:
{history_summary}

Generate detailed analysis JSON:"""

    raw = call_ai(system, user, model, max_tokens=1000)
    raw = raw.strip()
    raw = re.sub(r'^```json\s*', '', raw)
    raw = re.sub(r'```$', '', raw).strip()
    
    try:
        return json.loads(raw)
    except Exception:
        return {
            "strengths": ["Attempted all questions", "Shows understanding of core concepts"],
            "weaknesses": ["Some topics need more revision"],
            "improvements": ["Review highlighted topics", "Practice more questions"],
            "overall_feedback": "Good effort! Keep practicing to improve.",
            "topic_performance": {}
        }


def chat_with_document(user_message: str, context_chunks: List[str],
                        chat_history: List[dict], history_summary: str,
                        model: str = "groq") -> str:
    """RAG-powered chat about a document."""
    context = "\n\n---\n\n".join(context_chunks[:4])
    
    history_text = ""
    for msg in chat_history[-6:]:  # Last 6 messages
        role = "Student" if msg["role"] == "user" else "Assistant"
        history_text += f"{role}: {msg['content'][:200]}\n"
    
    system = f"""You are an intelligent study assistant. Answer questions based strictly on the provided document context.
If the answer isn't in the context, say so clearly. Be concise but thorough.

DOCUMENT CONTEXT:
{context}

STUDENT HISTORY:
{history_summary}"""

    user = f"""Conversation so far:
{history_text}

Current question: {user_message}"""

    return call_ai(system, user, model, max_tokens=800)