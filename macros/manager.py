"""Macro manager - persistence, trigger binding, and orchestration."""
from __future__ import annotations
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from logging_config import get_logger
from gestures.types import Gesture, GestureEvent, GestureState
from .types import Macro
from .recorder import MacroRecorder, RecorderConfig
from .player import MacroPlayer, PlayerConfig

log = get_logger("mano.macros.manager")


@dataclass
class MacroConfig:
    """Macro system configuration."""
    enabled: bool = True
    storage_path: str = "~/.mano/macros"
    record_trigger: str = "THUMBS_UP"  # Gesture to start/stop recording
    max_macros: int = 50
    playback_speed: float = 1.0
    record_mouse_moves: bool = True  # Whether to record cursor movement


class MacroManager:
    """Manages macro recording, playback, persistence, and gesture triggers."""
    
    def __init__(self, config: MacroConfig | None = None):
        self.config = config or MacroConfig()
        self._storage_path = Path(self.config.storage_path).expanduser()
        self._storage_path.mkdir(parents=True, exist_ok=True)
        
        self._recorder = MacroRecorder(RecorderConfig())
        self._player = MacroPlayer(PlayerConfig(playback_speed=self.config.playback_speed))
        
        # Loaded macros: name -> Macro
        self._macros: dict[str, Macro] = {}
        # Gesture -> macro name bindings
        self._trigger_bindings: dict[str, str] = {}
        
        # Callbacks for UI feedback
        self._status_callbacks: list[Callable[[str, str], None]] = []
        
        # Load saved macros
        self._load_all()
        
        # Wire up internal callbacks
        self._recorder.register_callback(self._on_recorder_status)
        self._player.register_callback(self._on_player_status)
    
    @property
    def is_recording(self) -> bool:
        return self._recorder.is_recording
    
    @property
    def is_playing(self) -> bool:
        return self._player.is_playing
    
    @property
    def macros(self) -> dict[str, Macro]:
        return self._macros.copy()
    
    @property
    def trigger_bindings(self) -> dict[str, str]:
        return self._trigger_bindings.copy()
    
    def register_status_callback(self, cb: Callable[[str, str], None]) -> None:
        """Register callback for status updates (status, message)."""
        self._status_callbacks.append(cb)
    
    def _emit_status(self, status: str, message: str = "") -> None:
        for cb in self._status_callbacks:
            cb(status, message)
    
    def _on_recorder_status(self, status: str) -> None:
        self._emit_status(status, f"Macro {status.replace('_', ' ')}")
    
    def _on_player_status(self, status: str, macro: Macro | None) -> None:
        msg = f"{macro.name}: {status.replace('_', ' ')}" if macro else status
        self._emit_status(status, msg)
    
    # === Recording API ===
    
    def start_recording(self, initial_pos: tuple[int, int] | None = None) -> bool:
        """Start recording a new macro."""
        if self._player.is_playing:
            self._player.stop()
        return self._recorder.start(initial_pos)
    
    def stop_recording(self, name: str | None = None) -> Macro | None:
        """Stop recording and save macro. Auto-generates name if not provided."""
        if not self._recorder.is_recording:
            return None
        
        name = name or f"Macro_{len(self._macros) + 1}"
        macro = self._recorder.stop(name)
        
        if macro:
            self.save_macro(macro)
        return macro
    
    def cancel_recording(self) -> None:
        """Cancel recording without saving."""
        self._recorder.cancel()
    
    def toggle_recording(self, initial_pos: tuple[int, int] | None = None) -> bool:
        """Toggle recording on/off. Returns True if now recording."""
        if self._recorder.is_recording:
            self.stop_recording()
            return False
        return self.start_recording(initial_pos)
    
    # === Recording event passthrough ===
    
    def record_move(self, x: int, y: int) -> None:
        if self.config.record_mouse_moves:
            self._recorder.record_move(x, y)
    
    def record_click(self, button: str = "left", pos: tuple[int, int] | None = None) -> None:
        self._recorder.record_click(button, pos)
    
    def record_double_click(self, pos: tuple[int, int] | None = None) -> None:
        self._recorder.record_double_click(pos)
    
    def record_drag_start(self, pos: tuple[int, int]) -> None:
        self._recorder.record_drag_start(pos)
    
    def record_drag_end(self, pos: tuple[int, int]) -> None:
        self._recorder.record_drag_end(pos)
    
    def record_scroll(self, dy: int, dx: int = 0) -> None:
        self._recorder.record_scroll(dy, dx)
    
    def record_key(self, key: str, modifiers: list[str] | None = None) -> None:
        self._recorder.record_key(key, modifiers)
    
    def record_text(self, text: str) -> None:
        self._recorder.record_text(text)
    
    # === Playback API ===
    
    def play_macro(self, name: str, speed: float | None = None) -> bool:
        """Play a macro by name."""
        macro = self._macros.get(name)
        if not macro:
            log.warning("macro_not_found", name=name)
            return False
        
        if self._recorder.is_recording:
            self._recorder.cancel()
        
        return self._player.play(macro, speed)
    
    def stop_playback(self) -> None:
        """Stop current playback."""
        self._player.stop()
    
    def pause_playback(self) -> None:
        """Pause current playback."""
        self._player.pause()
    
    def resume_playback(self) -> None:
        """Resume paused playback."""
        self._player.resume()
    
    # === Gesture trigger binding ===
    
    def bind_trigger(self, gesture_name: str, macro_name: str) -> bool:
        """Bind a gesture to trigger a macro."""
        if macro_name not in self._macros:
            return False
        
        self._trigger_bindings[gesture_name] = macro_name
        self._macros[macro_name].trigger_gesture = gesture_name
        self._save_bindings()
        self.save_macro(self._macros[macro_name])
        log.info("macro_trigger_bound", gesture=gesture_name, macro=macro_name)
        return True
    
    def unbind_trigger(self, gesture_name: str) -> bool:
        """Remove trigger binding for a gesture."""
        if gesture_name not in self._trigger_bindings:
            return False
        
        macro_name = self._trigger_bindings.pop(gesture_name)
        if macro_name in self._macros:
            self._macros[macro_name].trigger_gesture = None
            self.save_macro(self._macros[macro_name])
        
        self._save_bindings()
        log.info("macro_trigger_unbound", gesture=gesture_name)
        return True
    
    def process_gesture(self, event: GestureEvent) -> bool:
        """Process gesture for recording toggle or macro trigger. Returns True if handled."""
        gesture_name = event.gesture.name
        
        # Check for recording toggle gesture
        if gesture_name == self.config.record_trigger and event.state == GestureState.INSTANT:
            pos = MouseController.get_position() if hasattr(MouseController, 'get_position') else None
            self.toggle_recording(pos)
            return True
        
        # Check for macro trigger gestures (only on INSTANT state)
        if event.state == GestureState.INSTANT and gesture_name in self._trigger_bindings:
            macro_name = self._trigger_bindings[gesture_name]
            self.play_macro(macro_name)
            return True
        
        return False
    
    # === Persistence ===
    
    def save_macro(self, macro: Macro) -> bool:
        """Save macro to disk."""
        self._macros[macro.name] = macro
        path = self._storage_path / f"{macro.name}.json"
        try:
            path.write_text(macro.to_json())
            log.info("macro_saved", name=macro.name, path=str(path))
            return True
        except Exception as e:
            log.error("macro_save_failed", name=macro.name, error=str(e))
            return False
    
    def delete_macro(self, name: str) -> bool:
        """Delete macro from disk."""
        if name not in self._macros:
            return False
        
        # Remove trigger binding if exists
        macro = self._macros[name]
        if macro.trigger_gesture:
            self._trigger_bindings.pop(macro.trigger_gesture, None)
            self._save_bindings()
        
        # Remove from memory and disk
        del self._macros[name]
        path = self._storage_path / f"{name}.json"
        if path.exists():
            path.unlink()
        
        log.info("macro_deleted", name=name)
        return True
    
    def _load_all(self) -> None:
        """Load all macros from storage."""
        for path in self._storage_path.glob("*.json"):
            if path.name == "_bindings.json":
                continue
            try:
                macro = Macro.from_json(path.read_text())
                self._macros[macro.name] = macro
                if macro.trigger_gesture:
                    self._trigger_bindings[macro.trigger_gesture] = macro.name
            except Exception as e:
                log.warning("macro_load_failed", path=str(path), error=str(e))
        
        # Load bindings separately (in case macros were edited externally)
        self._load_bindings()
        log.info("macros_loaded", count=len(self._macros))
    
    def _save_bindings(self) -> None:
        """Save trigger bindings to disk."""
        path = self._storage_path / "_bindings.json"
        try:
            path.write_text(json.dumps(self._trigger_bindings, indent=2))
        except Exception as e:
            log.error("bindings_save_failed", error=str(e))
    
    def _load_bindings(self) -> None:
        """Load trigger bindings from disk."""
        path = self._storage_path / "_bindings.json"
        if not path.exists():
            return
        try:
            bindings = json.loads(path.read_text())
            # Only keep bindings for macros that exist
            self._trigger_bindings = {
                g: m for g, m in bindings.items() 
                if m in self._macros
            }
        except Exception as e:
            log.warning("bindings_load_failed", error=str(e))
    
    def list_macros(self) -> list[dict]:
        """List all macros with metadata."""
        return [
            {
                'name': m.name,
                'events': m.event_count,
                'duration': f"{m.duration:.1f}s",
                'trigger': m.trigger_gesture,
                'description': m.description
            }
            for m in self._macros.values()
        ]


# Import MouseController for position tracking
try:
    from controls import MouseController
except ImportError:
    MouseController = None
