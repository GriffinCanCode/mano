#!/usr/bin/env python3
"""
System test script for Mano.
Tests each component individually to verify setup.
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))


def test_camera():
    """Test camera access."""
    print("\n📷 Testing Camera...")
    from vision import Camera
    
    cam = Camera()
    if cam.start():
        frame = cam.read()
        cam.stop()
        if frame is not None:
            print(f"   ✅ Camera working ({frame.shape[1]}x{frame.shape[0]})")
            return True
    print("   ❌ Camera failed - check permissions")
    return False


def test_hand_tracking():
    """Test MediaPipe hand tracking."""
    print("\n🖐️  Testing Hand Tracking...")
    try:
        from vision import HandTracker
        import numpy as np
        
        tracker = HandTracker()
        # Create a dummy frame
        dummy = np.zeros((480, 640, 3), dtype=np.uint8)
        hands = tracker.process(dummy)
        tracker.close()
        print(f"   ✅ MediaPipe working (detected {len(hands)} hands in test)")
        return True
    except Exception as e:
        print(f"   ❌ MediaPipe failed: {e}")
        return False


def test_mouse_control():
    """Test mouse control."""
    print("\n🖱️  Testing Mouse Control...")
    try:
        from controls import MouseController
        
        mouse = MouseController()
        pos = mouse.get_position()
        print(f"   ✅ Mouse control working (cursor at {pos})")
        return True
    except Exception as e:
        print(f"   ❌ Mouse control failed: {e}")
        return False


def test_window_control():
    """Test window control."""
    print("\n🪟 Testing Window Control...")
    try:
        from controls import WindowController
        
        windows = WindowController.get_windows()
        print(f"   ✅ Window control working ({len(windows)} windows found)")
        return True
    except Exception as e:
        print(f"   ❌ Window control failed: {e}")
        return False


def test_screen_info():
    """Test screen info."""
    print("\n🖥️  Testing Screen Info...")
    try:
        from controls import ScreenInfo
        
        screens = ScreenInfo.get_screens()
        total = ScreenInfo.total_bounds()
        print(f"   ✅ Screen info working ({len(screens)} displays)")
        print(f"      Total resolution: {total.width}x{total.height}")
        return True
    except Exception as e:
        print(f"   ❌ Screen info failed: {e}")
        return False


def test_gesture_detection():
    """Test gesture detection."""
    print("\n👆 Testing Gesture Detection...")
    try:
        from gestures import GestureDetector, Gesture
        
        detector = GestureDetector()
        print(f"   ✅ Gesture detector ready")
        print(f"      Supported gestures: {[g.name for g in Gesture if g != Gesture.NONE][:5]}...")
        return True
    except Exception as e:
        print(f"   ❌ Gesture detection failed: {e}")
        return False


def main():
    print("=" * 50)
    print("🖐️  Mano System Test")
    print("=" * 50)
    
    results = {
        'Camera': test_camera(),
        'Hand Tracking': test_hand_tracking(),
        'Mouse Control': test_mouse_control(),
        'Window Control': test_window_control(),
        'Screen Info': test_screen_info(),
        'Gesture Detection': test_gesture_detection(),
    }
    
    print("\n" + "=" * 50)
    print("📋 Summary")
    print("=" * 50)
    
    passed = sum(results.values())
    total = len(results)
    
    for name, result in results.items():
        status = "✅" if result else "❌"
        print(f"   {status} {name}")
    
    print(f"\n   {passed}/{total} tests passed")
    
    if passed == total:
        print("\n🎉 All systems ready! Run: python3 main.py")
    else:
        print("\n⚠️  Some tests failed. Check permissions in System Preferences:")
        print("   • Privacy & Security > Camera")
        print("   • Privacy & Security > Accessibility")
    
    return passed == total


if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)
