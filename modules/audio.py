#!/usr/bin/env python3
"""
Audio Module - Speech Input & Output
Handles: Speech recognition (mic input) and TTS output (Fish Audio)
"""

import asyncio
import os
import tempfile
import subprocess
import threading
import queue
import time
from typing import Optional
import httpx
import speech_recognition as sr


class AudioSystem:
    """Unified audio system for voice input and output"""

    def __init__(self, fish_audio_key: str, fish_audio_ref: str):
        self.fish_audio_key = fish_audio_key
        self.fish_audio_ref = fish_audio_ref
        self.fish_audio_endpoint = "https://api.fish.audio/v1/tts"

        self.recognizer = sr.Recognizer()
        self.microphone = sr.Microphone()

        self.listening = False
        self.paused = False
        self.pause_lock = threading.Lock()  # CRITICAL FIX: Thread-safe pause control
        self.speech_queue = queue.Queue()
        self.listener_thread = None

        # CRITICAL FIX: Error tracking for exponential backoff
        self.consecutive_errors = 0
        self.last_error_time = 0
        self.error_backoff_time = 0

        self.http_client = httpx.AsyncClient(timeout=30.0)

        # OPTIMIZATION: Tune recognizer for faster, more accurate recognition
        print("🎤 Calibrating microphone for ambient noise...")
        with self.microphone as source:
            self.recognizer.adjust_for_ambient_noise(source, duration=1)
            # Balanced energy threshold - not too sensitive, not too high
            self.recognizer.energy_threshold = max(self.recognizer.energy_threshold, 300)
            self.recognizer.dynamic_energy_threshold = True
            self.recognizer.dynamic_energy_adjustment_damping = 0.15
            self.recognizer.dynamic_energy_ratio = 1.5
            # CRITICAL FIX: Increased pause threshold for better phrase detection
            self.recognizer.pause_threshold = 1.0  # Longer pause for complete phrases
        print(f"✅ Microphone ready! (threshold: {self.recognizer.energy_threshold})")

    def start_listening(self):
        """Start background listening for voice commands"""
        if self.listening:
            return

        self.listening = True
        self.listener_thread = threading.Thread(target=self._listen_loop, daemon=True)
        self.listener_thread.start()
        print("🎤 Listening for voice commands... (speak anytime)")

    def stop_listening(self):
        """Stop background listening"""
        self.listening = False
        if self.listener_thread:
            self.listener_thread.join(timeout=2)

    def _listen_loop(self):
        while self.listening:
            # CRITICAL FIX: Thread-safe pause check
            with self.pause_lock:
                if self.paused:
                    time.sleep(0.1)
                    continue

            # CRITICAL FIX: Exponential backoff after repeated errors
            if self.error_backoff_time > 0:
                current_time = time.time()
                if current_time - self.last_error_time < self.error_backoff_time:
                    time.sleep(0.5)
                    continue
                else:
                    # Reset backoff after cooldown
                    self.error_backoff_time = 0
                    self.consecutive_errors = 0

            try:
                with self.microphone as source:
                    # CRITICAL FIX: Increased timeouts for better reliability
                    # timeout=2: Wait up to 2 seconds for speech to start
                    # phrase_time_limit=5: Allow up to 5 seconds for complete phrases
                    audio = self.recognizer.listen(source, timeout=2, phrase_time_limit=5)

                # CRITICAL FIX: Thread-safe pause check before processing
                with self.pause_lock:
                    if self.paused:
                        continue

                try:
                    # CRITICAL FIX: Increased timeout for Google API
                    import concurrent.futures
                    with concurrent.futures.ThreadPoolExecutor() as executor:
                        future = executor.submit(self.recognizer.recognize_google, audio)
                        try:
                            # CRITICAL FIX: 8 second timeout (up from 3) for more reliable recognition
                            text = future.result(timeout=8.0)
                            if text.strip():
                                self.speech_queue.put(text)
                                print(f"\n🎤 Heard: \"{text}\"")
                                # Reset error count on success
                                self.consecutive_errors = 0
                                self.error_backoff_time = 0
                        except concurrent.futures.TimeoutError:
                            # CRITICAL FIX: Reduce console spam, add exponential backoff
                            self.consecutive_errors += 1
                            self.last_error_time = time.time()

                            # Only print warning every 5th timeout to reduce spam
                            if self.consecutive_errors % 5 == 0:
                                print(f"⚠️ Speech recognition timeout ({self.consecutive_errors} consecutive)")

                            # Exponential backoff: 2^n seconds, max 8 seconds
                            self.error_backoff_time = min(2 ** (self.consecutive_errors - 1), 8)

                except sr.UnknownValueError:
                    # Speech was unintelligible - this is normal, don't count as error
                    pass
                except sr.RequestError as e:
                    # Network/API error - count as error
                    self.consecutive_errors += 1
                    self.last_error_time = time.time()
                    print(f"⚠️ Speech recognition API error: {e}")
                    self.error_backoff_time = min(2 ** (self.consecutive_errors - 1), 8)

            except sr.WaitTimeoutError:
                # No speech detected - this is normal, don't spam console
                pass
            except Exception as e:
                if self.listening:
                    self.consecutive_errors += 1
                    self.last_error_time = time.time()
                    print(f"⚠️ Listening error: {e}")
                    self.error_backoff_time = min(2 ** (self.consecutive_errors - 1), 8)

    def get_speech_command(self, timeout: float = 0.1) -> Optional[str]:
        """Get speech command from queue (non-blocking)"""
        try:
            return self.speech_queue.get(timeout=timeout)
        except queue.Empty:
            return None

    async def speak(self, text: str) -> bool:
        """
        Generate speech using Fish Audio TTS and play it
        Returns True if successful, False otherwise

        CRITICAL: Pauses microphone during playback to prevent feedback loop
        """
        if not text:
            return False

        print(f"🔊 Baymax: {text}")

        # If no API key, just print
        if self.fish_audio_key == 'YOUR_FISH_AUDIO_KEY_HERE':
            return True

        # CRITICAL FIX: Thread-safe pause microphone to prevent audio feedback loop
        with self.pause_lock:
            self.paused = True

        try:
            response = await self.http_client.post(
                self.fish_audio_endpoint,
                headers={
                    "Authorization": f"Bearer {self.fish_audio_key}",
                    "Content-Type": "application/json"
                },
                json={
                    "text": text,
                    "format": "mp3",
                    "reference_id": self.fish_audio_ref
                }
            )

            if response.status_code != 200:
                print(f"⚠️ TTS failed with status {response.status_code}")
                return False

            # Save to temp file
            with tempfile.NamedTemporaryFile(suffix='.mp3', delete=False) as tmp:
                tmp.write(response.content)
                tmp_path = tmp.name

            # CRITICAL FIX: Use async subprocess to avoid blocking
            # Play audio (macOS: afplay, Linux: mpg123)
            try:
                process = await asyncio.create_subprocess_exec(
                    'afplay', tmp_path,
                    stdout=asyncio.subprocess.DEVNULL,
                    stderr=asyncio.subprocess.DEVNULL
                )
                await process.wait()
            except FileNotFoundError:
                try:
                    process = await asyncio.create_subprocess_exec(
                        'mpg123', tmp_path,
                        stdout=asyncio.subprocess.DEVNULL,
                        stderr=asyncio.subprocess.DEVNULL
                    )
                    await process.wait()
                except FileNotFoundError:
                    print("⚠️ No audio player found (install afplay or mpg123)")
                    return False
            finally:
                # Clean up
                if os.path.exists(tmp_path):
                    os.unlink(tmp_path)

                # CRITICAL FIX: Add delay before resuming to prevent echo
                await asyncio.sleep(0.5)

            return True

        except Exception as e:
            print(f"⚠️ TTS error: {e}")
            return False
        finally:
            # CRITICAL FIX: Thread-safe resume microphone after speaking
            with self.pause_lock:
                self.paused = False

    async def close(self):
        """Cleanup resources"""
        self.stop_listening()
        await self.http_client.aclose()
