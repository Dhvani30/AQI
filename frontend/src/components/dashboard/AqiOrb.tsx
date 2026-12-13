import { useEffect, useRef } from 'react';

interface AqiOrbProps {
  value: number | null;
}

type AqiState = 'good' | 'moderate' | 'sensitive' | 'unhealthy' | 'very-unhealthy' | 'hazardous';

interface Swirl {
  rx: number;
  ry: number;
  rotation: number;
  duration: number;
  direction: 1 | -1;
}

interface Particle {
  swirl: Swirl;
  angle: number;
  radius: number;
  speed: number;
  size: number;
  color: string;
  alpha: number;
  twinkle: number;
}

const SWIRLS: Swirl[] = [
  { rx: 66, ry: 23, rotation: -22, duration: 70, direction: 1 },
  { rx: 60, ry: 29, rotation: -4, duration: 55, direction: -1 },
  { rx: 52, ry: 36, rotation: 18, duration: 80, direction: 1 },
  { rx: 54, ry: 48, rotation: 44, duration: 65, direction: -1 },
  { rx: 56, ry: 57, rotation: 72, duration: 90, direction: 1 },
];

const PALETTES: Record<AqiState, [string, string, string]> = {
  good: ['#E9FFF4', '#8CF0C4', '#0B5A42'],
  moderate: ['#FFF6D0', '#F5D35E', '#6B5208'],
  sensitive: ['#FFE3C8', '#FFB070', '#7A3B18'],
  unhealthy: ['#FFE0DC', '#FF9A94', '#7A2326'],
  'very-unhealthy': ['#F4EAFF', '#C9A6F5', '#4C2A7C'],
  hazardous: ['#FFE4DD', '#FF8878', '#80101E'],
};

function stateFor(value: number | null): AqiState {
  if (value === null || value <= 50) return 'good';
  if (value <= 100) return 'moderate';
  if (value <= 150) return 'sensitive';
  if (value <= 200) return 'unhealthy';
  if (value <= 300) return 'very-unhealthy';
  return 'hazardous';
}

function particleCount(state: AqiState): number {
  const fields: Record<AqiState, number> = {
    good: 1,
    moderate: 2,
    sensitive: 3,
    unhealthy: 4,
    'very-unhealthy': 5,
    hazardous: 6,
  };
  return fields[state] * 24;
}

function createParticles(state: AqiState): Particle[] {
  const colors = PALETTES[state];
  const speedFactor = 0.6 + (particleCount(state) / 24) * 0.18;
  return Array.from({ length: particleCount(state) }, () => {
    const swirl = SWIRLS[Math.floor(Math.random() * SWIRLS.length)];
    const choice = Math.random();
    return {
      swirl,
      angle: Math.random() * Math.PI * 2,
      radius: 0.55 + Math.random() * 0.5,
      speed: (0.012 + Math.random() * 0.03) * speedFactor * swirl.direction,
      size: 0.5 + Math.random() * 1.2 + (choice > 0.92 ? 0.7 : 0),
      color: choice < 0.45 ? colors[0] : choice < 0.8 ? colors[1] : colors[2],
      alpha: 0.35 + Math.random() * 0.6,
      twinkle: Math.random() * Math.PI * 2,
    };
  });
}

export default function AqiOrb({ value }: AqiOrbProps) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const rootRef = useRef<HTMLDivElement>(null);
  const particlesRef = useRef<Particle[]>([]);
  const drawRef = useRef<(seconds: number) => void>(() => undefined);
  const state = stateFor(value);

  useEffect(() => {
    const canvas = canvasRef.current;
    const root = rootRef.current;
    const context = canvas?.getContext('2d');
    if (!canvas || !root || !context) return;

    let visible = true;
    let frame = 0;
    let reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    const startTime = performance.now();
    particlesRef.current = createParticles(state);

    drawRef.current = (seconds) => {
      const ratio = canvas.width / 184;
      context.clearRect(0, 0, canvas.width, canvas.height);
      for (const particle of particlesRef.current) {
        const { swirl } = particle;
        const angle = particle.angle + particle.speed * seconds;
        const spin = (seconds / swirl.duration) * Math.PI * 2 * swirl.direction;
        const rotation = (swirl.rotation * Math.PI) / 180 + spin;
        const x0 = Math.cos(angle) * swirl.rx * particle.radius;
        const y0 = Math.sin(angle) * swirl.ry * particle.radius;
        const x = 92 + x0 * Math.cos(rotation) - y0 * Math.sin(rotation);
        const y = 92 + x0 * Math.sin(rotation) + y0 * Math.cos(rotation);
        context.globalAlpha = particle.alpha * (0.75 + 0.25 * Math.sin(particle.twinkle + seconds * 1.4));
        context.fillStyle = particle.color;
        context.beginPath();
        context.arc(x * ratio, y * ratio, particle.size * ratio, 0, Math.PI * 2);
        context.fill();
      }
      context.globalAlpha = 1;
    };

    const resize = () => {
      const ratio = Math.min(window.devicePixelRatio || 1, 2);
      const size = root.clientWidth || 184;
      canvas.width = Math.round(size * ratio);
      canvas.height = Math.round(size * ratio);
      drawRef.current(0);
    };

    const animate = (now: number) => {
      drawRef.current((now - startTime) / 1000);
      frame = window.requestAnimationFrame(animate);
    };
    const kick = () => {
      window.cancelAnimationFrame(frame);
      if (!visible || reducedMotion || document.hidden) return;
      frame = window.requestAnimationFrame(animate);
    };
    const observer = new IntersectionObserver(([entry]) => {
      visible = entry.isIntersecting;
      kick();
    }, { threshold: 0.05 });
    const resizeObserver = new ResizeObserver(resize);
    const motionQuery = window.matchMedia('(prefers-reduced-motion: reduce)');
    const handleMotionChange = (event: MediaQueryListEvent) => {
      reducedMotion = event.matches;
      kick();
    };
    const handleVisibilityChange = () => kick();

    observer.observe(root);
    resizeObserver.observe(root);
    motionQuery.addEventListener('change', handleMotionChange);
    document.addEventListener('visibilitychange', handleVisibilityChange);
    resize();
    kick();

    return () => {
      window.cancelAnimationFrame(frame);
      observer.disconnect();
      resizeObserver.disconnect();
      motionQuery.removeEventListener('change', handleMotionChange);
      document.removeEventListener('visibilitychange', handleVisibilityChange);
    };
  }, [state]);

  return (
    <div
      ref={rootRef}
      className="aqi-orb"
      data-aqi-state={state}
      aria-hidden="true"
    >
      <div className="aqi-orb__glow" />
      <div className="aqi-orb__sphere">
        <div className="aqi-orb__bloom" />
        <svg className="aqi-orb__swirls" viewBox="0 0 184 184" focusable="false">
          {SWIRLS.map((swirl, index) => (
            <ellipse
              key={index}
              cx="92"
              cy="92"
              rx={swirl.rx}
              ry={swirl.ry}
              className={`aqi-orb-swirl-${index + 1}`}
            />
          ))}
        </svg>
        <canvas ref={canvasRef} className="aqi-orb__particles" />
        <div className="aqi-orb__shade" />
        <div className="aqi-orb__spec" />
      </div>
      <div className="aqi-orb__rim" />
    </div>
  );
}
