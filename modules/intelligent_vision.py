#!/usr/bin/env python3

import cv2
import numpy as np
from typing import List, Dict, Optional, Tuple
from dataclasses import dataclass
from ultralytics import YOLO
import threading


@dataclass
class DetectedObject:
    class_name: str
    confidence: float
    bbox: Tuple[int, int, int, int]
    center: Tuple[int, int]
    distance_estimate: float = 0.0


class IntelligentVision:

    def __init__(self, frame_width=640, frame_height=480):
        self.frame_width = frame_width
        self.frame_height = frame_height

        self.camera = None
        self.latest_frame = None
        self.frame_lock = threading.Lock()
        self.running = False
        self.capture_thread = None

        print("Loading YOLOv8...")
        self.yolo = YOLO('yolov8n.pt', verbose=False)
        self.yolo.overrides['verbose'] = False
        print("YOLO loaded!")

        self.detected_objects: List[DetectedObject] = []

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

    def get_latest_frame(self) -> Optional[np.ndarray]:
        with self.frame_lock:
            if self.latest_frame is not None:
                return self.latest_frame
            return None

    def detect_objects(self, frame: np.ndarray, confidence_threshold=0.5) -> List[DetectedObject]:
        small = cv2.resize(frame, (256, 256), interpolation=cv2.INTER_NEAREST)
        results = self.yolo(small, verbose=False, conf=confidence_threshold, device='cpu', half=False, imgsz=256, max_det=8, agnostic_nms=True)

        detected = []
        scale_x = self.frame_width / 256
        scale_y = self.frame_height / 256

        for result in results:
            boxes = result.boxes
            for box in boxes:
                x1, y1, x2, y2 = box.xyxy[0].cpu().numpy()
                x = int(x1 * scale_x)
                y = int(y1 * scale_y)
                w = int((x2 - x1) * scale_x)
                h = int((y2 - y1) * scale_y)

                center_x = int(x + w/2)
                center_y = int(y + h/2)

                cls = int(box.cls[0])
                conf = float(box.conf[0])
                class_name = self.yolo.names[cls]

                distance_est = 1000.0 / (w * h) if (w * h) > 0 else 0.0

                detected.append(DetectedObject(
                    class_name=class_name,
                    confidence=conf,
                    bbox=(x, y, w, h),
                    center=(center_x, center_y),
                    distance_estimate=distance_est
                ))

        self.detected_objects = detected
        return detected

    def draw_detections(self, frame: np.ndarray, objects: List[DetectedObject]) -> np.ndarray:
        for obj in objects:
            x, y, w, h = obj.bbox
            cx, cy = obj.center

            color = self._get_color_for_class(obj.class_name)

            cv2.rectangle(frame, (x, y), (x+w, y+h), color, 2)
            cv2.circle(frame, (cx, cy), 3, color, -1)

            label = f"{obj.class_name}"
            cv2.putText(frame, label, (x, y-5),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.4, color, 1)

        return frame

    # opt: color table built once on the class - was rebuilt for every box on every displayed frame
    _CLASS_COLORS = {
        'person': (0, 255, 0),
        'cup': (255, 0, 0),
        'bottle': (0, 255, 255),
        'cell phone': (255, 0, 255),
        'book': (0, 165, 255),
        'laptop': (255, 255, 0),
    }

    def _get_color_for_class(self, class_name: str) -> Tuple[int, int, int]:
        return self._CLASS_COLORS.get(class_name, (0, 0, 255))

    def get_scene_description(self) -> str:
        if not self.detected_objects:
            return "No objects detected"

        class_counts = {}
        for obj in self.detected_objects:
            class_counts[obj.class_name] = class_counts.get(obj.class_name, 0) + 1

        items = [f"{count} {name}{'s' if count > 1 else ''}"
                for name, count in class_counts.items()]

        return "I can see: " + ", ".join(items)

    def draw_ar_overlay(self, frame: np.ndarray, robot_angles: List[float],
                       target_object: Optional[DetectedObject] = None) -> np.ndarray:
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

        if target_object:
            tx, ty = target_object.center
            cv2.line(frame, (end_x, end_y), (tx, ty), (0, 255, 0), 2)
            cv2.drawMarker(frame, (tx, ty), (0, 255, 0), cv2.MARKER_CROSS, 15, 2)

        return frame

    def release(self):
        self.running = False
        if self.capture_thread:
            self.capture_thread.join(timeout=1.0)
        if self.camera:
            self.camera.release()
        cv2.destroyAllWindows()
