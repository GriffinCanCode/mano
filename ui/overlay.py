"""Visual feedback overlay using OpenCV."""
from __future__ import annotations
import cv2
import numpy as np
from dataclasses import dataclass
from collections import deque
import time
from typing import TYPE_CHECKING

from gestures.types import Gesture, GestureEvent

if TYPE_CHECKING:
    from vision.hand_tracker import HandLandmarks


@dataclass
class OverlayConfig:
    """Overlay configuration."""
    window_name: str = "Mano"
    show_landmarks: bool = True
    show_connections: bool = True
    show_gesture_label: bool = True
    show_fps: bool = True
    show_active_zone: bool = True
    show_mode_indicator: bool = True
    
    # Colors (BGR) - refined palette
    idle_color: tuple[int, int, int] = (180, 180, 180)  # Gray - idle/hover
    ready_color: tuple[int, int, int] = (255, 200, 100)  # Cyan - ready to grab
    grab_color: tuple[int, int, int] = (0, 140, 255)  # Orange - actively grabbing
    landmark_color: tuple[int, int, int] = (255, 255, 255)  # White
    connection_color: tuple[int, int, int] = (100, 100, 100)  # Dark gray
    zone_color: tuple[int, int, int] = (60, 60, 60)  # Subtle zone
    text_color: tuple[int, int, int] = (255, 255, 255)  # White text
    
    # Sizes
    landmark_radius: int = 4
    fingertip_radius: int = 8
    connection_thickness: int = 1
    font_scale: float = 0.6
    
    # Active zone (normalized)
    active_zone: tuple[float, float, float, float] = (0.1, 0.1, 0.9, 0.9)


# Hand connections for drawing
HAND_CONNECTIONS = [
    (0, 1), (1, 2), (2, 3), (3, 4),  # Thumb
    (0, 5), (5, 6), (6, 7), (7, 8),  # Index
    (0, 9), (9, 10), (10, 11), (11, 12),  # Middle
    (0, 13), (13, 14), (14, 15), (15, 16),  # Ring
    (0, 17), (17, 18), (18, 19), (19, 20),  # Pinky
    (5, 9), (9, 13), (13, 17),  # Palm
]

FINGERTIPS = [4, 8, 12, 16, 20]


class Overlay:
    """Visual feedback overlay with clear mode indicators."""
    
    def __init__(self, config: OverlayConfig | None = None):
        self.config = config or OverlayConfig()
        self._fps_history: deque[float] = deque(maxlen=30)
        self._last_time = time.time()
        self._current_gesture: str = "IDLE"
        self._current_action: str = ""
        self._is_grabbing = False
        self._mode = "IDLE"  # IDLE, READY, GRABBING
        self._grab_start_time = 0.0
    
    def update_gesture(self, gesture: Gesture, action: str | None = None) -> None:
        self._current_gesture = gesture.name
        self._current_action = action or ""
    
    def set_grabbing(self, grabbing: bool) -> None:
        was_grabbing = self._is_grabbing
        self._is_grabbing = grabbing
        if grabbing and not was_grabbing:
            self._grab_start_time = time.time()
            self._mode = "GRABBING"
        elif not grabbing:
            self._mode = "IDLE"
    
    def _calculate_fps(self) -> float:
        now = time.time()
        dt = now - self._last_time
        self._last_time = now
        if dt > 0:
            self._fps_history.append(1.0 / dt)
        return sum(self._fps_history) / len(self._fps_history) if self._fps_history else 0
    
    def draw(self, frame: np.ndarray, hands: list, events: list[GestureEvent] | None = None) -> np.ndarray:
        """Draw overlay with clear mode indicators."""
        h, w = frame.shape[:2]
        
        # Update state from events
        if events:
            for event in events:
                if event.gesture == Gesture.GRAB:
                    self.set_grabbing(True)
                elif event.gesture == Gesture.RELEASE:
                    self.set_grabbing(False)
                elif event.gesture not in (Gesture.POINT, Gesture.DRAGGING):
                    self.update_gesture(event.gesture)
        
        # Determine mode based on hand state
        if self._is_grabbing:
            self._mode = "GRABBING"
        elif any(hand.is_pointing() for hand in hands if hand.handedness == 'Left'):
            self._mode = "POINTING"
        else:
            self._mode = "IDLE"
        
        # Draw subtle active zone
        if self.config.show_active_zone:
            frame = self._draw_zone(frame, w, h)
        
        # Draw hands with mode-aware styling
        for hand in hands:
            frame = self._draw_hand(frame, hand, w, h)
        
        # Draw mode indicator (prominent)
        if self.config.show_mode_indicator:
            frame = self._draw_mode_indicator(frame, w, h)
        
        # Draw minimal HUD
        if self.config.show_fps:
            fps = self._calculate_fps()
            cv2.putText(frame, f"{fps:.0f}fps", (w - 60, h - 10),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.4, (120, 120, 120), 1)
        
        return frame
    
    def _draw_zone(self, frame: np.ndarray, w: int, h: int) -> np.ndarray:
        """Draw subtle active tracking zone."""
        az = self.config.active_zone
        x1, y1 = int(az[0] * w), int(az[1] * h)
        x2, y2 = int(az[2] * w), int(az[3] * h)
        
        # Draw corner markers only (less intrusive)
        corner_len = 20
        color = self.config.zone_color
        for (cx, cy) in [(x1, y1), (x2, y1), (x1, y2), (x2, y2)]:
            dx = corner_len if cx == x1 else -corner_len
            dy = corner_len if cy == y1 else -corner_len
            cv2.line(frame, (cx, cy), (cx + dx, cy), color, 1)
            cv2.line(frame, (cx, cy), (cx, cy + dy), color, 1)
        return frame
    
    def _draw_mode_indicator(self, frame: np.ndarray, w: int, h: int) -> np.ndarray:
        """Draw prominent mode indicator."""
        if self._mode == "GRABBING":
            color = self.config.grab_color
            text = "● MOVING"
            # Pulsing border effect
            elapsed = time.time() - self._grab_start_time
            pulse = int(abs(np.sin(elapsed * 4)) * 3) + 2
            cv2.rectangle(frame, (pulse, pulse), (w - pulse, h - pulse), color, pulse)
        elif self._mode == "READY":
            color = self.config.ready_color
            text = "○ READY"
        else:
            color = self.config.idle_color
            text = "◌ IDLE"
        
        # Mode text with background
        (tw, th), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, 0.7, 2)
        tx, ty = 15, 35
        cv2.rectangle(frame, (tx - 5, ty - th - 5), (tx + tw + 5, ty + 5), (0, 0, 0), -1)
        cv2.putText(frame, text, (tx, ty), cv2.FONT_HERSHEY_SIMPLEX, 0.7, color, 2)
        
        return frame
    
    def _draw_hand(self, frame: np.ndarray, hand: HandLandmarks, w: int, h: int) -> np.ndarray:
        """Draw hand with mode-aware styling."""
        points = [(int(p.x * w), int(p.y * h)) for p in hand.points]
        
        # Determine color based on mode
        if self._mode == "GRABBING":
            main_color = self.config.grab_color
        elif self._mode == "READY":
            main_color = self.config.ready_color
        else:
            main_color = self.config.idle_color
        
        # Draw connections (subtle)
        if self.config.show_connections:
            for start, end in HAND_CONNECTIONS:
                cv2.line(frame, points[start], points[end],
                        self.config.connection_color, self.config.connection_thickness)
        
        # Draw landmarks
        if self.config.show_landmarks:
            for i, point in enumerate(points):
                if i in FINGERTIPS:
                    # Highlighted fingertips
                    cv2.circle(frame, point, self.config.fingertip_radius, main_color, 2)
                    cv2.circle(frame, point, 3, main_color, -1)
                else:
                    cv2.circle(frame, point, self.config.landmark_radius, 
                              self.config.landmark_color, -1)
        
        # Draw palm center crosshair (shows what will be controlled)
        palm = (int(hand.palm_center.x * w), int(hand.palm_center.y * h))
        cross_size = 15 if self._mode == "GRABBING" else 10
        cv2.line(frame, (palm[0] - cross_size, palm[1]), (palm[0] + cross_size, palm[1]), main_color, 2)
        cv2.line(frame, (palm[0], palm[1] - cross_size), (palm[0], palm[1] + cross_size), main_color, 2)
        
        # Draw gesture feedback near wrist
        if self._mode != "IDLE":
            gesture_text = "POINT" if hand.is_pointing() else "PALM" if hand.is_open_palm() else ""
            if gesture_text:
                wrist = points[0]
                cv2.putText(frame, gesture_text, (wrist[0] - 20, wrist[1] + 25),
                           cv2.FONT_HERSHEY_SIMPLEX, 0.4, main_color, 1)
        
        return frame
    
    def show(self, frame: np.ndarray) -> bool:
        """Display frame in window. Returns False if window was closed."""
        cv2.imshow(self.config.window_name, frame)
        key = cv2.waitKey(1) & 0xFF
        return key != ord('q') and key != 27  # q or Escape to quit
    
    def close(self) -> None:
        """Close the overlay window."""
        cv2.destroyAllWindows()
