import React, { useMemo, useState, useEffect } from 'react';
import { CalibrationData, GuidedCalibrationData } from './types';

interface Props {
  data: CalibrationData;
  cursor: [number, number];
  displayBounds: { x: number; y: number; width: number; height: number };
}

const POSE_ICONS: Record<string, { demo: string; target: string; label: string }> = {
  fist: { demo: '🖐️', target: '✊', label: 'Make a Fist' },
  open_palm: { demo: '✊', target: '🖐️', label: 'Open Palm Wide' },
  pinch: { demo: '🖐️', target: '🤏', label: 'Pinch Fingers' },
};

const DIRECTION_CONFIGS: Record<string, { arrow: string; dir: string; label: string; hand: string }> = {
  point_up: { arrow: '⬆️', dir: 'up', label: 'Point Up', hand: '👆' },
  point_down: { arrow: '⬇️', dir: 'down', label: 'Point Down', hand: '👇' },
  point_left: { arrow: '⬅️', dir: 'left', label: 'Point Left', hand: '👈' },
  point_right: { arrow: '➡️', dir: 'right', label: 'Point Right', hand: '👉' },
};

const POSITION_STEPS = new Set(['center', 'top_left', 'top_right', 'bottom_left', 'bottom_right']);

const Calibration: React.FC<Props> = ({ data, cursor, displayBounds }) => {
  const [completedSteps, setCompletedSteps] = useState<Set<number>>(new Set());
  const isActive = data.phase !== 'complete';
  const isComplete = data.phase === 'complete';
  const isFailed = data.phase === 'failed';

  // Track completed steps
  useEffect(() => {
    if (data.guided) {
      const newCompleted = new Set(completedSteps);
      for (let i = 0; i < data.guided.step_index; i++) {
        newCompleted.add(i);
      }
      if (newCompleted.size !== completedSteps.size) {
        setCompletedSteps(newCompleted);
      }
    }
  }, [data.guided?.step_index]);

  // Reset on new calibration
  useEffect(() => {
    if (data.phase === 'detecting') {
      setCompletedSteps(new Set());
    }
  }, [data.phase]);

  if (!isActive && !isComplete) return null;

  const guided = data.guided;
  const pct = Math.round((guided?.progress ?? data.progress) * 100);

  const getStepTitle = (key: string): string => {
    const titles: Record<string, string> = {
      'DETECTING_HAND': 'Hand Detection',
      'center': 'Center Position',
      'top_left': 'Top Left',
      'top_right': 'Top Right',
      'bottom_left': 'Bottom Left',
      'bottom_right': 'Bottom Right',
      'fist': 'Fist Pose',
      'open_palm': 'Open Palm',
      'point_up': 'Point Up',
      'point_down': 'Point Down',
      'point_left': 'Point Left',
      'point_right': 'Point Right',
      'pinch': 'Pinch Gesture',
      'COMPLETE': 'Complete!',
    };
    return titles[key] || 'Calibration';
  };

  const renderGuide = () => {
    if (!guided?.data_key) return null;
    const { data_key, hand_position, step_progress } = guided;

    // Position guide
    if (POSITION_STEPS.has(data_key)) {
      const handPos = hand_position || {
        x: (cursor[0] - displayBounds.x) / displayBounds.width,
        y: (cursor[1] - displayBounds.y) / displayBounds.height,
      };
      return (
        <div className="calibration__position-guide calibration__position-guide--active">
          {['top_left', 'top_right', 'center', 'bottom_left', 'bottom_right'].map(pos => (
            <div
              key={pos}
              className={`calibration__position-target calibration__position-target--${pos} ${
                pos === data_key ? 'calibration__position-target--active' : ''
              } ${completedSteps.has(['center', 'top_left', 'top_right', 'bottom_left', 'bottom_right'].indexOf(pos)) ? 'calibration__position-target--completed' : ''}`}
            >
              {pos === 'center' ? '⭕' : pos === 'top_left' ? '↖️' : pos === 'top_right' ? '↗️' : pos === 'bottom_left' ? '↙️' : '↘️'}
            </div>
          ))}
          <div
            className="calibration__hand-cursor"
            style={{ left: `${handPos.x * 100}%`, top: `${handPos.y * 100}%` }}
          >
            ✋
          </div>
        </div>
      );
    }

    // Pose guide
    if (POSE_ICONS[data_key]) {
      const cfg = POSE_ICONS[data_key];
      return (
        <div className="calibration__pose-guide calibration__pose-guide--active">
          <div className="calibration__pose-demo">
            <div className="calibration__pose-hand">{cfg.demo}</div>
            <div className="calibration__pose-label">Current</div>
          </div>
          <div className="calibration__pose-arrow">→</div>
          <div className="calibration__pose-target">
            <div className="calibration__pose-hand">{cfg.target}</div>
            <div className="calibration__pose-label">{cfg.label}</div>
          </div>
        </div>
      );
    }

    // Direction guide
    if (DIRECTION_CONFIGS[data_key]) {
      const cfg = DIRECTION_CONFIGS[data_key];
      return (
        <div className="calibration__direction-guide calibration__direction-guide--active">
          <div className="calibration__direction-compass">
            <div className={`calibration__direction-arrow calibration__direction-arrow--${cfg.dir}`}>
              {cfg.arrow}
            </div>
            <div className="calibration__direction-label">{cfg.label}</div>
          </div>
          <div className="calibration__direction-hand">{cfg.hand}</div>
        </div>
      );
    }

    return null;
  };

  return (
    <div className={`calibration ${isActive ? 'calibration--active' : ''} ${isComplete ? 'calibration--complete' : ''} ${isFailed ? 'calibration--failed' : ''}`}>
      <div className="calibration__container">
        {/* Step dots */}
        {guided && (
          <div className="calibration__steps">
            {Array.from({ length: guided.total_steps }).map((_, i) => (
              <div
                key={i}
                className={`calibration__step-dot ${
                  i < guided.step_index ? 'calibration__step-dot--completed' :
                  i === guided.step_index ? 'calibration__step-dot--current' :
                  'calibration__step-dot--pending'
                }`}
              />
            ))}
          </div>
        )}

        {/* Header */}
        <div className="calibration__header">
          <div className="calibration__icon">{guided?.icon || '🖐️'}</div>
          <h1 className="calibration__title">
            {guided ? getStepTitle(guided.data_key || guided.phase) : 'Calibration'}
          </h1>
          <p className="calibration__subtitle">
            {guided?.instruction || data.message || 'Getting ready...'}
          </p>
        </div>

        {/* Visual guide */}
        <div className="calibration__visual">{renderGuide()}</div>

        {/* Progress */}
        <div className="calibration__progress">
          <div className="calibration__progress-bar">
            <div className="calibration__progress-fill" style={{ width: `${pct}%` }} />
            <div className="calibration__progress-glow" />
          </div>
          <div className="calibration__progress-info">
            {guided && (
              <span className="calibration__progress-step">
                Step {guided.step_index + 1}/{guided.total_steps}
              </span>
            )}
            <span className="calibration__progress-text">{pct}%</span>
          </div>
        </div>

        {/* Hold indicator */}
        {guided && guided.step_progress > 0 && guided.step_progress < 1 && (
          <div className="calibration__hold-indicator calibration__hold-indicator--active">
            <div className="calibration__hold-ring">
              <svg viewBox="0 0 100 100">
                <circle className="calibration__hold-bg" cx="50" cy="50" r="45" />
                <circle
                  className="calibration__hold-progress"
                  cx="50" cy="50" r="45"
                  style={{ strokeDashoffset: 283 * (1 - guided.step_progress) }}
                />
              </svg>
            </div>
            <span className="calibration__hold-text">Hold...</span>
          </div>
        )}

        {/* Monitor info */}
        {data.monitors && data.monitors.length > 0 && (
          <div className="calibration__monitors">
            {data.monitors.map(m => (
              <div key={m.id} className={`calibration__monitor-badge ${m.isPrimary ? 'calibration__monitor-badge--primary' : ''}`}>
                <span className="calibration__monitor-icon">{m.isPrimary ? '🖥️' : '📺'}</span>
                <span>{m.width}×{m.height}</span>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
};

export default Calibration;
