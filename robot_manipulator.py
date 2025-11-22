#!/usr/bin/env python3
"""
Robot with Object Manipulation
- Detects objects in camera
- Calculates coordinates
- Moves arm to pick them up
"""

import asyncio
import cv2
import json
import subprocess
import tempfile
import os
import numpy as np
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


def pixel_to_robot_angles(pixel_x, pixel_y, frame_width=640, frame_height=480):
    """Convert pixel coordinates to robot joint angles"""
    # Map X (0-640) to base rotation (-45 to +45 degrees)
    base_angle = ((pixel_x / frame_width) - 0.5) * 90

    # Map Y (0-480) to shoulder angle (-90 to 0 degrees)
    shoulder_angle = -((pixel_y / frame_height) * 90)

    # Elbow compensates to keep end effector level
    elbow_angle = 90 + shoulder_angle

    return [
        base_angle,      # Base rotation
        shoulder_angle,  # Shoulder
        elbow_angle,     # Elbow
        -45.0,          # Wrist tilt
        -90.0,          # Wrist rotate
        0.0             # Gripper (0=open, we'll close it separately)
    ]


POSITIONS = {
    "WAKE_UP": [0.0, -45.0, 90.0, -45.0, -90.0, 0.0],
    "LOOK_LEFT": [45.0, -45.0, 90.0, -45.0, -90.0, 0.0],
    "LOOK_RIGHT": [-45.0, -45.0, 90.0, -45.0, -90.0, 0.0],
    "HOME": [0.0, 0.0, 0.0, 0.0, 0.0, 0.0],
}


async def connect_robot():
    print("🔌 Connecting to Viam...")
    opts = RobotClient.Options.with_api_key(
        api_key=VIAM_API_KEY,
        api_key_id=VIAM_KEY_ID
    )
    robot = await RobotClient.at_address(VIAM_ADDRESS, opts)
    arm = Arm.from_robot(robot, "adeept_arm")
    print("✅ Robot connected!")
    return robot, arm


async def ask_gemini_about_object(image_pil, user_text):
    """Ask Gemini to locate object and decide action"""
    prompt = f"""User says: "{user_text}"

Analyze the image and respond in JSON:
{{
  "thought": "what you see",
  "object_detected": true/false,
  "object_name": "name of object to pick up",
  "object_location": {{
    "x": pixel_x (0-640),
    "y": pixel_y (0-480)
  }},
  "reply": "natural response",
  "action": "GRAB_OBJECT or WAKE_UP or LOOK_LEFT or LOOK_RIGHT or HOME or NONE"
}}

If user asks to pick up/grab an object:
- Set action to "GRAB_OBJECT"
- Provide pixel coordinates of the object center
- Estimate where the object is in the image

Available predefined actions: WAKE_UP, LOOK_LEFT, LOOK_RIGHT, HOME
"""

    response = await asyncio.to_thread(
        model.generate_content,
        [prompt, image_pil]
    )

    text = response.text.strip().replace('```json', '').replace('```', '').strip()
    return json.loads(text)


async def speak(text):
    print(f"🔊 {text}")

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
    except:
        pass


async def grab_object(arm, pixel_x, pixel_y):
    """Move arm to object location and grab it"""
    print(f"🎯 Target at pixel ({pixel_x}, {pixel_y})")

    # Calculate angles to reach object
    angles = pixel_to_robot_angles(pixel_x, pixel_y)
    print(f"📐 Robot angles: base={angles[0]:.1f}°, shoulder={angles[1]:.1f}°, elbow={angles[2]:.1f}°")

    # Move to object
    print("  → Reaching for object...")
    await arm.move_to_joint_positions(JointPositions(values=angles))
    await asyncio.sleep(1)

    # Close gripper (set last joint to close position)
    # Note: gripper control depends on your specific arm setup
    print("  → Closing gripper...")
    angles[-1] = 90.0  # Close gripper
    await arm.move_to_joint_positions(JointPositions(values=angles))
    await asyncio.sleep(1)

    print("✅ Grabbed!")


async def execute_action(arm, action, decision):
    """Execute robot action"""
    if action == "GRAB_OBJECT":
        if decision.get('object_detected'):
            loc = decision.get('object_location', {})
            x = loc.get('x', 320)
            y = loc.get('y', 240)
            await grab_object(arm, x, y)
        else:
            print("⚠️  No object detected to grab")

    elif action in POSITIONS:
        print(f"🦾 {action}")
        await arm.move_to_joint_positions(JointPositions(values=POSITIONS[action]))

    elif action == "NONE":
        pass  # Do nothing

    else:
        print(f"⚠️  Unknown action: {action}")


async def main():
    robot, arm = await connect_robot()

    camera = cv2.VideoCapture(0)
    camera.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
    camera.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)

    if not camera.isOpened():
        print("❌ Camera failed")
        return

    print("📹 Camera ready")
    print("\n" + "="*70)
    print("🤖 ROBOT MANIPULATOR READY")
    print("="*70)
    print("Commands:")
    print("  - 'pick up the blue object'")
    print("  - 'grab the cup'")
    print("  - 'what do you see?'")
    print("  - 'wake up', 'look left', etc.")
    print("="*70 + "\n")

    cv2.namedWindow('Robot View', cv2.WINDOW_NORMAL)

    running = True

    async def video_loop():
        while running:
            ret, frame = camera.read()
            if ret:
                # Add crosshair at center
                h, w = frame.shape[:2]
                cv2.line(frame, (w//2 - 20, h//2), (w//2 + 20, h//2), (0, 255, 0), 2)
                cv2.line(frame, (w//2, h//2 - 20), (w//2, h//2 + 20), (0, 255, 0), 2)
                cv2.putText(frame, "Robot Vision - 'q' to quit",
                           (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)
                cv2.imshow('Robot View', frame)
                if cv2.waitKey(1) & 0xFF == ord('q'):
                    break
            await asyncio.sleep(0.03)

    video_task = asyncio.create_task(video_loop())

    try:
        while running:
            user_input = await asyncio.to_thread(input, "\n👤 YOU: ")

            if user_input.lower() in ['quit', 'exit', 'q']:
                running = False
                break

            ret, frame = camera.read()
            if not ret:
                print("❌ Can't capture frame")
                continue

            rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            pil_image = Image.fromarray(rgb_frame)

            print("🧠 Analyzing...")
            decision = await ask_gemini_about_object(pil_image, user_input)

            print(f"💭 {decision.get('thought', 'Thinking...')}")

            if decision.get('object_detected'):
                loc = decision.get('object_location', {})
                obj_name = decision.get('object_name', 'object')
                print(f"🎯 Detected '{obj_name}' at pixel ({loc.get('x')}, {loc.get('y')})")

            # Execute action and speak in parallel
            await asyncio.gather(
                speak(decision.get('reply', '')),
                execute_action(arm, decision.get('action', 'NONE'), decision)
            )

    except KeyboardInterrupt:
        print("\n👋 Interrupted")
    finally:
        running = False
        video_task.cancel()
        camera.release()
        cv2.destroyAllWindows()
        await robot.close()
        print("✅ Done")


if __name__ == '__main__':
    asyncio.run(main())
