"""
QuizForge — Flask Backend
=========================
Handles:
  - File upload (PDF / Image)
  - AI question generation via Google Gemini or OpenAI
  - Quiz session management
  - Score persistence (SQLite)
"""

import os
import json
import base64
import sqlite3
import uuid
from datetime import datetime
from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS
from werkzeug.utils import secure_filename
import google.generativeai as genai  # pip install google-generativeai
# from openai import OpenAI           # Uncomment if using OpenAI

# ─────────────────────────────────────────────
# App Config
# ─────────────────────────────────────────────
app = Flask(__name__, static_folder="../frontend")
CORS(app)

UPLOAD_FOLDER = "uploads"
ALLOWED_EXTENSIONS = {"pdf", "png", "jpg", "jpeg"}
MAX_CONTENT_LENGTH = 20 * 1024 * 1024  # 20 MB

app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
app.config["MAX_CONTENT_LENGTH"] = MAX_CONTENT_LENGTH
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

# ── API Keys (use env vars in production) ──
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "YOUR_GEMINI_KEY_HERE")
# OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY", "YOUR_OPENAI_KEY")

genai.configure(api_key=GEMINI_API_KEY)


# ─────────────────────────────────────────────
# Database Setup (SQLite)
# ─────────────────────────────────────────────
DB_PATH = "quizforge.db"

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with get_db() as conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS quizzes (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                config TEXT NOT NULL,       -- JSON: {num_q, options, difficulty, timer, marking}
                questions TEXT NOT NULL,    -- JSON array of question objects
                created_at TEXT NOT NULL,
                source_file TEXT
            );

            CREATE TABLE IF NOT EXISTS attempts (
                id TEXT PRIMARY KEY,
                quiz_id TEXT NOT NULL,
                answers TEXT NOT NULL,      -- JSON: {q_index: selected_option}
                score INTEGER,
                correct INTEGER,
                wrong INTEGER,
                skipped INTEGER,
                time_taken INTEGER,         -- seconds
                completed_at TEXT NOT NULL,
                FOREIGN KEY (quiz_id) REFERENCES quizzes(id)
            );
        """)
    print("✅ Database initialized.")

init_db()


# ─────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────
def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def file_to_base64(filepath):
    with open(filepath, "rb") as f:
        return base64.b64encode(f.read()).decode("utf-8")


def get_mime_type(filename):
    ext = filename.rsplit(".", 1)[1].lower()
    return {
        "pdf": "application/pdf",
        "png": "image/png",
        "jpg": "image/jpeg",
        "jpeg": "image/jpeg",
    }.get(ext, "application/octet-stream")


# ─────────────────────────────────────────────
# AI Question Generator
# ─────────────────────────────────────────────
def build_prompt(config: dict, pasted_text: str = "") -> str:
    """Construct the prompt sent to the AI model."""
    num_q       = config.get("num_questions", 10)
    num_options = config.get("num_options", 4)
    difficulty  = config.get("difficulty", "medium")
    focus_topic = config.get("focus_topic", "")
    language    = config.get("language", "English")

    topic_clause = f"Focus specifically on the topic: {focus_topic}. " if focus_topic else ""

    prompt = f"""
You are an expert quiz question generator. Analyze the provided content and generate exactly {num_q} multiple-choice questions.

Instructions:
- {topic_clause}
- Difficulty level: {difficulty.upper()}
- Each question must have exactly {num_options} options (labeled A, B, C, D...)
- Only ONE option must be correct
- Questions should test deep understanding, NOT just trivia
- Language: {language}

{"Additional context:\n" + pasted_text if pasted_text else ""}

Respond ONLY with a valid JSON array. No preamble, no markdown fences.
Each element must follow this exact schema:
{{
  "question": "Question text here?",
  "options": ["Option A text", "Option B text", "Option C text", "Option D text"],
  "correct_index": 1,
  "explanation": "Brief explanation of why the answer is correct."
}}

Generate {num_q} questions now:
"""
    return prompt.strip()


def generate_questions_gemini(filepath: str, config: dict, pasted_text: str = "") -> list:
    """Use Google Gemini to generate questions from a file or text."""
    model = genai.GenerativeModel("gemini-1.5-pro")
    prompt = build_prompt(config, pasted_text)

    if filepath:
        mime = get_mime_type(filepath)
        b64  = file_to_base64(filepath)

        if mime == "application/pdf":
            content_part = {"mime_type": mime, "data": b64}
        else:
            content_part = {"mime_type": mime, "data": b64}

        response = model.generate_content([
            {"mime_type": content_part["mime_type"], "data": content_part["data"]},
            prompt
        ])
    else:
        response = model.generate_content(prompt)

    raw = response.text.strip()
    # Strip accidental markdown code fences
    if raw.startswith("```"):
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]
    questions = json.loads(raw.strip())
    return questions


def generate_questions_openai(filepath: str, config: dict, pasted_text: str = "") -> list:
    """Use OpenAI GPT-4o to generate questions. (Uncomment API key import above)"""
    # client = OpenAI(api_key=OPENAI_API_KEY)
    # prompt = build_prompt(config, pasted_text)
    # messages = [{"role": "user", "content": prompt}]

    # if filepath and filepath.endswith(".pdf"):
    #     # GPT-4o vision doesn't support PDF directly — use PyMuPDF to extract text first
    #     pass
    # elif filepath:
    #     b64 = file_to_base64(filepath)
    #     mime = get_mime_type(filepath)
    #     messages = [{
    #         "role": "user",
    #         "content": [
    #             {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}},
    #             {"type": "text", "text": prompt}
    #         ]
    #     }]

    # response = client.chat.completions.create(model="gpt-4o", messages=messages, max_tokens=4096)
    # raw = response.choices[0].message.content.strip()
    # return json.loads(raw)
    raise NotImplementedError("Configure OPENAI_API_KEY and uncomment this block.")


# ─────────────────────────────────────────────
# Routes — Static Files
# ─────────────────────────────────────────────
@app.route("/")
def index():
    return send_from_directory("../frontend", "dashboard.html")


@app.route("/<path:filename>")
def static_files(filename):
    return send_from_directory("../frontend", filename)


# ─────────────────────────────────────────────
# Route — Upload & Generate
# ─────────────────────────────────────────────
@app.route("/api/generate", methods=["POST"])
def generate_quiz():
    """
    Accepts:
        - file    (multipart/form-data)  — PDF or image
        - config  (JSON string)          — quiz configuration
        - text    (string, optional)     — pasted study material
        - engine  (string)               — 'gemini' | 'openai'

    Returns:
        { quiz_id, questions, config }
    """
    try:
        config_raw = request.form.get("config", "{}")
        config     = json.loads(config_raw)
        pasted_text = request.form.get("text", "")
        engine     = request.form.get("engine", "gemini").lower()
        filepath   = None

        # ── Handle uploaded file ──
        if "file" in request.files:
            file = request.files["file"]
            if file and file.filename and allowed_file(file.filename):
                filename = secure_filename(file.filename)
                unique   = f"{uuid.uuid4().hex}_{filename}"
                filepath = os.path.join(app.config["UPLOAD_FOLDER"], unique)
                file.save(filepath)
            elif file.filename:
                return jsonify({"error": "File type not allowed. Use PDF, PNG, or JPG."}), 400

        if not filepath and not pasted_text:
            return jsonify({"error": "Provide a file or paste text."}), 400

        # ── Generate via chosen engine ──
        if engine == "openai":
            questions = generate_questions_openai(filepath, config, pasted_text)
        else:
            questions = generate_questions_gemini(filepath, config, pasted_text)

        # ── Store quiz in DB ──
        quiz_id = uuid.uuid4().hex
        title   = config.get("title", "Untitled Quiz")

        with get_db() as conn:
            conn.execute(
                "INSERT INTO quizzes (id, title, config, questions, created_at, source_file) VALUES (?,?,?,?,?,?)",
                (quiz_id, title, json.dumps(config), json.dumps(questions),
                 datetime.utcnow().isoformat(), filepath)
            )

        return jsonify({
            "quiz_id": quiz_id,
            "questions": questions,
            "config": config,
            "total": len(questions)
        }), 200

    except json.JSONDecodeError as e:
        return jsonify({"error": f"AI returned invalid JSON: {str(e)}"}), 500
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ─────────────────────────────────────────────
# Route — Submit Attempt
# ─────────────────────────────────────────────
@app.route("/api/attempt", methods=["POST"])
def submit_attempt():
    """
    Accepts JSON body:
    {
        "quiz_id": "abc123",
        "answers": { "0": 2, "1": -1, "2": 3, ... },   # -1 = skipped
        "time_taken": 847   # seconds
    }
    """
    data = request.get_json()
    quiz_id    = data.get("quiz_id")
    answers    = data.get("answers", {})
    time_taken = data.get("time_taken", 0)

    with get_db() as conn:
        quiz = conn.execute("SELECT * FROM quizzes WHERE id=?", (quiz_id,)).fetchone()

    if not quiz:
        return jsonify({"error": "Quiz not found."}), 404

    questions = json.loads(quiz["questions"])
    config    = json.loads(quiz["config"])
    marking   = config.get("marking", {"correct": 4, "wrong": 1, "negative": False})

    correct = wrong = skipped = 0
    raw_score = 0

    for i, q in enumerate(questions):
        ans = answers.get(str(i))
        if ans is None or ans == -1:
            skipped += 1
        elif int(ans) == q["correct_index"]:
            correct += 1
            raw_score += marking.get("correct", 4)
        else:
            wrong += 1
            if marking.get("negative", False):
                raw_score -= marking.get("wrong", 1)

    max_score = len(questions) * marking.get("correct", 4)
    pct_score = round((raw_score / max_score) * 100, 1) if max_score else 0

    attempt_id = uuid.uuid4().hex
    with get_db() as conn:
        conn.execute(
            "INSERT INTO attempts (id, quiz_id, answers, score, correct, wrong, skipped, time_taken, completed_at) VALUES (?,?,?,?,?,?,?,?,?)",
            (attempt_id, quiz_id, json.dumps(answers), pct_score, correct, wrong, skipped,
             time_taken, datetime.utcnow().isoformat())
        )

    return jsonify({
        "attempt_id": attempt_id,
        "score": pct_score,
        "raw_score": raw_score,
        "max_score": max_score,
        "correct": correct,
        "wrong": wrong,
        "skipped": skipped
    }), 200


# ─────────────────────────────────────────────
# Route — Dashboard Stats
# ─────────────────────────────────────────────
@app.route("/api/stats", methods=["GET"])
def get_stats():
    """Return stats for the dashboard."""
    with get_db() as conn:
        total_quizzes = conn.execute("SELECT COUNT(*) FROM quizzes").fetchone()[0]
        total_attempts = conn.execute("SELECT COUNT(*) FROM attempts").fetchone()[0]
        avg_score = conn.execute("SELECT AVG(score) FROM attempts").fetchone()[0]
        recent = conn.execute("""
            SELECT a.score, a.correct, a.wrong, a.skipped, a.completed_at, q.title
            FROM attempts a JOIN quizzes q ON a.quiz_id = q.id
            ORDER BY a.completed_at DESC LIMIT 10
        """).fetchall()

    return jsonify({
        "total_quizzes": total_quizzes,
        "total_attempts": total_attempts,
        "avg_score": round(avg_score or 0, 1),
        "recent_attempts": [dict(r) for r in recent]
    }), 200


# ─────────────────────────────────────────────
# Route — Fetch a Quiz
# ─────────────────────────────────────────────
@app.route("/api/quiz/<quiz_id>", methods=["GET"])
def get_quiz(quiz_id):
    with get_db() as conn:
        quiz = conn.execute("SELECT * FROM quizzes WHERE id=?", (quiz_id,)).fetchone()
    if not quiz:
        return jsonify({"error": "Not found"}), 404
    q = dict(quiz)
    q["questions"] = json.loads(q["questions"])
    q["config"]    = json.loads(q["config"])
    return jsonify(q), 200


# ─────────────────────────────────────────────
# Route — Health Check
# ─────────────────────────────────────────────
@app.route("/api/health")
def health():
    return jsonify({"status": "ok", "version": "1.0.0"}), 200


# ─────────────────────────────────────────────
# Run
# ─────────────────────────────────────────────
if __name__ == "__main__":
    app.run(debug=True, port=5000)