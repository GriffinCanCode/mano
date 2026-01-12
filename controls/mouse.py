"""Mouse control for macOS using Quartz."""
from __future__ import annotations
from dataclasses import dataclass
from typing import Callable

try:
    from Quartz import (
        CGEventCreateMouseEvent,
        CGEventPost,
        CGEventSetIntegerValueField,
        kCGEventMouseMoved,
        kCGEventLeftMouseDown,
        kCGEventLeftMouseUp,
        kCGEventRightMouseDown,
        kCGEventRightMouseUp,
        kCGEventLeftMouseDragged,
        kCGEventScrollWheel,
        kCGMouseButtonLeft,
        kCGMouseButtonRight,
        kCGHIDEventTap,
        kCGScrollEventUnitPixel,
        CGEventGetLocation,
        CGEventCreate,
        CGDisplayHideCursor,
        CGDisplayShowCursor,
        CGMainDisplayID,
    )
    QUARTZ_AVAILABLE = True
except ImportError:
    QUARTZ_AVAILABLE = False
    # Fallback to pyautogui
    import pyautogui
    pyautogui.FAILSAFE = False


def hide_system_cursor() -> bool:
    """Hide the system cursor globally. Returns True if successful."""
    if QUARTZ_AVAILABLE:
        CGDisplayHideCursor(CGMainDisplayID())
        return True
    return False


def show_system_cursor() -> bool:
    """Show the system cursor globally. Returns True if successful."""
    if QUARTZ_AVAILABLE:
        CGDisplayShowCursor(CGMainDisplayID())
        return True
    return False

from .screen import ScreenInfo


@dataclass(slots=True)
class MouseConfig:
    """Mouse controller configuration."""
    sensitivity: float = 1.5
    smoothing: float = 0.3
    acceleration: float = 1.2
    scroll_sensitivity: float = 15.0
    click_duration: float = 0.05


class MouseController:
    """Controls mouse cursor and clicks using macOS Quartz API."""
    __slots__ = ('config', '_last_pos', '_smooth_pos', '_is_dragging', '_callbacks', '_smoothing_factor')
    
    def __init__(self, config: MouseConfig | None = None):
        self.config = config or MouseConfig()
        self._last_pos = (0.0, 0.0)
        self._smooth_pos = (0.0, 0.0)
        self._is_dragging = False
        self._callbacks: list[Callable[[str, tuple[int, int]], None]] = []
        self._smoothing_factor = 1.0 - self.config.smoothing  # Pre-compute
    
    def register_callback(self, callback: Callable[[str, tuple[int, int]], None]) -> None:
        self._callbacks.append(callback)
    
    def _emit(self, event: str, pos: tuple[int, int]) -> None:
        for cb in self._callbacks:
            cb(event, pos)
    
    @staticmethod
    def get_position() -> tuple[int, int]:
        """Get current cursor position."""
        if QUARTZ_AVAILABLE:
            event = CGEventCreate(None)
            loc = CGEventGetLocation(event)
            return int(loc.x), int(loc.y)
        return pyautogui.position()
    
    def move_to(self, x: int, y: int, smooth: bool = True) -> None:
        """Move cursor to absolute position."""
        if smooth:
            curr_x, curr_y = self._smooth_pos
            f = self._smoothing_factor
            new_x = curr_x + (x - curr_x) * f
            new_y = curr_y + (y - curr_y) * f
            self._smooth_pos = (new_x, new_y)
            x, y = int(new_x), int(new_y)
        else:
            self._smooth_pos = (float(x), float(y))
        
        if QUARTZ_AVAILABLE:
            evt_type = kCGEventLeftMouseDragged if self._is_dragging else kCGEventMouseMoved
            CGEventPost(kCGHIDEventTap, CGEventCreateMouseEvent(None, evt_type, (x, y), kCGMouseButtonLeft))
        else:
            pyautogui.moveTo(x, y, _pause=False)
        
        self._last_pos = (x, y)
    
    def move_relative(self, dx: float, dy: float) -> None:
        """Move cursor relative to current position."""
        curr_x, curr_y = self.get_position()
        cfg = self.config
        dx *= cfg.sensitivity
        dy *= cfg.sensitivity
        
        speed_sq = dx*dx + dy*dy
        if speed_sq > 1:
            speed = speed_sq ** 0.5
            accel = min(speed * cfg.acceleration, 5.0)
            factor = accel / speed * (speed ** 0.7)
            dx *= factor
            dy *= factor
        
        self.move_to(int(curr_x + dx), int(curr_y + dy))
    
    def click(self, button: str = "left") -> None:
        """Perform a mouse click."""
        pos = self.get_position()
        
        if QUARTZ_AVAILABLE:
            if button == "left":
                down_type, up_type = kCGEventLeftMouseDown, kCGEventLeftMouseUp
                btn = kCGMouseButtonLeft
            else:
                down_type, up_type = kCGEventRightMouseDown, kCGEventRightMouseUp
                btn = kCGMouseButtonRight
            
            down = CGEventCreateMouseEvent(None, down_type, pos, btn)
            up = CGEventCreateMouseEvent(None, up_type, pos, btn)
            CGEventPost(kCGHIDEventTap, down)
            CGEventPost(kCGHIDEventTap, up)
        else:
            if button == "left":
                pyautogui.click(_pause=False)
            else:
                pyautogui.rightClick(_pause=False)
        
        self._emit(f"{button}_click", pos)
    
    def double_click(self) -> None:
        """Perform a double click."""
        pos = self.get_position()
        
        if QUARTZ_AVAILABLE:
            for click_count in (1, 2):
                down = CGEventCreateMouseEvent(None, kCGEventLeftMouseDown, pos, kCGMouseButtonLeft)
                up = CGEventCreateMouseEvent(None, kCGEventLeftMouseUp, pos, kCGMouseButtonLeft)
                CGEventSetIntegerValueField(down, 1, click_count)  # kCGMouseEventClickState
                CGEventSetIntegerValueField(up, 1, click_count)
                CGEventPost(kCGHIDEventTap, down)
                CGEventPost(kCGHIDEventTap, up)
        else:
            pyautogui.doubleClick(_pause=False)
        
        self._emit("double_click", pos)
    
    def start_drag(self) -> None:
        """Start a drag operation."""
        if self._is_dragging:
            return
        
        pos = self.get_position()
        self._is_dragging = True
        
        if QUARTZ_AVAILABLE:
            down = CGEventCreateMouseEvent(None, kCGEventLeftMouseDown, pos, kCGMouseButtonLeft)
            CGEventPost(kCGHIDEventTap, down)
        else:
            pyautogui.mouseDown(_pause=False)
        
        self._emit("drag_start", pos)
    
    def end_drag(self) -> None:
        """End a drag operation."""
        if not self._is_dragging:
            return
        
        pos = self.get_position()
        self._is_dragging = False
        
        if QUARTZ_AVAILABLE:
            up = CGEventCreateMouseEvent(None, kCGEventLeftMouseUp, pos, kCGMouseButtonLeft)
            CGEventPost(kCGHIDEventTap, up)
        else:
            pyautogui.mouseUp(_pause=False)
        
        self._emit("drag_end", pos)
    
    def scroll(self, dy: int, dx: int = 0) -> None:
        """Scroll by given amount."""
        dy = int(dy * self.config.scroll_sensitivity)
        dx = int(dx * self.config.scroll_sensitivity)
        
        if QUARTZ_AVAILABLE:
            event = CGEventCreateScrollWheelEvent(None, kCGScrollEventUnitPixel, 2, dy, dx)
            CGEventPost(kCGHIDEventTap, event)
        else:
            pyautogui.scroll(dy, _pause=False)
        
        self._emit("scroll", (dx, dy))
    
    @property
    def is_dragging(self) -> bool:
        return self._is_dragging


# Need to import this separately for scroll
try:
    from Quartz import CGEventCreateScrollWheelEvent
except ImportError:
    pass
