"""Configuration loader and manager."""
from __future__ import annotations
from dataclasses import dataclass, field
from pathlib import Path
import yaml

from vision.camera import CameraConfig
from vision.hand_tracker import TrackerConfig
from gestures.detector import DetectorConfig
from mapping.action_mapper import ActionConfig
from ui.overlay import OverlayConfig
from ui.electron_overlay import ElectronOverlayConfig
from voice.listener import VoiceConfig
from macros.manager import MacroConfig


@dataclass
class ManoConfig:
    """Complete configuration for Mano."""
    camera: CameraConfig = field(default_factory=CameraConfig)
    tracking: TrackerConfig = field(default_factory=TrackerConfig)
    gestures: DetectorConfig = field(default_factory=DetectorConfig)
    actions: ActionConfig = field(default_factory=ActionConfig)
    ui: OverlayConfig = field(default_factory=OverlayConfig)
    electron_overlay: ElectronOverlayConfig = field(default_factory=ElectronOverlayConfig)
    voice: VoiceConfig = field(default_factory=VoiceConfig)
    macros: MacroConfig = field(default_factory=MacroConfig)
    show_overlay: bool = True
    show_electron_overlay: bool = True
    
    @classmethod
    def from_yaml(cls, path: str | Path) -> ManoConfig:
        """Load configuration from YAML file."""
        path = Path(path)
        if not path.exists():
            return cls()
        with open(path) as f:
            data = yaml.safe_load(f) or {}
        return cls.from_dict(data)
    
    @classmethod
    def from_dict(cls, data: dict) -> ManoConfig:
        """Create config from dictionary."""
        config = cls()
        
        # Camera config
        if cam := data.get('camera'):
            config.camera = CameraConfig(
                index=cam.get('index', 0),
                width=cam.get('width', 640),
                height=cam.get('height', 480),
                fps=cam.get('fps', 30),
                mirror=cam.get('mirror', True)
            )
        
        # Tracking config
        if track := data.get('tracking'):
            config.tracking = TrackerConfig(
                max_hands=track.get('max_hands', 2),
                min_detection_confidence=track.get('detection_confidence', 0.6),
                min_tracking_confidence=track.get('tracking_confidence', 0.5),
                model_complexity=track.get('model_complexity', 1),
                use_video_mode=track.get('use_video_mode', True)
            )
        
        # Gesture config
        if gest := data.get('gestures'):
            config.gestures = DetectorConfig(
                flick_velocity_threshold=gest.get('flick_velocity_threshold', 2.0),
                flick_cooldown=gest.get('flick_cooldown', 0.3),
                pinch_threshold=gest.get('pinch_threshold', 0.045),
                pinch_hold_time=gest.get('pinch_hold_time', 0.12),
                pinch_scroll_sensitivity=gest.get('pinch_scroll_sensitivity', 8.0),
                filter_freq=gest.get('filter_freq', 30.0),
                filter_min_cutoff=gest.get('filter_min_cutoff', 1.0),
                filter_beta=gest.get('filter_beta', 0.005),
                filter_d_cutoff=gest.get('filter_d_cutoff', 1.0),
                history_size=gest.get('history_size', 10)
            )
        
        # Action config
        if act := data.get('actions'):
            zone = act.get('active_zone', {})
            snap = act.get('snap', {})
            config.actions = ActionConfig(
                cursor_enabled=act.get('cursor_enabled', True),
                cursor_sensitivity=act.get('cursor_sensitivity', 2.2),
                cursor_deadzone=act.get('cursor_deadzone', 0.02),
                drag_smoothing=act.get('drag_smoothing', 0.85),
                drag_velocity_scale=act.get('drag_velocity_scale', 2.0),
                click_enabled=act.get('click_enabled', True),
                drag_enabled=act.get('drag_enabled', True),
                window_drag=act.get('window_drag', True),
                scroll_enabled=act.get('scroll_enabled', True),
                scroll_base_speed=act.get('scroll_base_speed', 1.5),
                scroll_max_speed=act.get('scroll_max_speed', 12.0),
                snap_enabled=snap.get('enabled', True),
                snap_radius=snap.get('radius', 50),
                snap_strength=snap.get('strength', 0.6),
                snap_sticky_radius=snap.get('sticky_radius', 30),
                snap_dwell_ms=snap.get('dwell_ms', 80),
                active_zone=(
                    zone.get('left', 0.2),
                    zone.get('top', 0.2),
                    zone.get('right', 0.8),
                    zone.get('bottom', 0.8)
                )
            )
        
        # UI config (debug window)
        if ui := data.get('ui'):
            config.show_overlay = ui.get('show_overlay', True)
            config.ui = OverlayConfig(
                show_landmarks=ui.get('show_landmarks', True),
                show_connections=ui.get('show_connections', True),
                show_gesture_label=ui.get('show_gesture_label', True),
                show_fps=ui.get('show_fps', True),
                show_active_zone=ui.get('show_active_zone', True),
                show_mode_indicator=ui.get('show_mode_indicator', True),
                active_zone=config.actions.active_zone
            )
        
        # Electron overlay config
        if eo := data.get('electron_overlay'):
            config.show_electron_overlay = eo.get('enabled', True)
            config.electron_overlay = ElectronOverlayConfig(
                enabled=eo.get('enabled', True),
                ws_port=eo.get('ws_port', 9876),
                update_fps=eo.get('update_fps', 60),
                trail_length=eo.get('trail_length', 12),
                auto_launch=eo.get('auto_launch', True),
            )
        
        # Voice input config
        if voice := data.get('voice'):
            config.voice = VoiceConfig(
                enabled=voice.get('enabled', True),
                wake_word=voice.get('wake_word', 'input'),
                model_path=voice.get('model_path', ''),
                sample_rate=voice.get('sample_rate', 16000),
                block_size=voice.get('block_size', 8000),
                typing_delay=voice.get('typing_delay', 0.01),
                feedback_sound=voice.get('feedback_sound', True),
            )
        
        # Macro config
        if macro := data.get('macros'):
            config.macros = MacroConfig(
                enabled=macro.get('enabled', True),
                storage_path=macro.get('storage_path', '~/.mano/macros'),
                record_trigger=macro.get('record_trigger', 'THUMBS_UP'),
                max_macros=macro.get('max_macros', 50),
                playback_speed=macro.get('playback_speed', 1.0),
                record_mouse_moves=macro.get('record_mouse_moves', True),
            )
        
        return config
    
    def save(self, path: str | Path) -> None:
        """Save configuration to YAML file."""
        data = {
            'camera': {
                'index': self.camera.index,
                'width': self.camera.width,
                'height': self.camera.height,
                'fps': self.camera.fps,
                'mirror': self.camera.mirror
            },
            'tracking': {
                'max_hands': self.tracking.max_hands,
                'detection_confidence': self.tracking.min_detection_confidence,
                'tracking_confidence': self.tracking.min_tracking_confidence,
                'model_complexity': self.tracking.model_complexity,
                'use_video_mode': self.tracking.use_video_mode
            },
            'gestures': {
                'flick_velocity_threshold': self.gestures.flick_velocity_threshold,
                'flick_cooldown': self.gestures.flick_cooldown,
                'pinch_threshold': self.gestures.pinch_threshold,
                'pinch_hold_time': self.gestures.pinch_hold_time,
                'pinch_scroll_sensitivity': self.gestures.pinch_scroll_sensitivity,
                'filter_freq': self.gestures.filter_freq,
                'filter_min_cutoff': self.gestures.filter_min_cutoff,
                'filter_beta': self.gestures.filter_beta,
                'filter_d_cutoff': self.gestures.filter_d_cutoff,
                'history_size': self.gestures.history_size
            },
            'actions': {
                'cursor_enabled': self.actions.cursor_enabled,
                'cursor_sensitivity': self.actions.cursor_sensitivity,
                'cursor_deadzone': self.actions.cursor_deadzone,
                'drag_smoothing': self.actions.drag_smoothing,
                'drag_velocity_scale': self.actions.drag_velocity_scale,
                'click_enabled': self.actions.click_enabled,
                'drag_enabled': self.actions.drag_enabled,
                'window_drag': self.actions.window_drag,
                'scroll_enabled': self.actions.scroll_enabled,
                'scroll_base_speed': self.actions.scroll_base_speed,
                'scroll_max_speed': self.actions.scroll_max_speed,
                'swipe_enabled': self.actions.swipe_enabled,
                'swipe_cooldown': self.actions.swipe_cooldown,
                'snap': {
                    'enabled': self.actions.snap_enabled,
                    'radius': self.actions.snap_radius,
                    'strength': self.actions.snap_strength,
                    'sticky_radius': self.actions.snap_sticky_radius,
                    'dwell_ms': self.actions.snap_dwell_ms,
                },
                'active_zone': {
                    'left': self.actions.active_zone[0],
                    'top': self.actions.active_zone[1],
                    'right': self.actions.active_zone[2],
                    'bottom': self.actions.active_zone[3]
                }
            },
            'ui': {
                'show_overlay': self.show_overlay,
                'show_landmarks': self.ui.show_landmarks,
                'show_connections': self.ui.show_connections,
                'show_gesture_label': self.ui.show_gesture_label,
                'show_fps': self.ui.show_fps,
                'show_active_zone': self.ui.show_active_zone,
                'show_mode_indicator': self.ui.show_mode_indicator
            },
            'electron_overlay': {
                'enabled': self.electron_overlay.enabled,
                'ws_port': self.electron_overlay.ws_port,
                'update_fps': self.electron_overlay.update_fps,
                'trail_length': self.electron_overlay.trail_length,
                'auto_launch': self.electron_overlay.auto_launch
            },
            'voice': {
                'enabled': self.voice.enabled,
                'wake_word': self.voice.wake_word,
                'model_path': self.voice.model_path,
                'sample_rate': self.voice.sample_rate,
                'block_size': self.voice.block_size,
                'typing_delay': self.voice.typing_delay,
                'feedback_sound': self.voice.feedback_sound
            },
            'macros': {
                'enabled': self.macros.enabled,
                'storage_path': self.macros.storage_path,
                'record_trigger': self.macros.record_trigger,
                'max_macros': self.macros.max_macros,
                'playback_speed': self.macros.playback_speed,
                'record_mouse_moves': self.macros.record_mouse_moves
            }
        }
        with open(path, 'w') as f:
            yaml.dump(data, f, default_flow_style=False, sort_keys=False)
