import React, { useRef, useEffect, useMemo } from 'react';
import { HandData, OverlayMode, MODE_COLORS, HAND_CONNECTIONS, FINGERTIPS } from './types';

interface Particle {
  x: number;
  y: number;
  vx: number;
  vy: number;
  life: number;
  r: number;
  g: number;
  b: number;
  size: number;
}

const particles: Particle[] = [];

interface Props {
  hands?: HandData[];
  mode: OverlayMode;
}

const FloatingHand: React.FC<Props> = ({ hands, mode }) => {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const frameRef = useRef<number>(0);
  
  const color = useMemo(() => MODE_COLORS[mode] || MODE_COLORS.idle, [mode]);
  const [r, g, b] = useMemo(() => color.split(',').map(s => parseInt(s.trim())), [color]);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    
    const ctx = canvas.getContext('2d')!;
    let animating = true;
    
    const W = 200, H = 150;
    const dpr = window.devicePixelRatio || 1;
    canvas.width = W * dpr;
    canvas.height = H * dpr;
    ctx.scale(dpr, dpr);

    const draw = () => {
      if (!animating) return;
      frameRef.current++;
      const time = performance.now() * 0.001;
      
      ctx.clearRect(0, 0, W, H);
      
      updateParticles(ctx, W, H);
      
      if (!hands || hands.length === 0) {
        drawIdleState(ctx, time, W, H);
        requestAnimationFrame(draw);
        return;
      }

      hands.forEach(hand => {
        const pts = hand.points;
        const screenPts = pts.map(p => ({
          x: p[0] * W * 0.85 + W * 0.075,
          y: p[1] * H * 0.85 + H * 0.075,
          z: p[2]
        }));

        drawEnergyField(ctx, screenPts, r, g, b, W, H);
        drawConnections(ctx, screenPts, time, r, g, b);
        drawJoints(ctx, screenPts, time, r, g, b);
        drawFingertips(ctx, screenPts, time, r, g, b);
        spawnParticles(screenPts, r, g, b);
      });

      requestAnimationFrame(draw);
    };

    draw();
    return () => { animating = false; };
  }, [hands, r, g, b]);

  return (
    <div
      className="floating-hand"
      style={{
        position: 'fixed',
        top: 16,
        right: 16,
        width: 200,
        height: 150,
        pointerEvents: 'none',
        zIndex: 100,
        borderRadius: 12,
        background: 'linear-gradient(135deg, rgba(0,20,30,0.6) 0%, rgba(0,10,20,0.4) 100%)',
        border: `1px solid rgba(${color}, 0.25)`,
        boxShadow: '0 4px 20px rgba(0,0,0,0.4), inset 0 0 30px rgba(0,0,0,0.2)',
        overflow: 'hidden',
      }}
    >
      <div
        style={{
          position: 'absolute',
          top: 6,
          left: 8,
          fontSize: 7,
          fontWeight: 700,
          letterSpacing: 1.5,
          color: `rgba(${color}, 0.6)`,
          textTransform: 'uppercase',
          fontFamily: '"SF Mono", "Monaco", "Courier New", monospace',
        }}
      >
        TRACKING
      </div>
      <canvas
        ref={canvasRef}
        style={{
          width: '100%',
          height: '100%',
        }}
      />
    </div>
  );
};

function spawnParticles(pts: { x: number; y: number; z: number }[], r: number, g: number, b: number) {
  FINGERTIPS.forEach(tip => {
    if (Math.random() > 0.2) return;
    const p = pts[tip];
    particles.push({
      x: p.x,
      y: p.y,
      vx: (Math.random() - 0.5) * 2,
      vy: (Math.random() - 0.5) * 2 - 0.5,
      life: 1,
      r, g, b,
      size: Math.random() * 2 + 1,
    });
  });
  while (particles.length > 60) particles.shift();
}

function updateParticles(ctx: CanvasRenderingContext2D, w: number, h: number) {
  for (let i = particles.length - 1; i >= 0; i--) {
    const p = particles[i];
    p.life -= 0.03;
    
    if (p.life <= 0 || p.x < 0 || p.x > w || p.y < 0 || p.y > h) {
      particles.splice(i, 1);
      continue;
    }
    
    p.x += p.vx * 0.5;
    p.y += p.vy * 0.5;
    p.vy += 0.02;
    
    const alpha = p.life * 0.7;
    const size = p.size * p.life;
    
    ctx.shadowBlur = 6;
    ctx.shadowColor = `rgba(${p.r}, ${p.g}, ${p.b}, ${alpha})`;
    ctx.fillStyle = `rgba(${p.r}, ${p.g}, ${p.b}, ${alpha})`;
    ctx.beginPath();
    ctx.arc(p.x, p.y, size, 0, Math.PI * 2);
    ctx.fill();
    ctx.shadowBlur = 0;
  }
}

function drawIdleState(ctx: CanvasRenderingContext2D, time: number, w: number, h: number) {
  const cx = w / 2, cy = h / 2;
  const pulse = 0.5 + 0.3 * Math.sin(time * 2);
  
  ctx.strokeStyle = `rgba(100, 120, 140, ${pulse * 0.4})`;
  ctx.lineWidth = 1;
  ctx.setLineDash([4, 4]);
  ctx.lineDashOffset = time * 20;
  ctx.beginPath();
  ctx.arc(cx, cy, 30 + Math.sin(time * 3) * 4, 0, Math.PI * 2);
  ctx.stroke();
  ctx.setLineDash([]);
  
  ctx.fillStyle = `rgba(100, 120, 140, ${pulse * 0.6})`;
  ctx.font = '8px "SF Mono", monospace';
  ctx.textAlign = 'center';
  ctx.fillText(`SCANNING${'.'.repeat(Math.floor(time * 2) % 4)}`, cx, cy + 50);
}

function drawEnergyField(
  ctx: CanvasRenderingContext2D,
  pts: { x: number; y: number; z: number }[],
  r: number, g: number, b: number,
  w: number, h: number
) {
  const cx = pts.reduce((s, p) => s + p.x, 0) / pts.length;
  const cy = pts.reduce((s, p) => s + p.y, 0) / pts.length;
  
  const grad = ctx.createRadialGradient(cx, cy, 0, cx, cy, 80);
  grad.addColorStop(0, `rgba(${r}, ${g}, ${b}, 0.15)`);
  grad.addColorStop(0.6, `rgba(${r}, ${g}, ${b}, 0.05)`);
  grad.addColorStop(1, 'transparent');
  
  ctx.fillStyle = grad;
  ctx.fillRect(0, 0, w, h);
}

function drawConnections(
  ctx: CanvasRenderingContext2D,
  pts: { x: number; y: number; z: number }[],
  time: number,
  r: number, g: number, b: number
) {
  ctx.shadowBlur = 6;
  ctx.shadowColor = `rgba(${r}, ${g}, ${b}, 0.6)`;
  
  HAND_CONNECTIONS.forEach(([i, j], idx) => {
    const p1 = pts[i], p2 = pts[j];
    const pulse = 0.5 + 0.5 * Math.sin(time * 4 + idx * 0.3);
    
    const grad = ctx.createLinearGradient(p1.x, p1.y, p2.x, p2.y);
    grad.addColorStop(0, `rgba(${r}, ${g}, ${b}, ${0.5 + pulse * 0.4})`);
    grad.addColorStop(0.5, `rgba(255, 255, 255, ${0.2 + pulse * 0.2})`);
    grad.addColorStop(1, `rgba(${r}, ${g}, ${b}, ${0.5 + pulse * 0.4})`);
    
    ctx.strokeStyle = grad;
    ctx.lineWidth = 1.2 + pulse * 0.5;
    ctx.lineCap = 'round';
    ctx.beginPath();
    ctx.moveTo(p1.x, p1.y);
    ctx.lineTo(p2.x, p2.y);
    ctx.stroke();
    
    // Energy pulse
    const t = (time * 2 + idx * 0.5) % 1;
    const px = p1.x + (p2.x - p1.x) * t;
    const py = p1.y + (p2.y - p1.y) * t;
    
    ctx.fillStyle = `rgba(255, 255, 255, ${0.6 * (1 - Math.abs(t - 0.5) * 2)})`;
    ctx.beginPath();
    ctx.arc(px, py, 1.5, 0, Math.PI * 2);
    ctx.fill();
  });
  
  ctx.shadowBlur = 0;
}

function drawJoints(
  ctx: CanvasRenderingContext2D,
  pts: { x: number; y: number; z: number }[],
  time: number,
  r: number, g: number, b: number
) {
  pts.forEach((p, idx) => {
    const isTip = FINGERTIPS.includes(idx);
    const isBase = [0, 5, 9, 13, 17].includes(idx);
    const size = isTip ? 4 : isBase ? 3 : 2;
    const pulse = 0.7 + 0.3 * Math.sin(time * 5 + idx);
    
    ctx.shadowBlur = 8;
    ctx.shadowColor = `rgba(${r}, ${g}, ${b}, 0.8)`;
    
    // Outer ring
    ctx.strokeStyle = `rgba(${r}, ${g}, ${b}, ${pulse * 0.8})`;
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.arc(p.x, p.y, size + 2, 0, Math.PI * 2);
    ctx.stroke();
    
    // Inner fill
    const grad = ctx.createRadialGradient(p.x, p.y, 0, p.x, p.y, size);
    grad.addColorStop(0, `rgba(255, 255, 255, ${pulse})`);
    grad.addColorStop(0.5, `rgba(${r}, ${g}, ${b}, ${pulse})`);
    grad.addColorStop(1, `rgba(${r}, ${g}, ${b}, ${pulse * 0.4})`);
    
    ctx.fillStyle = grad;
    ctx.beginPath();
    ctx.arc(p.x, p.y, size, 0, Math.PI * 2);
    ctx.fill();
    
    ctx.shadowBlur = 0;
  });
}

function drawFingertips(
  ctx: CanvasRenderingContext2D,
  pts: { x: number; y: number; z: number }[],
  time: number,
  r: number, g: number, b: number
) {
  FINGERTIPS.forEach((tip, i) => {
    const p = pts[tip];
    
    // Expanding rings (smaller)
    for (let ring = 0; ring < 2; ring++) {
      const t = (time + ring * 0.4) % 1.5;
      const scale = t * 12;
      const alpha = Math.max(0, 1 - t / 1.5) * 0.3;
      
      ctx.strokeStyle = `rgba(${r}, ${g}, ${b}, ${alpha})`;
      ctx.lineWidth = 0.8;
      ctx.beginPath();
      ctx.arc(p.x, p.y, 5 + scale, 0, Math.PI * 2);
      ctx.stroke();
    }
    
    // Core glow
    const grad = ctx.createRadialGradient(p.x, p.y, 0, p.x, p.y, 10);
    grad.addColorStop(0, `rgba(255, 255, 255, 0.5)`);
    grad.addColorStop(0.4, `rgba(${r}, ${g}, ${b}, 0.3)`);
    grad.addColorStop(1, 'transparent');
    
    ctx.fillStyle = grad;
    ctx.beginPath();
    ctx.arc(p.x, p.y, 10, 0, Math.PI * 2);
    ctx.fill();
    
    // Orbiting dots (smaller orbit)
    for (let j = 0; j < 2; j++) {
      const angle = time * 3 + j * Math.PI + i;
      const ox = p.x + Math.cos(angle) * 8;
      const oy = p.y + Math.sin(angle) * 8;
      
      ctx.fillStyle = `rgba(${r}, ${g}, ${b}, 0.6)`;
      ctx.beginPath();
      ctx.arc(ox, oy, 1, 0, Math.PI * 2);
      ctx.fill();
    }
  });
}

export default FloatingHand;
