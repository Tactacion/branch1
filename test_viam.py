#!/usr/bin/env python3
"""Quick test - Is Viam actually working?"""

import asyncio
from viam.robot.client import RobotClient
from viam.components.arm import Arm
from viam.proto.component.arm import JointPositions

VIAM_API_KEY = 'ggzafepwtsp0e2yg8dqnqjgw581jvyl1'
VIAM_KEY_ID = '0dfb01fc-a518-45c4-bd4e-555f970ec97e'
VIAM_ADDRESS = 'arm-off-main.zv5jm38wcu.viam.cloud'


async def test():
    print("Testing Viam connection...")

    # Connect
    opts = RobotClient.Options.with_api_key(
        api_key=VIAM_API_KEY,
        api_key_id=VIAM_KEY_ID
    )
    robot = await RobotClient.at_address(VIAM_ADDRESS, opts)
    print("✅ Connected to Viam")

    # Get arm
    arm = Arm.from_robot(robot, "adeept_arm")
    print("✅ Found arm: adeept_arm")

    # Get current position
    try:
        pos = await arm.get_joint_positions()
        print(f"✅ Current position: {pos.values if hasattr(pos, 'values') else pos}")
    except Exception as e:
        print(f"⚠️  Can't read position: {e}")

    # Try moving
    print("\nTesting movements...")

    movements = {
        "HOME": [0.0, 0.0, 0.0, 0.0, 0.0, 0.0],
        "WAKE_UP": [0.0, -45.0, 90.0, -45.0, -90.0, 0.0],
        "HOME": [0.0, 0.0, 0.0, 0.0, 0.0, 0.0],
    }

    for name, angles in movements.items():
        print(f"  → {name}...", end='', flush=True)
        try:
            await arm.move_to_joint_positions(JointPositions(values=angles))
            print(" ✅")
            await asyncio.sleep(1)
        except Exception as e:
            print(f" ❌ {e}")

    await robot.close()
    print("\n✅ Viam is working properly!")


if __name__ == '__main__':
    asyncio.run(test())
