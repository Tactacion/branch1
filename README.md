# BAYMAX - Personal Healthcare Companion Robot

A voice and vision agent that drives a robot arm through the Viam SDK. `baymax_pro.py` runs YOLOv8 on the webcam feed, sends a spoken or typed command together with the current frame to Gemini, and turns the pixel Gemini picks into a 3D target that the arm moves toward at up to 0.4 m/s.

![Overview: webcam frames and a spoken command go through BaymaxPro to Gemini, and the decision that comes back drives the Viam arm, the spoken reply and the on-screen overlay](docs/figures/overview.svg)

*Figure 1 - the parts `baymax_pro.py` wires together. Speech recognition, Gemini, Fish Audio and the Viam arm are external, everything in blue is in this repo.*

## Setup & Run

Install:

```bash
pip3 install -r requirements.txt
```

PyAudio needs PortAudio first:

```bash
# macOS
brew install portaudio
pip3 install pyaudio

# Linux
sudo apt-get install portaudio19-dev python3-pyaudio
pip3 install pyaudio
```

Keys go in the constants at the top of `baymax_pro.py` (lines 29-39): `VIAM_API_KEY`, `VIAM_KEY_ID`, `VIAM_ADDRESS`, `GEMINI_API_KEY`, `FISH_AUDIO_KEY` and `FISH_AUDIO_REF` (a Fish Audio voice reference id). `.env.template` lists the same names, but nothing in the code loads a `.env` file, so editing the constants is what takes effect. With `FISH_AUDIO_KEY = 'YOUR_FISH_AUDIO_KEY_HERE'` replies are only printed, not spoken (`modules/audio.py:169`).

Run:

```bash
python3 baymax_pro.py
```

Without the wake word:

```bash
DISABLE_WAKE_WORD=true python3 baymax_pro.py
```

An OpenCV window called `Baymax Pro Vision` opens with the YOLO boxes, a red 3-link arm overlay drawn from the current joint angles, and status lines (wake word state, `LISTENING` / `PROCESSING`, the tracked object, object count and FPS). Every executed track or reach is appended to `baymax_movements.csv`. Quit with `q` in the window, `quit` (or `exit`, `q`) in the terminal, or Ctrl+C.

These commands come from `requirements.txt`, the previous README and the startup print-outs in `baymax_pro.py`. None of them were re-run for this write-up.

### Talking to it

By default a command needs a wake word: `veronica`, `hey max`, `baymax`, `hey robot`, `robot` or `max` (`baymax_pro.py:167`). The wake word is cut out of the text and the rest is the command. After 30 s without a command the wake word has to be said again. Typed lines in the terminal go through the same path as speech.

The startup banner suggests `track the cup`, `what do you see?` and `grab the bottle`. Gemini answers with one of these actions (prompt in `modules/intelligent_brain.py`, handling in `BaymaxPro._execute_action()`):

| Action | What the arm does |
|--------|-------------------|
| `WAKE_UP` | moves to (0.20, 0.00, 0.20) m |
| `LOOK_LEFT` | moves to (0.15, 0.10, 0.15) m |
| `LOOK_RIGHT` | moves to (0.15, -0.10, 0.15) m |
| `HOME` | moves to (0.17, 0.00, 0.15) m, also the start position |
| `TRACK_OBJECT` | moves to the pixel Gemini picked, then keeps following that object's YOLO box |
| `REACH_OBJECT` | same code path as `TRACK_OBJECT` |
| `NONE` | no new move (tracking that is already on keeps running), only the spoken reply |

Positions are in the robot frame (x forward, y left, z up) from `modules/robot_control.py:65-71`. Track and reach only run when Gemini's confidence is at least 0.4 (`baymax_pro.py:251`). The previous README's action list (`TRACK_FACE`, `TRACK_TARGET`, `REACH_FORWARD`) belongs to `modules/brain.py`, which `baymax_pro.py` does not use.

## How It Works

`BaymaxPro.run()` starts six asyncio loops on one event loop (`baymax_pro.py:423-430`):

- `vision_loop` - draws boxes, the arm overlay and the status text on the latest frame and shows it
- `detection_loop` - YOLOv8n (`yolov8n.pt`) on the latest frame resized to 256x256, CPU, confidence 0.35, at most 8 boxes, then a 60 ms sleep
- `tracking_loop` - while tracking, takes the first YOLO box whose class name equals the tracked name and makes its center the new target, with a 16 ms sleep between passes
- `robot_update_loop` - calls `RobotController.update()`, with a 16 ms sleep between passes
- `input_loop` - polls the speech queue and stdin, 0.1 s each
- `wake_word_monitor_loop` - turns the wake word off after 30 s idle

Two threads sit under these. The camera thread keeps only the newest frame (640x480 MJPG, 30 fps and a buffer of 1 requested from OpenCV). The listener thread records phrases of up to 5 s, sends them to Google speech recognition with an 8 s timeout and queues the text. After a recognition error it pauses about 1 s before listening again.

A command is handled one at a time. The current frame goes to `gemini-2.0-flash-exp` together with the command and the class names YOLO currently sees. The prompt asks for JSON with a thought, the objects it sees, the target object and its pixel center, a confidence, a 1-4 word reply and an action. The action and the reply then run in parallel. The reply goes to Fish Audio TTS (`api.fish.audio/v1/tts`), comes back as mp3, is written to a temp file and played with `afplay`, falling back to `mpg123`. The microphone is paused while the reply is fetched and played, plus 0.5 s after playback.

### Driving the arm

![How the arm is driven: a target pixel becomes a 3D target position, and each update pass moves the current position toward it by at most 0.4 m/s times dt, solves inverse kinematics and sends joint angles to the Viam arm](docs/figures/how-it-works.svg)

*Figure 2 - one pass of `RobotController.update()`. The arm is controlled in Cartesian space and only the result of the step goes through inverse kinematics.*

- pixel -> robot frame - `CameraToRobotTransform` with fixed numbers from `robot_control.py:125-132`: 1.25 mm per pixel, camera 500 mm above the base, no offset. `baymax_pro.py` passes a target height of 100 mm
- speed limit - each pass measures `dt` and moves at most `0.4 m/s * dt` toward the target (6.4 mm at 16 ms), and snaps to the target inside 10 mm
- inverse kinematics - closed-form, wrist held horizontal, wrist roll and gripper fixed at 0 (`kinematics.py`, `compute_inverse_kinematics()`). If the next point is out of reach it raises `ValueError`, `update()` skips that pass and the arm stays where it is
- sending - the six angles are converted to degrees and sent with `move_to_joint_positions` as an asyncio task that is not awaited, so the loop does not wait for Viam
- no robot - if the Viam connection fails at startup, the controller and the overlay keep running and nothing is sent ("AR simulation mode")

The update rate is printed every 5 s (`Robot update frequency: ... Hz`).

### Example

![Example: with the hardcoded calibration the image center is the robot base, down in the image is forward for the robot, and only pixels within about 164 px of the center pass the reach check at the 100 mm target height](docs/figures/example.svg)

*Figure 3 - where pixel (400, 300) lands with the calibration above. Worked out by hand from the constants in the code (illustrative, nothing was run). Targets outside the circle fail the IK reach check at z = 100 mm.*

The image center maps to the robot base and moving down the image is moving forward for the robot. At 100 mm height one pixel is 1.5625 mm, so the full 640x480 frame covers 1000 x 750 mm and the IK only accepts targets within 256 mm of the base (about 164 px from the center).

## What's In The Repo

| Path | What it is |
|------|------------|
| `baymax_pro.py` | entry point - config constants, `BaymaxPro` and its six loops, `MovementLogger` (CSV) |
| `modules/intelligent_vision.py` | camera thread, YOLOv8n detection, box and arm-overlay drawing |
| `modules/intelligent_brain.py` | Gemini prompt and JSON parsing |
| `modules/audio.py` | listener thread, Google speech recognition, Fish Audio TTS and playback |
| `modules/robot_control.py` | Viam connection, presets, pixel -> position, the speed-limited `update()` |
| `modules/kinematics.py` | inverse and forward kinematics, the speed-limited step |
| `modules/coordinate_transform.py` | pixel <-> robot frame transform |
| `modules/vision.py` | MediaPipe face detection and blue-object color tracking |
| `modules/brain.py`, `modules/social_brain.py` | a Gemini brain with fixed actions, and a social / hybrid brain |
| `test_viam.py`, `test_viam_connection.py` | standalone Viam connection checks that move the arm |
| `.env.template` | names of the keys and settings |

`baymax_pro.py` does not import `vision.py`, `brain.py` or `social_brain.py`.

## Optimizations Implemented (marked in code with opt: comments)

- `modules/kinematics.py` `get_instantaneous_controller_target()` - reuses the distance it already computed instead of calling `is_close_to_target()` - that call redid the same subtraction and `np.linalg.norm` on every controller pass (2 norms -> 1 per pass)
- `modules/intelligent_vision.py` `_get_color_for_class()` - the class -> color table is a class attribute now - it was rebuilt as a new dict for every box on every drawn frame

Both are small. Results are the same for every input (old and new versions were compared in a scratch script, nothing was run on the robot).

## Optimizations Worth Doing Next (not done here)

- `modules/robot_control.py` `update()` - a new `move_to_joint_positions` task is created on every pass (16 ms sleep between passes) and earlier ones are neither awaited nor cancelled, so when Viam takes longer than a pass the calls can pile up. Keeping a handle to the last task and skipping the send while it is still pending would cap it at one call in flight. Not done because it changes which points the arm receives, and that needs the hardware to check.
- `modules/audio.py` `_listen_loop()` - a new `ThreadPoolExecutor` per phrase, and leaving its `with` block waits for `recognize_google` to finish, so the 8 s `future.result(timeout=8.0)` does not bound the wait. One executor created in `__init__` would make the timeout real. Catch: timed-out requests keep running in the background and the error backoff would start earlier than it does now.
- `modules/intelligent_vision.py` `get_latest_frame()` - returns the shared frame without a copy, and `vision_loop` draws onto that same array. A `.copy()` before drawing (about 0.9 MB per displayed frame at 640x480x3) would keep YOLO and the Gemini upload from getting a frame that already has the overlay on it. Not done because it changes what the model sees.
- `modules/robot_control.py` `pixel_to_position()` - builds a new `CameraToRobotTransform` on every call, which the tracking loop makes on every pass while tracking. Building it once in `__init__` removes that per-call setup. Catch: the gain is small, and the frame size is a call argument, so the cached transform would have to be keyed on it.

## Issues & Special Notes

- keys and the Viam address are constants in `baymax_pro.py` - only `DISABLE_WAKE_WORD` is read from the environment, and `WEBCAM_INDEX` from `.env.template` is not read (the camera is index 0 unless `init_camera(camera_index=...)` is changed in `baymax_pro.py:119`)
- needs a webcam, a microphone and a Viam machine with an arm component named `adeept_arm` (`robot_control.py:41`). Without the arm it still runs, but only the overlay moves
- link lengths in `modules/kinematics.py:15-21` are SO-ARM100 values - the comment there says to adjust them for a different arm
- the camera calibration is hardcoded (see "Driving the arm"), so objects more than about 164 px from the image center give targets the IK rejects and the arm stops short of them
- continuous tracking only follows a YOLO box whose class name is exactly Gemini's `target_object` string (`baymax_pro.py:305-306`). If the names differ, the arm stays at the first pixel Gemini gave
- `baymax_movements.csv` is recreated with only a header at every start (`baymax_pro.py:56` opens it with `'w'`)
- `test_viam.py` and `test_viam_connection.py` move the arm (the second one sets all six joints to 10 degrees, then back to 0) and have their own credential constants
- the startup banner suggests `python3 calibration_mode.py`, which is not in the repo

## Known Limitations

- speech recognition requires an internet connection (Google speech API)
- Gemini API has rate limits (free tier)
- robot control requires a Viam cloud connection
- PyAudio installation can be tricky on some systems

## Troubleshooting

"No module named 'pyaudio'" - install PortAudio and PyAudio as in Setup & Run.

"Camera failed to open":
- close other apps using the camera
- try another camera index in `baymax_pro.py`: `self.vision.init_camera(camera_index=1)`

"Robot connection failed":
- check the robot is online at app.viam.com
- check the keys and address in `baymax_pro.py`
- Baymax keeps running in "AR simulation mode" without the robot

"Microphone not working":

```bash
# list microphones
python3 -c "import speech_recognition as sr; print(sr.Microphone.list_microphone_names())"

# check the microphone opens
python3 -c "import speech_recognition as sr; r = sr.Recognizer(); m = sr.Microphone(); print('Mic works!')"
```

On macOS the terminal also needs microphone access (System Settings -> Privacy & Security -> Microphone).

No audio output:
- check the Fish Audio key and voice reference id
- check a player is installed: `which afplay` (macOS) or `which mpg123` (Linux)
- the reply is always printed to the terminal, so it still shows up when TTS fails

## Privacy

- the current camera frame goes to Gemini with every command. Frames are not written to disk
- microphone audio goes to Google speech recognition and is not saved
- reply text goes to Fish Audio. The mp3 that comes back is written to a temp file and deleted after playing
- `baymax_movements.csv` stores the command, pixel, target position and joint angles of each track or reach, locally

## Requirements

- Python 3.9 or newer (the code uses `asyncio.to_thread`) and the packages in `requirements.txt`
- PortAudio for PyAudio
- a webcam and a microphone
- `afplay` (macOS) or `mpg123` to play replies
- a Viam machine with an arm component named `adeept_arm`, a Gemini API key, a Fish Audio API key and voice reference id

Right now this is one script driving one arm, with the calibration and the keys written into the code. Most of what it does needs the webcam, the microphone, three cloud APIs and a reachable Viam machine.

## Credits

Built with:
- [Viam](https://viam.com) - Robot control
- [Google Gemini](https://deepmind.google/technologies/gemini/) - Multimodal AI
- [Fish Audio](https://fish.audio) - Text-to-speech
- [MediaPipe](https://mediapipe.dev) - Face detection
- [OpenCV](https://opencv.org) - Computer vision
- [SpeechRecognition](https://pypi.org/project/SpeechRecognition/) - Voice input

## License

MIT License - Feel free to modify and extend.
