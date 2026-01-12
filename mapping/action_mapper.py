"""Maps gestures to system actions."""
from __future__ import annotations
from dataclasses import dataclass
from typing import Callable
import time
import math

from logging_config import get_logger
from gestures.types import Gesture, GestureState, GestureEvent
from controls import MouseController, WindowController, KeyboardController, ScreenInfo
from controls.snap_targets import SnapTargetDetector, SnapTarget, SnapConfig

log = get_logger("mano.actions")

# Pre-compute for hot path
_SQRT = math.sqrt


class ScreenSpaceFilter:
    """Low-latency jitter filter with smooth multi-monitor support.
    
    Key features:
    - Near 1:1 tracking for intentional movements
    - Jitter filtering for hand tremor
    - Smooth transitions across monitor boundaries (no glitches)
    - Velocity clamping prevents runaway acceleration
    """
    __slots__ = ('x', 'y', 'vx', 'vy', 'last_t', 'initialized', '_jitter_thresh', 
                 '_max_vel', '_smoothing')
    
    def __init__(self, jitter_threshold: float = 3.0, max_velocity: float = 4000.0,
                 smoothing: float = 0.15):
        self.x = self.y = 0.0
        self.vx = self.vy = 0.0
        self.last_t = 0.0
        self.initialized = False
        self._jitter_thresh = jitter_threshold * jitter_threshold
        self._max_vel = max_velocity  # Clamp to prevent monitor-boundary spikes
        self._smoothing = smoothing   # Base smoothing for consistent feel
    
    def filter(self, x: float, y: float, now: float) -> tuple[int, int]:
        if not self.initialized:
            self.x, self.y, self.last_t, self.initialized = x, y, now, True
            return int(x), int(y)
        
        dt = now - self.last_t
        if dt < 1e-6:
            return int(self.x), int(self.y)
        self.last_t = now
        
        dx, dy = x - self.x, y - self.y
        dist_sq = dx*dx + dy*dy
        
        # Micro-jitter deadzone - only blocks tiny tremors
        if dist_sq < self._jitter_thresh:
            return int(self.x), int(self.y)
        
        dist = _SQRT(dist_sq)
        inv_dt = 1.0 / dt
        
        # Raw velocity with clamping to prevent monitor-boundary spikes
        raw_vx = min(self._max_vel, max(-self._max_vel, dx * inv_dt))
        raw_vy = min(self._max_vel, max(-self._max_vel, dy * inv_dt))
        
        # Detect large jumps (likely monitor boundary) - use heavier smoothing
        is_boundary_jump = dist > 100  # Large position change
        
        if is_boundary_jump:
            # Boundary crossing: reset velocity, use direct tracking
            self.vx = self.vy = 0.0
            self.x, self.y = x, y
        else:
            # Normal tracking with velocity-adaptive smoothing
            # Faster EMA for velocity (0.5/0.5 - balanced response)
            self.vx = 0.5 * raw_vx + 0.5 * self.vx
            self.vy = 0.5 * raw_vy + 0.5 * self.vy
            
            speed = _SQRT(self.vx*self.vx + self.vy*self.vy)
            
            # Adaptive smoothing: less smoothing at higher speeds for responsiveness
            # Range: 0.15 (slow) -> 0.02 (fast) 
            adaptive_smooth = max(0.02, self._smoothing * (1.0 - min(speed / 2000.0, 0.9)))
            
            # Exponential smoothing (lerp towards target)
            blend = 1.0 - adaptive_smooth
            self.x += dx * blend
            self.y += dy * blend
        
        return int(self.x), int(self.y)
    
    def reset(self) -> None:
        self.initialized = False
        self.vx = self.vy = 0.0
    
    @property
    def velocity(self) -> tuple[float, float]:
        """Current velocity for visual effects."""
        return (self.vx, self.vy)
    
    @property
    def speed(self) -> float:
        """Current speed magnitude."""
        return _SQRT(self.vx*self.vx + self.vy*self.vy)


@dataclass
class ActionConfig:
    """Action mapper configuration."""
    cursor_enabled: bool = True
    cursor_sensitivity: float = 2.2
    cursor_deadzone: float = 0.02
    drag_smoothing: float = 0.85
    drag_velocity_scale: float = 2.0
    
    click_enabled: bool = True
    drag_enabled: bool = True
    window_drag: bool = True
    click_enabled: bool = True  # Single click via middle pinch tap
    click_hold_enabled: bool = True  # Click-and-hold for text selection
    
    scroll_enabled: bool = True
    scroll_base_speed: float = 1.5
    scroll_max_speed: float = 12.0
    
    # Snap-to-target accessibility settings
    snap_enabled: bool = True
    snap_radius: int = 50          # Distance to start snapping (px)
    snap_strength: float = 0.6     # Pull strength (0-1)
    snap_sticky_radius: int = 30   # Distance to stay locked once snapped
    snap_dwell_ms: int = 80        # Hover time before snap engages
    
    active_zone: tuple[float, float, float, float] = (0.2, 0.2, 0.8, 0.8)
    
    swipe_enabled: bool = True
    swipe_cooldown: float = 0.5


class ActionMapper:
    """Maps detected gestures to system control actions.
    
    Gesture mapping:
    - POINT (Left hand): Cursor movement with snap-to-target
    - GRAB/DRAGGING (Two-hand): Window/element drag
    - FLICK_UP (Left hand): Scroll
    """
    __slots__ = ('config', 'mouse', 'window', 'keyboard', '_total_bounds', '_is_grabbing', 
                 '_is_pointing', '_is_click_holding', '_last_cursor_pos', '_hover_pos', '_point_filter', '_drag_filter',
                 '_custom_handlers', '_az', '_tb_x', '_tb_y', '_tb_w', '_tb_h', '_snap_detector',
                 '_current_snap_target')
    
    def __init__(self, config: ActionConfig | None = None):
        self.config = config or ActionConfig()
        
        self.mouse = MouseController()
        self.window = WindowController()
        self.keyboard = KeyboardController()
        
        tb = ScreenInfo.total_bounds()
        self._total_bounds = tb
        # Pre-extract for hot path
        self._tb_x, self._tb_y, self._tb_w, self._tb_h = tb.x, tb.y, tb.width, tb.height
        
        self._is_grabbing = self._is_pointing = self._is_click_holding = False
        self._last_cursor_pos: tuple[int, int] | None = None
        self._hover_pos: tuple[int, int] | None = None
        
        cfg = self.config
        # Pointing: responsive with light smoothing, handles monitor boundaries
        self._point_filter = ScreenSpaceFilter(jitter_threshold=3.0, max_velocity=4000.0, smoothing=0.12)
        # Dragging: slightly more smoothing for stable window movement
        self._drag_filter = ScreenSpaceFilter(jitter_threshold=4.0, max_velocity=3000.0, smoothing=0.18)
        
        # Snap-to-target for accessibility
        self._snap_detector = SnapTargetDetector(SnapConfig(
            enabled=cfg.snap_enabled,
            snap_radius=cfg.snap_radius,
            snap_strength=cfg.snap_strength,
            sticky_radius=cfg.snap_sticky_radius,
            min_dwell_ms=cfg.snap_dwell_ms,
        ))
        self._current_snap_target: SnapTarget | None = None
        
        self._custom_handlers: dict[Gesture, Callable[[GestureEvent], None]] = {}
        # Cache active zone for hot path
        self._az = cfg.active_zone
    
    def register_handler(self, gesture: Gesture, handler: Callable[[GestureEvent], None]) -> None:
        self._custom_handlers[gesture] = handler
    
    def _normalize_to_screen(self, x: float, y: float) -> tuple[int, int]:
        az = self._az
        # Inline clamp for speed
        nx = (x - az[0]) / (az[2] - az[0])
        ny = (y - az[1]) / (az[3] - az[1])
        nx = 0.0 if nx < 0.0 else (1.0 if nx > 1.0 else nx)
        ny = 0.0 if ny < 0.0 else (1.0 if ny > 1.0 else ny)
        return int(self._tb_x + nx * self._tb_w), int(self._tb_y + ny * self._tb_h)
    
    def process_event(self, event: GestureEvent) -> str | None:
        handler = self._custom_handlers.get(event.gesture)
        if handler:
            handler(event)
            return f"custom:{event.gesture.name}"
        return self._handle_gesture(event)
    
    def _handle_gesture(self, event: GestureEvent) -> str | None:
        gesture, state, now = event.gesture, event.state, event.timestamp
        cfg = self.config
        
        # POINTING (Left hand cursor movement) - only when not dragging or click-holding
        if gesture == Gesture.POINT and cfg.cursor_enabled and not self._is_grabbing and not self._is_click_holding:
            raw_x, raw_y = self._normalize_to_screen(*event.position)
            screen_x, screen_y = self._point_filter.filter(float(raw_x), float(raw_y), now)
            
            # Apply snap-to-target for accessibility (helps with shaky hands)
            snap_target, (snap_x, snap_y) = self._snap_detector.find_snap_target(screen_x, screen_y, now)
            self._current_snap_target = snap_target
            
            # Use snapped position if we found a target
            final_x, final_y = (snap_x, snap_y) if snap_target else (screen_x, screen_y)
            
            last = self._last_cursor_pos
            if last:
                dx, dy = final_x - last[0], final_y - last[1]
                if dx*dx + dy*dy < 25:  # 5*5, avoid abs()
                    return "pointing" if not snap_target else "snapping"
            
            self._last_cursor_pos = self._hover_pos = (final_x, final_y)
            self._is_pointing = True
            self.mouse.move_to(final_x, final_y, smooth=False)
            return "snapping" if self._snap_detector.is_snapped else "pointing"
        
        # TWO-HAND DRAG START
        if gesture == Gesture.GRAB and cfg.drag_enabled and state == GestureState.STARTED:
            self._is_grabbing, self._is_pointing = True, False
            self._drag_filter.reset()
            
            raw_x, raw_y = self._normalize_to_screen(*event.position)
            self._drag_filter.filter(float(raw_x), float(raw_y), now)
            
            if cfg.window_drag:
                self.window.grab_window_at(raw_x, raw_y)
            self.mouse.start_drag()
            return "grab_start"
        
        # DRAGGING
        if gesture == Gesture.DRAGGING and self._is_grabbing:
            raw_x, raw_y = self._normalize_to_screen(*event.position)
            screen_x, screen_y = self._drag_filter.filter(float(raw_x), float(raw_y), now)
            
            last = self._last_cursor_pos
            if last:
                dx, dy = screen_x - last[0], screen_y - last[1]
                if dx*dx + dy*dy < 16:  # 4*4
                    return "dragging"
            
            self._last_cursor_pos = (screen_x, screen_y)
            if self.window.has_grabbed_window:
                self.window.move_grabbed_window(screen_x, screen_y)
            self.mouse.move_to(screen_x, screen_y, smooth=False)
            return "dragging"
        
        # RELEASE
        if gesture == Gesture.RELEASE and self._is_grabbing:
            self._is_grabbing = self._is_pointing = False
            self._last_cursor_pos = None
            self._drag_filter.reset()
            self._point_filter.reset()
            self.window.release_window()
            self.mouse.end_drag()
            return "release"
        
        # SCROLL (flick)
        if gesture == Gesture.FLICK_UP and cfg.scroll_enabled:
            self.mouse.scroll(int(-cfg.scroll_max_speed))
            return "scroll_down"
        
        # PINCH SCROLL (pinch + move hand up/down)
        if gesture == Gesture.PINCH_SCROLL and cfg.scroll_enabled:
            scroll_amount = int(event.velocity[1] * cfg.scroll_max_speed)
            if scroll_amount != 0:
                self.mouse.scroll(scroll_amount)
                return "scroll_up" if scroll_amount > 0 else "scroll_down"
        
        # SINGLE CLICK (quick middle pinch tap)
        if gesture == Gesture.CLICK and cfg.click_enabled:
            self.mouse.click()
            return "click"
        
        # CLICK-AND-HOLD START (for text selection, drag items)
        if gesture == Gesture.CLICK_HOLD and state == GestureState.STARTED and cfg.click_hold_enabled:
            self._is_click_holding = True
            self.mouse.start_drag()
            return "click_hold_start"
        
        # CLICK-AND-HOLD ONGOING (move while holding mouse down)
        if gesture == Gesture.CLICK_HOLD and state == GestureState.ONGOING and self._is_click_holding:
            raw_x, raw_y = self._normalize_to_screen(*event.position)
            screen_x, screen_y = self._point_filter.filter(float(raw_x), float(raw_y), now)
            self._last_cursor_pos = (screen_x, screen_y)
            self.mouse.move_to(screen_x, screen_y, smooth=False)
            return "click_hold"
        
        # CLICK-AND-HOLD RELEASE (mouse up)
        if gesture == Gesture.CLICK_RELEASE and self._is_click_holding:
            self._is_click_holding = False
            self.mouse.end_drag()
            return "click_release"
        
        # HORIZONTAL SWIPE (desktop switch - matches trackpad behavior)
        # Swipe left → go to next desktop (right), swipe right → go to previous (left)
        if gesture == Gesture.SWIPE_LEFT and cfg.swipe_enabled:
            log.info("desktop_switch", direction="right")
            self.keyboard.desktop_right()
            return "desktop_right"
        
        if gesture == Gesture.SWIPE_RIGHT and cfg.swipe_enabled:
            log.info("desktop_switch", direction="left")
            self.keyboard.desktop_left()
            return "desktop_left"
        
        return None
    
    @property
    def is_grabbing(self) -> bool:
        return self._is_grabbing
    
    @property
    def is_click_holding(self) -> bool:
        """Whether in click-and-hold mode (for text selection)."""
        return self._is_click_holding
    
    @property
    def hover_position(self) -> tuple[int, int] | None:
        return self._hover_pos
    
    @property
    def snap_target(self) -> SnapTarget | None:
        """Current snap target (if any) for overlay visualization."""
        return self._current_snap_target
    
    @property
    def is_snapped(self) -> bool:
        """Whether cursor is currently snapped to a target."""
        return self._snap_detector.is_snapped
    
    @property
    def cursor_speed(self) -> float:
        """Current cursor speed for visual effects (px/sec)."""
        return self._point_filter.speed