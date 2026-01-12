"""Macro recording and playback system."""
from .types import MacroEvent, MacroEventType, Macro
from .recorder import MacroRecorder
from .player import MacroPlayer
from .manager import MacroManager, MacroConfig

__all__ = [
    'MacroEvent', 'MacroEventType', 'Macro',
    'MacroRecorder', 'MacroPlayer', 'MacroManager', 'MacroConfig'
]
