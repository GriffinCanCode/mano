"""WebSocket-based overlay bridge for Electron renderer."""
from __future__ import annotations
import asyncio
import os
import signal
import subprocess
import time
from collections import deque
from dataclasses import dataclass
from enum import Enum, auto
from pathlib import Path
from threading import Thread

import websockets
from websockets.server import serve, WebSocketServerProtocol

# Use orjson for faster JSON serialization (3-10x faster than stdlib json)
try:
    import orjson
    def _dumps(obj: dict) -> str:
        return orjson.dumps(obj).decode('utf-8')
except ImportError:
    import json
    def _dumps(obj: dict) -> str:
        return json.dumps(obj, separators=(',', ':'))

from logging_config import get_logger

log = get_logger("mano.overlay")


class OverlayMode(Enum):
    """Visual indicator mode states."""
    IDLE = auto()
    POINTING = auto()
    READY = auto()
    GRABBING = auto()
    SCROLLING = auto()
    CLICKING = auto()
    SELECTING = auto()
    SNAPPING = auto()  # Cursor snapped to a UI element


@dataclass
class ElectronOverlayConfig:
    """Electron overlay configuration."""
    enabled: bool = True
    ws_port: int = 9876
    update_fps: int = 60
    trail_length: int = 12
    auto_launch: bool = True  # Auto-launch Electron app


class ElectronOverlay:
    """WebSocket server that bridges Python state to Electron overlay."""
    __slots__ = ('config', '_clients', '_loop', '_thread', '_running', '_electron_proc',
                 '_trail', '_last_mode', '_frame_interval', '_last_send')
    
    MODE_MAP = {
        OverlayMode.IDLE: 'idle', OverlayMode.POINTING: 'pointing', OverlayMode.READY: 'ready',
        OverlayMode.GRABBING: 'grabbing', OverlayMode.SCROLLING: 'scrolling', OverlayMode.CLICKING: 'clicking',
        OverlayMode.SELECTING: 'selecting', OverlayMode.SNAPPING: 'snapping',
    }
    
    def __init__(self, config: ElectronOverlayConfig | None = None):
        self.config = config or ElectronOverlayConfig()
        self._clients: set[WebSocketServerProtocol] = set()
        self._loop: asyncio.AbstractEventLoop | None = None
        self._thread: Thread | None = None
        self._running = False
        self._electron_proc: subprocess.Popen | None = None
        
        self._trail: deque[tuple[int, int]] = deque(maxlen=self.config.trail_length)
        self._last_mode = OverlayMode.IDLE
        self._frame_interval = 1.0 / self.config.update_fps
        self._last_send = 0.0
    
    def start(self) -> None:
        """Start WebSocket server and optionally launch Electron."""
        if self._running or not self.config.enabled:
            return
        
        self._running = True
        self._thread = Thread(target=self._run_server, daemon=True)
        self._thread.start()
        
        # Launch Electron app
        if self.config.auto_launch:
            self._launch_electron()
    
    def _run_server(self) -> None:
        """Run async WebSocket server in thread."""
        self._loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self._loop)
        self._loop.run_until_complete(self._serve())
    
    async def _serve(self) -> None:
        """WebSocket server coroutine."""
        async with serve(self._handler, '127.0.0.1', self.config.ws_port):
            log.info("websocket_server_started", url=f"ws://127.0.0.1:{self.config.ws_port}")
            while self._running:
                await asyncio.sleep(0.1)
    
    async def _handler(self, ws: WebSocketServerProtocol) -> None:
        """Handle WebSocket client connection."""
        self._clients.add(ws)
        log.info("overlay_connected", clients=len(self._clients))
        try:
            async for _ in ws:
                pass  # We only send, not receive
        except websockets.exceptions.ConnectionClosedError:
            pass  # Normal disconnect, don't log as error
        except websockets.exceptions.ConnectionClosedOK:
            pass  # Clean disconnect
        finally:
            self._clients.discard(ws)
            log.info("overlay_disconnected", clients=len(self._clients))
    
    def _launch_electron(self) -> None:
        """Launch Electron overlay app."""
        overlay_dir = Path(__file__).parent.parent / 'overlay-electron'
        if not overlay_dir.exists():
            log.warning("electron_overlay_missing", hint="skipping auto-launch")
            return
        
        # Kill any lingering overlay processes from previous runs
        subprocess.run(['pkill', '-f', 'Electron.*mano-overlay'], capture_output=True)
        subprocess.run(['pkill', '-f', 'electron.*dist/main.js'], capture_output=True)
        time.sleep(0.2)  # Allow processes to terminate
        
        # Check if npm dependencies installed
        node_modules = overlay_dir / 'node_modules'
        if not node_modules.exists():
            log.info("installing_electron_deps")
            subprocess.run(['npm', 'install'], cwd=overlay_dir, check=True, capture_output=True)
        
        # Check if TypeScript compiled
        dist_dir = overlay_dir / 'dist'
        if not dist_dir.exists():
            log.info("building_electron_overlay")
            subprocess.run(['npm', 'run', 'build'], cwd=overlay_dir, check=True, capture_output=True)
        
        # Launch Electron in new process group for clean termination
        log.info("launching_electron_overlay")
        self._electron_proc = subprocess.Popen(
            ['npm', 'start'],
            cwd=overlay_dir,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            start_new_session=True,
        )
        
        # Start thread to log Electron output
        Thread(target=self._log_electron_output, daemon=True).start()
    
    # Active modes that track trails
    _TRAIL_MODES = frozenset({OverlayMode.GRABBING, OverlayMode.READY, OverlayMode.POINTING, OverlayMode.SNAPPING})
    
    def update(
        self,
        mode: OverlayMode,
        cursor_pos: tuple[int, int],
        action_label: str = '',
        hands: list | None = None,
        snap_target: dict | None = None,
        cursor_speed: float = 0.0,
    ) -> None:
        """Send state update to Electron overlay (thread-safe, rate-limited).
        
        Args:
            snap_target: Optional dict with {x, y, width, height, role, title, is_snapped}
            cursor_speed: Current cursor speed in px/sec for visual effects
        """
        if not self._running or not self._clients:
            return
        
        # Rate limit
        now = time.time()
        if now - self._last_send < self._frame_interval:
            return
        self._last_send = now
        
        # Update trail for active modes
        trail = self._trail
        if mode in self._TRAIL_MODES:
            trail.append(cursor_pos)
        elif mode == OverlayMode.IDLE:
            trail.clear()
        
        # Build minimal state - avoid full hand serialization unless needed for debug
        state: dict = {
            'mode': self.MODE_MAP[mode],
            'cursor': cursor_pos,  # tuple is JSON serializable
            'label': action_label or None,
            'trail': list(trail) if trail else None,
            'timestamp': now,
            'speed': cursor_speed,  # For velocity-based visual effects
        }
        
        # Include snap target info for magnetic cursor visualization
        if snap_target:
            state['snap'] = snap_target
        
        # Only serialize hands if there are clients that need them (usually debug)
        if hands:
            state['hands'] = [
                {'points': [(p.x, p.y, p.z) for p in h.points], 'handedness': h.handedness, 'confidence': h.confidence}
                for h in hands
            ]
        
        # Send to all clients
        if self._loop:
            asyncio.run_coroutine_threadsafe(self._broadcast(_dumps(state)), self._loop)
        
        self._last_mode = mode
    
    def _log_electron_output(self) -> None:
        """Log Electron stdout/stderr for debugging."""
        if not self._electron_proc:
            return
        for line in iter(self._electron_proc.stderr.readline, b''):
            if line:
                log.warning("electron_stderr", msg=line.decode().strip())
        for line in iter(self._electron_proc.stdout.readline, b''):
            if line:
                log.debug("electron_stdout", msg=line.decode().strip())
    
    async def _broadcast(self, message: str) -> None:
        """Broadcast message to all connected clients."""
        if not self._clients:
            return
        await asyncio.gather(
            *(client.send(message) for client in self._clients),
            return_exceptions=True
        )
    
    def click_feedback(self, pos: tuple[int, int]) -> None:
        """Trigger click visual feedback."""
        self.update(OverlayMode.CLICKING, pos)
    
    def stop(self) -> None:
        """Stop server and Electron app."""
        # Send shutdown signal to Electron clients first
        if self._loop and self._clients:
            try:
                asyncio.run_coroutine_threadsafe(self._broadcast('shutdown'), self._loop).result(timeout=0.5)
            except Exception:
                pass
        
        self._running = False
        time.sleep(0.3)  # Let Electron receive shutdown message
        
        # Stop Electron - kill process group since npm spawns electron as child
        if self._electron_proc:
            try:
                os.killpg(os.getpgid(self._electron_proc.pid), signal.SIGTERM)
            except (ProcessLookupError, OSError):
                pass
            try:
                self._electron_proc.terminate()
                self._electron_proc.wait(timeout=1.0)
            except Exception:
                pass
            self._electron_proc = None
        
        # Fallback: kill any lingering Electron overlay processes
        subprocess.run(['pkill', '-f', 'Electron.*mano-overlay'], capture_output=True)
        subprocess.run(['pkill', '-f', 'electron.*dist/main.js'], capture_output=True)
        
        # Stop server thread
        if self._loop:
            self._loop.call_soon_threadsafe(self._loop.stop)
        if self._thread:
            self._thread.join(timeout=2.0)
    
    @property
    def is_running(self) -> bool:
        return self._running


def mode_from_action(
    action: str | None, 
    is_grabbing: bool, 
    is_pointing_stable: bool,
    is_dragging: bool = False,
    is_snapped: bool = False,
) -> OverlayMode:
    """Convert action mapper state to overlay mode.
    
    Priority: selecting > clicking > scrolling > snapping > grabbing/dragging > pointing > idle
    """
    if action == 'select':
        return OverlayMode.SELECTING
    if action in ('click', 'right_click', 'double_click'):
        return OverlayMode.CLICKING
    if action and 'scroll' in action:
        return OverlayMode.SCROLLING
    if is_snapped or action == 'snapping':
        return OverlayMode.SNAPPING
    if is_grabbing or is_dragging:
        return OverlayMode.GRABBING
    if is_pointing_stable or action == 'pointing':
        return OverlayMode.POINTING
    return OverlayMode.IDLE
