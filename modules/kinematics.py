#!/usr/bin/env python3
"""
Kinematics Module - Inverse/Forward Kinematics for 6DOF Robotic Arm
Adapted from CalHacks2025 SO-ARM100 implementation

This module provides:
- Inverse kinematics: x,y,z coordinates → joint angles
- Forward kinematics: joint angles → x,y,z position
- Coordinate transformations between camera and robot frames
"""

import numpy as np

# ==================== ARM LINK LENGTHS (meters) ====================
# These are SO-ARM100 link lengths from CalHacks repo
# Adjust these for your specific robot arm if different
L1 = 0.0304   # Base to shoulder horizontal offset
L2 = 0.0542   # Shoulder vertical offset
L3 = 0.116    # Upper arm length
L4 = 0.1347   # Forearm length
L5 = 0.155    # Wrist to gripper tip (including gripper)

# Joint angle corrections
BETA = np.deg2rad(14.45)  # Mechanical offset angle
WRIST_ROLL_MULTIPLIER = 1.6028533  # Gear ratio for wrist roll

# ==================== DH PARAMETERS ====================
# Denavit-Hartenberg parameters for forward kinematics
# Convention: [theta_offset, d, a, alpha]
ROBOT_DH_TABLE = [
    [0, L2, L1, np.pi / 2],   # Joint 1: Base rotation
    [0, 0.0, L3, 0.0],         # Joint 2: Shoulder lift
    [0, 0.0, L4, 0.0],         # Joint 3: Elbow flex
    [0, 0.0, 0.0, -np.pi / 2], # Joint 4: Wrist flex
    [0, L5, 0.0, 0.0],         # Joint 5: Wrist roll
    [0, 0.0, 0.0, 0.0],        # Joint 6: Gripper
]


def compute_inverse_kinematics(x, y, z, wrist_angle=np.pi/2, include_gripper=True):
    """
    Compute inverse kinematics for desired end effector position.

    Args:
        x (float): X coordinate in meters (forward from base)
        y (float): Y coordinate in meters (left from base)
        z (float): Z coordinate in meters (up from base)
        wrist_angle (float): Desired wrist approach angle in radians.
                            π/2 = horizontal, 0 = vertical down
        include_gripper (bool): If True, returns 6 joint angles. If False, returns 4.

    Returns:
        np.array: Joint angles in radians [j1, j2, j3, j4, (j5), (j6)]
                 DH convention angles (not mechanical angles!)

    Raises:
        ValueError: If target position is unreachable

    Example:
        >>> angles = compute_inverse_kinematics(0.17, 0.0, 0.15)
        >>> # Returns 6 joint angles for x=170mm forward, z=150mm up
    """

    # Calculate base rotation (joint 1)
    joint_1 = np.arctan2(y, x)

    # Back-calculate wrist position from end effector
    # We need to find where the wrist joint should be
    elbow_z = z - L5 * np.sin(wrist_angle)
    wrist_r = L5 * np.cos(wrist_angle)

    # Project back from end effector to wrist position
    elbow_x = x - wrist_r * np.cos(joint_1)
    elbow_y = y - wrist_r * np.sin(joint_1)

    # Solve 2-link planar IK for shoulder and elbow
    r = np.sqrt(elbow_x**2 + elbow_y**2)
    delta_r = r - L1  # horizontal distance from shoulder
    s = elbow_z - L2  # vertical distance from shoulder

    # Check if target is reachable
    distance_to_target = np.sqrt(delta_r**2 + s**2)
    max_reach = L3 + L4
    min_reach = abs(L3 - L4)

    if distance_to_target > max_reach:
        raise ValueError(f"Target unreachable: distance {distance_to_target:.3f}m > max reach {max_reach:.3f}m")
    if distance_to_target < min_reach:
        raise ValueError(f"Target too close: distance {distance_to_target:.3f}m < min reach {min_reach:.3f}m")

    # Standard 2-link IK solution
    F = (delta_r**2 + s**2 - L3**2 - L4**2) / (2 * L3 * L4)
    F = np.clip(F, -1.0, 1.0)  # Avoid numerical errors

    # Joint 3 (elbow): Choose elbow-up configuration
    joint_3 = np.arctan2(-np.sqrt(1 - F**2), F)

    # Joint 2 (shoulder)
    joint_2 = np.arctan2(s, delta_r) - np.arctan2(L4 * np.sin(joint_3), L3 + L4 * np.cos(joint_3))

    # Joint 4 (wrist flex): Maintain desired wrist angle
    # Constraint: θ2 + θ3 + θ4 = wrist_angle - π/2
    joint_4 = wrist_angle - np.pi/2 - (joint_2 + joint_3)

    if include_gripper:
        # Joints 5 and 6 (wrist roll and gripper)
        joint_5 = 0.0  # Wrist roll (can be controlled separately)
        joint_6 = 0.0  # Gripper (controlled separately)
        return np.array([joint_1, joint_2, joint_3, joint_4, joint_5, joint_6])
    else:
        return np.array([joint_1, joint_2, joint_3, joint_4])


def compute_forward_kinematics(joint_angles):
    """
    Compute end effector position from joint angles using forward kinematics.

    Args:
        joint_angles (np.array): Joint angles in radians (DH convention)
                                Can be 4, 5, or 6 elements

    Returns:
        np.array: End effector position [x, y, z] in meters

    Example:
        >>> angles = np.array([0, 0, 0, 0, 0, 0])
        >>> pos = compute_forward_kinematics(angles)
        >>> print(pos)  # [x, y, z] in meters
    """

    def dh_transform_matrix(theta, d, a, alpha):
        """Compute DH transformation matrix"""
        ct, st = np.cos(theta), np.sin(theta)
        ca, sa = np.cos(alpha), np.sin(alpha)

        return np.array([
            [ct, -st * ca,  st * sa, a * ct],
            [st,  ct * ca, -ct * sa, a * st],
            [0,   sa,       ca,      d     ],
            [0,   0,        0,       1     ]
        ])

    # Build transformation chain
    T_overall = np.eye(4)
    num_joints = len(joint_angles)

    for i in range(min(num_joints, len(ROBOT_DH_TABLE))):
        theta = joint_angles[i] + ROBOT_DH_TABLE[i][0]
        d = ROBOT_DH_TABLE[i][1]
        a = ROBOT_DH_TABLE[i][2]
        alpha = ROBOT_DH_TABLE[i][3]

        T = dh_transform_matrix(theta, d, a, alpha)
        T_overall = T_overall @ T

    # Extract end effector position
    return T_overall[:3, 3]


def dh_to_mechanical_angles(dh_angles):
    """
    Convert DH convention angles to mechanical servo angles.

    Args:
        dh_angles (np.array): Joint angles in DH convention [6 elements]

    Returns:
        np.array: Mechanical angles in radians [6 elements]
    """
    mech = np.zeros_like(dh_angles)

    mech[0] = -dh_angles[0]
    mech[1] = -dh_angles[1] - BETA + np.pi/2
    mech[2] = -dh_angles[2] + BETA - np.pi/2
    mech[3] = -dh_angles[3] - np.pi/2
    mech[4] = dh_angles[4] / WRIST_ROLL_MULTIPLIER * -1.0
    mech[5] = dh_angles[5]  # Gripper

    return mech


def mechanical_to_dh_angles(mech_angles):
    """
    Convert mechanical servo angles to DH convention angles.

    Args:
        mech_angles (np.array): Mechanical angles in radians [6 elements]

    Returns:
        np.array: DH convention angles in radians [6 elements]
    """
    dh = np.zeros_like(mech_angles)

    dh[0] = mech_angles[0] * -1.0
    dh[1] = mech_angles[1] * -1.0 - BETA + np.pi/2
    dh[2] = mech_angles[2] * -1.0 + BETA - np.pi/2
    dh[3] = mech_angles[3] * -1.0 - np.pi/2
    dh[4] = mech_angles[4] * WRIST_ROLL_MULTIPLIER * -1.0
    dh[5] = mech_angles[5]  # Gripper

    return dh


def is_position_reachable(x, y, z):
    """
    Check if a target position is within the robot's workspace.

    Args:
        x, y, z (float): Target coordinates in meters

    Returns:
        bool: True if reachable, False otherwise
    """
    try:
        compute_inverse_kinematics(x, y, z, include_gripper=False)
        return True
    except ValueError:
        return False


def get_workspace_limits():
    """
    Get approximate workspace limits for the robot arm.

    Returns:
        dict: Workspace limits {'x_min', 'x_max', 'y_min', 'y_max', 'z_min', 'z_max'}
    """
    max_reach = L1 + L3 + L4 + L5
    min_reach = max(0, L3 + L4 + L5 - L1)

    return {
        'x_min': 0.0,
        'x_max': max_reach,
        'y_min': -max_reach,
        'y_max': max_reach,
        'z_min': -0.1,  # Can go slightly below base
        'z_max': max_reach,
        'radius_max': max_reach,
        'radius_min': min_reach
    }


def is_close_to_target(current_pos, target_pos, threshold_m=0.01):
    """
    Check if current position is within threshold distance of target.
    (From CalHacks2025 ActuatorLayer - for low-latency control)

    Args:
        current_pos (np.array): Current position [x, y, z] in meters
        target_pos (np.array): Target position [x, y, z] in meters
        threshold_m (float): Distance threshold in meters (default 10mm)

    Returns:
        bool: True if within threshold, False otherwise
    """
    distance = np.linalg.norm(target_pos - current_pos)
    return distance <= threshold_m


def get_instantaneous_controller_target(current_pos, target_pos, linear_speed, dt):
    """
    Compute next target position with speed limiting for safe, smooth movement.
    (From CalHacks2025 ActuatorLayer - CRITICAL for low-latency tracking!)

    This prevents jerky movements and ensures safe speed limits by calculating
    how far the robot can move in one time step at the given speed.

    Args:
        current_pos (np.array): Current position [x, y, z] in meters
        target_pos (np.array): Desired target position [x, y, z] in meters
        linear_speed (float): Maximum speed in m/s (CalHacks uses 0.4 m/s)
        dt (float): Time step in seconds

    Returns:
        np.array: Next safe target position [x, y, z] in meters

    Example:
        >>> current = np.array([0.15, 0.0, 0.1])
        >>> target = np.array([0.25, 0.0, 0.15])
        >>> next_pos = get_instantaneous_controller_target(current, target, 0.4, 0.033)
        >>> # Returns position 0.0132m (13.2mm) closer to target
    """
    direction_vector = target_pos - current_pos
    distance_to_target = np.linalg.norm(direction_vector)

    # Already at target
    # opt: reuse the distance computed above - is_close_to_target() redid the subtraction and norm on every tick
    if distance_to_target <= 0.01:
        return target_pos

    # Calculate safe step size based on speed limit
    direction_unit_vector = direction_vector / distance_to_target
    distance_step = linear_speed * dt

    # If we can reach target in this step, go directly there
    if distance_step >= distance_to_target:
        return target_pos
    else:
        # Move toward target at limited speed
        return current_pos + direction_unit_vector * distance_step


# ==================== TESTING ====================
if __name__ == "__main__":
    print("="*60)
    print("KINEMATICS MODULE TEST")
    print("="*60)

    # Test 1: Forward kinematics
    print("\n1. Forward Kinematics Test")
    print("-" * 40)
    zero_angles = np.zeros(6)
    pos = compute_forward_kinematics(zero_angles)
    print(f"Zero position: x={pos[0]:.3f}, y={pos[1]:.3f}, z={pos[2]:.3f} m")

    # Test 2: Inverse kinematics
    print("\n2. Inverse Kinematics Test")
    print("-" * 40)
    target_x, target_y, target_z = 0.17, 0.0, 0.15
    print(f"Target: x={target_x}, y={target_y}, z={target_z}")

    try:
        angles = compute_inverse_kinematics(target_x, target_y, target_z)
        print(f"IK solution (degrees):")
        for i, angle in enumerate(angles):
            print(f"  Joint {i+1}: {np.rad2deg(angle):.2f}°")

        # Verify with forward kinematics
        fk_pos = compute_forward_kinematics(angles)
        print(f"\nVerification (FK):")
        print(f"  Computed: x={fk_pos[0]:.3f}, y={fk_pos[1]:.3f}, z={fk_pos[2]:.3f}")
        error = np.linalg.norm(fk_pos - np.array([target_x, target_y, target_z]))
        print(f"  Error: {error*1000:.2f} mm")

    except ValueError as e:
        print(f"Error: {e}")

    # Test 3: Workspace limits
    print("\n3. Workspace Limits")
    print("-" * 40)
    limits = get_workspace_limits()
    for key, value in limits.items():
        print(f"  {key}: {value:.3f} m")

    # Test 4: Reachability check
    print("\n4. Reachability Tests")
    print("-" * 40)
    test_points = [
        (0.2, 0.0, 0.1, "Forward center"),
        (0.1, 0.1, 0.1, "Forward left"),
        (0.5, 0.0, 0.1, "Too far"),
        (0.05, 0.0, 0.1, "Too close"),
    ]

    for x, y, z, desc in test_points:
        reachable = is_position_reachable(x, y, z)
        status = "✓ REACHABLE" if reachable else "✗ UNREACHABLE"
        print(f"  ({x:.2f}, {y:.2f}, {z:.2f}) {desc}: {status}")

    print("\n" + "="*60)
    print("TEST COMPLETE")
    print("="*60)
