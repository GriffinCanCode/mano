import React, { useMemo } from 'react';
import { OverlayMode, MODE_COLORS } from './types';

interface Props {
  mode: OverlayMode;
}

const StatusIndicator: React.FC<Props> = ({ mode }) => {
  const color = useMemo(() => MODE_COLORS[mode] || MODE_COLORS.idle, [mode]);

  return (
    <div
      className="status"
      style={{
        '--mode-color': color,
        background: `rgba(${color}, 0.8)`,
      } as React.CSSProperties}
    />
  );
};

export default StatusIndicator;
