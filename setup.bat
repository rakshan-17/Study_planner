@echo off
echo ================================================
echo   StudyMind AI -- Setup Script (Windows)
echo ================================================
echo.

:: Check Python
python --version >nul 2>&1
if errorlevel 1 (
    echo ERROR: Python not found. Install Python 3.10+ from python.org
    pause & exit /b 1
)

echo Setting up backend...
cd backend

python -m venv venv
call venv\Scripts\activate.bat

echo Installing dependencies...
pip install --quiet --upgrade pip
pip install --quiet flask flask-cors flask-jwt-extended bcrypt pdfplumber numpy groq
pip install --quiet sentence-transformers
pip install --quiet transformers

if not exist ..\data mkdir ..\data
if not exist ..\uploads mkdir ..\uploads

echo.
echo ================================================
echo   Setup Complete!
echo ================================================
echo.
echo To start backend:
echo   cd backend
echo   venv\Scripts\activate
echo   set GROQ_API_KEY=your-key-here
echo   python app.py
echo.
echo Then open frontend\index.html in your browser.
echo.
pause
