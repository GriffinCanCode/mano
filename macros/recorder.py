"""Macro recorder - captures mouse/keyboard events into sequences."""
from __future__ import annotations
import time
from dataclasses import dataclass
from typing import Callable

from logging_config import get_logger
from .types import MacroEvent, MacroEventType, Macro

log = get_logger("mano.macros.recorder")


@dataclass
class RecorderConfig:
    """Recorder configuration."""
    max_events: int = 1000  # Max events per macro
    max_duration: float = 300.0  # Max recording duration (5 min)
    min_move_distance: int = 5  # Min pixels between move events
    move_sample_interval: float = 0.033  # ~30fps for moves


class MacroRecorder:
    """Records mouse/keyboard events into macro sequences."""
    
    def __init__(self, config: RecorderConfig | None = None):
        self.config = config or RecorderConfig()
        self._recording = False
        self._start_time = 0.0
        self._events: list[MacroEvent] = []
        self._last_pos: tuple[int, int] = (0, 0)
        self._last_move_time = 0.0
        self._callbacks: list[Callable[[str], None]] = []  # Status callbacks
    
    @property
    def is_recording(self) -> bool:
        return self._recording
    
    @property
    def events(self) -> list[MacroEvent]:
        return self._events
    
    @property
    def elapsed(self) -> float:
        return time.time() - self._start_time if self._recording else 0.0
    
    def register_callback(self, cb: Callable[[str], None]) -> None:
        """Register status callback (recording_started, recording_stopped, etc)."""
        self._callbacks.append(cb)
    
    def _emit(self, status: str) -> None:
        for cb in self._callbacks:
            cb(status)
    
    def start(self, initial_pos: tuple[int, int] | None = None) -> bool:
        """Start recording a new macro."""
        if self._recording:
            return False
        
        self._recording = True
        self._start_time = time.time()
        self._events = []
        self._last_pos = initial_pos or (0, 0)
        self._last_move_time = 0.0
        
        log.info("macro_recording_started")
        self._emit("recording_started")
        return True
    
    def stop(self, name: str = "Untitled") -> Macro | None:
        """Stop recording and return the macro."""
        if not self._recording:
            return None
        
        self._recording = False
        duration = time.time() - self._start_time
        
        if not self._events:
            log.warning("macro_empty", message="No events recorded")
            self._emit("recording_empty")
            return None
        
        macro = Macro(name=name, events=self._events.copy())
        log.info("macro_recording_stopped", events=len(self._events), duration=f"{duration:.1f}s")
        self._emit("recording_stopped")
        return macro
    
    def cancel(self) -> None:
        """Cancel recording without saving."""
        if self._recording:
            self._recording = False
            self._events = []
            log.info("macro_recording_cancelled")
            self._emit("recording_cancelled")
    
    def _timestamp(self) -> float:
        """Get relative timestamp from recording start."""
        return time.time() - self._start_time
    
    def _check_limits(self) -> bool:
        """Check if recording limits are exceeded."""
        if len(self._events) >= self.config.max_events:
            log.warning("macro_max_events", max=self.config.max_events)
            return False
        if self.elapsed > self.config.max_duration:
            log.warning("macro_max_duration", max=self.config.max_duration)
            return False
        return True
    
    def record_move(self, x: int, y: int) -> None:
        """Record mouse movement (throttled)."""
        if not self._recording or not self._check_limits():
            return
        
        now = time.time()
        # Throttle move events
        if now - self._last_move_time < self.config.move_sample_interval:
            return
        
        # Skip tiny movements
        dx, dy = abs(x - self._last_pos[0]), abs(y - self._last_pos[1])
        if dx < self.config.min_move_distance and dy < self.config.min_move_distance:
            return
        
        self._events.append(MacroEvent(
            event_type=MacroEventType.MOUSE_MOVE,
            timestamp=self._timestamp(),
            data={'x': x, 'y': y}
        ))
        self._last_pos = (x, y)
        self._last_move_time = now
    
    def record_click(self, button: str = "left", pos: tuple[int, int] | None = None) -> None:
        """Record mouse click."""
        if not self._recording or not self._check_limits():
            return
        
        self._events.append(MacroEvent(
            event_type=MacroEventType.MOUSE_CLICK,
            timestamp=self._timestamp(),
            data={'button': button, 'x': pos[0] if pos else 0, 'y': pos[1] if pos else 0}
        ))
        log.debug("macro_event", event="click", button=button)
    
    def record_double_click(self, pos: tuple[int, int] | None = None) -> None:
        """Record double click."""
        if not self._recording or not self._check_limits():
            return
        
        self._events.append(MacroEvent(
            event_type=MacroEventType.MOUSE_DOUBLE_CLICK,
            timestamp=self._timestamp(),
            data={'x': pos[0] if pos else 0, 'y': pos[1] if pos else 0}
        ))
        log.debug("macro_event", event="double_click")
    
    def record_drag_start(self, pos: tuple[int, int]) -> None:
        """Record drag start."""
        if not self._recording or not self._check_limits():
            return
        
        self._events.append(MacroEvent(
            event_type=MacroEventType.MOUSE_DRAG_START,
            timestamp=self._timestamp(),
            data={'x': pos[0], 'y': pos[1]}
        ))
        log.debug("macro_event", event="drag_start")
    
    def record_drag_end(self, pos: tuple[int, int]) -> None:
        """Record drag end."""
        if not self._recording or not self._check_limits():
            return
        
        self._events.append(MacroEvent(
            event_type=MacroEventType.MOUSE_DRAG_END,
            timestamp=self._timestamp(),
            data={'x': pos[0], 'y': pos[1]}
        ))
        log.debug("macro_event", event="drag_end")
    
    def record_scroll(self, dy: int, dx: int = 0) -> None:
        """Record scroll event."""
        if not self._recording or not self._check_limits():
            return
        
        self._events.append(MacroEvent(
            event_type=MacroEventType.MOUSE_SCROLL,
            timestamp=self._timestamp(),
            data={'dy': dy, 'dx': dx}
        ))
        log.debug("macro_event", event="scroll", dy=dy)
    
    def record_key(self, key: str, modifiers: list[str] | None = None) -> None:
        """Record key press."""
        if not self._recording or not self._check_limits():
            return
        
        self._events.append(MacroEvent(
            event_type=MacroEventType.KEY_PRESS,
            timestamp=self._timestamp(),
            data={'key': key, 'modifiers': modifiers or []}
        ))
        log.debug("macro_event", event="key", key=key)
    
    def record_text(self, text: str) -> None:
        """Record text typing."""
        if not self._recording or not self._check_limits():
            return
        
        self._events.append(MacroEvent(
            event_type=MacroEventType.KEY_TYPE,
            timestamp=self._timestamp(),
            data={'text': text}
        ))
        log.debug("macro_event", event="type", text=text[:20])
    
    def record_delay(self, seconds: float) -> None:
        """Explicitly record a delay."""
        if not self._recording or not self._check_limits():
            return
        
        self._events.append(MacroEvent(
            event_type=MacroEventType.DELAY,
            timestamp=self._timestamp(),
            data={'duration': seconds}
        ))
