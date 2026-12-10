# Environment Setup Guide

This project uses **two separate virtual environments** to handle different library requirements:

## 📁 Environment Structure

### 1. **venv_face** - Face/Multimedia Evaluation (Degraded Libraries)
**Files:**
- `multi.py` - Face evaluation model
- `stress_analyzer.py` - Stress calculation

**Key Libraries:**
- MediaPipe 0.10.11
- NumPy 1.26.4 (NOT 2.x)
- OpenCV 4.9.0.80
- PyTorch 2.2.2
- TensorFlow 2.19.1
- Transformers 4.46.0
- Protobuf <4

### 2. **venv_voice** - Voice/API Services (Newer Libraries)
**Files:**
- `voice_service.py` - Gemini voice service
- `voice_model.py` - HuBERT emotion model
- `app.py` - Flask API server

**Key Libraries:**
- Flask 3.0.0
- FastAPI 0.110.0
- Faster Whisper 1.0.3
- Transformers 4.57.3 (newer)
- PyTorch 2.9.1 (newer)
- NumPy 2.3.5 (newer)

## 🚀 Usage

### Running Face Evaluation
```bash
# Activate face environment
source venv_face/bin/activate

# Run face monitoring
python multi.py

# Run stress analyzer
python stress_analyzer.py
```

### Running Voice Services
```bash
# Activate voice environment
source venv_voice/bin/activate

# Run voice service
python voice_service.py

# Run voice model
python voice_model.py

# Run API server (Note: face endpoints won't work without venv_face)
python app.py
```

## ⚠️ Important Notes

1. **app.py** imports from `multi.py`, but they're in different environments
   - Face endpoints in app.py will fail unless you run face services separately
   - Consider running face services as a separate microservice

2. **Environment Isolation:**
   - Always activate the correct environment before running files
   - Don't mix libraries between environments

3. **API Integration:**
   - For full functionality, you may need to run face services separately
   - Or modify app.py to communicate with face services via API/subprocess

## 📝 Installation Commands

### Face Environment
```bash
python3.11 -m venv venv_face
source venv_face/bin/activate
pip install --upgrade pip
pip install -r requirements_face.txt
```

### Voice Environment
```bash
python3.11 -m venv venv_voice
source venv_voice/bin/activate
pip install --upgrade pip
pip install -r requirements_voice.txt
```

