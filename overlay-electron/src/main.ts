import { app, BrowserWindow, screen, Display, ipcMain } from 'electron';
import * as path from 'path';
import WebSocket from 'ws';
import { spawn, ChildProcess } from 'child_process';

interface OverlayWindow {
  window: BrowserWindow;
  display: Display;
  bounds: { x: number; y: number; width: number; height: number };
}

const overlayWindows: Map<number, OverlayWindow> = new Map();
let ws: WebSocket | null = null;
let reconnectInterval: NodeJS.Timeout | null = null;
let cursorHiderProcess: ChildProcess | null = null;
let wasConnected = false;
let disconnectCount = 0;
let isShuttingDown = false;

const WS_PORT = 9876;

// Long-running Python script to keep cursor hidden (uses already-available Quartz)
const CURSOR_HIDER_SCRIPT = `
import time
from Quartz import CGDisplayHideCursor, CGMainDisplayID
while True:
    CGDisplayHideCursor(CGMainDisplayID())
    time.sleep(0.05)
`;

function startCursorHiding(): void {
  if (process.platform !== 'darwin' || cursorHiderProcess) return;
  
  cursorHiderProcess = spawn('python3', ['-c', CURSOR_HIDER_SCRIPT], {
    stdio: 'ignore',
    detached: false,
  });
  
  cursorHiderProcess.on('error', () => { cursorHiderProcess = null; });
  cursorHiderProcess.on('exit', () => { cursorHiderProcess = null; });
}

function stopCursorHiding(): void {
  if (cursorHiderProcess) {
    cursorHiderProcess.kill('SIGTERM');
    cursorHiderProcess = null;
  }
  // Show cursor on exit
  spawn('python3', ['-c', 'from Quartz import CGDisplayShowCursor, CGMainDisplayID; CGDisplayShowCursor(CGMainDisplayID())'], {
    stdio: 'ignore',
  });
}

// Safe logging - ignore EPIPE when parent process closes
function log(...args: unknown[]): void {
  if (isShuttingDown) return;
  try { console.log(...args); } catch { /* pipe closed */ }
}

// Handle EPIPE errors globally (parent process closed stdout/stderr)
process.stdout.on('error', (err: NodeJS.ErrnoException) => {
  if (err.code === 'EPIPE') process.exit(0);
});
process.stderr.on('error', (err: NodeJS.ErrnoException) => {
  if (err.code === 'EPIPE') process.exit(0);
});

function createOverlayForDisplay(display: Display): OverlayWindow {
  const { x, y, width, height } = display.bounds;

  const window = new BrowserWindow({
    x,
    y,
    width,
    height,
    // Essential for transparent overlay
    transparent: true,
    frame: false,
    hasShadow: false,
    // macOS-specific for proper overlay behavior
    type: 'panel',
    // Prevent any resize/move issues
    resizable: false,
    movable: false,
    minimizable: false,
    maximizable: false,
    closable: false,
    focusable: false,
    skipTaskbar: true,
    // Don't show in expose/mission control
    hiddenInMissionControl: true,
    webPreferences: {
      preload: path.join(__dirname, 'preload.js'),
      contextIsolation: true,
      nodeIntegration: false,
      // GPU acceleration is critical for performance
      backgroundThrottling: false,
    },
  });

  // Click-through: ignore all mouse events, forward them to apps below
  window.setIgnoreMouseEvents(true, { forward: true });

  // Critical: stay above everything including fullscreen apps
  // 'screen-saver' is the highest safe level on macOS
  window.setAlwaysOnTop(true, 'screen-saver');

  // Visible on all workspaces/spaces including fullscreen
  window.setVisibleOnAllWorkspaces(true, { visibleOnFullScreen: true });

  // Load the renderer
  window.loadFile(path.join(__dirname, 'renderer', 'index.html'));

  // Send display info to renderer for coordinate mapping
  window.webContents.on('did-finish-load', () => {
    window.webContents.send('display-info', {
      id: display.id,
      bounds: display.bounds,
      scaleFactor: display.scaleFactor,
    });
  });

  log(`🖥️  Display ${display.id}: ${width}x${height} at (${x},${y})`);

  return { window, display, bounds: { x, y, width, height } };
}

function createAllOverlays(): void {
  const displays = screen.getAllDisplays();
  log(`📺 Found ${displays.length} display(s)`);

  for (const display of displays) {
    const overlay = createOverlayForDisplay(display);
    overlayWindows.set(display.id, overlay);
  }
}

function updateOverlayBounds(): void {
  const displays = screen.getAllDisplays();
  const currentIds = new Set(displays.map((d) => d.id));

  // Remove windows for disconnected displays
  for (const [id, overlay] of overlayWindows) {
    if (!currentIds.has(id)) {
      log(`🔌 Display ${id} disconnected`);
      overlay.window.close();
      overlayWindows.delete(id);
    }
  }

  // Add/update windows for connected displays
  for (const display of displays) {
    const existing = overlayWindows.get(display.id);
    if (existing) {
      // Update bounds if display moved/resized
      const { x, y, width, height } = display.bounds;
      if (
        existing.bounds.x !== x ||
        existing.bounds.y !== y ||
        existing.bounds.width !== width ||
        existing.bounds.height !== height
      ) {
        log(`📐 Display ${display.id} resized: ${width}x${height}`);
        existing.window.setBounds({ x, y, width, height });
        existing.bounds = { x, y, width, height };
        existing.window.webContents.send('display-info', {
          id: display.id,
          bounds: display.bounds,
          scaleFactor: display.scaleFactor,
        });
      }
    } else {
      // New display connected
      log(`🔗 Display ${display.id} connected`);
      const overlay = createOverlayForDisplay(display);
      overlayWindows.set(display.id, overlay);
    }
  }
}

function broadcastToAllWindows(channel: string, data: string): void {
  for (const [, overlay] of overlayWindows) {
    if (!overlay.window.isDestroyed()) {
      overlay.window.webContents.send(channel, data);
    }
  }
}

function connectWebSocket(): void {
  ws = new WebSocket(`ws://127.0.0.1:${WS_PORT}`);

  ws.on('open', () => {
    log('✅ Connected to Mano backend');
    wasConnected = true;
    disconnectCount = 0;
    if (reconnectInterval) {
      clearInterval(reconnectInterval);
      reconnectInterval = null;
    }
  });

  ws.on('message', (data: WebSocket.RawData) => {
    const msg = data.toString();
    // Check for shutdown command from backend
    if (msg === 'shutdown' || msg.includes('"shutdown":true')) {
      log('🛑 Backend requested shutdown');
      cleanup();
      return;
    }
    broadcastToAllWindows('overlay-state', msg);
  });

  ws.on('close', () => {
    disconnectCount++;
    // If we were connected and now disconnected, backend probably exited
    if (wasConnected && disconnectCount >= 2) {
      log('🛑 Backend disconnected, shutting down overlay');
      cleanup();
      return;
    }
    log('⚠️  Disconnected from backend, reconnecting...');
    scheduleReconnect();
  });

  ws.on('error', (err: NodeJS.ErrnoException) => {
    if (err.code !== 'ECONNREFUSED') {
      log('WebSocket error:', err.message);
    }
  });
}

function scheduleReconnect(): void {
  if (!reconnectInterval) {
    reconnectInterval = setInterval(() => {
      if (!ws || ws.readyState === WebSocket.CLOSED) {
        connectWebSocket();
      }
    }, 1000);
  }
}

function cleanup(): void {
  if (isShuttingDown) return;
  isShuttingDown = true;
  
  // Restore system cursor
  stopCursorHiding();
  
  if (reconnectInterval) {
    clearInterval(reconnectInterval);
    reconnectInterval = null;
  }
  if (ws) {
    ws.close();
    ws = null;
  }
  for (const [, overlay] of overlayWindows) {
    if (!overlay.window.isDestroyed()) {
      overlay.window.close();
    }
  }
  overlayWindows.clear();
  app.quit();
}

// Handle termination signals
process.on('SIGTERM', cleanup);
process.on('SIGINT', cleanup);
process.on('SIGHUP', cleanup);

app.whenReady().then(() => {
  // Hide dock icon on macOS
  if (process.platform === 'darwin') {
    app.dock?.hide();
  }

  createAllOverlays();
  connectWebSocket();
  
  // Hide system cursor globally
  startCursorHiding();

  // Handle display changes (connect/disconnect/resize)
  screen.on('display-added', () => updateOverlayBounds());
  screen.on('display-removed', () => updateOverlayBounds());
  screen.on('display-metrics-changed', () => updateOverlayBounds());
});

app.on('window-all-closed', () => {
  if (ws) ws.close();
  if (reconnectInterval) clearInterval(reconnectInterval);
  app.quit();
});

// Prevent app from quitting when all windows closed (for hot-reload scenarios)
app.on('before-quit', () => {
  for (const [, overlay] of overlayWindows) {
    if (!overlay.window.isDestroyed()) {
      overlay.window.close();
    }
  }
});
