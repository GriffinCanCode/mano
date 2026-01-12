"""Camera capture module."""
from __future__ import annotations
import cv2
import numpy as np
from dataclasses import dataclass
from typing import Generator


@dataclass
class CameraConfig:
    """Camera configuration."""
    index: int = 0
    width: int = 640
    height: int = 480
    fps: int = 30
    mirror: bool = True  # Mirror for intuitive control


class Camera:
    """Handles webcam capture with configurable settings."""
    __slots__ = ('config', '_cap', '_mirror')
    
    def __init__(self, config: CameraConfig | None = None):
        self.config = config or CameraConfig()
        self._cap: cv2.VideoCapture | None = None
        self._mirror = self.config.mirror  # Cache for hot path
    
    def start(self) -> bool:
        """Initialize and start the camera."""
        self._cap = cv2.VideoCapture(self.config.index)
        if not self._cap.isOpened():
            return False
        
        cap = self._cap
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.config.width)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.config.height)
        cap.set(cv2.CAP_PROP_FPS, self.config.fps)
        # Reduce buffer size to minimize latency
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        return True
    
    def stop(self) -> None:
        """Release camera resources."""
        if self._cap:
            self._cap.release()
            self._cap = None
    
    def read(self) -> np.ndarray | None:
        """Read a single frame from the camera."""
        cap = self._cap
        if not cap:
            return None
        
        success, frame = cap.read()
        if not success:
            return None
        
        # cv2.flip with dst=frame does in-place flip (no allocation)
        return cv2.flip(frame, 1, dst=frame) if self._mirror else frame
    
    def stream(self) -> Generator[np.ndarray, None, None]:
        """Generator that yields frames continuously."""
        while self._cap and self._cap.isOpened():
            frame = self.read()
            if frame is not None:
                yield frame
    
    @property
    def resolution(self) -> tuple[int, int]:
        """Return current camera resolution."""
        return self.config.width, self.config.height
    
    @property
    def is_open(self) -> bool:
        """Check if camera is open."""
        return self._cap is not None and self._cap.isOpened()
    
    def __enter__(self) -> Camera:
        self.start()
        return self
    
    def __exit__(self, *args) -> None:
        self.stop()
