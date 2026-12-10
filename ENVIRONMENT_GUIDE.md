# Environment Guide - Separate Virtual Environments

This project uses **separate virtual environments** for each file/module to handle different library version requirements.

## 📁 Environment Structure

### 1. **venv_multi** - Face Evaluation (`multi.py`)
**File:** `multi.py` (and `stress_analyzer.py` uses same environment)

**Key Libraries:**
- NumPy 1.26.4 (NOT 2.x - required for MediaPipe)
- MediaPipe 0.10.11
- OpenCV 4.9.0.80
- PyTorch 2.2.2
- TensorFlow 2.19.1
- Transformers 4.46.0
- Protobuf <4

**Usage:**
```bash
source venv_multi/bin/activate
python multi.py
# or
python stress_analyzer.py  # Uses same environment
```

---

### 2. **venv_voice_service** - Voice Service (`voice_service.py`)
**File:** `voice_service.py`

**Key Libraries:**
- Faster Whisper 1.0.3
- Transformers 4.57.3 (newer)
- PyTorch 2.9.1 (newer)
- NumPy 2.3.5 (newer)
- Google Generative AI
- pyttsx3

**Usage:**
```bash
source venv_voice_service/bin/activate
python voice_service.py
```

---

### 3. **venv_voice_model** - Voice Model (`voice_model.py`)
**File:** `voice_model.py`

**Key Libraries:**
- Transformers 4.57.3
- NumPy 2.3.5
- SoundDevice, SoundFile

**Usage:**
```bash
source venv_voice_model/bin/activate
python voice_model.py
```

---

### 4. **venv_app** - API Server (`app.py`)
**File:** `app.py`

**Key Libraries:**
- Flask 3.0.0
- FastAPI 0.110.0
- Voice dependencies (for voice endpoints)
- Face endpoints require `venv_multi` (optional imports)

**Usage:**
```bash
source venv_app/bin/activate
python app.py
```

**Note:** Face endpoints in app.py will return 503 error if `venv_multi` is not available. Voice endpoints work independently.

---

## 🚀 Quick Start

### Running Face Evaluation
```bash
source venv_multi/bin/activate
python multi.py
```

### Running Stress Analyzer
```bash
source venv_multi/bin/activate
python stress_analyzer.py
```

### Running Voice Service
```bash
source venv_voice_service/bin/activate
python voice_service.py
```

### Running Voice Model
```bash
source venv_voice_model/bin/activate
python voice_model.py
```

### Running API Server
```bash
source venv_app/bin/activate
python app.py
```

---

## 📋 Requirements Files

Each environment has its own requirements file:

- `requirements_multi.txt` - For multi.py
- `requirements_stress.txt` - Note: Uses same as multi.py
- `requirements_voice_service.txt` - For voice_service.py
- `requirements_voice_model.txt` - For voice_model.py
- `requirements_app.txt` - For app.py

---

## ⚠️ Important Notes

1. **Environment Isolation:**
   - Each file should be run in its designated environment
   - Don't mix libraries between environments
   - Always activate the correct environment before running

2. **Dependencies:**
   - `stress_analyzer.py` imports from `multi.py`, so they share `venv_multi`
   - `app.py` has optional imports for face services

3. **Library Versions:**
   - Face services use degraded/stable versions (NumPy 1.26.4, MediaPipe 0.10.11)
   - Voice services use newer versions (NumPy 2.3.5, Transformers 4.57.3)

---

## 🔧 Installation (if needed)

### Face Environment
```bash
python3.11 -m venv venv_multi
source venv_multi/bin/activate
pip install --upgrade pip
pip install -r requirements_multi.txt
```

### Voice Service Environment
```bash
python3.11 -m venv venv_voice_service
source venv_voice_service/bin/activate
pip install --upgrade pip
pip install -r requirements_voice_service.txt
```

### Voice Model Environment
```bash
python3.11 -m venv venv_voice_model
source venv_voice_model/bin/activate
pip install --upgrade pip
pip install -r requirements_voice_model.txt
```

### API Environment
```bash
python3.11 -m venv venv_app
source venv_app/bin/activate
pip install --upgrade pip
pip install -r requirements_app.txt
```

---

## ✅ Verification

Test each environment:

```bash
# Test face environment
source venv_multi/bin/activate
python -c "import mediapipe; print('MediaPipe:', mediapipe.__version__)"

# Test voice service
source venv_voice_service/bin/activate
python -c "import faster_whisper; print('Faster Whisper installed')"

# Test voice model
source venv_voice_model/bin/activate
python -c "from transformers import pipeline; print('Transformers installed')"

# Test API
source venv_app/bin/activate
python -c "from flask import Flask; print('Flask installed')"
```

