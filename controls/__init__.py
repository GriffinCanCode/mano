"""System control module for macOS."""
from .mouse import MouseController, hide_system_cursor, show_system_cursor
from .window import WindowController
from .keyboard import KeyboardController
from .screen import ScreenInfo
from .snap_targets import SnapTargetDetector, SnapTarget, SnapConfig

__all__ = [
    "MouseController", "WindowController", "KeyboardController", "ScreenInfo",
    "hide_system_cursor", "show_system_cursor",
    "SnapTargetDetector", "SnapTarget", "SnapConfig",
]
