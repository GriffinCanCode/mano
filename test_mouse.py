#!/usr/bin/env python3
"""Quick test to verify mouse control works."""
import time

def test_mouse_movement():
    """Test mouse movement using Quartz (native) or pyautogui fallback."""
    print("🖱️  Testing Mouse Control")
    print("=" * 40)
    
    # Try Quartz first (native macOS)
    try:
        from Quartz import (
            CGEventCreateMouseEvent, CGEventPost, CGEventCreate,
            CGEventGetLocation, kCGEventMouseMoved, kCGMouseButtonLeft,
            kCGHIDEventTap
        )
        print("✅ Quartz available (native macOS API)")
        
        # Get current position
        event = CGEventCreate(None)
        loc = CGEventGetLocation(event)
        start_x, start_y = int(loc.x), int(loc.y)
        print(f"📍 Current position: ({start_x}, {start_y})")
        
        print("\n🔄 Moving cursor in a square pattern...")
        print("   Watch your cursor move!")
        
        # Move in a square pattern
        positions = [
            (start_x + 200, start_y),      # Right
            (start_x + 200, start_y + 200), # Down
            (start_x, start_y + 200),       # Left
            (start_x, start_y),             # Back to start
        ]
        
        for i, (x, y) in enumerate(positions):
            print(f"   Step {i+1}: Moving to ({x}, {y})")
            # Animate movement
            for step in range(20):
                frac = (step + 1) / 20
                curr_x = int(start_x + frac * (x - start_x))
                curr_y = int(start_y + frac * (y - start_y))
                event = CGEventCreateMouseEvent(None, kCGEventMouseMoved, (curr_x, curr_y), kCGMouseButtonLeft)
                CGEventPost(kCGHIDEventTap, event)
                time.sleep(0.02)
            start_x, start_y = x, y
            time.sleep(0.3)
        
        print("\n✅ Mouse movement with Quartz works!")
        return True
        
    except ImportError:
        print("⚠️  Quartz not available, trying pyautogui...")
    except Exception as e:
        print(f"❌ Quartz error: {e}")
        print("   This might be an accessibility permission issue!")
        print("   Go to: System Settings → Privacy & Security → Accessibility")
        print("   Make sure your Terminal/IDE is allowed.")
    
    # Fallback to pyautogui
    try:
        import pyautogui
        pyautogui.FAILSAFE = False
        
        print("✅ pyautogui available (cross-platform)")
        
        start_x, start_y = pyautogui.position()
        print(f"📍 Current position: ({start_x}, {start_y})")
        
        print("\n🔄 Moving cursor in a square pattern...")
        print("   Watch your cursor move!")
        
        positions = [
            (start_x + 200, start_y),
            (start_x + 200, start_y + 200),
            (start_x, start_y + 200),
            (start_x, start_y),
        ]
        
        for i, (x, y) in enumerate(positions):
            print(f"   Step {i+1}: Moving to ({x}, {y})")
            pyautogui.moveTo(x, y, duration=0.4)
            time.sleep(0.2)
        
        print("\n✅ Mouse movement with pyautogui works!")
        return True
        
    except Exception as e:
        print(f"❌ pyautogui error: {e}")
        return False


if __name__ == "__main__":
    success = test_mouse_movement()
    if not success:
        print("\n🔧 Troubleshooting:")
        print("1. Grant Accessibility permissions to Terminal/IDE")
        print("2. Run: pip install pyobjc-framework-Quartz pyautogui")
        print("3. Try running with sudo (last resort)")
