"""Gesture type definitions."""
from __future__ import annotations
from enum import Enum, auto
from dataclasses import dataclass
from typing import NamedTuple


class Gesture(Enum):
    """Recognized gesture types."""
    NONE = auto()
    
    # Pointer gesture (left hand only)
    POINT = auto()          # Index finger extended - cursor control
    
    # Two-hand drag gestures (left palm + right point)
    GRAB = auto()           # Two-hand drag start
    RELEASE = auto()        # Drag end (left palm lowered)
    DRAGGING = auto()       # Moving while dragging
    
    # Scroll gestures
    FLICK_UP = auto()       # Index finger flick up
    PINCH_SCROLL = auto()   # Pinch + move up/down to scroll
    
    # Click/Select gestures (middle+thumb pinch)
    CLICK = auto()              # Quick middle+thumb pinch tap (single click)
    CLICK_HOLD = auto()         # Middle+thumb pinch hold (click-and-hold for selection)
    CLICK_RELEASE = auto()      # Middle+thumb pinch released after hold
    
    # Desktop navigation swipes
    SWIPE_LEFT = auto()     # Swipe left (next desktop)
    SWIPE_RIGHT = auto()    # Swipe right (previous desktop)
    
    # Special gestures
    THUMBS_UP = auto()      # Thumbs up (macro trigger)


class GestureState(Enum):
    """State of a gesture."""
    STARTED = auto()    # Gesture just began
    ONGOING = auto()    # Gesture is continuing
    ENDED = auto()      # Gesture just ended
    INSTANT = auto()    # One-shot gesture (tap)


@dataclass
class GestureEvent:
    """A detected gesture event."""
    gesture: Gesture
    state: GestureState
    confidence: float
    position: tuple[float, float]  # Normalized position (0-1)
    velocity: tuple[float, float] = (0.0, 0.0)  # Movement velocity
    timestamp: float = 0.0
    hand: str = "Right"  # Which hand triggered it
    
    def screen_position(self, width: int, height: int) -> tuple[int, int]:
        """Convert to screen coordinates."""
        return int(self.position[0] * width), int(self.position[1] * height)


class Point2D(NamedTuple):
    """Simple 2D point for tracking."""
    x: float
    y: float
    
    def distance_to(self, other: Point2D) -> float:
        return ((self.x - other.x)**2 + (self.y - other.y)**2) ** 0.5
