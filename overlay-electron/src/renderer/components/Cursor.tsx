import React, { useRef, useMemo, useLayoutEffect } from 'react';
import { OverlayMode, MODE_COLORS, MODE_LABELS } from './types';

interface Props {
  x: number;
  y: number;
  mode: OverlayMode;
  label?: string;
  visible?: boolean;
  speed?: number;  // Cursor speed in px/sec
}

// Speed thresholds for visual effects
const SPEED_SLOW = 200;
const SPEED_FAST = 800;
const SPEED_BURST = 1500;

const Cursor: React.FC<Props> = ({ x, y, mode, label, visible = true, speed = 0 }) => {
  const cursorRef = useRef<HTMLDivElement>(null);
  const labelRef = useRef<HTMLDivElement>(null);
  const afterglowRef = useRef<HTMLDivElement>(null);
  const prevPosRef = useRef({ x, y });
  const color = useMemo(() => MODE_COLORS[mode] || MODE_COLORS.idle, [mode]);
  const displayLabel = label || MODE_LABELS[mode];

  // Direct DOM manipulation for instant cursor updates - bypasses React render cycle
  useLayoutEffect(() => {
    const cursor = cursorRef.current;
    const afterglow = afterglowRef.current;
    
    if (cursor) {
      // Calculate motion direction for stretch effect
      const dx = x - prevPosRef.current.x;
      const dy = y - prevPosRef.current.y;
      const angle = Math.atan2(dy, dx) * (180 / Math.PI);
      
      // Speed-based effects
      const speedNorm = Math.min(speed / SPEED_BURST, 1);
      const scaleX = 1 + speedNorm * 0.3;  // Stretch in motion direction
      const scaleY = 1 - speedNorm * 0.1;  // Slight compression perpendicular
      
      // Apply transform with motion stretch
      if (speed > SPEED_FAST) {
        cursor.style.transform = `translate3d(${x}px, ${y}px, 0) rotate(${angle}deg) scaleX(${scaleX}) scaleY(${scaleY})`;
        cursor.classList.add('cursor--fast');
        if (speed > SPEED_BURST) cursor.classList.add('cursor--burst');
        else cursor.classList.remove('cursor--burst');
      } else {
        cursor.style.transform = `translate3d(${x}px, ${y}px, 0)`;
        cursor.classList.remove('cursor--fast', 'cursor--burst');
      }
      
      // Afterglow trails fast movement with delay
      if (afterglow && speed > SPEED_SLOW) {
        afterglow.style.transform = `translate3d(${prevPosRef.current.x}px, ${prevPosRef.current.y}px, 0)`;
        afterglow.style.opacity = String(Math.min(speedNorm * 0.6, 0.5));
      } else if (afterglow) {
        afterglow.style.opacity = '0';
      }
    }
    
    if (labelRef.current) {
      labelRef.current.style.transform = `translate3d(${x}px, ${y + 50}px, 0)`;
    }
    
    prevPosRef.current = { x, y };
  }, [x, y, speed]);

  if (!visible) return null;

  return (
    <>
      {/* Afterglow - trails behind during fast movement */}
      <div
        ref={afterglowRef}
        className="cursor__afterglow"
        style={{ '--mode-color': color } as React.CSSProperties}
      />
      
      <div
        ref={cursorRef}
        className={`cursor cursor--${mode}`}
        style={{ '--mode-color': color, '--speed-factor': speed / SPEED_BURST } as React.CSSProperties}
      >
        <div className="cursor__glow" />
        <div className="cursor__ring" />
        <div className="cursor__dot" />
        <div className="cursor__crosshair" />
        <div className="cursor__streak" />
      </div>
      
      {displayLabel && mode !== 'idle' && (
        <div
          ref={labelRef}
          className="label label--visible"
          style={{ '--mode-color': color } as React.CSSProperties}
        >
          {displayLabel}
        </div>
      )}
    </>
  );
};

export default Cursor;
