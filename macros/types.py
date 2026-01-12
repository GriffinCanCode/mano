"""Macro event types and data structures."""
from __future__ import annotations
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Any
import time
import json


class MacroEventType(Enum):
    """Types of recordable macro events."""
    MOUSE_MOVE = auto()
    MOUSE_CLICK = auto()
    MOUSE_DOUBLE_CLICK = auto()
    MOUSE_DRAG_START = auto()
    MOUSE_DRAG_END = auto()
    MOUSE_SCROLL = auto()
    KEY_PRESS = auto()
    KEY_TYPE = auto()
    DELAY = auto()


@dataclass
class MacroEvent:
    """Single event in a macro sequence."""
    event_type: MacroEventType
    timestamp: float  # Relative time from macro start
    data: dict[str, Any] = field(default_factory=dict)
    
    def to_dict(self) -> dict:
        return {
            'type': self.event_type.name,
            'timestamp': self.timestamp,
            'data': self.data
        }
    
    @classmethod
    def from_dict(cls, d: dict) -> MacroEvent:
        return cls(
            event_type=MacroEventType[d['type']],
            timestamp=d['timestamp'],
            data=d.get('data', {})
        )


@dataclass
class Macro:
    """A recorded macro sequence."""
    name: str
    events: list[MacroEvent] = field(default_factory=list)
    trigger_gesture: str | None = None  # Gesture name that triggers playback
    created_at: float = field(default_factory=time.time)
    description: str = ""
    
    @property
    def duration(self) -> float:
        """Total duration of macro in seconds."""
        return self.events[-1].timestamp if self.events else 0.0
    
    @property
    def event_count(self) -> int:
        return len(self.events)
    
    def to_dict(self) -> dict:
        return {
            'name': self.name,
            'events': [e.to_dict() for e in self.events],
            'trigger_gesture': self.trigger_gesture,
            'created_at': self.created_at,
            'description': self.description
        }
    
    @classmethod
    def from_dict(cls, d: dict) -> Macro:
        return cls(
            name=d['name'],
            events=[MacroEvent.from_dict(e) for e in d.get('events', [])],
            trigger_gesture=d.get('trigger_gesture'),
            created_at=d.get('created_at', time.time()),
            description=d.get('description', '')
        )
    
    def to_json(self) -> str:
        return json.dumps(self.to_dict(), indent=2)
    
    @classmethod
    def from_json(cls, s: str) -> Macro:
        return cls.from_dict(json.loads(s))
