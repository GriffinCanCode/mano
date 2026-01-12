"""Screen information utilities for macOS."""
from __future__ import annotations
from dataclasses import dataclass
from typing import NamedTuple

try:
    from Quartz import CGGetActiveDisplayList, CGDisplayBounds
    QUARTZ_AVAILABLE = True
except ImportError:
    QUARTZ_AVAILABLE = False


class ScreenBounds(NamedTuple):
    """Screen boundary information."""
    x: int
    y: int
    width: int
    height: int
    
    @property
    def center(self) -> tuple[int, int]:
        return self.x + self.width // 2, self.y + self.height // 2
    
    def contains(self, x: int, y: int) -> bool:
        return self.x <= x < self.x + self.width and self.y <= y < self.y + self.height


@dataclass
class ScreenInfo:
    """Provides information about connected displays."""
    
    _screens: list[ScreenBounds] | None = None
    
    @classmethod
    def get_screens(cls) -> list[ScreenBounds]:
        """Get all connected screens using Quartz."""
        if not QUARTZ_AVAILABLE:
            return [ScreenBounds(0, 0, 1920, 1080)]
        
        screens: list[ScreenBounds] = []
        max_displays = 32
        
        # Get active displays
        err, active_displays, count = CGGetActiveDisplayList(max_displays, None, None)
        if err:
            return [ScreenBounds(0, 0, 1920, 1080)]
            
        for i in range(count):
            display_id = active_displays[i]
            bounds = CGDisplayBounds(display_id)
            screens.append(ScreenBounds(
                int(bounds.origin.x),
                int(bounds.origin.y),
                int(bounds.size.width),
                int(bounds.size.height)
            ))
        
        return screens or [ScreenBounds(0, 0, 1920, 1080)]
    
    @classmethod
    def main_screen(cls) -> ScreenBounds:
        """Get the main screen bounds."""
        screens = cls.get_screens()
        # Quartz main screen is always at (0,0) and usually the first one
        return screens[0] if screens else ScreenBounds(0, 0, 1920, 1080)
    
    @classmethod
    def total_bounds(cls) -> ScreenBounds:
        """Get total bounds across all screens."""
        screens = cls.get_screens()
        if not screens:
            return ScreenBounds(0, 0, 1920, 1080)
        
        min_x = min(s.x for s in screens)
        min_y = min(s.y for s in screens)
        max_x = max(s.x + s.width for s in screens)
        max_y = max(s.y + s.height for s in screens)
        
        return ScreenBounds(min_x, min_y, max_x - min_x, max_y - min_y)
    
    @classmethod
    def screen_at(cls, x: int, y: int) -> ScreenBounds | None:
        """Get the screen containing the given point."""
        for screen in cls.get_screens():
            if screen.contains(x, y):
                return screen
        return None
