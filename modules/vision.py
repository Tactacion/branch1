#!/usr/bin/env python3

import cv2
import numpy as np
import mediapipe as mp
from typing import Optional, Tuple, List
from dataclasses import dataclass
import threading


@dataclass
class Detection:
    label: str
    x: int
    y: int
    width: int
    height: int
    confidence: float


class VisionSystem:

    def __init__(self, frame_width=640, frame_height=480):
        self.frame_width = frame_width
        self.frame_height = frame_height

        self.mp_face = mp.solutions.face_detection
        self.face_detection = self.mp_face.FaceDetection(
            min_detection_confidence=0.4,
            model_selection=0
        )

        self.target_color_lower = np.array([100, 150, 50])
        self.target_color_upper = np.array([130, 255, 255])

        self.camera = None
        self.latest_frame = None
        self.frame_lock = threading.Lock()
        self.capture_thread = None
        self.running = False

    def init_camera(self, camera_index=0):
        self.camera = cv2.VideoCapture(camera_index)
        self.camera.set(cv2.CAP_PROP_FRAME_WIDTH, self.frame_width)
        self.camera.set(cv2.CAP_PROP_FRAME_HEIGHT, self.frame_height)
        self.camera.set(cv2.CAP_PROP_FPS, 30)
        self.camera.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        self.camera.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc('M','J','P','G'))

        if not self.camera.isOpened():
            raise RuntimeError("Failed to open camera!")

        self._start_capture_thread()
        return True

    def _start_capture_thread(self):
        self.running = True
        def capture_loop():
            while self.running and self.camera and self.camera.isOpened():
                ret, frame = self.camera.read()
                if ret:
                    with self.frame_lock:
                        self.latest_frame = frame

        self.capture_thread = threading.Thread(target=capture_loop, daemon=True)
        self.capture_thread.start()

    def capture_frame(self):
        with self.frame_lock:
            return self.latest_frame if self.latest_frame is not None else None

    def detect_friend(self, frame: np.ndarray) -> Optional[Detection]:
        small = cv2.resize(frame, (320, 240))
        rgb_frame = cv2.cvtColor(small, cv2.COLOR_BGR2RGB)
        results = self.face_detection.process(rgb_frame)

        if results.detections:
            detection = results.detections[0]
            bbox = detection.location_data.relative_bounding_box

            x = int(bbox.xmin * self.frame_width)
            y = int(bbox.ymin * self.frame_height)
            width = int(bbox.width * self.frame_width)
            height = int(bbox.height * self.frame_height)

            return Detection(
                label="FRIEND",
                x=x,
                y=y,
                width=width,
                height=height,
                confidence=detection.score[0]
            )
        return None

    def detect_target(self, frame: np.ndarray) -> Optional[Detection]:
        small = cv2.resize(frame, (320, 240))
        hsv = cv2.cvtColor(small, cv2.COLOR_BGR2HSV)
        mask = cv2.inRange(hsv, self.target_color_lower, self.target_color_upper)

        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel, iterations=1)
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel, iterations=1)

        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

        if contours:
            largest = max(contours, key=cv2.contourArea)
            area = cv2.contourArea(largest)

            if area > 200:
                x, y, w, h = cv2.boundingRect(largest)
                x = int(x * 2)
                y = int(y * 2)
                w = int(w * 2)
                h = int(h * 2)
                return Detection(
                    label="TARGET",
                    x=x,
                    y=y,
                    width=w,
                    height=h,
                    confidence=min(area / 5000, 1.0)
                )
        return None

    def draw_ar_overlay(self, frame: np.ndarray, robot_angles: List[float],
                       friend: Optional[Detection], target: Optional[Detection]) -> np.ndarray:
        if friend:
            cv2.rectangle(frame,
                         (friend.x, friend.y),
                         (friend.x + friend.width, friend.y + friend.height),
                         (0, 255, 0), 2)
            cv2.putText(frame, f"FRIEND",
                       (friend.x, friend.y - 10),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 0), 2)

        if target:
            cv2.rectangle(frame,
                         (target.x, target.y),
                         (target.x + target.width, target.y + target.height),
                         (0, 0, 255), 2)
            cv2.putText(frame, f"TARGET",
                       (target.x, target.y - 10),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 255), 2)

        self._draw_virtual_arm(frame, robot_angles, target)

        return frame

    def _draw_virtual_arm(self, frame: np.ndarray, robot_angles: List[float],
                         target: Optional[Detection]):
        h, w = frame.shape[:2]

        base_x = w // 2
        base_y = h - 50

        base_angle = robot_angles[0] if robot_angles else 0
        shoulder_angle = robot_angles[1] if len(robot_angles) > 1 else -45
        elbow_angle = robot_angles[2] if len(robot_angles) > 2 else 90

        link1_len = 120
        link2_len = 100
        link3_len = 80

        angle1_rad = np.radians(base_angle + 90)
        angle2_rad = np.radians(base_angle + shoulder_angle + 90)
        angle3_rad = np.radians(base_angle + shoulder_angle + elbow_angle + 90)

        j1_x = int(base_x + link1_len * np.cos(angle1_rad))
        j1_y = int(base_y - link1_len * np.sin(angle1_rad))

        j2_x = int(j1_x + link2_len * np.cos(angle2_rad))
        j2_y = int(j1_y - link2_len * np.sin(angle2_rad))

        end_x = int(j2_x + link3_len * np.cos(angle3_rad))
        end_y = int(j2_y - link3_len * np.sin(angle3_rad))

        cv2.line(frame, (base_x, base_y), (j1_x, j1_y), (0, 0, 255), 4)
        cv2.line(frame, (j1_x, j1_y), (j2_x, j2_y), (0, 0, 255), 3)
        cv2.line(frame, (j2_x, j2_y), (end_x, end_y), (0, 0, 255), 3)

        cv2.circle(frame, (base_x, base_y), 6, (0, 255, 255), -1)
        cv2.circle(frame, (j1_x, j1_y), 5, (0, 255, 255), -1)
        cv2.circle(frame, (j2_x, j2_y), 5, (0, 255, 255), -1)
        cv2.circle(frame, (end_x, end_y), 4, (255, 0, 255), -1)

        if target:
            target_x = target.x + target.width // 2
            target_y = target.y + target.height // 2
            cv2.line(frame, (end_x, end_y), (target_x, target_y),
                    (0, 255, 0), 2)
            cv2.drawMarker(frame, (target_x, target_y),
                          (0, 255, 0), cv2.MARKER_CROSS, 15, 2)

    def release(self):
        self.running = False
        if self.capture_thread:
            self.capture_thread.join(timeout=1.0)
        if self.camera:
            self.camera.release()
        cv2.destroyAllWindows()
