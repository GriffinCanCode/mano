import React, { useRef, useLayoutEffect } from 'react';
import { MODE_COLORS } from './types';

interface Props {
  x: number;
  y: number;
  visible: boolean;
}

const ScrollIndicator: React.FC<Props> = ({ x, y, visible }) => {
  const ref = useRef<HTMLDivElement>(null);

  // Direct DOM update for instant position changes
  useLayoutEffect(() => {
    if (ref.current) {
      ref.current.style.transform = `translate3d(${x}px, ${y}px, 0)`;
    }
  }, [x, y]);

  if (!visible) return null;

  return (
    <div
      ref={ref}
      className="scroll-indicator scroll-indicator--visible"
      style={{ '--mode-color': MODE_COLORS.scrolling } as React.CSSProperties}
    >
      <div className="scroll-indicator__arrow scroll-indicator__arrow--up">▲</div>
      <div className="scroll-indicator__line" />
      <div className="scroll-indicator__arrow scroll-indicator__arrow--down">▼</div>
    </div>
  );
};

export default ScrollIndicator;
