#!/usr/bin/env python3
"""
SIMPLE TEST: Does Viam connection work?
This will PROVE if we can actually control your robot.
"""

import asyncio
from viam.robot.client import RobotClient
from viam.components.arm import Arm
from viam.proto.component.arm import JointPositions

# Your Viam credentials
VIAM_API_KEY = 'ggzafepwtsp0e2yg8dqnqjgw581jvyl1'
VIAM_KEY_ID = '0dfb01fc-a518-45c4-bd4e-555f970ec97e'
VIAM_ADDRESS = 'arm-off-main.zv5jm38wcu.viam.cloud'


async def test_viam():
    print("="*60)
    print("🔧 VIAM CONNECTION TEST")
    print("="*60)
    print()

    # Step 1: Connect
    print("1️⃣ Connecting to Viam...")
    try:
        opts = RobotClient.Options.with_api_key(
            api_key=VIAM_API_KEY,
            api_key_id=VIAM_KEY_ID
        )
        robot = await RobotClient.at_address(VIAM_ADDRESS, opts)
        print("   ✅ Connected to Viam server!")
    except Exception as e:
        print(f"   ❌ FAILED to connect: {e}")
        return

    # Step 2: Get arm component
    print("\n2️⃣ Getting arm component...")
    try:
        arm = Arm.from_robot(robot, "adeept_arm")
        print("   ✅ Found arm: adeept_arm")
    except Exception as e:
        print(f"   ❌ FAILED to get arm: {e}")
        print("\n   🔍 Available components:")
        resources = await robot.get_resource_names()
        for r in resources:
            print(f"      - {r}")
        await robot.close()
        return

    # Step 3: Get current position
    print("\n3️⃣ Reading current joint positions...")
    try:
        current_pos = await arm.get_joint_positions()
        print(f"   ✅ Current angles (deg): {[f'{v:.1f}' for v in current_pos.values]}")
    except Exception as e:
        print(f"   ⚠️  Could not read position: {e}")

    # Step 4: Try to move!
    print("\n4️⃣ Sending TEST MOVEMENT command...")
    print("   Target: All joints to 10 degrees")

    test_angles = [10.0, 10.0, 10.0, 10.0, 10.0, 10.0]

    try:
        print("   Sending command...")
        await arm.move_to_joint_positions(JointPositions(values=test_angles))
        print("   ✅ COMMAND SENT!")

        # Wait a moment
        await asyncio.sleep(2)

        # Check if it moved
        new_pos = await arm.get_joint_positions()
        print(f"   📊 New angles (deg): {[f'{v:.1f}' for v in new_pos.values]}")

        # Check if ANY joint changed
        if current_pos and new_pos:
            moved = any(abs(new_pos.values[i] - current_pos.values[i]) > 1.0
                       for i in range(len(new_pos.values)))
            if moved:
                print("   ✅ ROBOT MOVED! Viam connection works!")
            else:
                print("   ⚠️  Command sent but robot didn't move")
                print("      Check Viam dashboard for errors")

    except Exception as e:
        print(f"   ❌ FAILED to send movement: {e}")
        import traceback
        traceback.print_exc()

    # Step 5: Return to zero
    print("\n5️⃣ Returning to zero position...")
    try:
        zero_angles = [0.0, 0.0, 0.0, 0.0, 0.0, 0.0]
        await arm.move_to_joint_positions(JointPositions(values=zero_angles))
        print("   ✅ Returned to zero")
    except Exception as e:
        print(f"   ⚠️  Could not return to zero: {e}")

    # Cleanup
    print("\n6️⃣ Closing connection...")
    await robot.close()
    print("   ✅ Disconnected")

    print("\n" + "="*60)
    print("TEST COMPLETE")
    print("="*60)
    print("\n👀 Did you see the robot move in Viam dashboard?")
    print("   YES → Viam works, issue is in baymax_pro.py")
    print("   NO → Viam config issue or robot not responding")


if __name__ == "__main__":
    asyncio.run(test_viam())
