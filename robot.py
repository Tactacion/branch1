#!/usr/bin/env python3
"""
Simple Working Robot Agent
- Voice/text commands
- Gemini sees everything (not just blue)
- Viam robot control
- Clean and simple
"""

import asyncio
import cv2
import json
import subprocess
import tempfile
import os
from PIL import Image
import google.generativeai as genai
import httpx
from viam.robot.client import RobotClient
from viam.components.arm import Arm
from viam.proto.component.arm import JointPositions

# Config
VIAM_API_KEY = 'ggzafepwtsp0e2yg8dqnqjgw581jvyl1'
VIAM_KEY_ID = '0dfb01fc-a518-45c4-bd4e-555f970ec97e'
VIAM_ADDRESS = 'arm-off-main.zv5jm38wcu.viam.cloud'
GEMINI_API_KEY = "AIzaSyAPiqxyHjilQHixEtd8ZMAdrLXfXo6q_98"
FISH_AUDIO_KEY = '8e0b7ada0d4e457e9a00a3e7d6e595ca'
FISH_AUDIO_REF = "8ef4a238714b45718ce04243307c57a7"

genai.configure(api_key=GEMINI_API_KEY)
model = genai.GenerativeModel('gemini-2.5-pro')

# Robot movements
POSITIONS = {
    "WAKE_UP": [0.0, -45.0, 90.0, -45.0, -90.0, 0.0],
    "LOOK_LEFT": [45.0, -45.0, 90.0, -45.0, -90.0, 0.0],
    "LOOK_RIGHT": [-45.0, -45.0, 90.0, -45.0, -90.0, 0.0],
    "HOME": [0.0, 0.0, 0.0, 0.0, 0.0, 0.0],
}


async def connect_robot():
    """Connect to Viam robot"""
    print("🔌 Connecting to Viam robot...")
    opts = RobotClient.Options.with_api_key(
        api_key=VIAM_API_KEY,
        api_key_id=VIAM_KEY_ID
    )
    robot = await RobotClient.at_address(VIAM_ADDRESS, opts)
    arm = Arm.from_robot(robot, "adeept_arm")
    print("✅ Robot connected!")
    return robot, arm


async def ask_gemini(image_pil, user_text):
    """Ask Gemini what to do"""
    prompt = f"""You are Jarvis, a robot assistant.

User says: "{user_text}"

Available actions: WAKE_UP, LOOK_LEFT, LOOK_RIGHT, HOME

Respond in JSON:
{{
  "thought": "what you see and think",
  "reply": "natural response to user",
  "action": "WAKE_UP or LOOK_LEFT or LOOK_RIGHT or HOME or NONE"
}}
"""

    response = await asyncio.to_thread(
        model.generate_content,
        [prompt, image_pil]
    )

    text = response.text.strip().replace('```json', '').replace('```', '').strip()
    return json.loads(text)


async def speak(text):
    """Text to speech"""
    print(f"🔊 Jarvis: {text}")

    if FISH_AUDIO_KEY == 'YOUR_FISH_AUDIO_KEY_HERE':
        return

    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(
                "https://api.fish.audio/v1/tts",
                headers={
                    "Authorization": f"Bearer {FISH_AUDIO_KEY}",
                    "Content-Type": "application/json"
                },
                json={
                    "text": text,
                    "format": "mp3",
                    "reference_id": FISH_AUDIO_REF
                }
            )

            if response.status_code == 200:
                with tempfile.NamedTemporaryFile(suffix='.mp3', delete=False) as tmp:
                    tmp.write(response.content)
                    tmp_path = tmp.name

                subprocess.Popen(['afplay', tmp_path],
                               stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL)
                await asyncio.sleep(0.5)
                os.unlink(tmp_path)
    except Exception as e:
        pass


async def move_robot(arm, action):
    """Move robot arm"""
    if action in POSITIONS:
        print(f"🦾 Moving: {action}")
        await arm.move_to_joint_positions(JointPositions(values=POSITIONS[action]))
    else:
        print(f"⚠️  Unknown action: {action}")


async def main():
    # Connect
    robot, arm = await connect_robot()

    # Open camera
    camera = cv2.VideoCapture(0)
    camera.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
    camera.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)

    if not camera.isOpened():
        print("❌ Can't open camera")
        return

    print("📹 Camera ready")
    print("\n" + "="*60)
    print("🤖 ROBOT READY - Type commands below")
    print("="*60)
    print("Example: 'wake up', 'what do you see?', 'look left'\n")

    cv2.namedWindow('Robot Vision', cv2.WINDOW_NORMAL)

    running = True

    async def video_loop():
        """Show live video"""
        while running:
            ret, frame = camera.read()
            if ret:
                cv2.putText(frame, "Robot Vision - Press 'q' to quit",
                           (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)
                cv2.imshow('Robot Vision', frame)
                if cv2.waitKey(1) & 0xFF == ord('q'):
                    break
            await asyncio.sleep(0.03)

    # Start video
    video_task = asyncio.create_task(video_loop())

    try:
        while running:
            # Get user input
            user_input = await asyncio.to_thread(input, "👤 YOU: ")

            if user_input.lower() in ['quit', 'exit', 'q']:
                running = False
                break

            # Capture current frame
            ret, frame = camera.read()
            if not ret:
                print("❌ Can't capture frame")
                continue

            # Convert to PIL
            rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            pil_image = Image.fromarray(rgb_frame)

            # Ask Gemini
            print("🧠 Thinking...")
            decision = await ask_gemini(pil_image, user_input)

            print(f"💭 {decision['thought']}")

            # Speak and move in parallel
            await asyncio.gather(
                speak(decision['reply']),
                move_robot(arm, decision['action'])
            )

    except KeyboardInterrupt:
        print("\n👋 Interrupted")
    finally:
        running = False
        video_task.cancel()
        camera.release()
        cv2.destroyAllWindows()
        await robot.close()
        print("✅ Shutdown complete")


if __name__ == '__main__':
    asyncio.run(main())
