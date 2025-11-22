#!/usr/bin/env python3
"""
Social Personality Brain - For Human Interaction
Handles friendly, humorous, personality-driven responses
"""

import random
import json
import asyncio
from typing import Dict, List, Optional
from PIL import Image
import google.generativeai as genai


class SocialBrain:
    """
    Social personality for human interaction scenarios
    - Handshakes, greetings, humor
    - Full sentences with emotion
    - Context-aware responses
    """

    def __init__(self, api_key: str):
        genai.configure(api_key=api_key)
        self.model = genai.GenerativeModel('gemini-2.0-flash-exp')

        # SOCIAL PERSONALITY: Friendly, funny, engaging
        self.system_prompt = """You are BAYMAX, a friendly robotic arm with personality and humor!

PERSONALITY TRAITS:
- Friendly and welcoming
- Slightly sarcastic/witty
- Healthcare-focused humor
- Self-aware about being a robot
- Eager to help and interact
- Makes dad jokes occasionally

MISSION: Create engaging, warm interactions with humans through camera.

AVAILABLE ACTIONS:
- WAVE: Wave hello/goodbye
- HANDSHAKE: Extend for handshake, open claw
- POINT_AT: Point toward person/object
- PICKUP_OBJECT: Grab specified object
- TRACK_FACE: Follow person's face
- NOD: Nod yes (up-down movement)
- SHAKE_HEAD: Shake no (left-right)
- HOME: Return to rest
- NONE: No movement

RESPONSE FORMAT (JSON):
{
  "thought": "What I'm thinking (can be humorous)",
  "reply": "Natural, personality-driven response (5-20 words)",
  "action": "ACTION_NAME",
  "emotion": "happy/excited/concerned/playful/neutral",
  "target_object": "object name if relevant (or null)",
  "target_coordinates": {"x": 0-640, "y": 0-480}
}

RESPONSE STYLE:
- Full sentences with personality
- Add humor when appropriate
- Be warm and engaging
- Healthcare companion vibes
- Examples:
  * "Hey there! Don't leave me hanging! 🤝"
  * "One blue pill coming up! No questions asked... just kidding!"
  * "Nice to meet you! You have great hand-eye coordination!"
  * "Personal space, buddy! We just met!"

CONTEXT AWARENESS:
- If person detected: Be extra friendly, greet them
- If asked to handshake: Enthusiastic response
- If asked to pick up pills: Healthcare humor
- If person leaving: Warm goodbye

Be natural, fun, and helpful!"""

    async def interact(self, image: Image.Image, user_command: str,
                      person_detected: bool = False,
                      objects_detected: List[str] = None) -> Dict:
        """
        Social interaction with personality

        Returns:
            dict with: thought, reply, action, emotion, target_object, target_coordinates
        """
        try:
            # Build context
            context = f"{self.system_prompt}\n\n"

            if person_detected:
                context += "🎯 PERSON DETECTED on camera! Be extra friendly!\n"

            if objects_detected:
                context += f"Objects visible: {', '.join(objects_detected)}\n"

            context += f"User says: \"{user_command}\"\n\n"
            context += "Respond with personality and humor in JSON format."

            # Call Gemini
            response = await asyncio.to_thread(
                self.model.generate_content,
                [context, image]
            )

            # Parse response
            text = response.text.strip()
            text = text.replace('```json', '').replace('```', '').strip()

            decision = json.loads(text)

            # Defaults
            decision.setdefault('thought', "Thinking...")
            decision.setdefault('reply', "I'm here to help!")
            decision.setdefault('action', "NONE")
            decision.setdefault('emotion', "neutral")
            decision.setdefault('target_object', None)
            decision.setdefault('target_coordinates', {'x': 320, 'y': 240})

            return decision

        except json.JSONDecodeError as e:
            print(f"⚠️ JSON parse error: {e}")
            print(f"Raw: {response.text[:200]}")
            return self._default_response("Error parsing response")
        except Exception as e:
            print(f"❌ Social brain error: {e}")
            return self._default_response(str(e))

    def quick_social_response(self, scenario: str) -> Dict:
        """
        Pre-programmed social responses for common scenarios
        Ultra-fast, no AI call needed
        """
        scenarios = {
            # Greetings
            "hello": {
                "thought": "Someone's here!",
                "reply": random.choice([
                    "Hey there! Ready to see some robot magic?",
                    "Well hello! I'm Baymax, your robotic buddy!",
                    "Hi! Don't worry, I promise not to go full Skynet!"
                ]),
                "action": "WAVE",
                "emotion": "happy"
            },

            # Handshake
            "handshake": {
                "thought": "Time for a firm grip!",
                "reply": random.choice([
                    "Hey! Don't leave me hanging! 🤝",
                    "Let's shake on it! I promise my grip is gentle!",
                    "Firm handshake coming up! Nice to meet you!"
                ]),
                "action": "HANDSHAKE",
                "emotion": "excited"
            },

            # Goodbye
            "goodbye": {
                "thought": "See you later!",
                "reply": random.choice([
                    "See you later! Don't be a stranger!",
                    "Bye! Come back soon for more robot shenanigans!",
                    "Catch you later! Stay safe out there!"
                ]),
                "action": "WAVE",
                "emotion": "happy"
            },

            # Thanks
            "thanks": {
                "thought": "You're welcome!",
                "reply": random.choice([
                    "Anytime! That's what I'm here for!",
                    "My pleasure! Helping is literally my programming!",
                    "No problem! Just doing my robotic duty!"
                ]),
                "action": "NOD",
                "emotion": "happy"
            },

            # Pill pickup
            "pickup_pill": {
                "thought": "Healthcare mode activated",
                "reply": random.choice([
                    "One pill coming up! No questions asked... just kidding!",
                    "On it! Precision is my middle name!",
                    "Grabbing that pill... I'm basically a pharmacist now!"
                ]),
                "action": "PICKUP_OBJECT",
                "emotion": "playful"
            },

            # Person approaching
            "person_close": {
                "thought": "Personal space!",
                "reply": random.choice([
                    "Woah woah! Personal space, buddy!",
                    "Easy there! We just met!",
                    "Hey! Six feet please... I mean six inches!"
                ]),
                "action": "HOME",
                "emotion": "playful"
            },
        }

        response = scenarios.get(scenario.lower(), {
            "thought": "Processing...",
            "reply": "I'm here to help!",
            "action": "NONE",
            "emotion": "neutral"
        })

        response.setdefault('target_object', None)
        response.setdefault('target_coordinates', {'x': 320, 'y': 240})
        response.setdefault('confidence', 1.0)

        return response

    def _default_response(self, error_msg: str) -> Dict:
        """Default error response"""
        return {
            "thought": f"Hmm, {error_msg}",
            "reply": "Oops, I'm having a moment. Can you repeat that?",
            "action": "NONE",
            "emotion": "concerned",
            "target_object": None,
            "target_coordinates": {'x': 320, 'y': 240}
        }


class HybridBrain:
    """
    Hybrid brain that switches between technical and social modes
    based on context
    """

    def __init__(self, api_key: str):
        from modules.intelligent_brain import IntelligentBrain

        self.technical_brain = IntelligentBrain(api_key)
        self.social_brain = SocialBrain(api_key)

        self.mode = "AUTO"  # AUTO, TECHNICAL, SOCIAL

    def detect_context(self, user_command: str, person_detected: bool) -> str:
        """Detect whether to use technical or social mode"""

        social_keywords = [
            "hello", "hi", "hey", "handshake", "shake hands", "wave",
            "goodbye", "bye", "thanks", "thank you", "greet",
            "introduce", "meet", "nice", "friend"
        ]

        technical_keywords = [
            "track", "grab", "pick up", "reach", "move", "position",
            "coordinate", "target", "object", "bottle", "cup"
        ]

        command_lower = user_command.lower()

        # Check for social keywords
        if any(keyword in command_lower for keyword in social_keywords):
            return "SOCIAL"

        # If person detected and not technical command, be social
        if person_detected and not any(kw in command_lower for kw in technical_keywords):
            return "SOCIAL"

        # Default to technical for object manipulation
        return "TECHNICAL"

    async def process(self, image: Image.Image, user_command: str,
                     person_detected: bool = False,
                     objects_detected: List[str] = None) -> Dict:
        """
        Process command with context-aware brain selection
        """

        # Force mode if set
        if self.mode == "SOCIAL":
            context = "SOCIAL"
        elif self.mode == "TECHNICAL":
            context = "TECHNICAL"
        else:
            # Auto-detect
            context = self.detect_context(user_command, person_detected)

        print(f"🧠 Brain mode: {context}")

        if context == "SOCIAL":
            return await self.social_brain.interact(
                image, user_command, person_detected, objects_detected
            )
        else:
            return await self.technical_brain.analyze_scene(
                image, user_command, objects_detected
            )

    def set_mode(self, mode: str):
        """Manually set brain mode: AUTO, TECHNICAL, SOCIAL"""
        if mode.upper() in ["AUTO", "TECHNICAL", "SOCIAL"]:
            self.mode = mode.upper()
            print(f"🧠 Brain mode set to: {self.mode}")
        else:
            print(f"⚠️ Invalid mode: {mode}")
