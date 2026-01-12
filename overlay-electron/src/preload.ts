import { contextBridge, ipcRenderer } from 'electron';

export interface DisplayInfo {
  id: number;
  bounds: { x: number; y: number; width: number; height: number };
  scaleFactor: number;
}

export interface OverlayState {
  mode: 'idle' | 'pointing' | 'ready' | 'grabbing' | 'scrolling' | 'clicking';
  cursor: [number, number];
  label?: string;
  trail?: Array<[number, number]>;
  timestamp?: number;
}

export interface ManoAPI {
  onState: (callback: (state: OverlayState) => void) => void;
  onDisplayInfo: (callback: (info: DisplayInfo) => void) => void;
}

contextBridge.exposeInMainWorld('mano', {
  onState: (callback: (state: OverlayState) => void) => {
    ipcRenderer.on('overlay-state', (_event, data: string) => {
      callback(JSON.parse(data) as OverlayState);
    });
  },
  onDisplayInfo: (callback: (info: DisplayInfo) => void) => {
    ipcRenderer.on('display-info', (_event, info: DisplayInfo) => {
      callback(info);
    });
  },
} satisfies ManoAPI);
