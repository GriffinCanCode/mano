"""Hand tracking using MediaPipe Tasks API."""
from __future__ import annotations
import cv2
import math
import numpy as np
from dataclasses import dataclass, field
from typing import NamedTuple
from enum import IntEnum
from pathlib import Path

import mediapipe as mp
from mediapipe.tasks import python
from mediapipe.tasks.python import vision

from logging_config import get_logger

log = get_logger("mano.tracker")

# Pre-compute constants
_TWO_PI = 2.0 * math.pi
_RAD_TO_DEG = 180.0 / math.pi


class Landmark(IntEnum):
    """MediaPipe hand landmark indices."""
    WRIST = 0
    THUMB_CMC = 1
    THUMB_MCP = 2
    THUMB_IP = 3
    THUMB_TIP = 4
    INDEX_MCP = 5
    INDEX_PIP = 6
    INDEX_DIP = 7
    INDEX_TIP = 8
    MIDDLE_MCP = 9
    MIDDLE_PIP = 10
    MIDDLE_DIP = 11
    MIDDLE_TIP = 12
    RING_MCP = 13
    RING_PIP = 14
    RING_DIP = 15
    RING_TIP = 16
    PINKY_MCP = 17
    PINKY_PIP = 18
    PINKY_DIP = 19
    PINKY_TIP = 20


class Point3D(NamedTuple):
    """3D point with normalized coordinates."""
    x: float
    y: float
    z: float
    
    def to_pixel(self, width: int, height: int) -> tuple[int, int]:
        return int(self.x * width), int(self.y * height)
    
    def distance_to(self, other: Point3D) -> float:
        dx, dy, dz = self.x - other.x, self.y - other.y, self.z - other.z
        return math.sqrt(dx*dx + dy*dy + dz*dz)
    
    def distance_2d(self, other: Point3D) -> float:
        dx, dy = self.x - other.x, self.y - other.y
        return math.sqrt(dx*dx + dy*dy)
    
    def to_array(self) -> np.ndarray:
        return np.array([self.x, self.y, self.z], dtype=np.float32)
    
    def __sub__(self, other: Point3D) -> np.ndarray:
        return np.array([self.x - other.x, self.y - other.y, self.z - other.z], dtype=np.float32)


@dataclass
class HandLandmarks:
    """Processed hand landmark data with helper methods."""
    points: list[Point3D]
    handedness: str  # 'Left' or 'Right'
    confidence: float
    frame_width: int = 640
    frame_height: int = 480
    # Cached computations (lazily evaluated)
    _palm_normal: np.ndarray | None = field(default=None, repr=False, compare=False)
    _palm_facing_score: float | None = field(default=None, repr=False, compare=False)
    _palm_center: Point3D | None = field(default=None, repr=False, compare=False)
    _extended_cache: dict[str, bool] | None = field(default=None, repr=False, compare=False)
    _extension_scores: dict[str, float] | None = field(default=None, repr=False, compare=False)
    _is_pointing_cache: bool | None = field(default=None, repr=False, compare=False)
    _extended_count: int | None = field(default=None, repr=False, compare=False)
    
    def __getitem__(self, idx: Landmark | int) -> Point3D:
        return self.points[int(idx)]
    
    @property
    def wrist(self) -> Point3D:
        return self[Landmark.WRIST]
    
    @property
    def thumb_tip(self) -> Point3D:
        return self[Landmark.THUMB_TIP]
    
    @property
    def index_tip(self) -> Point3D:
        return self[Landmark.INDEX_TIP]
    
    @property
    def middle_tip(self) -> Point3D:
        return self[Landmark.MIDDLE_TIP]
    
    @property
    def ring_tip(self) -> Point3D:
        return self[Landmark.RING_TIP]
    
    @property
    def pinky_tip(self) -> Point3D:
        return self[Landmark.PINKY_TIP]
    
    @property
    def palm_center(self) -> Point3D:
        """Approximate palm center from MCP joints (cached)."""
        if self._palm_center is not None:
            return self._palm_center
        p = self.points
        i, m, r, pk = p[Landmark.INDEX_MCP], p[Landmark.MIDDLE_MCP], p[Landmark.RING_MCP], p[Landmark.PINKY_MCP]
        self._palm_center = Point3D(
            (i.x + m.x + r.x + pk.x) * 0.25,
            (i.y + m.y + r.y + pk.y) * 0.25,
            (i.z + m.z + r.z + pk.z) * 0.25
        )
        return self._palm_center
    
    def palm_normal(self) -> np.ndarray:
        """Calculate palm normal vector using cross product of palm plane vectors."""
        if self._palm_normal is not None:
            return self._palm_normal
        
        w, idx, pnk = self.wrist, self[Landmark.INDEX_MCP], self[Landmark.PINKY_MCP]
        
        # Vectors along palm (inline for speed)
        v1x, v1y, v1z = idx.x - w.x, idx.y - w.y, idx.z - w.z
        v2x, v2y, v2z = pnk.x - w.x, pnk.y - w.y, pnk.z - w.z
        
        # Cross product
        nx = v1y * v2z - v1z * v2y
        ny = v1z * v2x - v1x * v2z
        nz = v1x * v2y - v1y * v2x
        
        norm = math.sqrt(nx*nx + ny*ny + nz*nz)
        if norm > 1e-6:
            inv_norm = 1.0 / norm
            nx, ny, nz = nx * inv_norm, ny * inv_norm, nz * inv_norm
        else:
            nx, ny, nz = 0.0, 0.0, -1.0
        
        # Flip for right hand
        if self.handedness == 'Right':
            nx, ny, nz = -nx, -ny, -nz
        
        self._palm_normal = np.array([nx, ny, nz], dtype=np.float32)
        return self._palm_normal
    
    def palm_facing_camera(self) -> float:
        """Get score of how much palm faces camera (1.0 = directly facing, 0.0 = away).
        
        Uses z-component of palm normal. Positive z = palm faces away from camera.
        Returns value 0-1 where 1 means palm directly faces camera.
        """
        if self._palm_facing_score is not None:
            return self._palm_facing_score
        
        normal = self.palm_normal()
        # Camera looks down -Z axis, palm normal pointing to camera has negative Z
        # Convert to 0-1 score: -1 (facing camera) -> 1.0, +1 (facing away) -> 0.0
        facing_score = (1.0 - normal[2]) / 2.0
        self._palm_facing_score = np.clip(facing_score, 0.0, 1.0)
        return self._palm_facing_score
    
    def palm_facing_away(self) -> bool:
        """Check if palm is facing away from camera (back of hand visible)."""
        return self.palm_facing_camera() < 0.35
    
    def hand_orientation_reliable(self) -> bool:
        """Check if hand orientation is clear enough for reliable gesture detection.
        
        Returns False when hand is at an angle where gestures are ambiguous.
        """
        facing = self.palm_facing_camera()
        # Reject when palm is sideways (facing score between 0.3-0.7)
        return facing > 0.6 or facing < 0.25
    
    def pose_confidence(self) -> float:
        """Get overall confidence in hand pose detection.
        
        Combines MediaPipe confidence with orientation reliability.
        Low values mean gesture detection should be more conservative.
        """
        orientation_factor = 1.0
        facing = self.palm_facing_camera()
        
        # Reduce confidence when hand is at ambiguous angle
        if 0.25 < facing < 0.6:
            # Sideways hand - moderate reduction
            orientation_factor = 0.7
        elif facing < 0.25:
            # Palm facing away - minor reduction
            orientation_factor = 0.8
        
        return self.confidence * orientation_factor
    
    def _finger_angle(self, tip: Point3D, mid: Point3D, base: Point3D) -> float:
        """Calculate angle at mid joint in degrees (0=straight, 180=fully bent)."""
        # Inline vector math for speed (avoid array allocation)
        v1x, v1y, v1z = tip.x - mid.x, tip.y - mid.y, tip.z - mid.z
        v2x, v2y, v2z = base.x - mid.x, base.y - mid.y, base.z - mid.z
        
        norm1 = math.sqrt(v1x*v1x + v1y*v1y + v1z*v1z)
        norm2 = math.sqrt(v2x*v2x + v2y*v2y + v2z*v2z)
        if norm1 < 1e-6 or norm2 < 1e-6:
            return 90.0
        
        dot = v1x*v2x + v1y*v2y + v1z*v2z
        cos_angle = max(-1.0, min(1.0, dot / (norm1 * norm2)))
        return math.acos(cos_angle) * _RAD_TO_DEG
    
    # Pre-computed tip landmark lookup
    _TIP_LANDMARKS = {
        'thumb': Landmark.THUMB_TIP, 'index': Landmark.INDEX_TIP,
        'middle': Landmark.MIDDLE_TIP, 'ring': Landmark.RING_TIP, 'pinky': Landmark.PINKY_TIP,
    }
    
    def _finger_tip_to_palm_distance(self, finger: str) -> float:
        """Distance from fingertip to palm plane, normalized by hand size."""
        tip_lm = self._TIP_LANDMARKS.get(finger)
        if tip_lm is None:
            return 0.0
        
        tip, palm, wrist = self[tip_lm], self.palm_center, self.wrist
        mcp = self[Landmark.MIDDLE_MCP]
        
        # Hand size: wrist to middle MCP
        hand_size = wrist.distance_to(mcp)
        if hand_size < 1e-6:
            hand_size = 0.15
        
        return tip.distance_to(palm) / hand_size
    
    # Pre-computed finger joint indices (class-level to avoid repeated dict creation)
    _FINGER_JOINTS = {
        'thumb': (Landmark.THUMB_TIP, Landmark.THUMB_IP, Landmark.THUMB_MCP, Landmark.THUMB_CMC),
        'index': (Landmark.INDEX_TIP, Landmark.INDEX_DIP, Landmark.INDEX_PIP, Landmark.INDEX_MCP),
        'middle': (Landmark.MIDDLE_TIP, Landmark.MIDDLE_DIP, Landmark.MIDDLE_PIP, Landmark.MIDDLE_MCP),
        'ring': (Landmark.RING_TIP, Landmark.RING_DIP, Landmark.RING_PIP, Landmark.RING_MCP),
        'pinky': (Landmark.PINKY_TIP, Landmark.PINKY_DIP, Landmark.PINKY_PIP, Landmark.PINKY_MCP),
    }
    
    def finger_extended(self, finger: str, strict: bool = False) -> bool:
        """Check if finger is extended using 3D angle-based detection (cached)."""
        # Use cache for non-strict checks (most common case)
        if not strict:
            if self._extended_cache is None:
                self._extended_cache = {}
            elif finger in self._extended_cache:
                return self._extended_cache[finger]
        
        result = self._compute_finger_extended(finger, strict)
        if not strict and self._extended_cache is not None:
            self._extended_cache[finger] = result
        return result
    
    def _compute_finger_extended(self, finger: str, strict: bool) -> bool:
        """Compute finger extension (internal, uncached).
        
        Uses multiple heuristics for robustness at various hand angles:
        1. 3D joint angle (works well when palm visible)
        2. Distance ratio (works at oblique angles)
        3. Y-coordinate (backup when palm faces camera)
        """
        joints = self._FINGER_JOINTS.get(finger)
        if not joints:
            return False
        
        tip_idx, dip_idx, pip_idx, mcp_idx = joints
        tip, dip, pip, mcp = self[tip_idx], self[dip_idx], self[pip_idx], self[mcp_idx]
        
        # 3D joint angle - lowered thresholds for better detection at angles
        angle = self._finger_angle(tip, pip if finger != 'thumb' else dip, mcp)
        angle_threshold = 110 if strict else 90  # More lenient
        angle_extended = angle > angle_threshold
        
        # Distance-based extension ratio - lowered threshold
        finger_length = tip.distance_to(mcp)
        pip_to_mcp = pip.distance_to(mcp)
        extension_ratio = finger_length / (pip_to_mcp * 2.5) if pip_to_mcp > 1e-6 else 0.5
        ratio_extended = extension_ratio > (0.70 if strict else 0.55)  # More lenient
        
        # Thumb special case
        if finger == 'thumb':
            return angle_extended and tip.distance_to(self[Landmark.INDEX_MCP]) > (0.04 if strict else 0.03)
        
        # Y-coordinate check - works when palm faces camera
        facing = self.palm_facing_camera()
        if facing > 0.5:  # Lowered threshold
            y_extended = tip.y < (pip.y - (0.008 if strict else 0.003))  # More lenient
            return angle_extended or ratio_extended or y_extended
        
        # At oblique angles, rely more on ratio which is angle-independent
        return angle_extended or ratio_extended
    
    # Main fingers (thumb excluded - too unreliable due to involuntary movement)
    MAIN_FINGERS = ('index', 'middle', 'ring', 'pinky')
    
    @property
    def extended_fingers(self) -> list[str]:
        """List of currently extended main fingers (thumb excluded - unreliable)."""
        return [f for f in self.MAIN_FINGERS if self.finger_extended(f)]
    
    @property
    def fingers_extended_count(self) -> int:
        """Count of extended main fingers (thumb excluded), cached."""
        if self._extended_count is not None:
            return self._extended_count
        self._extended_count = sum(1 for f in self.MAIN_FINGERS if self.finger_extended(f))
        return self._extended_count
    
    def fingers_extended_strict(self) -> int:
        """Strict finger count (thumb excluded) - uses stricter thresholds."""
        return sum(1 for f in self.MAIN_FINGERS if self.finger_extended(f, strict=True))
    
    def non_thumb_fingers_extended(self) -> int:
        """Alias for fingers_extended_count (thumb always excluded now)."""
        return self.fingers_extended_count
    
    def _finger_extension_score(self, finger: str) -> float:
        """Get finger extension score (0=fully curled, 1=fully extended), cached."""
        if self._extension_scores is None:
            self._extension_scores = {}
        elif finger in self._extension_scores:
            return self._extension_scores[finger]
        
        if finger not in self._FINGER_JOINTS or finger == 'thumb':
            return 0.0
        
        tip_idx, dip_idx, pip_idx, mcp_idx = self._FINGER_JOINTS[finger]
        tip, dip, pip, mcp = self[tip_idx], self[dip_idx], self[pip_idx], self[mcp_idx]
        
        tip_to_mcp = tip.distance_to(mcp)
        max_length = dip.distance_to(tip) + pip.distance_to(dip) + mcp.distance_to(pip)
        
        score = min(tip_to_mcp / max_length, 1.0) if max_length > 1e-6 else 0.5
        self._extension_scores[finger] = score
        return score
    
    def is_index_dominant(self) -> bool:
        """Check if index is more extended than other fingers.
        
        ORIENTATION-AGNOSTIC pointing detection - works at any hand angle.
        Uses relative comparison instead of absolute thresholds.
        """
        index_score = self._finger_extension_score('index')
        middle_score = self._finger_extension_score('middle')
        ring_score = self._finger_extension_score('ring')
        pinky_score = self._finger_extension_score('pinky')
        
        others_avg = (middle_score + ring_score + pinky_score) / 3
        others_max = max(middle_score, ring_score, pinky_score)
        
        # Lenient: index just needs to be somewhat more extended than average
        # OR index is the most extended finger overall
        return (index_score > others_avg + 0.08) or (index_score > others_max and index_score > 0.5)
    
    def index_vector(self) -> tuple[float, float, float]:
        """Get the 3D vector from index MCP to index TIP (pointing direction)."""
        mcp, tip = self[Landmark.INDEX_MCP], self[Landmark.INDEX_TIP]
        return (tip.x - mcp.x, tip.y - mcp.y, tip.z - mcp.z)
    
    def index_direction_2d(self) -> tuple[float, float]:
        """Get normalized 2D index direction (ignoring z), useful for cursor movement."""
        vx, vy, _ = self.index_vector()
        mag = math.sqrt(vx*vx + vy*vy)
        return (vx / mag, vy / mag) if mag > 1e-6 else (0.0, 0.0)
    
    def is_pointing(self) -> bool:
        """Check if index finger is primary extended finger (pointing mode), cached.
        
        Uses multiple detection strategies for robustness at various angles:
        1. Classic: index extended + few other fingers extended
        2. Dominant: index more extended than other fingers (orientation-agnostic)
        3. Score-based: index has high extension score regardless of angle
        """
        if self._is_pointing_cache is not None:
            return self._is_pointing_cache
        
        # Strategy 1: Index is clearly dominant (works at any angle)
        if self.is_index_dominant():
            self._is_pointing_cache = True
            return True
        
        # Strategy 2: Classic check - index extended with few others
        if self.finger_extended('index'):
            extended = self.fingers_extended_count
            if extended <= 2:
                self._is_pointing_cache = True
                return True
        
        # Strategy 3: High index extension score (lenient for weird angles)
        index_score = self._finger_extension_score('index')
        if index_score > 0.65:  # Index is fairly extended
            others_avg = sum(self._finger_extension_score(f) for f in ('middle', 'ring', 'pinky')) / 3
            if index_score > others_avg:  # And more than others
                self._is_pointing_cache = True
                return True
        
        self._is_pointing_cache = False
        return False
    
    def is_open_palm(self) -> bool:
        """Check if hand shows open palm (3+ main fingers extended).
        
        Used for two-hand drag activation (left hand open palm).
        More lenient than before - works at more angles.
        """
        # Use non-strict count for better detection at various angles
        extended = self.fingers_extended_count
        if extended >= 3:
            return True
        # Fallback: if orientation is very reliable, accept 2+ fingers
        return extended >= 2 and self.palm_facing_camera() > 0.7
    
    def is_pinching(self, threshold: float = 0.045) -> bool:
        """Check if thumb and index finger tips are pinched together.
        
        Args:
            threshold: Max distance between tips (normalized, ~0.045 default)
        
        Returns True when thumb tip and index tip are close together.
        """
        return self.thumb_tip.distance_2d(self.index_tip) < threshold
    
    def is_middle_pinching(self, threshold: float = 0.05) -> bool:
        """Check if thumb and middle finger tips are pinched together.
        
        Used for select gesture (separate from index pinch for scroll).
        """
        return self.thumb_tip.distance_2d(self.middle_tip) < threshold
    
    def pinch_distance(self) -> float:
        """Get normalized 2D distance between thumb tip and index tip."""
        return self.thumb_tip.distance_2d(self.index_tip)
    
    def middle_pinch_distance(self) -> float:
        """Get normalized 2D distance between thumb tip and middle tip."""
        return self.thumb_tip.distance_2d(self.middle_tip)
    
    def cursor_position(self) -> tuple[int, int]:
        """Get cursor position from index finger tip."""
        return self.index_tip.to_pixel(self.frame_width, self.frame_height)


@dataclass
class TrackerConfig:
    """Hand tracker configuration."""
    max_hands: int = 2
    min_detection_confidence: float = 0.6
    min_tracking_confidence: float = 0.5
    model_complexity: int = 1  # 0=lite, 1=full
    use_video_mode: bool = True  # VIDEO mode for temporal tracking (smoother)


# Model path (will be downloaded on first run)
MODEL_URL = "https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task"
MODEL_PATH = Path(__file__).parent.parent / "models" / "hand_landmarker.task"


def _ensure_model() -> Path:
    """Download model if not present."""
    if MODEL_PATH.exists():
        return MODEL_PATH
    
    MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
    
    import urllib.request
    log.info("downloading_model", url=MODEL_URL)
    urllib.request.urlretrieve(MODEL_URL, MODEL_PATH)
    log.info("model_downloaded", path=str(MODEL_PATH))
    
    return MODEL_PATH


class HandTracker:
    """MediaPipe-based hand tracking using Tasks API."""
    
    def __init__(self, config: TrackerConfig | None = None):
        self.config = config or TrackerConfig()
        self._frame_timestamp_ms = 0
        
        # Ensure model is downloaded
        model_path = _ensure_model()
        
        # VIDEO mode enables temporal tracking between frames (smoother, lower latency)
        # IMAGE mode processes each frame independently (higher latency, less smooth)
        running_mode = vision.RunningMode.VIDEO if self.config.use_video_mode else vision.RunningMode.IMAGE
        
        # Create hand landmarker options
        base_options = python.BaseOptions(model_asset_path=str(model_path))
        options = vision.HandLandmarkerOptions(
            base_options=base_options,
            running_mode=running_mode,
            num_hands=self.config.max_hands,
            min_hand_detection_confidence=self.config.min_detection_confidence,
            min_hand_presence_confidence=self.config.min_tracking_confidence,
            min_tracking_confidence=self.config.min_tracking_confidence,
        )
        
        self._landmarker = vision.HandLandmarker.create_from_options(options)
    
    def process(self, frame: np.ndarray) -> list[HandLandmarks]:
        """Process a frame and return detected hands."""
        h, w = frame.shape[:2]
        
        # Convert BGR to RGB for MediaPipe (reuse buffer when possible)
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        
        # Create MediaPipe Image
        mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
        
        # Detect hands - VIDEO mode uses temporal tracking for smoother results
        if self.config.use_video_mode:
            self._frame_timestamp_ms += 33  # ~30fps increment
            result = self._landmarker.detect_for_video(mp_image, self._frame_timestamp_ms)
        else:
            result = self._landmarker.detect(mp_image)
        
        hand_lms, handedness = result.hand_landmarks, result.handedness
        if not hand_lms or not handedness:
            return []
        
        # Pre-allocate list
        hands = [
            HandLandmarks(
                points=[Point3D(lm.x, lm.y, lm.z) for lm in lms],
                handedness=hd[0].category_name,
                confidence=hd[0].score,
                frame_width=w,
                frame_height=h
            )
            for lms, hd in zip(hand_lms, handedness)
        ]
        return hands
    
    def close(self) -> None:
        """Release resources."""
        if hasattr(self, '_landmarker'):
            self._landmarker.close()
    
    def __enter__(self) -> HandTracker:
        return self
    
    def __exit__(self, *args) -> None:
        self.close()
