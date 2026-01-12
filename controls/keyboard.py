"""Keyboard control for macOS."""
from __future__ import annotations
import subprocess

try:
    from Quartz import (
        CGEventCreateKeyboardEvent,
        CGEventPost,
        CGEventSetFlags,
        kCGHIDEventTap,
        kCGEventFlagMaskCommand,
        kCGEventFlagMaskShift,
        kCGEventFlagMaskControl,
        kCGEventFlagMaskAlternate,
    )
    QUARTZ_AVAILABLE = True
except ImportError:
    QUARTZ_AVAILABLE = False
    import pyautogui


# macOS virtual key codes
KEY_CODES = {
    'a': 0, 'b': 11, 'c': 8, 'd': 2, 'e': 14, 'f': 3, 'g': 5, 'h': 4,
    'i': 34, 'j': 38, 'k': 40, 'l': 37, 'm': 46, 'n': 45, 'o': 31, 'p': 35,
    'q': 12, 'r': 15, 's': 1, 't': 17, 'u': 32, 'v': 9, 'w': 13, 'x': 7,
    'y': 16, 'z': 6,
    '0': 29, '1': 18, '2': 19, '3': 20, '4': 21, '5': 23, '6': 22, '7': 26,
    '8': 28, '9': 25,
    'space': 49, 'return': 36, 'enter': 76, 'tab': 48, 'escape': 53,
    'delete': 51, 'backspace': 51, 'forward_delete': 117,
    'up': 126, 'down': 125, 'left': 123, 'right': 124,
    'home': 115, 'end': 119, 'pageup': 116, 'pagedown': 121,
    'f1': 122, 'f2': 120, 'f3': 99, 'f4': 118, 'f5': 96, 'f6': 97,
    'f7': 98, 'f8': 100, 'f9': 101, 'f10': 109, 'f11': 103, 'f12': 111,
    'volumeup': 72, 'volumedown': 73, 'mute': 74,
    'play': 16, 'next': 17, 'previous': 18,  # Media keys (different)
}


class KeyboardController:
    """Controls keyboard input on macOS."""
    
    @staticmethod
    def press_key(key: str, modifiers: list[str] | None = None) -> bool:
        """Press a key with optional modifiers."""
        modifiers = modifiers or []
        key = key.lower()
        
        if QUARTZ_AVAILABLE:
            return KeyboardController._press_quartz(key, modifiers)
        return KeyboardController._press_pyautogui(key, modifiers)
    
    @staticmethod
    def _press_quartz(key: str, modifiers: list[str]) -> bool:
        """Press key using Quartz."""
        key_code = KEY_CODES.get(key)
        if key_code is None:
            return False
        
        # Build modifier flags
        flags = 0
        if 'cmd' in modifiers or 'command' in modifiers:
            flags |= kCGEventFlagMaskCommand
        if 'shift' in modifiers:
            flags |= kCGEventFlagMaskShift
        if 'ctrl' in modifiers or 'control' in modifiers:
            flags |= kCGEventFlagMaskControl
        if 'alt' in modifiers or 'option' in modifiers:
            flags |= kCGEventFlagMaskAlternate
        
        # Key down
        down = CGEventCreateKeyboardEvent(None, key_code, True)
        if flags:
            CGEventSetFlags(down, flags)
        CGEventPost(kCGHIDEventTap, down)
        
        # Key up
        up = CGEventCreateKeyboardEvent(None, key_code, False)
        if flags:
            CGEventSetFlags(up, flags)
        CGEventPost(kCGHIDEventTap, up)
        
        return True
    
    @staticmethod
    def _press_pyautogui(key: str, modifiers: list[str]) -> bool:
        """Press key using pyautogui fallback."""
        try:
            hotkey = modifiers + [key]
            pyautogui.hotkey(*hotkey, _pause=False)
            return True
        except Exception:
            return False
    
    @staticmethod
    def type_text(text: str) -> bool:
        """Type a string of text."""
        if QUARTZ_AVAILABLE:
            # Use AppleScript for reliable text typing
            script = f'''
            tell application "System Events"
                keystroke "{text.replace('"', '\\"')}"
            end tell
            '''
            try:
                result = subprocess.run(
                    ['osascript', '-e', script],
                    capture_output=True,
                    timeout=2.0
                )
                return result.returncode == 0
            except Exception:
                return False
        else:
            try:
                pyautogui.typewrite(text, _pause=False)
                return True
            except Exception:
                return False
    
    @staticmethod
    def hotkey(*keys: str) -> bool:
        """Press a hotkey combination."""
        if len(keys) == 0:
            return False
        
        modifiers = list(keys[:-1])
        key = keys[-1]
        return KeyboardController.press_key(key, modifiers)
    
    # Convenience methods
    @staticmethod
    def copy() -> bool:
        return KeyboardController.hotkey('cmd', 'c')
    
    @staticmethod
    def paste() -> bool:
        return KeyboardController.hotkey('cmd', 'v')
    
    @staticmethod
    def cut() -> bool:
        return KeyboardController.hotkey('cmd', 'x')
    
    @staticmethod
    def undo() -> bool:
        return KeyboardController.hotkey('cmd', 'z')
    
    @staticmethod
    def redo() -> bool:
        return KeyboardController.hotkey('cmd', 'shift', 'z')
    
    @staticmethod
    def select_all() -> bool:
        return KeyboardController.hotkey('cmd', 'a')
    
    @staticmethod
    def save() -> bool:
        return KeyboardController.hotkey('cmd', 's')
    
    @staticmethod
    def spotlight() -> bool:
        return KeyboardController.hotkey('cmd', 'space')
    
    @staticmethod
    def screenshot() -> bool:
        return KeyboardController.hotkey('cmd', 'shift', '4')
    
    @staticmethod
    def desktop_left() -> bool:
        """Switch to previous desktop (like 3-finger swipe left)."""
        return KeyboardController.hotkey('ctrl', 'left')
    
    @staticmethod
    def desktop_right() -> bool:
        """Switch to next desktop (like 3-finger swipe right)."""
        return KeyboardController.hotkey('ctrl', 'right')