import React, { useMemo } from 'react';
import { SnapTarget, MODE_COLORS } from './types';

interface Props {
  snap?: SnapTarget;
  toLocal: (gx: number, gy: number) => { x: number; y: number; visible: boolean };
  scaleFactor: number;
}

const SnapIndicator: React.FC<Props> = ({ snap, toLocal, scaleFactor }) => {
  const style = useMemo(() => {
    if (!snap) return null;
    
    const { x, y, visible } = toLocal(snap.x, snap.y);
    if (!visible) return null;
    
    const width = snap.width * scaleFactor;
    const height = snap.height * scaleFactor;
    
    return {
      left: x,
      top: y,
      width,
      height,
      '--snap-color': MODE_COLORS.snapping,
    } as React.CSSProperties;
  }, [snap, toLocal, scaleFactor]);

  if (!snap || !style) return null;

  const targetType = snap.is_traffic_light
    ? 'traffic-light'
    : snap.is_input
    ? 'input'
    : snap.is_button
    ? 'button'
    : 'generic';

  return (
    <div
      className={`snap-indicator snap-indicator--${targetType} ${snap.is_snapped ? 'snap-indicator--locked' : ''}`}
      style={style}
    >
      <div className="snap-indicator__border" />
      <div className="snap-indicator__corners">
        <span className="snap-indicator__corner snap-indicator__corner--tl" />
        <span className="snap-indicator__corner snap-indicator__corner--tr" />
        <span className="snap-indicator__corner snap-indicator__corner--bl" />
        <span className="snap-indicator__corner snap-indicator__corner--br" />
      </div>
      {snap.is_snapped && (
        <div className="snap-indicator__magnet">
          <svg viewBox="0 0 24 24" width="16" height="16">
            <path
              fill="currentColor"
              d="M3 7v6a9 9 0 0 0 18 0V7h-4v6a5 5 0 0 1-10 0V7H3zm4-2h4v8a1 1 0 0 0 2 0V5h4V3H7v2z"
            />
          </svg>
        </div>
      )}
    </div>
  );
};

export default SnapIndicator;
