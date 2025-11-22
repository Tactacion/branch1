# Start Here

## Digital Twin Robot (Recommended)

```bash
python3 digital_twin.py
```

**What you see:**
- RED virtual arm overlay on webcam
- Virtual arm syncs with Viam robot in real-time
- Green box around your face (FRIEND)
- Blue box around blue objects (TARGET)
- Arm automatically reaches toward detected objects

**How it works:**
1. Camera detects objects at 30 FPS
2. Virtual arm (red) shows where robot will move
3. Viam robot receives same commands
4. Everything stays synced

**Commands:**
```
👤 YOU: grab it
👤 YOU: wave
👤 YOU: what do you see?
```

## Watch Robot Move

Go to **app.viam.com** → Control tab

See physical robot move as virtual arm moves on screen.

## Test Viam Connection

```bash
python3 test_viam.py
```

## Files

- `digital_twin.py` ← USE THIS (AR overlay + Viam sync)
- `robot_manipulator.py` ← Object grabbing
- `test_viam.py` ← Connection test
