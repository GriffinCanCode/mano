import React, { useRef, useLayoutEffect, useMemo } from 'react';
import { OverlayMode, MODE_COLORS } from './types';

interface Props {
  trail?: Array<[number, number]>;
  mode: OverlayMode;
  toLocal: (gx: number, gy: number) => { x: number; y: number; visible: boolean };
}

const TRAIL_SIZE = 8; // Reduced for better perf

const Trail: React.FC<Props> = ({ trail, mode, toLocal }) => {
  const containerRef = useRef<HTMLDivElement>(null);
  const dotsRef = useRef<HTMLDivElement[]>([]);
  const color = useMemo(() => MODE_COLORS[mode] || MODE_COLORS.idle, [mode]);

  // Direct DOM manipulation for instant trail updates
  useLayoutEffect(() => {
    if (!containerRef.current) return;
    
    const container = containerRef.current;
    const len = Math.min(trail?.length || 0, TRAIL_SIZE);
    
    // Ensure we have enough dot elements
    while (dotsRef.current.length < TRAIL_SIZE) {
      const dot = document.createElement('div');
      dot.className = 'trail__dot';
      dot.style.cssText = 'position:fixed;top:0;left:0;width:5px;height:5px;pointer-events:none;will-change:transform,opacity;';
      container.appendChild(dot);
      dotsRef.current.push(dot);
    }
    
    // Update dot positions
    for (let i = 0; i < TRAIL_SIZE; i++) {
      const dot = dotsRef.current[i];
      if (i >= len || !trail) {
        dot.style.opacity = '0';
        continue;
      }
      
      const [gx, gy] = trail[trail.length - len + i];
      const { x, y, visible } = toLocal(gx, gy);
      
      if (!visible) {
        dot.style.opacity = '0';
        continue;
      }
      
      const progress = (i + 1) / len;
      dot.style.transform = `translate3d(${x}px, ${y}px, 0) scale(${0.4 + progress * 0.6}) rotate(45deg)`;
      dot.style.opacity = String(progress * 0.35);
      dot.style.background = `rgba(${color}, ${progress * 0.5})`;
      dot.style.boxShadow = `0 0 4px rgba(${color}, ${progress * 0.4})`;
    }
  }, [trail, toLocal, color]);

  return <div ref={containerRef} className="trail" />;
};

export default Trail;
