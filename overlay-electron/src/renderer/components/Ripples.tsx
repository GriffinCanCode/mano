import React, { useState, useEffect, useCallback } from 'react';
import { OverlayMode, MODE_COLORS } from './types';

interface Ripple {
  id: number;
  x: number;
  y: number;
}

interface Props {
  mode: OverlayMode;
  prevMode: OverlayMode;
  cursorX: number;
  cursorY: number;
}

let rippleId = 0;

const Ripples: React.FC<Props> = ({ mode, prevMode, cursorX, cursorY }) => {
  const [ripples, setRipples] = useState<Ripple[]>([]);
  const color = MODE_COLORS[mode] || MODE_COLORS.idle;

  useEffect(() => {
    if ((mode === 'clicking' || mode === 'selecting') && prevMode !== mode) {
      const id = ++rippleId;
      setRipples(prev => [...prev, { id, x: cursorX, y: cursorY }]);
      
      // Auto-remove after animation
      setTimeout(() => {
        setRipples(prev => prev.filter(r => r.id !== id));
      }, 600);
    }
  }, [mode, prevMode, cursorX, cursorY]);

  return (
    <div className="ripples">
      {ripples.map(r => (
        <div
          key={r.id}
          className="ripple"
          style={{
            left: `${r.x}px`,
            top: `${r.y}px`,
            '--mode-color': color,
          } as React.CSSProperties}
        />
      ))}
    </div>
  );
};

export default Ripples;
