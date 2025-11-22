# 🤖 BAYMAX - Personal Healthcare Companion Robot

A complete multimodal AI robot agent with vision, voice input/output, and physical robotics control.

## ✨ Features

- 👁️ **Real-time Vision**: Face detection + color tracking with AR overlay
- 🎤 **Voice Input**: Continuous speech recognition (speak anytime!)
- 🔊 **Voice Output**: Natural text-to-speech responses
- 🧠 **AI Brain**: Gemini 2.0 Flash multimodal understanding
- 🦾 **Robot Control**: Smooth Viam robot arm movements with pixel-to-angle mapping
- 🎨 **AR Visualization**: Virtual robot arm overlay synced with physical robot

## 🏗️ Architecture

```
baymax.py (Main Orchestrator)
├── modules/vision.py        - Computer vision (MediaPipe + OpenCV)
├── modules/audio.py         - Speech recognition + TTS
├── modules/robot_control.py - Viam robot integration
└── modules/brain.py         - Gemini AI decision making
```

## 🚀 Quick Start

### 1. Install Dependencies

```bash
cd /Users/revanshphull/spoovis
pip3 install -r requirements.txt
```

**Note for macOS (PyAudio):**
```bash
brew install portaudio
pip3 install pyaudio
```

**Note for Linux (PyAudio):**
```bash
sudo apt-get install portaudio19-dev python3-pyaudio
pip3 install pyaudio
```

### 2. Run Baymax

```bash
python3 baymax.py
```

### 3. Interact

**Voice Commands (just speak):**
- "Hello Baymax"
- "Look left"
- "What do you see?"
- "Wake up"
- "Grab that"

**Text Commands (type in terminal):**
- Same commands as above
- Type and press Enter

**Visual Interaction:**
- Show your face → Detected as GREEN "FRIEND"
- Show blue object → Detected as RED "TARGET"
- Robot arm automatically tracks blue objects

**Exit:**
- Press `q` in video window
- Type `quit` in terminal
- Press Ctrl+C

## 📹 What You'll See

```
┌─────────────────────────────────────────┐
│  BAYMAX VISION WINDOW                   │
├─────────────────────────────────────────┤
│                                         │
│  🟢 Green Box = FRIEND (your face)     │
│  🔴 Red Box = TARGET (blue objects)    │
│  🔴 Red Arm = Virtual robot overlay    │
│  🎤 Status indicator (listening/processing)│
│                                         │
└─────────────────────────────────────────┘

TERMINAL:
🤖 Starting Baymax...
✅ Robot connected!
✅ Camera ready!
✅ Microphone ready!

🎤 Heard: "hello baymax"
🧠 Processing: "hello baymax"
💭 Thought: I see a person waving...
🔊 Baymax: Hello! I'm here to help.
🦾 Action: WAKE_UP
```

## 🎯 Available Actions

Baymax can perform these physical movements:

| Action | Description | Trigger |
|--------|-------------|---------|
| `WAKE_UP` | Greeting position | "hello", "wake up" |
| `LOOK_LEFT` | Turn left | "look left" |
| `LOOK_RIGHT` | Turn right | "look right" |
| `REACH_FORWARD` | Extend arm | "reach", "grab" |
| `TRACK_FACE` | Point at person | Auto when face detected |
| `TRACK_TARGET` | Point at object | Auto when blue object detected |
| `HOME` | Rest position | "go home", "rest" |

## 🔧 Configuration

All configuration is in `baymax.py`:

```python
# Viam Robot
VIAM_API_KEY = 'your_key'
VIAM_KEY_ID = 'your_key_id'
VIAM_ADDRESS = 'your_robot.viam.cloud'

# Gemini AI
GEMINI_API_KEY = "your_gemini_key"

# Fish Audio TTS
FISH_AUDIO_KEY = 'your_fish_audio_key'
FISH_AUDIO_REF = 'your_voice_reference_id'
```

## 🧪 Testing

Test individual components:

```bash
# Test Viam connection
python3 -c "from modules.robot_control import RobotController; import asyncio; r = RobotController('key', 'keyid', 'address'); asyncio.run(r.connect())"

# Test camera
python3 -c "from modules.vision import VisionSystem; v = VisionSystem(); v.init_camera(); print('Camera works!')"

# Test microphone
python3 -c "import speech_recognition as sr; r = sr.Recognizer(); m = sr.Microphone(); print('Mic works!')"
```

## 📁 Project Structure

```
spoovis/
├── baymax.py              ← MAIN FILE (run this!)
├── modules/
│   ├── __init__.py
│   ├── vision.py          ← Computer vision
│   ├── audio.py           ← Speech input/output
│   ├── robot_control.py   ← Viam robot
│   └── brain.py           ← Gemini AI
├── archive/               ← Old files (moved here)
├── requirements.txt       ← Dependencies
└── README.md             ← This file

```

## 🐛 Troubleshooting

### "No module named 'pyaudio'"
```bash
# macOS
brew install portaudio
pip3 install pyaudio

# Linux
sudo apt-get install portaudio19-dev
pip3 install pyaudio
```

### "Camera failed to open"
- Close other apps using camera
- Try changing camera index in code: `self.vision.init_camera(camera_index=1)`

### "Robot connection failed"
- Check robot is online at app.viam.com
- Verify API keys are correct
- Baymax will run in "AR simulation mode" if robot offline

### "Microphone not working"
```bash
# Test microphone
python3 -c "import speech_recognition as sr; print(sr.Microphone.list_microphone_names())"

# Grant microphone permissions
# macOS: System Settings → Privacy & Security → Microphone
```

### No audio output
- Verify Fish Audio API key is valid
- Check audio player installed: `which afplay` (macOS) or `which mpg123` (Linux)
- Audio will print to terminal if TTS fails

## 🎓 How It Works

### 1. Vision Loop (30 FPS)
```
Capture Frame → Detect Face → Detect Objects → Update Robot Target
→ Draw AR Overlay → Display
```

### 2. Input Loop (Async)
```
Listen for Voice OR Text Input → Process with Gemini AI
→ Execute Robot Action + Speak Response
```

### 3. Smooth Robot Movement
```
Current Position → Target Position → Interpolate (P-controller)
→ Send to Physical Robot (async)
```

## 💡 Tips

1. **Speak Naturally**: No wake word needed, just speak!
2. **Blue Objects**: Use blue toys/objects for best tracking
3. **Lighting**: Good lighting improves face detection
4. **Distance**: Stay 1-3 feet from camera for best detection
5. **Microphone**: Speak clearly, reduce background noise

## 📊 Performance

- Vision: 30 FPS
- Speech Recognition: Continuous background listening
- AI Response: 2-4 seconds (depends on Gemini API)
- Robot Movement: Smooth interpolation at 30 Hz

## 🔒 Privacy

- All processing happens locally except:
  - Speech recognition: Google Speech API
  - AI decisions: Google Gemini API
  - Voice synthesis: Fish Audio API
- Camera feed is NOT saved or uploaded
- Audio is NOT recorded (only transcribed on-the-fly)

## 🚧 Known Limitations

- Speech recognition requires internet connection
- Gemini API has rate limits (free tier)
- Robot control requires Viam cloud connection
- PyAudio installation can be tricky on some systems

## 🎯 Future Enhancements

- [ ] Offline speech recognition (Whisper)
- [ ] Multi-object tracking
- [ ] Gesture recognition
- [ ] Custom voice training
- [ ] Mobile app control
- [ ] Cloud recording/playback

## 📄 License

MIT License - Feel free to modify and extend!

## 🙏 Credits

Built with:
- [Viam](https://viam.com) - Robot control
- [Google Gemini](https://deepmind.google/technologies/gemini/) - Multimodal AI
- [Fish Audio](https://fish.audio) - Text-to-speech
- [MediaPipe](https://mediapipe.dev) - Face detection
- [OpenCV](https://opencv.org) - Computer vision
- [SpeechRecognition](https://pypi.org/project/SpeechRecognition/) - Voice input

---

**Made with ❤️ for human-robot interaction**

For issues or questions, check the code comments or create an issue.
