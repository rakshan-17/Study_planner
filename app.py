from flask import Flask, send_from_directory
from flask_cors import CORS
from flask_jwt_extended import JWTManager
from routes.auth import auth_bp
from routes.upload import upload_bp
from routes.questions import questions_bp
from routes.test import test_bp
from routes.chat import chat_bp
import os

# Load .env file if present
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass  # dotenv optional

# Frontend folder is one level up from backend/
FRONTEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "frontend"))

app = Flask(__name__, static_folder=FRONTEND_DIR, static_url_path="")
app.config["JWT_SECRET_KEY"] = os.environ.get("JWT_SECRET", "smart-study-secret-2024")
app.config["MAX_CONTENT_LENGTH"] = 50 * 1024 * 1024  # 50MB

# Allow all origins - works for file://, localhost:3000, localhost:5000
CORS(app, origins="*", supports_credentials=False)
JWTManager(app)

app.register_blueprint(auth_bp, url_prefix="/api/auth")
app.register_blueprint(upload_bp, url_prefix="/api/upload")
app.register_blueprint(questions_bp, url_prefix="/api/questions")
app.register_blueprint(test_bp, url_prefix="/api/test")
app.register_blueprint(chat_bp, url_prefix="/api/chat")

# Serve the frontend
@app.route("/")
def index():
    return send_from_directory(FRONTEND_DIR, "index.html")

@app.route("/<path:filename>")
def static_files(filename):
    return send_from_directory(FRONTEND_DIR, filename)

if __name__ == "__main__":
    print("\n" + "=" * 52)
    print("  StudyMind AI is running!")
    print("  >>> Open http://localhost:5000 in your browser <<<")
    print("=" * 52 + "\n")
    app.run(debug=True, port=5000)