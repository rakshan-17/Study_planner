#!/bin/bash
# ─────────────────────────────────────────────────────────────
# StudyMind AI — Setup & Run Script
# ─────────────────────────────────────────────────────────────

set -e
GREEN='\033[0;32m'
CYAN='\033[0;36m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m'

echo -e "${CYAN}"
echo "  ╔═══════════════════════════════════════╗"
echo "  ║     StudyMind AI — Setup Script       ║"
echo "  ╚═══════════════════════════════════════╝"
echo -e "${NC}"

# Check Python
if ! command -v python3 &>/dev/null; then
    echo -e "${RED}✗ Python 3 not found. Install Python 3.10+${NC}"; exit 1
fi
echo -e "${GREEN}✓ Python found: $(python3 --version)${NC}"

# Setup backend
echo -e "\n${CYAN}→ Setting up backend...${NC}"
cd backend

python3 -m venv venv 2>/dev/null || true
source venv/bin/activate

echo -e "${YELLOW}Installing Python packages (this may take a few minutes)...${NC}"
pip install --quiet --upgrade pip
pip install --quiet flask flask-cors flask-jwt-extended bcrypt pdfplumber numpy groq

# Try sentence-transformers (large, optional)
echo -e "${YELLOW}Installing sentence-transformers for RAG embeddings...${NC}"
pip install --quiet sentence-transformers || echo -e "${YELLOW}⚠ sentence-transformers skipped - RAG will use keyword matching${NC}"

# Try transformers for local model (optional)
echo -e "${YELLOW}Installing transformers (local AI model)...${NC}"
pip install --quiet transformers torch --index-url https://download.pytorch.org/whl/cpu || \
pip install --quiet transformers || echo -e "${YELLOW}⚠ transformers skipped - use Groq only${NC}"

mkdir -p ../data ../uploads
echo -e "${GREEN}✓ Backend ready${NC}"
cd ..

echo -e "\n${GREEN}═══════════════════════════════════════${NC}"
echo -e "${GREEN}✓ Setup complete!${NC}"
echo -e "${GREEN}═══════════════════════════════════════${NC}"
echo ""
echo -e "To start the backend:"
echo -e "  ${CYAN}cd backend && source venv/bin/activate && python app.py${NC}"
echo ""
echo -e "To open the frontend:"
echo -e "  ${CYAN}Open frontend/index.html in your browser${NC}"
echo ""
echo -e "${YELLOW}Set your Groq API key (free at console.groq.com):${NC}"
echo -e "  ${CYAN}export GROQ_API_KEY='your-key-here'${NC}"
echo ""
