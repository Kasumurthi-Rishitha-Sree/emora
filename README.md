# Mental Health Assistant Backend

A comprehensive backend system for analyzing emotions and stress levels through face and voice evaluation.

## Features

### Face Evaluation
- Real-time emotion detection (happy, sad, angry, neutral)
- Drowsiness detection using Eye Aspect Ratio (EAR)
- Yawning detection using Mouth Aspect Ratio (MAR)
- Stress level calculation using cognitive formulas
- 10-second window aggregation for stress analysis

### Voice Evaluation
- Speech-to-text conversion using Faster Whisper
- Text-based emotion analysis using RoBERTa
- Audio-based emotion classification using HuBERT
- Conversational AI using Google Gemini 2.5 Flash
- Text-to-speech responses

## Project Structure

```
Backend/
├── multi.py              # Face evaluation model (DriverMonitor class)
├── stress_analyzer.py    # Stress calculation with 10-second chunks
├── voice_service.py      # Gemini service with speech-to-text and TTS
├── voice_model.py        # HuBERT emotion model for audio classification
├── app.py                # Flask backend API server
├── requirements.txt      # Python dependencies
├── .env.example          # Environment variables template
└── README.md             # This file
```

## Setup

This project uses **separate virtual environments** for each file to handle different library version requirements. See `ENVIRONMENT_GUIDE.md` for detailed instructions.

### Quick Setup

1. **Create all virtual environments:**
   ```bash
   python3.11 -m venv venv_multi
   python3.11 -m venv venv_voice_service
   python3.11 -m venv venv_voice_model
   python3.11 -m venv venv_app
   ```

2. **Install dependencies in each environment:**
   ```bash
   # Face evaluation
   source venv_multi/bin/activate
   pip install --upgrade pip
   pip install -r requirements_multi.txt
   deactivate
   
   # Voice service
   source venv_voice_service/bin/activate
   pip install --upgrade pip
   pip install -r requirements_voice_service.txt
   deactivate
   
   # Voice model
   source venv_voice_model/bin/activate
   pip install --upgrade pip
   pip install -r requirements_voice_model.txt
   deactivate
   
   # API server
   source venv_app/bin/activate
   pip install --upgrade pip
   pip install -r requirements_app.txt
   deactivate
   ```

3. **Set up environment variables:**
   ```bash
   # .env file should already exist with GEMINI_API_KEY
   # If not, create it:
   echo "GEMINI_API_KEY=your_key_here" > .env
   ```

4. **Run services:**
   ```bash
   # Face evaluation
   source venv_multi/bin/activate
   python multi.py
   
   # Voice service
   source venv_voice_service/bin/activate
   python voice_service.py
   
   # API server
   source venv_app/bin/activate
   python app.py
   ```

**Note:** Use Python 3.11 (not 3.12 or 3.13) for MediaPipe compatibility.

## API Endpoints

### Health Check
- `GET /health` - Check API status

### Face Monitoring
- `POST /api/face/start` - Start face monitoring and stress analysis
- `POST /api/face/stop` - Stop face monitoring
- `GET /api/face/metrics` - Get current face evaluation metrics

### Voice Analysis
- `POST /api/voice/analyze` - Analyze voice emotion using HuBERT model
- `POST /api/voice/chat` - Voice chat with Gemini (text input)

### Stress Calculation
- `POST /api/stress/calculate` - Calculate stress level from emotion averages

## Usage

### Running Face Evaluation
```python
from multi import DriverMonitor
from stress_analyzer import stress_logger
import threading

monitor = DriverMonitor()
logger = threading.Thread(target=stress_logger, args=(monitor,), daemon=True)
logger.start()
monitor.start_monitoring()
```

### Running Voice Service
```python
python voice_service.py
```

### Running Voice Model
```python
python voice_model.py
```

## Notes

- Face evaluation processes video live and creates 10-second chunks for stress calculation
- Voice evaluation uses Gemini service to convert speech to text, analyze emotions, and provide responses
- All original code has been preserved without modifications
- CSV files are generated for stress logging (`video_stress_10sec.csv`)

## Requirements

- Python 3.11 or 3.12 (recommended for MediaPipe compatibility)
  - Python 3.13 may not support MediaPipe yet
- Webcam for face evaluation
- Microphone for voice evaluation
- Google Gemini API key

