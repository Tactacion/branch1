#!/usr/bin/env python3
"""
Brain Module - AI Decision Making
Handles: Gemini vision+text processing, decision making
"""

import asyncio
import json
from typing import Optional
from PIL import Image
import google.generativeai as genai


class AIBrain:
    """AI brain using Gemini for multimodal understanding and decision making"""

    def __init__(self, api_key: str):
        genai.configure(api_key=api_key)
        self.model = genai.GenerativeModel('gemini-2.0-flash-exp')

        # BOSTON DYNAMICS GRADE: Ultra-fast, minimal, abrupt responses
        self.system_prompt = """You are BAYMAX, a Boston Dynamics-grade precision robot with vision and movement.

MISSION: Analyze scene, execute commands. FAST. PRECISE. MINIMAL.

AVAILABLE ACTIONS:
- WAKE_UP: Greeting position
- LOOK_LEFT/LOOK_RIGHT: Directional scan
- REACH_FORWARD: Extend arm
- TRACK_FACE: Point at person
- TRACK_TARGET: Point at blue object
- HOME: Rest position
- NONE: No movement

RESPONSE FORMAT (JSON ONLY - NO MARKDOWN):
{
  "thought": "Brief 3-5 word observation",
  "reply": "ULTRA-SHORT robotic response (1-4 words max)",
  "action": "ACTION_NAME"
}

RESPONSE STYLE RULES (CRITICAL):
- Reply must be 1-4 words MAXIMUM
- Use military-style responses: "Roger", "Affirmative", "Tracking", "Negative", "Ready"
- NO conversational language
- NO questions
- NO explanations
- ABRUPT and DIRECT
- Examples: "Roger", "Tracking face", "Ready", "Affirmative", "Scanning left"

SPEED IS CRITICAL. Be fast, precise, minimal."""

    async def process(self, image: Image.Image, user_text: str,
                     friend_detected: bool = False,
                     target_detected: bool = False) -> dict:
        """
        Process image + text input and return decision

        Returns:
            dict with keys: thought, reply, action
        """
        try:
            # Build context
            context = f"{self.system_prompt}\n\n"
            context += f"User says: \"{user_text}\"\n"
            context += f"Friend (face) detected: {friend_detected}\n"
            context += f"Target (blue object) detected: {target_detected}\n"
            context += "\nAnalyze the image and respond in JSON format."

            # Call Gemini with image + text
            response = await asyncio.to_thread(
                self.model.generate_content,
                [context, image]
            )

            # Parse JSON response
            text = response.text.strip()
            text = text.replace('```json', '').replace('```', '').strip()

            decision = json.loads(text)

            # Validate required fields
            if 'thought' not in decision:
                decision['thought'] = "Processing..."
            if 'reply' not in decision:
                decision['reply'] = "I understand."
            if 'action' not in decision:
                decision['action'] = "NONE"

            return decision

        except json.JSONDecodeError as e:
            print(f"⚠️ JSON parse error: {e}")
            print(f"Raw response: {response.text[:200]}")
            return {
                "thought": "Error parsing response",
                "reply": "I'm having trouble processing that.",
                "action": "NONE"
            }
        except Exception as e:
            print(f"❌ Brain error: {e}")
            return {
                "thought": f"Error: {str(e)}",
                "reply": "I encountered an error.",
                "action": "NONE"
            }

    def quick_decision(self, action_type: str, context: str = "") -> dict:
        """
        BOSTON DYNAMICS GRADE: Instant response without vision (ultra-fast)
        """
        action_map = {
            "wake": ("WAKE_UP", "Roger"),
            "wake up": ("WAKE_UP", "Roger"),
            "hello": ("WAKE_UP", "Ready"),
            "hi": ("WAKE_UP", "Ready"),
            "left": ("LOOK_LEFT", "Scanning left"),
            "look left": ("LOOK_LEFT", "Scanning left"),
            "right": ("LOOK_RIGHT", "Scanning right"),
            "look right": ("LOOK_RIGHT", "Scanning right"),
            "reach": ("REACH_FORWARD", "Extending"),
            "grab": ("REACH_FORWARD", "Extending"),
            "home": ("HOME", "Resting"),
            "rest": ("HOME", "Resting"),
            "sleep": ("HOME", "Resting"),
        }

        action_data = action_map.get(action_type.lower(), ("NONE", "Standby"))
        action, reply = action_data

        return {
            "thought": f"Quick: {action_type}",
            "reply": reply,
            "action": action
        }
