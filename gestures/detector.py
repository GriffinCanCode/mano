"""Gesture detection with two-hand drag support."""
from __future__ import annotations
import time
import math
from dataclasses import dataclass, field
from collections import deque
from typing import TYPE_CHECKING

from logging_config import get_logger
from .types import Gesture, GestureState, GestureEvent

if TYPE_CHECKING:
    from vision.hand_tracker import HandLandmarks

log = get_logger("mano.gestures")

# Pre-computed constants
_TWO_PI = 2.0 * math.pi


class OneEuroFilter:
    """Adaptive low-pass filter for smooth, low-latency tracking."""
    __slots__ = ('min_cutoff', 'beta', 'x_prev', 'dx_prev', 't_prev', '_tau_d', '_beta_2pi')
    
    def __init__(self, freq: float = 30.0, min_cutoff: float = 1.0, 
                 beta: float = 0.007, d_cutoff: float = 1.0):
        self.min_cutoff, self.beta = min_cutoff, beta
        self.x_prev: float | None = None
        self.dx_prev: float = 0.0
        self.t_prev: float | None = None
        self._tau_d = 1.0 / (_TWO_PI * d_cutoff)
        self._beta_2pi = beta * _TWO_PI  # Pre-compute for hot path
    
    def filter(self, x: float, t: float) -> float:
        if self.x_prev is None:
            self.x_prev, self.t_prev = x, t
            return x
        
        dt = t - self.t_prev
        if dt < 1e-6:
            return self.x_prev
        
        inv_dt = 1.0 / dt
        dx = (x - self.x_prev) * inv_dt
        a_d = 1.0 / (1.0 + self._tau_d * inv_dt)
        dx_hat = a_d * dx + (1 - a_d) * self.dx_prev
        
        tau = 1.0 / (_TWO_PI * self.min_cutoff + self._beta_2pi * abs(dx_hat))
        a = 1.0 / (1.0 + tau * inv_dt)
        x_hat = a * x + (1 - a) * self.x_prev
        
        self.x_prev, self.dx_prev, self.t_prev = x_hat, dx_hat, t
        return x_hat
    
    def reset(self) -> None:
        self.x_prev, self.dx_prev, self.t_prev = None, 0.0, None


class OneEuroFilter2D:
    """2D One Euro Filter for position smoothing."""
    __slots__ = ('x_filter', 'y_filter')
    
    def __init__(self, freq: float = 30.0, min_cutoff: float = 1.0,
                 beta: float = 0.007, d_cutoff: float = 1.0):
        self.x_filter = OneEuroFilter(freq, min_cutoff, beta, d_cutoff)
        self.y_filter = OneEuroFilter(freq, min_cutoff, beta, d_cutoff)
    
    def filter(self, x: float, y: float, t: float) -> tuple[float, float]:
        return self.x_filter.filter(x, t), self.y_filter.filter(y, t)
    
    def reset(self) -> None:
        self.x_filter.reset()
        self.y_filter.reset()


@dataclass
class DetectorConfig:
    """Gesture detector configuration."""
    flick_velocity_threshold: float = 2.0
    flick_cooldown: float = 0.3
    
    # Index+thumb pinch scroll detection
    pinch_threshold: float = 0.045
    pinch_hold_time: float = 0.12
    pinch_scroll_sensitivity: float = 8.0
    
    # Middle+thumb pinch click detection
    middle_pinch_threshold: float = 0.05
    click_hold_time: float = 0.15  # Hold duration before click-and-hold starts
    click_tap_max_time: float = 0.2  # Max time for quick tap (single click)
    
    # Horizontal swipe detection (desktop switch)
    swipe_velocity_threshold: float = 1.5  # Horizontal velocity needed (lower = easier to trigger)
    swipe_cooldown: float = 0.6
    
    filter_freq: float = 30.0
    filter_min_cutoff: float = 1.0
    filter_beta: float = 0.005
    filter_d_cutoff: float = 1.0
    
    history_size: int = 10


@dataclass
class HandState:
    """Tracks state for a single hand."""
    positions: deque[tuple[float, float, float]] = field(default_factory=lambda: deque(maxlen=10))  # (x, y, t)
    wrist_positions: deque[tuple[float, float, float]] = field(default_factory=lambda: deque(maxlen=15))  # Wrist tracking for swipes
    pos_filter: OneEuroFilter2D | None = None
    last_flick_time: float = 0.0
    last_swipe_time: float = 0.0  # Horizontal swipe cooldown
    # Index+thumb pinch state (scroll)
    pinch_start_time: float = 0.0
    pinch_start_y: float = 0.0
    is_pinching: bool = False
    # Middle+thumb pinch state (click/click-hold)
    middle_pinch_start: float = 0.0
    is_middle_pinching: bool = False
    is_click_holding: bool = False  # True once click-hold has started
    # Pointing hysteresis - prevents flickering at boundary conditions
    was_pointing: bool = False
    pointing_confidence: float = 0.0  # EMA of pointing detection


class GestureDetector:
    """Detects gestures with two-hand drag support.
    
    - Left hand pointing: cursor control
    - Left hand flick: scroll
    - Left open palm + Right pointing: drag mode (right hand controls position)
    """
    __slots__ = ('config', '_hand_states', '_is_dragging', '_drag_position', '_filter_params')
    
    def __init__(self, config: DetectorConfig | None = None):
        self.config = config or DetectorConfig()
        self._hand_states: dict[str, HandState] = {}
        self._is_dragging = False
        self._drag_position: tuple[float, float] | None = None
        # Cache filter params to avoid repeated attribute access
        self._filter_params = (config.filter_freq, config.filter_min_cutoff, 
                               config.filter_beta, config.filter_d_cutoff) if config else (30.0, 1.0, 0.005, 1.0)
    
    def _get_state(self, hand: str) -> HandState:
        state = self._hand_states.get(hand)
        if state is None:
            state = HandState()
            state.pos_filter = OneEuroFilter2D(*self._filter_params)
            self._hand_states[hand] = state
        return state
    
    def _smooth_position(self, state: HandState, x: float, y: float, t: float) -> tuple[float, float]:
        pf = state.pos_filter
        if pf is None:
            state.pos_filter = pf = OneEuroFilter2D()
        return pf.filter(x, y, t)
    
    def _calculate_velocity(self, state: HandState) -> tuple[float, float]:
        positions = state.positions
        n = len(positions)
        if n < 3:
            return (0.0, 0.0)
        x1, y1, t1 = positions[max(0, n - 5)]
        x2, y2, t2 = positions[-1]
        dt = t2 - t1
        return ((x2 - x1) / dt, (y2 - y1) / dt) if dt > 0.001 else (0.0, 0.0)
    
    def _calculate_wrist_velocity_x(self, state: HandState) -> float:
        """Calculate horizontal wrist velocity for swipe detection."""
        positions = state.wrist_positions
        n = len(positions)
        if n < 4:
            return 0.0
        # Compare positions from ~6 samples ago to latest for swipe detection
        x1, _, t1 = positions[max(0, n - 8)]
        x2, _, t2 = positions[-1]
        dt = t2 - t1
        return (x2 - x1) / dt if dt > 0.02 else 0.0

    def detect_two_hands(self, hands: list[HandLandmarks]) -> list[GestureEvent]:
        """Main detection entry - handles both single and two-hand gestures."""
        now = time.time()
        
        # Separate hands (inline for speed)
        left_hand = right_hand = None
        for h in hands:
            hd = h.handedness
            if hd == 'Left':
                left_hand = h
            elif hd == 'Right':
                right_hand = h
        
        # TWO-HAND DRAG: Left open palm + Right pointing
        if left_hand and right_hand and left_hand.is_open_palm() and right_hand.is_pointing():
            state = self._get_state('Right')
            tip = right_hand.index_tip
            sx, sy = self._smooth_position(state, tip.x, tip.y, now)
            pos = (sx, sy)
            state.positions.append((sx, sy, now))
            velocity = self._calculate_velocity(state)
            conf = right_hand.confidence
            
            if not self._is_dragging:
                self._is_dragging = True
                self._drag_position = pos
                return [GestureEvent(Gesture.GRAB, GestureState.STARTED, conf, pos, velocity, now, 'Right')]
            self._drag_position = pos
            return [GestureEvent(Gesture.DRAGGING, GestureState.ONGOING, conf, pos, velocity, now, 'Right')]
        
        # Drag release
        if self._is_dragging:
            self._is_dragging = False
            pos = self._drag_position or (0.5, 0.5)
            self._drag_position = None
            self._hand_states.pop('Right', None)
            return [GestureEvent(Gesture.RELEASE, GestureState.ENDED, 0.9, pos, (0.0, 0.0), now, 'Right')]
        
        # Single-hand pointing/flick
        return self._detect_left_hand(left_hand, now) if left_hand else []
    
    def _detect_left_hand(self, hand: HandLandmarks, now: float) -> list[GestureEvent]:
        """Detect left hand gestures (point, flick, pinch scroll, middle-pinch select)."""
        state = self._get_state('Left')
        tip = hand.index_tip
        sx, sy = self._smooth_position(state, tip.x, tip.y, now)
        pos = (sx, sy)
        state.positions.append((sx, sy, now))
        velocity = self._calculate_velocity(state)
        conf = hand.confidence
        cfg = self.config
        
        # MIDDLE+THUMB PINCH = CLICK / CLICK-HOLD (for text selection, drag items)
        is_middle_pinching = hand.is_middle_pinching(cfg.middle_pinch_threshold)
        
        if is_middle_pinching:
            if not state.is_middle_pinching:
                # Middle pinch just started
                state.is_middle_pinching = True
                state.middle_pinch_start = now
                state.is_click_holding = False
            elif state.is_click_holding:
                # Already in click-hold mode - continue (for drag selection)
                return [GestureEvent(Gesture.CLICK_HOLD, GestureState.ONGOING, conf, pos, velocity, now, 'Left')]
            elif (now - state.middle_pinch_start) > cfg.click_hold_time:
                # Held long enough - start click-hold (mouse down)
                state.is_click_holding = True
                return [GestureEvent(Gesture.CLICK_HOLD, GestureState.STARTED, conf, pos, velocity, now, 'Left')]
            return []  # Still waiting to determine tap vs hold
        else:
            # Middle pinch released
            if state.is_middle_pinching:
                pinch_duration = now - state.middle_pinch_start
                was_holding = state.is_click_holding
                # Reset state
                state.is_middle_pinching = False
                state.middle_pinch_start = 0.0
                state.is_click_holding = False
                
                if was_holding:
                    # Was in click-hold - release it (mouse up)
                    return [GestureEvent(Gesture.CLICK_RELEASE, GestureState.ENDED, conf, pos, velocity, now, 'Left')]
                elif pinch_duration < cfg.click_tap_max_time:
                    # Quick tap - single click
                    return [GestureEvent(Gesture.CLICK, GestureState.INSTANT, conf, pos, velocity, now, 'Left')]
        
        # INDEX+THUMB PINCH = SCROLL (only when not middle-pinching)
        is_pinching = hand.is_pinching(cfg.pinch_threshold)
        
        if is_pinching:
            if not state.is_pinching:
                state.is_pinching = True
                state.pinch_start_time = now
                state.pinch_start_y = sy
            elif now - state.pinch_start_time > cfg.pinch_hold_time:
                dy = state.pinch_start_y - sy
                if abs(dy) > 0.01:
                    scroll_velocity = (0.0, dy * cfg.pinch_scroll_sensitivity)
                    state.pinch_start_y = sy
                    return [GestureEvent(Gesture.PINCH_SCROLL, GestureState.ONGOING, conf, pos, scroll_velocity, now, 'Left')]
            return []  # Still pinching index, suppress other gestures
        else:
            state.is_pinching = False
            state.pinch_start_time = 0.0
        
        # Flick up (scroll) - check before pointing
        if velocity[1] < -cfg.flick_velocity_threshold and now - state.last_flick_time > cfg.flick_cooldown:
            state.last_flick_time = now
            return [GestureEvent(Gesture.FLICK_UP, GestureState.INSTANT, conf, pos, velocity, now, 'Left')]
        
        # Track wrist for swipe detection (more stable than fingertip)
        wrist = hand.wrist
        state.wrist_positions.append((wrist.x, wrist.y, now))
        
        # Horizontal swipe (desktop switch) - uses wrist velocity, needs 2+ fingers extended
        if hand.fingers_extended_count >= 2 and now - state.last_swipe_time > cfg.swipe_cooldown:
            wrist_vx = self._calculate_wrist_velocity_x(state)
            if wrist_vx > cfg.swipe_velocity_threshold:
                state.last_swipe_time = now
                log.debug("swipe_detected", direction="left", velocity=wrist_vx)
                return [GestureEvent(Gesture.SWIPE_LEFT, GestureState.INSTANT, conf, pos, (wrist_vx, 0.0), now, 'Left')]
            elif wrist_vx < -cfg.swipe_velocity_threshold:
                state.last_swipe_time = now
                log.debug("swipe_detected", direction="right", velocity=wrist_vx)
                return [GestureEvent(Gesture.SWIPE_RIGHT, GestureState.INSTANT, conf, pos, (wrist_vx, 0.0), now, 'Left')]
        
        # Pointing (cursor move) with hysteresis to prevent flickering
        is_pointing_now = hand.is_pointing()
        
        # Update pointing confidence (EMA for smooth transitions)
        target = 1.0 if is_pointing_now else 0.0
        state.pointing_confidence = 0.7 * state.pointing_confidence + 0.3 * target
        
        # Hysteresis: easier to stay pointing than to start, easier to stop than to start
        if state.was_pointing:
            # Already pointing - use lower threshold to stay (sticky)
            is_pointing = state.pointing_confidence > 0.3
        else:
            # Not pointing - use higher threshold to start
            is_pointing = state.pointing_confidence > 0.6
        
        state.was_pointing = is_pointing
        
        if is_pointing:
            return [GestureEvent(Gesture.POINT, GestureState.ONGOING, conf, pos, velocity, now, 'Left')]
        
        return []
    
    def detect(self, hand: HandLandmarks) -> list[GestureEvent]:
        """Single hand detection - delegates to detect_two_hands."""
        return self.detect_two_hands([hand])
    
    def reset(self, hand: str | None = None) -> None:
        if hand:
            self._hand_states.pop(hand, None)
        else:
            self._hand_states.clear()
        if not hand or hand == 'Right':
            self._is_dragging = False
            self._drag_position = None
    
    def get_pointing_state(self, hand: str = "Left") -> bool:
        """Returns True if hand is in pointing mode (not dragging)."""
        return not self._is_dragging
    
    @property
    def is_dragging(self) -> bool:
        return self._is_dragging
