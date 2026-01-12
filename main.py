#!/usr/bin/env python3
"""
Mano - Hand Gesture Control System for macOS
Control your Mac with natural hand gestures.
"""
from __future__ import annotations
import argparse
import sys
import time
from pathlib import Path

# Add project root to path for imports
sys.path.insert(0, str(Path(__file__).parent))

from logging_config import configure_logging, get_logger
from vision import Camera, HandTracker
from gestures import GestureDetector
from mapping import ActionMapper
from ui import Overlay, ElectronOverlay, mode_from_action
from config import ManoConfig
from controls import MouseController
from voice import VoiceInput
from macros import MacroManager

log = get_logger("mano.main")


class Mano:
    """Main orchestrator for hand gesture control."""
    __slots__ = ('config', 'camera', 'tracker', 'detector', 'mapper', 'electron_overlay', 
                 'overlay', 'voice', 'macros', '_running')
    
    def __init__(self, config: ManoConfig):
        self.config = config
        
        # Initialize components
        self.camera = Camera(config.camera)
        self.tracker = HandTracker(config.tracking)
        self.detector = GestureDetector(config.gestures)
        self.mapper = ActionMapper(config.actions)
        self.electron_overlay = ElectronOverlay(config.electron_overlay) if config.show_electron_overlay else None
        self.overlay = Overlay(config.ui) if config.show_overlay and not self.electron_overlay else None
        self.voice = VoiceInput(config.voice) if config.voice.enabled else None
        self.macros = MacroManager(config.macros) if config.macros.enabled else None
        
        self._running = False
    
    def _print_controls(self) -> None:
        """Print control instructions."""
        controls = [
            "👆 LEFT POINT  → Move cursor (left index finger)",
            "🖐️+👆 DRAG     → Left palm + Right point = Drag",
            "🤏 PINCH+MOVE  → Pinch + move hand up/down to scroll",
            "☝️ FLICK UP    → Quick scroll",
        ]
        if self.voice:
            controls.append(f"🎤 SAY '{self.config.voice.wake_word} <text>' → Type text")
        if self.macros:
            controls.append(f"👍 {self.config.macros.record_trigger} → Toggle macro recording")
        log.info("controls", gestures=controls, quit_key="q or ESC")
    
    def _record_action(self, action: str, event) -> None:
        """Record an action to the macro if recording."""
        if not self.macros:
            return
        
        pos = MouseController.get_position()
        
        match action:
            case "pointing":
                self.macros.record_move(*pos)
            case "grab_start":
                self.macros.record_drag_start(pos)
            case "release":
                self.macros.record_drag_end(pos)
            case "dragging":
                self.macros.record_move(*pos)
            case "scroll_up" | "scroll_down":
                _, dy = event.velocity if hasattr(event, 'velocity') else (0, 0)
                self.macros.record_scroll(int(dy))
    
    def _camera_loop(self) -> None:
        """Camera/gesture processing loop - optimized hot path."""
        # Cache references for hot path
        overlay = self.overlay
        electron = self.electron_overlay
        macros = self.macros
        mapper = self.mapper
        detector = self.detector
        tracker = self.tracker
        camera_stream = self.camera.stream
        
        use_cv_overlay = overlay is not None
        has_macros = macros is not None
        _mode_from_action = mode_from_action
        _get_position = MouseController.get_position
        
        try:
            for frame in camera_stream():
                if not self._running:
                    break
                
                hands = tracker.process(frame)
                last_action = None
                
                # Two-hand detection
                all_events = detector.detect_two_hands(hands)
                
                for event in all_events:
                    if has_macros and macros.process_gesture(event):
                        continue
                    
                    if action := mapper.process_event(event):
                        last_action = action
                        if use_cv_overlay:
                            overlay._current_action = action
                        if has_macros and macros.is_recording:
                            self._record_action(action, event)
                
                # Update Electron overlay
                if electron and electron.is_running:
                    is_grabbing = mapper.is_grabbing
                    is_snapped = mapper.is_snapped
                    mode = _mode_from_action(
                        last_action, is_grabbing,
                        detector.get_pointing_state() if not is_grabbing else False,
                        detector.is_dragging,
                        is_snapped,
                    )
                    label = last_action or ""
                    if has_macros:
                        if macros.is_recording:
                            label = "🔴 RECORDING"
                        elif macros.is_playing:
                            label = "▶️ PLAYING"
                    
                    # Build snap target info for overlay visualization
                    snap_data = None
                    if snap_target := mapper.snap_target:
                        snap_data = {
                            'x': snap_target.x, 'y': snap_target.y,
                            'width': snap_target.width, 'height': snap_target.height,
                            'role': snap_target.role, 'title': snap_target.title,
                            'is_snapped': is_snapped, 'is_traffic_light': snap_target.is_traffic_light,
                            'is_input': snap_target.is_input, 'is_button': snap_target.is_button,
                        }
                    
                    electron.update(mode, _get_position(), label, hands, snap_data, mapper.cursor_speed)
                
                # Update debug overlay
                if use_cv_overlay:
                    frame = overlay.draw(frame, hands, all_events)
                    if not overlay.show(frame):
                        break
        except KeyboardInterrupt:
            pass
        except Exception as e:
            log.exception("camera_loop_error", error=str(e))
    
    def run(self) -> None:
        """Main entry point."""
        log.info("mano_starting", app="Hand Gesture Control")
        
        if not self.camera.start():
            log.error("camera_failed", hint="Check permissions")
            return
        
        log.info("camera_started")
        
        # Start Electron overlay first
        if self.electron_overlay:
            self.electron_overlay.start()
            log.info("electron_overlay_started", mode="GPU-accelerated")
            time.sleep(0.5)  # Let Electron connect
        
        # Start voice input
        if self.voice and self.voice.start():
            log.info("voice_input_ready", wake_word=self.config.voice.wake_word)
        
        self._print_controls()
        self._running = True
        
        try:
            self._camera_loop()
        except KeyboardInterrupt:
            log.info("interrupted")
        finally:
            self.stop()
    
    def stop(self) -> None:
        """Clean shutdown."""
        self._running = False
        self.camera.stop()
        self.tracker.close()
        if self.overlay:
            self.overlay.close()
        if self.electron_overlay:
            self.electron_overlay.stop()
        if self.voice:
            self.voice.stop()
        log.info("mano_stopped")


def parse_args() -> argparse.Namespace:
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(description="Mano - Hand Gesture Control for macOS")
    parser.add_argument('-c', '--config', type=str, default='config.yaml', help='Path to config file')
    parser.add_argument('--camera', type=int, default=None, help='Camera device index')
    parser.add_argument('--debug', action='store_true', help='Enable debug overlay and verbose logging')
    parser.add_argument('--json-logs', action='store_true', help='Output logs in JSON format')
    parser.add_argument('--no-overlay', action='store_true', help='Disable debug camera overlay')
    parser.add_argument('--no-electron', action='store_true', help='Disable Electron overlay')
    parser.add_argument('--sensitivity', type=float, default=None, help='Cursor sensitivity')
    parser.add_argument('--no-voice', action='store_true', help='Disable voice input')
    return parser.parse_args()


def main() -> None:
    """Entry point."""
    args = parse_args()
    
    # Initialize logging
    level = "DEBUG" if args.debug else "INFO"
    configure_logging(level=level, json_output=args.json_logs)
    
    # Load config
    config_path = Path(args.config)
    config = ManoConfig.from_yaml(config_path) if config_path.exists() else ManoConfig()
    log.info("config_loaded", path=str(config_path) if config_path.exists() else "default")
    
    # CLI overrides
    if args.camera is not None:
        config.camera.index = args.camera
    if args.no_overlay:
        config.show_overlay = False
    elif args.debug:
        config.show_overlay = True
        config.ui.show_landmarks = True
        config.ui.show_fps = True
    if args.no_electron:
        config.show_electron_overlay = False
    if args.sensitivity is not None:
        config.actions.cursor_sensitivity = args.sensitivity
    if args.no_voice:
        config.voice.enabled = False
    
    Mano(config).run()


if __name__ == "__main__":
    main()
