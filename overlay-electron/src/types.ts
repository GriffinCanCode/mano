export type OverlayMode = 'idle' | 'pointing' | 'ready' | 'grabbing' | 'scrolling' | 'clicking' | 'calibrating' | 'selecting' | 'snapping';

export interface CalibrationData {
  phase: 'detecting' | 'sampling' | 'complete' | 'failed';
  progress: number;
  workspace?: { minX: number; minY: number; maxX: number; maxY: number; confidence: number };
  monitors?: Array<{ id: number; x: number; y: number; width: number; height: number; isPrimary: boolean }>;
  message?: string;
}

export interface HandData {
  points: Array<[number, number, number]>;
  handedness: string;
  confidence: number;
}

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

export interface OverlayState {
  mode: OverlayMode;
  cursor: [number, number];
  label?: string;
  trail?: Array<[number, number]>;
  timestamp?: number;
  calibration?: CalibrationData;
  hands?: HandData[];
  snap?: SnapTarget;
}

export interface DisplayInfo {
  id: number;
  bounds: { x: number; y: number; width: number; height: number };
  scaleFactor: number;
}

declare global {
  interface Window {
    mano: {
      onState: (callback: (state: OverlayState) => void) => void;
      onDisplayInfo: (callback: (info: DisplayInfo) => void) => void;
    };
  }
}
