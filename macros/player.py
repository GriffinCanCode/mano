"""Macro player - replays recorded macro sequences."""
from __future__ import annotations
import time
import threading
from dataclasses import dataclass
from typing import Callable

from logging_config import get_logger
from controls import MouseController, KeyboardController
from .types import Macro, MacroEvent, MacroEventType

log = get_logger("mano.macros.player")


@dataclass 
class PlayerConfig:
    """Player configuration."""
    playback_speed: float = 1.0  # 1.0 = normal, 2.0 = 2x speed
    min_delay: float = 0.001  # Minimum delay between events
    smooth_moves: bool = True  # Use smooth cursor movement


class MacroPlayer:
    """Replays macro sequences with timing."""
    
    def __init__(self, config: PlayerConfig | None = None):
        self.config = config or PlayerConfig()
        self._playing = False
        self._paused = False
        self._stop_requested = False
        self._current_macro: Macro | None = None
        self._current_event_idx = 0
        self._callbacks: list[Callable[[str, Macro | None], None]] = []
        self._play_thread: threading.Thread | None = None
        
        # Controllers
        self._mouse = MouseController()
        self._keyboard = KeyboardController
    
    @property
    def is_playing(self) -> bool:
        return self._playing
    
    @property
    def is_paused(self) -> bool:
        return self._paused
    
    @property
    def progress(self) -> float:
        """Playback progress (0-1)."""
        if not self._current_macro or not self._current_macro.events:
            return 0.0
        return self._current_event_idx / len(self._current_macro.events)
    
    def register_callback(self, cb: Callable[[str, Macro | None], None]) -> None:
        """Register status callback (playback_started, playback_finished, etc)."""
        self._callbacks.append(cb)
    
    def _emit(self, status: str) -> None:
        for cb in self._callbacks:
            cb(status, self._current_macro)
    
    def play(self, macro: Macro, speed: float | None = None, blocking: bool = False) -> bool:
        """Start macro playback. Returns False if already playing."""
        if self._playing:
            return False
        
        self._current_macro = macro
        self._current_event_idx = 0
        self._stop_requested = False
        self._paused = False
        
        if speed is not None:
            self.config.playback_speed = speed
        
        if blocking:
            self._play_loop()
        else:
            self._play_thread = threading.Thread(target=self._play_loop, daemon=True)
            self._play_thread.start()
        
        return True
    
    def _play_loop(self) -> None:
        """Main playback loop."""
        if not self._current_macro:
            return
        
        self._playing = True
        log.info("macro_playback_started", name=self._current_macro.name, events=len(self._current_macro.events))
        self._emit("playback_started")
        
        events = self._current_macro.events
        speed = self.config.playback_speed
        
        try:
            prev_timestamp = 0.0
            for i, event in enumerate(events):
                if self._stop_requested:
                    break
                
                # Handle pause
                while self._paused and not self._stop_requested:
                    time.sleep(0.05)
                
                self._current_event_idx = i
                
                # Wait for event timing (adjusted for speed)
                delay = (event.timestamp - prev_timestamp) / speed
                if delay > self.config.min_delay:
                    time.sleep(delay)
                prev_timestamp = event.timestamp
                
                # Execute event
                self._execute_event(event)
            
            log.info("macro_playback_finished", name=self._current_macro.name)
            self._emit("playback_finished")
        except Exception as e:
            log.exception("macro_playback_error", error=str(e))
            self._emit("playback_error")
        finally:
            self._playing = False
            self._current_macro = None
    
    def _execute_event(self, event: MacroEvent) -> None:
        """Execute a single macro event."""
        data = event.data
        
        match event.event_type:
            case MacroEventType.MOUSE_MOVE:
                self._mouse.move_to(data['x'], data['y'], smooth=self.config.smooth_moves)
            
            case MacroEventType.MOUSE_CLICK:
                if 'x' in data and 'y' in data and data['x'] and data['y']:
                    self._mouse.move_to(data['x'], data['y'], smooth=False)
                self._mouse.click(data.get('button', 'left'))
            
            case MacroEventType.MOUSE_DOUBLE_CLICK:
                if 'x' in data and 'y' in data and data['x'] and data['y']:
                    self._mouse.move_to(data['x'], data['y'], smooth=False)
                self._mouse.double_click()
            
            case MacroEventType.MOUSE_DRAG_START:
                self._mouse.move_to(data['x'], data['y'], smooth=False)
                self._mouse.start_drag()
            
            case MacroEventType.MOUSE_DRAG_END:
                self._mouse.move_to(data['x'], data['y'], smooth=False)
                self._mouse.end_drag()
            
            case MacroEventType.MOUSE_SCROLL:
                self._mouse.scroll(data.get('dy', 0), data.get('dx', 0))
            
            case MacroEventType.KEY_PRESS:
                self._keyboard.press_key(data['key'], data.get('modifiers'))
            
            case MacroEventType.KEY_TYPE:
                self._keyboard.type_text(data['text'])
            
            case MacroEventType.DELAY:
                time.sleep(data.get('duration', 0))
    
    def pause(self) -> None:
        """Pause playback."""
        if self._playing and not self._paused:
            self._paused = True
            self._emit("playback_paused")
    
    def resume(self) -> None:
        """Resume paused playback."""
        if self._playing and self._paused:
            self._paused = False
            self._emit("playback_resumed")
    
    def stop(self) -> None:
        """Stop playback."""
        if self._playing:
            self._stop_requested = True
            self._paused = False  # Unpause to allow loop to exit
            if self._play_thread:
                self._play_thread.join(timeout=1.0)
            self._emit("playback_stopped")
