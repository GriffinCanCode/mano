export type OverlayMode = 'idle' | 'pointing' | 'ready' | 'grabbing' | 'scrolling' | 'clicking' | 'selecting' | 'calibrating' | 'snapping';

export interface SnapTarget {
  x: number;
  y: number;
  width: number;
  height: number;
  role: string;
  title: string;
  is_snapped: boolean;
  is_traffic_light: boolean;
  is_input: boolean;
  is_button: boolean;
}

export interface GuidedCalibrationData {
  phase: string;
  instruction: string;
  icon: string;
  step_index: number;
  total_steps: number;
  progress: number;
  step_progress: number;
  data_key: string | null;
  hand_position?: { x: number; y: number };
}

export interface CalibrationData {
  phase: 'detecting' | 'sampling' | 'complete' | 'failed';
  progress: number;
  workspace?: { minX: number; minY: number; maxX: number; maxY: number; confidence: number };
  monitors?: Array<{ id: number; x: number; y: number; width: number; height: number; isPrimary: boolean }>;
  message?: string;
  guided?: GuidedCalibrationData;
}

export interface HandData {
  points: Array<[number, number, number]>;
  handedness: string;
  confidence: number;
}

export interface OverlayState {
  mode: OverlayMode;
  cursor: [number, number];
  label?: string;
  trail?: Array<[number, number]>;
  timestamp?: number;
  calibration?: CalibrationData;
  hands?: HandData[];
  snap?: SnapTarget;
  speed?: number;  // Cursor speed in px/sec for velocity-based visuals
}

export interface DisplayInfo {
  id: number;
  bounds: { x: number; y: number; width: number; height: number };
  scaleFactor: number;
}

export const MODE_COLORS: Record<OverlayMode, string> = {
  idle: '140, 160, 180',
  pointing: '0, 220, 255',
  ready: '255, 220, 0',
  grabbing: '255, 80, 120',
  scrolling: '0, 255, 180',
  clicking: '255, 50, 100',
  selecting: '180, 100, 255',
  calibrating: '120, 80, 255',
  snapping: '0, 255, 120',  // Neon green - magnetic snap
};

export const MODE_LABELS: Record<OverlayMode, string> = {
  idle: '',
  pointing: 'POINT',
  ready: 'READY',
  grabbing: 'MOVING',
  scrolling: 'SCROLL',
  clicking: 'CLICK',
  selecting: 'SELECT',
  calibrating: 'CALIBRATING',
  snapping: 'SNAP',
};

// Hand skeleton connections
export const HAND_CONNECTIONS = [
  [0, 1], [1, 2], [2, 3], [3, 4],
  [0, 5], [5, 6], [6, 7], [7, 8],
  [0, 9], [9, 10], [10, 11], [11, 12],
  [0, 13], [13, 14], [14, 15], [15, 16],
  [0, 17], [17, 18], [18, 19], [19, 20],
  [5, 9], [9, 13], [13, 17], [0, 17]
];

// Fingertip indices
export const FINGERTIPS = [4, 8, 12, 16, 20];
