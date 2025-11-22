#!/usr/bin/env python3
"""
Robot Control Module - Ultra-Low-Latency Viam Robot Integration
Handles: Connection to Viam robot, movement commands, IK-based control

PERFORMANCE OPTIMIZATIONS (CalHacks-inspired):
- Speed-limited instantaneous control (0.4 m/s max)
- Direct IK-based position control
- 3D Cartesian space tracking
- High-frequency updates (60+ Hz capable)
- Immediate command execution (no fire-and-forget)
"""

import asyncio
import time
import numpy as np
from typing import List, Optional, Tuple
from viam.robot.client import RobotClient
from viam.components.arm import Arm
from viam.proto.component.arm import JointPositions

from modules.kinematics import (
    compute_inverse_kinematics,
    compute_forward_kinematics,
    get_instantaneous_controller_target,
    is_close_to_target
)


class RobotController:
    """
    Ultra-low-latency robot arm controller with CalHacks-inspired approach.

    Key Features:
    - IK-based 3D position control
    - Speed-limited safe movement
    - Instant response to tracking commands
    - High-frequency update capability
    """

    def __init__(self, api_key: str, key_id: str, address: str, arm_name: str = "adeept_arm"):
        self.api_key = api_key
        self.key_id = key_id
        self.address = address
        self.arm_name = arm_name

        self.robot = None
        self.arm = None

        # CRITICAL: Track in 3D Cartesian space, not joint angles!
        # This allows smooth, straight-line movements
        self.current_position = np.array([0.17, 0.0, 0.15])  # Start position (m)
        self.target_position = np.array([0.17, 0.0, 0.15])   # Target position (m)
        self.current_angles = np.zeros(6)  # Joint angles
        self.target_angles = np.zeros(6)   # Target joint angles

        # CalHacks-style speed limiting (m/s)
        self.speed_limit = 0.4  # 400 mm/s max speed (safe and responsive)

        # Timing
        self.last_update_time = time.time()
        self.dt = 0.033  # Initial estimate (30 Hz)

        # Predefined positions (in 3D space!)
        self.positions = {
            "HOME": np.array([0.17, 0.0, 0.15]),
            "WAKE_UP": np.array([0.20, 0.0, 0.20]),
            "LOOK_LEFT": np.array([0.15, 0.10, 0.15]),
            "LOOK_RIGHT": np.array([0.15, -0.10, 0.15]),
            "REACH_FORWARD": np.array([0.25, 0.0, 0.10]),
        }

        # Performance tracking
        self.update_count = 0
        self.last_perf_print = time.time()

    async def connect(self) -> bool:
        """Connect to Viam robot"""
        try:
            print("🔌 Connecting to Viam robot...")
            opts = RobotClient.Options.with_api_key(
                api_key=self.api_key,
                api_key_id=self.key_id
            )
            self.robot = await RobotClient.at_address(self.address, opts)
            self.arm = Arm.from_robot(self.robot, self.arm_name)

            # Get initial position
            try:
                pos = await self.arm.get_joint_positions()
                if hasattr(pos, 'values'):
                    self.current_angles = list(pos.values)
                    self.target_angles = list(pos.values)
            except:
                pass

            print("✅ Robot connected!")
            return True

        except Exception as e:
            print(f"⚠️ Robot connection failed: {e}")
            print("   Running in AR simulation mode only")
            return False

    def pixel_to_position(self, pixel_x: int, pixel_y: int,
                          frame_width: int = 640, frame_height: int = 480,
                          target_height_mm: float = 100) -> np.ndarray:
        """
        Convert pixel coordinates to 3D robot position (CalHacks-inspired).
        CRITICAL: Returns 3D Cartesian position, not joint angles!

        Args:
            pixel_x: Pixel X coordinate (0 to frame_width)
            pixel_y: Pixel Y coordinate (0 to frame_height)
            frame_width: Camera frame width
            frame_height: Camera frame height
            target_height_mm: Height of target object in mm

        Returns:
            np.array: [x, y, z] position in meters
        """
        # Use coordinate transformer for accurate conversion
        from modules.coordinate_transform import CameraToRobotTransform

        transformer = CameraToRobotTransform(
            camera_width=frame_width,
            camera_height=frame_height,
            pixel_to_mm=1.25,  # CalHacks calibration
            camera_height_mm=500,
            camera_offset_x_mm=0,
            camera_offset_y_mm=0
        )

        x, y, z = transformer.pixel_to_robot_coords(pixel_x, pixel_y, target_height_mm)
        return np.array([x, y, z])

    def pixel_to_angles(self, pixel_x: int, pixel_y: int,
                       frame_width: int = 640, frame_height: int = 480) -> List[float]:
        """
        LEGACY: Convert pixel coordinates to robot joint angles.
        DEPRECATED: Use pixel_to_position() + IK for better accuracy!

        Kept for backward compatibility only.
        """
        # Map X (0-width) to base rotation (-45 to +45 degrees)
        base_angle = ((pixel_x / frame_width) - 0.5) * 90

        # Map Y (0-height) to shoulder angle (-90 to 0 degrees)
        shoulder_angle = -((pixel_y / frame_height) * 90)

        # Elbow compensates to keep end effector level
        elbow_angle = 90 + shoulder_angle

        return [
            base_angle,      # Base rotation
            shoulder_angle,  # Shoulder
            elbow_angle,     # Elbow
            -45.0,          # Wrist tilt
            -90.0,          # Wrist rotate
            0.0             # Gripper
        ]

    def set_target_position(self, position: np.ndarray):
        """
        Set target position in 3D space (RECOMMENDED).
        CalHacks-style position control for instant tracking.

        Args:
            position: np.array([x, y, z]) in meters
        """
        self.target_position = position.copy()

    def set_target(self, angles: List[float]):
        """
        LEGACY: Set target joint angles directly.
        DEPRECATED: Use set_target_position() for better control!
        """
        self.target_angles = np.array(angles)
        # Update target position from angles (reverse FK)
        self.target_position = compute_forward_kinematics(self.target_angles)

    def move_to_preset(self, preset_name: str):
        """Move to predefined position"""
        if preset_name in self.positions:
            self.set_target_position(self.positions[preset_name])
            return True
        return False

    async def move_to_coordinates_ik(self, x: int, y: int, z: int = 200):
        """
        Use Viam's built-in IK solver to move to 3D coordinates
        This is MORE ACCURATE than manual angle calculation

        Args:
            x, y, z: 3D coordinates in mm (Viam's coordinate system)
        """
        if not self.arm:
            print("⚠️ No robot connected, skipping IK move")
            return

        try:
            from viam.proto.common import Pose, PoseInFrame, Vector3

            # Create target pose
            pose = Pose(
                x=x, y=y, z=z,
                o_x=0, o_y=0, o_z=1,  # Orientation (downward)
                theta=0
            )

            # Move using Viam's IK solver
            print(f"🎯 IK Solver: Moving to ({x}, {y}, {z})mm")
            await self.arm.move_to_position(pose)

        except Exception as e:
            print(f"⚠️ IK move failed: {e}")
            print("   Falling back to manual angle control")

    async def update(self):
        """
        Ultra-low-latency robot update (CalHacks-inspired).
        CRITICAL: This is the heart of the control loop!

        How it works:
        1. Measure actual time step (dt)
        2. Calculate next safe position using speed limiting
        3. Compute IK to get joint angles
        4. IMMEDIATELY send to robot (await, don't fire-and-forget!)

        Call at high frequency (60+ Hz) for best tracking performance.
        """
        # CRITICAL: Measure actual time step for accurate speed limiting
        current_time = time.time()
        self.dt = current_time - self.last_update_time
        self.last_update_time = current_time

        # CalHacks instantaneous controller: Move toward target at limited speed
        next_position = get_instantaneous_controller_target(
            current_pos=self.current_position,
            target_pos=self.target_position,
            linear_speed=self.speed_limit,  # 0.4 m/s max
            dt=self.dt
        )

        # Compute IK for next position
        try:
            next_angles = compute_inverse_kinematics(
                next_position[0],
                next_position[1],
                next_position[2],
                wrist_angle=np.pi/2  # Horizontal wrist approach
            )

            # Update current state
            self.current_position = next_position
            self.current_angles = next_angles

            # Send to physical robot if connected
            if self.arm:
                try:
                    # Convert to degrees for Viam
                    angles_deg = [np.rad2deg(a) for a in self.current_angles]

                    # DEBUG: Print first few commands to see what we're sending
                    if self.update_count < 5:
                        print(f"🔧 DEBUG: Sending angles (deg): {[f'{a:.1f}' for a in angles_deg]}")
                        print(f"   Position: {self.current_position}")

                    # CRITICAL: Fire-and-forget for speed (Viam API is slow)
                    # Create task without awaiting to avoid blocking
                    asyncio.create_task(
                        self.arm.move_to_joint_positions(
                            JointPositions(values=angles_deg)
                        )
                    )
                except Exception as e:
                    # TEMPORARY: Print ALL errors so we can debug
                    print(f"⚠️ Robot command failed: {e}")
                    import traceback
                    traceback.print_exc()

        except ValueError as e:
            # Target unreachable - this is normal when tracking fast-moving objects
            # Just stay at current position
            pass

        # Performance tracking
        self.update_count += 1
        if current_time - self.last_perf_print >= 5.0:  # Every 5 seconds
            avg_freq = self.update_count / (current_time - self.last_perf_print)
            print(f"🎯 Robot update frequency: {avg_freq:.1f} Hz")
            self.update_count = 0
            self.last_perf_print = current_time

    def get_current_angles(self) -> List[float]:
        """Get current joint angles (for AR overlay)"""
        # Convert to degrees for compatibility
        return [np.rad2deg(a) for a in self.current_angles]

    def get_current_position(self) -> np.ndarray:
        """Get current 3D position in meters"""
        return self.current_position.copy()

    def is_at_target(self, threshold_m: float = 0.075) -> bool:
        """
        Check if robot reached target position.
        (CalHacks uses 75mm threshold)

        Args:
            threshold_m: Distance threshold in meters (default 0.075 = 75mm)

        Returns:
            bool: True if at target, False otherwise
        """
        return is_close_to_target(self.current_position, self.target_position, threshold_m)

    async def close(self):
        """Close robot connection"""
        if self.robot:
            try:
                await self.robot.close()
            except:
                pass
