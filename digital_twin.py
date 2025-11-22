#!/usr/bin/env python3
"""
Digital Twin Robot Agent
- Virtual arm overlay on webcam (AR)
- Synced with Viam robot movements
- 30 FPS vision loop
- Background Gemini brain
"""

import asyncio
import cv2
import numpy as np
import json
import subprocess
import tempfile
import os
from queue import Queue, Empty
from PIL import Image
import mediapipe as mp
import google.generativeai as genai
import httpx
from viam.robot.client import RobotClient
from viam.components.arm import Arm
from viam.proto.component.arm import JointPositions

# ================= CONFIGURATION =================
VIAM_API_KEY = 'ggzafepwtsp0e2yg8dqnqjgw581jvyl1'
VIAM_KEY_ID = '0dfb01fc-a518-45c4-bd4e-555f970ec97e'
VIAM_ADDRESS = 'arm-off-main.zv5jm38wcu.viam.cloud'
GEMINI_API_KEY = "AIzaSyAPiqxyHjilQHixEtd8ZMAdrLXfXo6q_98"
FISH_AUDIO_KEY = '8e0b7ada0d4e457e9a00a3e7d6e595ca'
FISH_AUDIO_ENDPOINT = "https://api.fish.audio/v1/tts"
FISH_AUDIO_REF = "8ef4a238714b45718ce04243307c57a7"

# Vision
FRAME_WIDTH = 640
FRAME_HEIGHT = 480
TARGET_COLOR_LOWER = np.array([100, 150, 50])
TARGET_COLOR_UPPER = np.array([130, 255, 255])
# =================================================

genai.configure(api_key=GEMINI_API_KEY)
model = genai.GenerativeModel('gemini-2.5-pro')


class VirtualArmHUD:
    """AR overlay - virtual robot arm visualization"""

    def __init__(self):
        # Joint angles (degrees)
        self.base_angle = 0.0
        self.shoulder_angle = -45.0
        self.elbow_angle = 90.0

        # Target for arm to reach
        self.target_x = FRAME_WIDTH // 2
        self.target_y = FRAME_HEIGHT // 2

        # Link lengths (pixels)
        self.link1_length = 120
        self.link2_length = 100
        self.link3_length = 80

    def update_target(self, x, y):
        """Set where arm should reach"""
        self.target_x = x
        self.target_y = y

        # Simple IK: calculate angles to reach target
        # Map X to base rotation
        self.base_angle = ((x / FRAME_WIDTH) - 0.5) * 90  # -45 to +45

        # Map Y to shoulder/elbow
        self.shoulder_angle = -((y / FRAME_HEIGHT) * 90)
        self.elbow_angle = 90 + self.shoulder_angle

    def get_joint_angles(self):
        """Get current angles for Viam"""
        return [
            self.base_angle,
            self.shoulder_angle,
            self.elbow_angle,
            -45.0,
            -90.0,
            0.0
        ]

    def draw(self, frame):
        """Draw virtual arm on frame"""
        h, w = frame.shape[:2]

        # Base position (bottom center)
        base_x = w // 2
        base_y = h - 50

        # Calculate joint positions using forward kinematics
        angle1_rad = np.radians(self.base_angle + 90)
        angle2_rad = np.radians(self.base_angle + self.shoulder_angle + 90)
        angle3_rad = np.radians(self.base_angle + self.shoulder_angle + self.elbow_angle + 90)

        # Joint 1 (shoulder)
        j1_x = int(base_x + self.link1_length * np.cos(angle1_rad))
        j1_y = int(base_y - self.link1_length * np.sin(angle1_rad))

        # Joint 2 (elbow)
        j2_x = int(j1_x + self.link2_length * np.cos(angle2_rad))
        j2_y = int(j1_y - self.link2_length * np.sin(angle2_rad))

        # End effector
        end_x = int(j2_x + self.link3_length * np.cos(angle3_rad))
        end_y = int(j2_y - self.link3_length * np.sin(angle3_rad))

        # Draw arm segments (RED)
        cv2.line(frame, (base_x, base_y), (j1_x, j1_y), (0, 0, 255), 6)
        cv2.line(frame, (j1_x, j1_y), (j2_x, j2_y), (0, 0, 255), 5)
        cv2.line(frame, (j2_x, j2_y), (end_x, end_y), (0, 0, 255), 4)

        # Draw joints (YELLOW)
        cv2.circle(frame, (base_x, base_y), 10, (0, 255, 255), -1)
        cv2.circle(frame, (j1_x, j1_y), 8, (0, 255, 255), -1)
        cv2.circle(frame, (j2_x, j2_y), 8, (0, 255, 255), -1)
        cv2.circle(frame, (end_x, end_y), 6, (255, 0, 255), -1)  # End effector

        # Draw line to target (GREEN)
        cv2.line(frame, (end_x, end_y), (self.target_x, self.target_y),
                (0, 255, 0), 2, cv2.LINE_AA)

        # Draw target crosshair
        cv2.drawMarker(frame, (self.target_x, self.target_y),
                      (0, 255, 0), cv2.MARKER_CROSS, 20, 2)

        return frame


class VisionReflex:
    """Fast vision processing - 30 FPS"""

    def __init__(self):
        self.mp_face = mp.solutions.face_detection
        self.face_detection = self.mp_face.FaceDetection(min_detection_confidence=0.5)
        self.friend = None
        self.target = None

    def detect_friend(self, frame):
        """Detect face"""
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        results = self.face_detection.process(rgb)

        if results.detections:
            bbox = results.detections[0].location_data.relative_bounding_box
            h, w, _ = frame.shape
            x = int(bbox.xmin * w)
            y = int(bbox.ymin * h)
            width = int(bbox.width * w)
            height = int(bbox.height * h)
            self.friend = (x, y, width, height)
            return x + width//2, y + height//2
        self.friend = None
        return None

    def detect_target(self, frame):
        """Detect blue object"""
        hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
        mask = cv2.inRange(hsv, TARGET_COLOR_LOWER, TARGET_COLOR_UPPER)

        kernel = np.ones((5, 5), np.uint8)
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel)
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)

        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

        if contours:
            largest = max(contours, key=cv2.contourArea)
            if cv2.contourArea(largest) > 500:
                x, y, w, h = cv2.boundingRect(largest)
                self.target = (x, y, w, h)
                return x + w//2, y + h//2
        self.target = None
        return None

    def draw_detections(self, frame):
        """Draw bounding boxes"""
        if self.friend:
            x, y, w, h = self.friend
            cv2.rectangle(frame, (x, y), (x+w, y+h), (0, 255, 0), 2)
            cv2.putText(frame, "FRIEND", (x, y-10),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)

        if self.target:
            x, y, w, h = self.target
            cv2.rectangle(frame, (x, y), (x+w, y+h), (255, 0, 0), 2)
            cv2.putText(frame, "TARGET", (x, y-10),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 0, 0), 2)

        return frame


class ViamController:
    """Controls physical Viam robot"""

    def __init__(self):
        self.robot = None
        self.arm = None
        self.current_angles = [0.0, 0.0, 0.0, 0.0, 0.0, 0.0]

    async def connect(self):
        """Connect to Viam"""
        try:
            opts = RobotClient.Options.with_api_key(
                api_key=VIAM_API_KEY,
                api_key_id=VIAM_KEY_ID
            )
            self.robot = await RobotClient.at_address(VIAM_ADDRESS, opts)
            self.arm = Arm.from_robot(self.robot, "adeept_arm")
            print("✅ Viam connected")
            return True
        except Exception as e:
            print(f"⚠️  Viam offline: {e}")
            return False

    async def move_to(self, angles):
        """Fire-and-forget move command"""
        if self.arm:
            self.current_angles = angles
            try:
                asyncio.create_task(
                    self.arm.move_to_joint_positions(JointPositions(values=angles))
                )
            except:
                pass

    async def close(self):
        if self.robot:
            await self.robot.close()


class RobotBrain:
    """Background AI brain - doesn't block vision"""

    def __init__(self):
        self.http_client = httpx.AsyncClient(timeout=30.0)
        self.command_queue = Queue(maxsize=1)
        self.running = True

    async def process_command(self, frame_pil, user_text):
        """Ask Gemini what to do"""
        try:
            prompt = f"""You are a robot arm in SIMULATION MODE with a virtual gripper.

User says: "{user_text}"

Available tools: GRAB (simulate grabbing), WAVE (wave motion), HOME (rest position)

Respond in JSON:
{{
  "thought": "brief observation",
  "reply": "brief natural response",
  "tool": "GRAB or WAVE or HOME or NONE"
}}

Be brief and action-oriented."""

            response = await asyncio.to_thread(
                model.generate_content,
                [prompt, frame_pil]
            )

            text = response.text.strip().replace('```json', '').replace('```', '').strip()
            return json.loads(text)

        except Exception as e:
            return {
                "thought": f"Error: {e}",
                "reply": "I'm having trouble processing that.",
                "tool": "NONE"
            }

    async def speak(self, text):
        """Non-blocking TTS"""
        print(f"🔊 {text}")

        if FISH_AUDIO_KEY == 'YOUR_FISH_AUDIO_KEY_HERE':
            return

        try:
            response = await self.http_client.post(
                FISH_AUDIO_ENDPOINT,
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

    async def close(self):
        self.running = False
        await self.http_client.aclose()


class DigitalTwin:
    """Main orchestrator"""

    def __init__(self):
        self.hud = VirtualArmHUD()
        self.vision = VisionReflex()
        self.viam = ViamController()
        self.brain = RobotBrain()
        self.camera = None
        self.running = True

    async def run(self):
        """Main loop"""
        # Connect systems
        await self.viam.connect()

        self.camera = cv2.VideoCapture(0)
        self.camera.set(cv2.CAP_PROP_FRAME_WIDTH, FRAME_WIDTH)
        self.camera.set(cv2.CAP_PROP_FRAME_HEIGHT, FRAME_HEIGHT)

        if not self.camera.isOpened():
            print("❌ Camera failed")
            return

        print("\n" + "="*70)
        print("🤖 DIGITAL TWIN - SIMULATION MODE")
        print("="*70)
        print("Red arm = Virtual overlay (synced with Viam)")
        print("Green box = Friend (face)")
        print("Blue box = Target (blue objects)")
        print("\nType commands or press 'q' to quit")
        print("="*70 + "\n")

        cv2.namedWindow('Digital Twin', cv2.WINDOW_NORMAL)

        async def video_loop():
            """30 FPS vision loop"""
            while self.running:
                ret, frame = self.camera.read()
                if not ret:
                    break

                # Fast vision processing
                friend_pos = self.vision.detect_friend(frame)
                target_pos = self.vision.detect_target(frame)

                # Update virtual arm target
                if target_pos:
                    self.hud.update_target(*target_pos)
                elif friend_pos:
                    self.hud.update_target(*friend_pos)

                # Sync with Viam (fire-and-forget)
                await self.viam.move_to(self.hud.get_joint_angles())

                # Draw detections
                frame = self.vision.draw_detections(frame)

                # Draw virtual arm
                frame = self.hud.draw(frame)

                # Add overlay text
                cv2.putText(frame, "SIMULATION MODE", (10, 30),
                           cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 255), 2)
                cv2.putText(frame, f"Base: {self.hud.base_angle:.1f}° "
                                  f"Shoulder: {self.hud.shoulder_angle:.1f}°",
                           (10, 60), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)

                cv2.imshow('Digital Twin', frame)

                if cv2.waitKey(1) & 0xFF == ord('q'):
                    self.running = False
                    break

                await asyncio.sleep(0.03)

        # Start video loop
        video_task = asyncio.create_task(video_loop())

        # Command loop
        try:
            while self.running:
                user_input = await asyncio.to_thread(input, "\n👤 YOU: ")

                if user_input.lower() in ['quit', 'exit', 'q']:
                    self.running = False
                    break

                # Capture current frame
                ret, frame = self.camera.read()
                if ret:
                    rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                    pil_image = Image.fromarray(rgb_frame)

                    print("🧠 Processing...")
                    decision = await self.brain.process_command(pil_image, user_input)

                    print(f"💭 {decision.get('thought', '')}")

                    # Speak
                    await self.brain.speak(decision.get('reply', ''))

        except KeyboardInterrupt:
            print("\n👋 Interrupted")
        finally:
            self.running = False
            video_task.cancel()
            self.camera.release()
            cv2.destroyAllWindows()
            await self.viam.close()
            await self.brain.close()
            print("✅ Done")


async def main():
    twin = DigitalTwin()
    await twin.run()


if __name__ == '__main__':
    asyncio.run(main())
