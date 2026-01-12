"""Snap-to-target detection for accessibility using macOS AXUIElement APIs."""
from __future__ import annotations
from dataclasses import dataclass
from typing import NamedTuple
import math

try:
    from ApplicationServices import (
        AXUIElementCreateSystemWide,
        AXUIElementCopyElementAtPosition,
        AXUIElementCopyAttributeValue,
        AXValueGetValue,
        kAXValueCGPointType,
        kAXValueCGSizeType,
        kAXErrorSuccess,
    )
    from Quartz import CGPoint
    AX_AVAILABLE = True
except ImportError:
    AX_AVAILABLE = False

# Attribute constants
kAXRoleAttribute = "AXRole"
kAXSubroleAttribute = "AXSubrole"
kAXPositionAttribute = "AXPosition"
kAXSizeAttribute = "AXSize"
kAXTitleAttribute = "AXTitle"
kAXDescriptionAttribute = "AXDescription"

# Clickable roles we snap to
SNAP_ROLES = frozenset({
    'AXButton', 'AXPopUpButton', 'AXCheckBox', 'AXRadioButton',
    'AXTextField', 'AXTextArea', 'AXSearchField', 'AXComboBox',
    'AXLink', 'AXMenuItem', 'AXMenuButton', 'AXSlider',
    'AXTabGroup', 'AXTab', 'AXToolbarButton', 'AXImage',
})

# Traffic light subroles
TRAFFIC_LIGHT_SUBROLES = frozenset({
    'AXCloseButton', 'AXMinimizeButton', 'AXZoomButton', 'AXFullScreenButton',
})


class SnapTarget(NamedTuple):
    """A detected UI element to snap to."""
    x: int
    y: int
    width: int
    height: int
    role: str
    subrole: str
    title: str
    
    @property
    def center(self) -> tuple[int, int]:
        return self.x + self.width // 2, self.y + self.height // 2
    
    @property
    def is_traffic_light(self) -> bool:
        return self.subrole in TRAFFIC_LIGHT_SUBROLES
    
    @property
    def is_input(self) -> bool:
        return self.role in {'AXTextField', 'AXTextArea', 'AXSearchField', 'AXComboBox'}
    
    @property
    def is_button(self) -> bool:
        return 'Button' in self.role or 'Button' in self.subrole


@dataclass(slots=True)
class SnapConfig:
    """Configuration for snap-to-target behavior."""
    enabled: bool = True
    snap_radius: int = 50          # Distance to start snapping
    snap_strength: float = 0.6     # How strongly to pull (0-1)
    sticky_radius: int = 30        # Distance to stay snapped once engaged
    min_dwell_ms: int = 80         # Min time hovering before snap engages
    traffic_light_boost: float = 1.3  # Extra snap strength for traffic lights
    input_boost: float = 1.2       # Extra snap strength for inputs


class SnapTargetDetector:
    """Detects nearby UI elements for cursor snapping using AXUIElement API."""
    __slots__ = ('config', '_system_wide', '_current_target', '_snap_engaged', '_dwell_start', '_last_check')
    
    def __init__(self, config: SnapConfig | None = None):
        self.config = config or SnapConfig()
        self._system_wide = AXUIElementCreateSystemWide() if AX_AVAILABLE else None
        self._current_target: SnapTarget | None = None
        self._snap_engaged = False
        self._dwell_start = 0.0
        self._last_check = (0, 0)
    
    def _get_element_at(self, x: int, y: int) -> tuple[SnapTarget | None, object | None]:
        """Get UI element at position via AXUIElement (returns target and raw element)."""
        if not self._system_wide:
            return None, None
        
        err, element = AXUIElementCopyElementAtPosition(self._system_wide, float(x), float(y), None)
        if err != kAXErrorSuccess or not element:
            return None, None
        
        # Get role
        err, role = AXUIElementCopyAttributeValue(element, kAXRoleAttribute, None)
        if err != kAXErrorSuccess:
            return None, None
        role = str(role) if role else ''
        
        # Get subrole
        err, subrole = AXUIElementCopyAttributeValue(element, kAXSubroleAttribute, None)
        subrole = str(subrole) if err == kAXErrorSuccess and subrole else ''
        
        # Skip non-interactive elements (unless traffic light)
        if role not in SNAP_ROLES and subrole not in TRAFFIC_LIGHT_SUBROLES:
            return None, element
        
        # Get position
        err, pos_val = AXUIElementCopyAttributeValue(element, kAXPositionAttribute, None)
        if err != kAXErrorSuccess or not pos_val:
            return None, element
        success, point = AXValueGetValue(pos_val, kAXValueCGPointType, None)
        if not success:
            return None, element
        
        # Get size
        err, size_val = AXUIElementCopyAttributeValue(element, kAXSizeAttribute, None)
        if err != kAXErrorSuccess or not size_val:
            return None, element
        success, size = AXValueGetValue(size_val, kAXValueCGSizeType, None)
        if not success:
            return None, element
        
        # Get title
        err, title = AXUIElementCopyAttributeValue(element, kAXTitleAttribute, None)
        title = str(title) if err == kAXErrorSuccess and title else ''
        
        return SnapTarget(
            x=int(point.x),
            y=int(point.y),
            width=int(size.width),
            height=int(size.height),
            role=role,
            subrole=subrole,
            title=title,
        ), element
    
    def _search_nearby(self, cx: int, cy: int, radius: int) -> SnapTarget | None:
        """Search for clickable elements in a spiral pattern around cursor."""
        # Check center first
        target, _ = self._get_element_at(cx, cy)
        if target:
            return target
        
        # Spiral outward with adaptive step size
        steps = max(4, radius // 12)
        for r in range(12, radius + 1, 12):
            for angle in range(0, 360, 360 // steps):
                rad = math.radians(angle)
                x = int(cx + r * math.cos(rad))
                y = int(cy + r * math.sin(rad))
                target, _ = self._get_element_at(x, y)
                if target:
                    return target
        return None
    
    def find_snap_target(self, cursor_x: int, cursor_y: int, now: float) -> tuple[SnapTarget | None, tuple[int, int]]:
        """Find snap target near cursor and compute snapped position.
        
        Returns: (target, snapped_pos) - target may be None if no snap, pos is final cursor position.
        """
        cfg = self.config
        if not cfg.enabled or not AX_AVAILABLE:
            return None, (cursor_x, cursor_y)
        
        # Check if we have an engaged target and should stay snapped
        if self._snap_engaged and self._current_target:
            tc = self._current_target.center
            dist = math.sqrt((cursor_x - tc[0])**2 + (cursor_y - tc[1])**2)
            
            # Stay snapped within sticky radius
            if dist <= cfg.sticky_radius:
                return self._current_target, tc
            
            # Disengage if moved far enough
            if dist > cfg.snap_radius * 1.5:
                self._snap_engaged = False
                self._current_target = None
        
        # Throttle expensive AX lookups - only check every ~20px of movement
        dx, dy = cursor_x - self._last_check[0], cursor_y - self._last_check[1]
        if dx*dx + dy*dy < 400 and self._current_target is None:  # 20^2
            return None, (cursor_x, cursor_y)
        self._last_check = (cursor_x, cursor_y)
        
        # Search for nearby target
        target = self._search_nearby(cursor_x, cursor_y, cfg.snap_radius)
        
        if not target:
            self._current_target = None
            self._snap_engaged = False
            self._dwell_start = 0.0
            return None, (cursor_x, cursor_y)
        
        tc = target.center
        dist = math.sqrt((cursor_x - tc[0])**2 + (cursor_y - tc[1])**2)
        
        # Start/continue dwell timing
        if self._current_target is None or target.center != self._current_target.center:
            self._current_target = target
            self._dwell_start = now
            self._snap_engaged = False
        
        # Check dwell time before engaging snap
        dwell_ms = (now - self._dwell_start) * 1000
        if dwell_ms < cfg.min_dwell_ms:
            # Not dwelled long enough - apply soft attraction
            soft_strength = 0.15 * (dwell_ms / cfg.min_dwell_ms)
            snap_x = int(cursor_x + (tc[0] - cursor_x) * soft_strength)
            snap_y = int(cursor_y + (tc[1] - cursor_y) * soft_strength)
            return target, (snap_x, snap_y)
        
        # Compute snap strength based on distance and target type
        strength = cfg.snap_strength
        if target.is_traffic_light:
            strength *= cfg.traffic_light_boost
        elif target.is_input:
            strength *= cfg.input_boost
        
        # Distance-based falloff
        falloff = max(0.0, 1.0 - dist / cfg.snap_radius)
        effective_strength = min(1.0, strength * falloff)
        
        # Compute snapped position
        snap_x = int(cursor_x + (tc[0] - cursor_x) * effective_strength)
        snap_y = int(cursor_y + (tc[1] - cursor_y) * effective_strength)
        
        # Engage snap if close enough to center
        if dist < cfg.sticky_radius:
            self._snap_engaged = True
            return target, tc  # Full snap to center
        
        return target, (snap_x, snap_y)
    
    def reset(self) -> None:
        """Reset snap state."""
        self._current_target = None
        self._snap_engaged = False
        self._dwell_start = 0.0
    
    @property
    def current_target(self) -> SnapTarget | None:
        return self._current_target
    
    @property
    def is_snapped(self) -> bool:
        return self._snap_engaged
