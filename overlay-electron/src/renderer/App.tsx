import React, { useState, useEffect, useCallback, useRef } from 'react';
import {
  FloatingHand,
  Cursor,
  Trail,
  ScrollIndicator,
  Ripples,
  StatusIndicator,
  Calibration,
  SnapIndicator,
  OverlayState,
  OverlayMode,
  DisplayInfo,
} from './components';

const App: React.FC = () => {
  const [state, setState] = useState<OverlayState | null>(null);
  const [display, setDisplay] = useState<DisplayInfo>({
    id: 0,
    bounds: { x: 0, y: 0, width: 1920, height: 1080 },
    scaleFactor: 1,
  });
  const prevModeRef = useRef<OverlayMode>('idle');

  // Convert global screen coords to local window coords
  const toLocal = useCallback(
    (globalX: number, globalY: number) => {
      const x = (globalX - display.bounds.x) * display.scaleFactor;
      const y = (globalY - display.bounds.y) * display.scaleFactor;
      const visible =
        globalX >= display.bounds.x &&
        globalX < display.bounds.x + display.bounds.width &&
        globalY >= display.bounds.y &&
        globalY < display.bounds.y + display.bounds.height;
      return { x, y, visible };
    },
    [display]
  );

  useEffect(() => {
    window.mano.onState((s: OverlayState) => {
      setState(prev => {
        if (prev) prevModeRef.current = prev.mode;
        return s;
      });
    });

    window.mano.onDisplayInfo((info: DisplayInfo) => {
      setDisplay(info);
      console.log(`📺 Display ${info.id}: ${info.bounds.width}x${info.bounds.height} @ ${info.scaleFactor}x`);
    });

    console.log('🎨 React overlay initialized');
  }, []);

  if (!state) {
    return <StatusIndicator mode="idle" />;
  }

  const [gx, gy] = state.cursor;
  const { x: cursorX, y: cursorY, visible: cursorVisible } = toLocal(gx, gy);
  const mode = state.mode;

  return (
    <>
      {/* Floating hand visualization - no box! */}
      <FloatingHand hands={state.hands} mode={mode} />

      {/* Calibration overlay */}
      {mode === 'calibrating' && state.calibration && (
        <Calibration
          data={state.calibration}
          cursor={state.cursor}
          displayBounds={display.bounds}
        />
      )}

      {/* Snap target indicator - shows magnetic target */}
      <SnapIndicator snap={state.snap} toLocal={toLocal} scaleFactor={display.scaleFactor} />

      {/* Cursor indicator */}
      <Cursor
        x={cursorX}
        y={cursorY}
        mode={mode}
        label={state.label}
        visible={cursorVisible && mode !== 'scrolling'}
        speed={state.speed || 0}
      />

      {/* Trail */}
      <Trail trail={state.trail} mode={mode} toLocal={toLocal} />

      {/* Scroll indicator */}
      <ScrollIndicator x={cursorX} y={cursorY} visible={mode === 'scrolling' && cursorVisible} />

      {/* Click ripples */}
      <Ripples mode={mode} prevMode={prevModeRef.current} cursorX={cursorX} cursorY={cursorY} />

      {/* Status dot */}
      <StatusIndicator mode={mode} />
    </>
  );
};

export default App;
