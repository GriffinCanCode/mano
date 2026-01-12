"""Gesture recognition module."""
from .detector import GestureDetector, DetectorConfig, OneEuroFilter, OneEuroFilter2D
from .types import Gesture, GestureState, GestureEvent, Point2D

__all__ = [
    # Main detector
    "GestureDetector", "DetectorConfig",
    # Types
    "Gesture", "GestureState", "GestureEvent", "Point2D",
    # Filters
    "OneEuroFilter", "OneEuroFilter2D",
]
