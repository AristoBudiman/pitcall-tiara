// Urutan array roda resmi F1 25: 0=RL, 1=RR, 2=FL, 3=FR
export const WHEEL_RL = 0;
export const WHEEL_RR = 1;
export const WHEEL_FL = 2;
export const WHEEL_FR = 3;

export function formatLapTime(ms: number | null | undefined): string {
  if (!ms || ms <= 0) return "--:--.---";
  const totalSec = ms / 1000;
  const mins = Math.floor(totalSec / 60);
  const secs = Math.floor(totalSec % 60);
  const millis = Math.floor(ms % 1000);
  return `${mins}:${secs.toString().padStart(2, "0")}.${millis.toString().padStart(3, "0")}`;
}

export function formatSectorTime(ms: number | null | undefined): string {
  if (!ms || ms <= 0) return "--.---";
  const secs = ms / 1000;
  return secs.toFixed(3);
}

export function formatGap(ms: number, position: number): string {
  if (position === 1) return "LEADER";
  if (ms <= 0) return "+0.000";
  return `+${(ms / 1000).toFixed(3)}`;
}

export function formatDelta(deltaS: number | null | undefined): string {
  if (deltaS === null || deltaS === undefined) return "-.---";
  const sign = deltaS >= 0 ? "+" : "";
  return `${sign}${deltaS.toFixed(3)}s`;
}

export function formatGear(gear: number): string {
  if (gear < 0) return "R";
  if (gear === 0) return "N";
  return String(gear);
}

export function formatSessionClock(seconds: number): string {
  const s = Math.max(0, Math.floor(seconds));
  const m = Math.floor(s / 60);
  const rem = s % 60;
  return `${m.toString().padStart(2, "0")}:${rem.toString().padStart(2, "0")}`;
}

export function tyreCompoundColor(compound: number): string {
  switch (compound) {
    case 16:
    case 12:
    case 20:
    case 11:
    case 19:
      return "#ef4444"; // Soft / Super Soft
    case 17:
    case 13:
    case 21:
      return "#eab308"; // Medium
    case 18:
    case 14:
    case 22:
    case 9:
      return "#e2e8f0"; // Hard / Dry
    case 7:
      return "#22c55e"; // Inters
    case 8:
    case 10:
    case 15:
      return "#3b82f6"; // Wet
    default:
      return "#94a3b8";
  }
}

export function tyreCompoundShort(name: string): string {
  const lower = name.toLowerCase();
  if (lower.includes("super")) return "SS";
  if (lower.includes("soft")) return "S";
  if (lower.includes("med")) return "M";
  if (lower.includes("hard")) return "H";
  if (lower.includes("inter")) return "I";
  if (lower.includes("wet")) return "W";
  return "?";
}
