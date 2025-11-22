#!/usr/bin/env python3
"""
Intelligent Brain Module - Gemini-Powered Scene Understanding
Uses Gemini 2.0 Flash for intelligent spatial reasoning and decision making
"""

import asyncio
import json
from typing import Optional, Dict, List, Tuple
from PIL import Image
import google.generativeai as genai


class IntelligentBrain:
    """
    Production-grade AI brain using Gemini 2.0 Flash
    Provides intelligent scene understanding and spatial reasoning
    """

    def __init__(self, api_key: str):
        genai.configure(api_key=api_key)
        self.model = genai.GenerativeModel('gemini-2.0-flash-exp')

        # BOSTON DYNAMICS GRADE: Ultra-fast, minimal, abrupt responses
        self.system_prompt = """You are VERONICA, a Boston Dynamics-grade precision robotics system.

MISSION: Analyze scene, identify targets, provide coordinates. FAST. PRECISE. MINIMAL.

AVAILABLE ACTIONS:
- WAKE_UP: Greeting position
- TRACK_OBJECT: Point at target (needs coords)
- REACH_OBJECT: Reach for target (needs coords)
- LOOK_LEFT/LOOK_RIGHT: Directional scan
- HOME: Rest position
- NONE: No movement

RESPONSE FORMAT (JSON ONLY - NO MARKDOWN):
{
  "thought": "Brief 3-5 word observation",
  "objects_detected": ["item1", "item2"],
  "target_object": "item_name or null",
  "target_coordinates": {"x": 0-640, "y": 0-480},
  "confidence": 0.0-1.0,
  "reply": "ULTRA-SHORT robotic response (1-4 words max)",
  "action": "ACTION_NAME"
}

RESPONSE STYLE RULES (CRITICAL):
- Reply must be 1-4 words MAXIMUM
- Use military-style responses: "Roger", "Affirmative", "Tracking", "Negative", "Target acquired"
- NO conversational language
- NO questions
- NO explanations
- ABRUPT and DIRECT
- Examples: "Roger", "Tracking cup", "Target locked", "Scanning", "Affirmative", "Object found"

COORDINATE RULES:
- Image: 640x480 pixels, (0,0) = top-left
- Provide CENTER coordinates only
- Confidence < 0.4 = don't attempt grab
- If unsure: reply "Target unclear", confidence 0.0

SPEED IS CRITICAL. Be fast, precise, minimal."""

    async def analyze_scene(self, image: Image.Image, user_command: str,
                           detected_objects: List[str] = None) -> Dict:
        """
        Analyze scene with Gemini and get intelligent decision

        Args:
            image: PIL Image of current scene
            user_command: User's voice/text command
            detected_objects: List of objects detected by YOLO (optional context)

        Returns:
            dict with: thought, objects_detected, target_object, target_coordinates,
                      confidence, reply, action
        """
        try:
            # Build context with detected objects if available
            context = f"{self.system_prompt}\n\n"

            if detected_objects:
                context += f"YOLO detected these objects: {', '.join(detected_objects)}\n"

            context += f"User says: \"{user_command}\"\n\n"
            context += "Analyze the image carefully and respond in JSON format with precise coordinates."

            # Call Gemini with image + text
            response = await asyncio.to_thread(
                self.model.generate_content,
                [context, image]
            )

            # Parse JSON response
            text = response.text.strip()
            text = text.replace('```json', '').replace('```', '').strip()

            decision = json.loads(text)

            # Validate and set defaults
            decision.setdefault('thought', "Processing...")
            decision.setdefault('objects_detected', [])
            decision.setdefault('target_object', None)
            decision.setdefault('target_coordinates', {'x': 320, 'y': 240})
            decision.setdefault('confidence', 0.0)
            decision.setdefault('reply', "I understand.")
            decision.setdefault('action', "NONE")

            return decision

        except json.JSONDecodeError as e:
            print(f"⚠️ JSON parse error: {e}")
            print(f"Raw response: {response.text[:300]}")
            return self._error_response("Error parsing AI response")
        except Exception as e:
            print(f"❌ Brain error: {e}")
            return self._error_response(str(e))

    async def identify_object_coordinates(self, image: Image.Image,
                                         object_name: str) -> Optional[Tuple[int, int, float]]:
        """
        Ask Gemini to identify pixel coordinates of a specific object

        Returns:
            (x, y, confidence) or None if object not found
        """
        try:
            prompt = f"""Look at this image and find the {object_name}.

Respond in JSON:
{{
  "found": true/false,
  "x": pixel_x (0-640),
  "y": pixel_y (0-480),
  "confidence": 0.0-1.0
}}

Provide the CENTER coordinates of the {object_name}. Be precise."""

            response = await asyncio.to_thread(
                self.model.generate_content,
                [prompt, image]
            )

            text = response.text.strip().replace('```json', '').replace('```', '').strip()
            result = json.loads(text)

            if result.get('found'):
                return (result['x'], result['y'], result['confidence'])
            return None

        except Exception as e:
            print(f"⚠️ Object identification error: {e}")
            return None

    def _error_response(self, error_msg: str) -> Dict:
        """Return error response"""
        return {
            "thought": f"Error: {error_msg}",
            "objects_detected": [],
            "target_object": None,
            "target_coordinates": {'x': 320, 'y': 240},
            "confidence": 0.0,
            "reply": "I'm having trouble processing that.",
            "action": "NONE"
        }
