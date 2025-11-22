#!/usr/bin/env python3
"""
Coordinate Transformation Module
Converts between camera pixel coordinates and robot workspace coordinates

Camera Frame:
  - Origin: Top-left corner of image
  - X: Right (pixels)
  - Y: Down (pixels)
  - Range: (0,0) to (640, 480)

Robot Frame (from CalHacks implementation):
  - Origin: Robot base
  - X: Forward from base (meters)
  - Y: Left from base (meters)
  - Z: Up from base (meters)
  - Coordinate system: Right-hand rule

This module handles the transformation between these frames.
"""

import numpy as np
from typing import Tuple, Optional

class CameraToRobotTransform:
    """
    Transforms camera pixel coordinates to robot workspace coordinates.

    Calibration parameters determine the transformation.
    """

    def __init__(self,
                 camera_width=640,
                 camera_height=480,
                 pixel_to_mm=1.25,  # Based on CalHacks: 145/116 ≈ 1.25
                 camera_height_mm=500,  # Camera mounted ~500mm above robot base
                 camera_offset_x_mm=0,  # Camera offset from robot center
                 camera_offset_y_mm=0):
        """
        Initialize coordinate transformer.

        Args:
            camera_width (int): Camera image width in pixels
            camera_height (int): Camera image height in pixels
            pixel_to_mm (float): Conversion factor from pixels to mm at working height
            camera_height_mm (float): Camera height above robot base in mm
            camera_offset_x_mm (float): Camera X offset from robot base in mm
            camera_offset_y_mm (float): Camera Y offset from robot base in mm
        """
        self.camera_width = camera_width
        self.camera_height = camera_height
        self.pixel_to_mm = pixel_to_mm
        self.camera_height_mm = camera_height_mm
        self.camera_offset_x_mm = camera_offset_x_mm
        self.camera_offset_y_mm = camera_offset_y_mm

        # Camera center in pixels
        self.center_x = camera_width / 2
        self.center_y = camera_height / 2

    def pixel_to_robot_coords(self, pixel_x: int, pixel_y: int,
                               target_height_mm: Optional[float] = None) -> Tuple[float, float, float]:
        """
        Convert camera pixel coordinates to robot workspace coordinates.

        Args:
            pixel_x (int): X coordinate in camera frame (0 = left)
            pixel_y (int): Y coordinate in camera frame (0 = top)
            target_height_mm (float, optional): Target height in mm. If None, uses table height.

        Returns:
            Tuple[float, float, float]: (x, y, z) in robot frame (meters)

        Example:
            >>> transform = CameraToRobotTransform()
            >>> x, y, z = transform.pixel_to_robot_coords(320, 240)  # Center of image
            >>> print(f"Robot coords: ({x:.3f}, {y:.3f}, {z:.3f}) meters")
        """

        # Default target height (table surface)
        if target_height_mm is None:
            target_height_mm = 50  # 50mm above base (typical table height)

        # Convert to camera center-relative coordinates
        dx_pixels = pixel_x - self.center_x  # Right is positive
        dy_pixels = pixel_y - self.center_y  # Down is positive

        # Convert pixels to mm at target height
        # Scale factor adjusts for perspective (closer objects = larger in pixels)
        height_ratio = (self.camera_height_mm - target_height_mm) / self.camera_height_mm
        effective_pixel_to_mm = self.pixel_to_mm / height_ratio if height_ratio > 0 else self.pixel_to_mm

        dx_mm = dx_pixels * effective_pixel_to_mm
        dy_mm = dy_pixels * effective_pixel_to_mm

        # Transform to robot frame
        # Camera Y (down) → Robot X (forward)
        # Camera X (right) → Robot -Y (right is negative Y in robot frame)
        robot_x_mm = dy_mm + self.camera_offset_x_mm
        robot_y_mm = -dx_mm + self.camera_offset_y_mm
        robot_z_mm = target_height_mm

        # Convert mm to meters
        return (robot_x_mm / 1000.0, robot_y_mm / 1000.0, robot_z_mm / 1000.0)

    def robot_to_pixel_coords(self, robot_x: float, robot_y: float, robot_z: float) -> Tuple[int, int]:
        """
        Convert robot workspace coordinates to camera pixel coordinates.

        Args:
            robot_x (float): X in robot frame (meters, forward)
            robot_y (float): Y in robot frame (meters, left)
            robot_z (float): Z in robot frame (meters, up)

        Returns:
            Tuple[int, int]: (pixel_x, pixel_y) in camera frame
        """

        # Convert meters to mm
        robot_x_mm = robot_x * 1000.0
        robot_y_mm = robot_y * 1000.0
        robot_z_mm = robot_z * 1000.0

        # Account for camera offset
        dx_mm = robot_x_mm - self.camera_offset_x_mm
        dy_mm = robot_y_mm - self.camera_offset_y_mm

        # Account for perspective
        height_ratio = (self.camera_height_mm - robot_z_mm) / self.camera_height_mm
        effective_pixel_to_mm = self.pixel_to_mm / height_ratio if height_ratio > 0 else self.pixel_to_mm

        # Transform to camera frame
        # Robot X (forward) → Camera Y (down)
        # Robot -Y (left is negative) → Camera X (right)
        dx_pixels = -dy_mm / effective_pixel_to_mm
        dy_pixels = dx_mm / effective_pixel_to_mm

        # Convert to absolute pixel coordinates
        pixel_x = int(self.center_x + dx_pixels)
        pixel_y = int(self.center_y + dy_pixels)

        # Clamp to image bounds
        pixel_x = max(0, min(self.camera_width - 1, pixel_x))
        pixel_y = max(0, min(self.camera_height - 1, pixel_y))

        return (pixel_x, pixel_y)

    def calibrate_from_points(self, pixel_points, robot_points):
        """
        Calibrate transformation from known point correspondences.

        Args:
            pixel_points: List of (pixel_x, pixel_y) tuples
            robot_points: List of (robot_x, robot_y, robot_z) tuples

        This would use least-squares fitting to find optimal transformation.
        TODO: Implement if needed for precise calibration.
        """
        raise NotImplementedError("Calibration from points not yet implemented")


# ==================== SIMPLE PIXEL TO ANGLES CONVERTER ====================
def pixel_to_angles_simple(pixel_x: int, pixel_y: int,
                           image_width: int, image_height: int,
                           pan_range_deg: float = 90.0,
                           tilt_range_deg: float = 60.0) -> dict:
    """
    Simple conversion from pixel coordinates to robot joint angles.

    This is a simplified version for quick testing without full IK.
    Similar to what's currently in robot_control.py.

    Args:
        pixel_x, pixel_y: Target pixel coordinates
        image_width, image_height: Image dimensions
        pan_range_deg: Pan range in degrees (left to right)
        tilt_range_deg: Tilt range in degrees (up to down)

    Returns:
        dict: Joint angles in degrees
    """

    # Normalize to [-1, 1]
    norm_x = (pixel_x / image_width) * 2 - 1
    norm_y = (pixel_y / image_height) * 2 - 1

    # Map to joint angles
    pan_angle = norm_x * (pan_range_deg / 2)  # Joint 1 (base rotation)
    tilt_angle = -norm_y * (tilt_range_deg / 2)  # Joint 2 (shoulder lift)

    return {
        'j1': pan_angle,
        'j2': tilt_angle,
        'j3': 0.0,
        'j4': 0.0,
        'j5': 0.0,
        'j6': 0.0
    }


# ==================== TESTING ====================
if __name__ == "__main__":
    print("="*60)
    print("COORDINATE TRANSFORMATION TEST")
    print("="*60)

    # Create transformer
    transform = CameraToRobotTransform(
        camera_width=640,
        camera_height=480,
        pixel_to_mm=1.25,
        camera_height_mm=500,
        camera_offset_x_mm=0,
        camera_offset_y_mm=0
    )

    # Test 1: Center of image
    print("\n1. Image Center → Robot Coords")
    print("-" * 40)
    pixel_x, pixel_y = 320, 240
    robot_x, robot_y, robot_z = transform.pixel_to_robot_coords(pixel_x, pixel_y)
    print(f"Pixel: ({pixel_x}, {pixel_y})")
    print(f"Robot: x={robot_x:.3f}, y={robot_y:.3f}, z={robot_z:.3f} m")

    # Test 2: Top-left corner
    print("\n2. Top-Left Corner → Robot Coords")
    print("-" * 40)
    pixel_x, pixel_y = 0, 0
    robot_x, robot_y, robot_z = transform.pixel_to_robot_coords(pixel_x, pixel_y)
    print(f"Pixel: ({pixel_x}, {pixel_y})")
    print(f"Robot: x={robot_x:.3f}, y={robot_y:.3f}, z={robot_z:.3f} m")

    # Test 3: Bottom-right corner
    print("\n3. Bottom-Right Corner → Robot Coords")
    print("-" * 40)
    pixel_x, pixel_y = 639, 479
    robot_x, robot_y, robot_z = transform.pixel_to_robot_coords(pixel_x, pixel_y)
    print(f"Pixel: ({pixel_x}, {pixel_y})")
    print(f"Robot: x={robot_x:.3f}, y={robot_y:.3f}, z={robot_z:.3f} m")

    # Test 4: Roundtrip conversion
    print("\n4. Roundtrip Test (Robot → Pixel → Robot)")
    print("-" * 40)
    original = (0.17, 0.0, 0.05)  # 170mm forward, 50mm high
    print(f"Original robot coords: {original}")

    px, py = transform.robot_to_pixel_coords(*original)
    print(f"  → Pixel: ({px}, {py})")

    rx, ry, rz = transform.pixel_to_robot_coords(px, py, target_height_mm=original[2]*1000)
    print(f"  → Robot: ({rx:.3f}, {ry:.3f}, {rz:.3f})")

    error = np.linalg.norm(np.array(original) - np.array([rx, ry, rz]))
    print(f"  Error: {error*1000:.2f} mm")

    # Test 5: Simple angle conversion
    print("\n5. Simple Pixel → Angles")
    print("-" * 40)
    test_pixels = [(320, 240), (100, 100), (540, 380)]
    for px, py in test_pixels:
        angles = pixel_to_angles_simple(px, py, 640, 480)
        print(f"  Pixel ({px:3d}, {py:3d}) → Pan: {angles['j1']:6.1f}°, Tilt: {angles['j2']:6.1f}°")

    print("\n" + "="*60)
    print("TEST COMPLETE")
    print("="*60)
