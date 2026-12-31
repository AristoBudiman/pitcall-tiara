/**
 * Tabel warna dan nama tim resmi berdasarkan Lampiran Spesifikasi UDP:
 * - F1 25 (v3, hal. 23) untuk format 2025
 * - F1 25: 2026 Season Pack (v1.2, hal. 25) untuk format 2026
 */

export interface TeamMeta {
  name: string;
  color: string;
}

export const TEAM_META_BY_ID: Record<number, TeamMeta> = {
  // F1 2025
  0: { name: "Mercedes", color: "#27F4D2" },
  1: { name: "Ferrari", color: "#E80020" },
  2: { name: "Red Bull Racing", color: "#3671C6" },
  3: { name: "Williams", color: "#64C4FF" },
  4: { name: "Aston Martin", color: "#229971" },
  5: { name: "Alpine", color: "#0093CC" },
  6: { name: "RB", color: "#6692FF" },
  7: { name: "Haas", color: "#B6BABD" },
  8: { name: "McLaren", color: "#FF8000" },
  9: { name: "Sauber", color: "#52E252" },
  // Generic / Custom / Story
  41: { name: "F1 Generic", color: "#94A3B8" },
  104: { name: "F1 Custom Team", color: "#A855F7" },
  129: { name: "Konnersport", color: "#F59E0B" },
  142: { name: "APXGP '24", color: "#D4AF37" },
  154: { name: "APXGP '25", color: "#D4AF37" },
  155: { name: "Konnersport '24", color: "#F59E0B" },
  // F2 '24
  158: { name: "Art GP '24", color: "#CBD5E1" },
  159: { name: "Campos '24", color: "#F97316" },
  160: { name: "Rodin Motorsport '24", color: "#EC4899" },
  161: { name: "AIX Racing '24", color: "#22C55E" },
  162: { name: "DAMS '24", color: "#38BDF8" },
  163: { name: "Hitech '24", color: "#E2E8F0" },
  164: { name: "MP Motorsport '24", color: "#FB923C" },
  165: { name: "Prema '24", color: "#EF4444" },
  166: { name: "Trident '24", color: "#3B82F6" },
  167: { name: "Van Amersfoort Racing '24", color: "#EA580C" },
  168: { name: "Invicta '24", color: "#EAB308" },
  // F1 '24
  185: { name: "Mercedes '24", color: "#27F4D2" },
  186: { name: "Ferrari '24", color: "#E80020" },
  187: { name: "Red Bull Racing '24", color: "#3671C6" },
  188: { name: "Williams '24", color: "#64C4FF" },
  189: { name: "Aston Martin '24", color: "#229971" },
  190: { name: "Alpine '24", color: "#0093CC" },
  191: { name: "RB '24", color: "#6692FF" },
  192: { name: "Haas '24", color: "#B6BABD" },
  193: { name: "McLaren '24", color: "#FF8000" },
  194: { name: "Sauber '24", color: "#52E252" },
  // F2 '25 (2026 Season Pack)
  465: { name: "Art GP '25", color: "#CBD5E1" },
  466: { name: "Campos '25", color: "#F97316" },
  467: { name: "Rodin Motorsport '25", color: "#EC4899" },
  468: { name: "AIX Racing '25", color: "#22C55E" },
  469: { name: "DAMS '25", color: "#38BDF8" },
  470: { name: "Hitech '25", color: "#E2E8F0" },
  471: { name: "MP Motorsport '25", color: "#FB923C" },
  472: { name: "Prema '25", color: "#EF4444" },
  473: { name: "Trident '25", color: "#3B82F6" },
  474: { name: "Van Amersfoort Racing '25", color: "#EA580C" },
  475: { name: "Invicta '25", color: "#EAB308" },
  // F1 '26 (2026 Season Pack)
  476: { name: "Mercedes '26", color: "#27F4D2" },
  477: { name: "Ferrari '26", color: "#E80020" },
  478: { name: "Red Bull Racing '26", color: "#3671C6" },
  479: { name: "Williams '26", color: "#64C4FF" },
  480: { name: "Aston Martin '26", color: "#229971" },
  481: { name: "Alpine '26", color: "#0093CC" },
  482: { name: "RB '26", color: "#6692FF" },
  483: { name: "Haas '26", color: "#B6BABD" },
  484: { name: "McLaren '26", color: "#FF8000" },
  485: { name: "Audi '26", color: "#F50537" },
  486: { name: "Cadillac '26", color: "#E5C158" },
  // F2 '26 (2026 Season Pack)
  489: { name: "Art GP '26", color: "#CBD5E1" },
  490: { name: "Campos '26", color: "#F97316" },
  491: { name: "Rodin Motorsport '26", color: "#EC4899" },
  492: { name: "AIX Racing '26", color: "#22C55E" },
  493: { name: "DAMS '26", color: "#38BDF8" },
  494: { name: "Hitech '26", color: "#E2E8F0" },
  495: { name: "MP Motorsport '26", color: "#FB923C" },
  496: { name: "Prema '26", color: "#EF4444" },
  497: { name: "Trident '26", color: "#3B82F6" },
  498: { name: "Van Amersfoort Racing '26", color: "#EA580C" },
  499: { name: "Invicta '26", color: "#EAB308" },
};

export function getTeamColor(teamId: number, fallbackColor?: string): string {
  if (fallbackColor && fallbackColor.startsWith("#")) return fallbackColor;
  return TEAM_META_BY_ID[teamId]?.color ?? "#94A3B8";
}

export function getTeamName(teamId: number, fallbackName?: string): string {
  if (fallbackName && fallbackName !== "Unknown Team") return fallbackName;
  return TEAM_META_BY_ID[teamId]?.name ?? `Team ${teamId}`;
}

export function driverShortCode(driverName: string, carIndex = 0): string {
  const raw = (driverName || "").trim();
  if (!raw) return `C${String(carIndex + 1).padStart(2, "0")}`;
  const parts = raw.split(/\s+/).filter(Boolean);
  if (parts.length === 2 && parts[0].toLowerCase() === "car" && /^\d+$/.test(parts[1])) {
    return `C${parts[1].padStart(2, "0")}`;
  }
  const target = parts.length > 1 ? parts[parts.length - 1] : parts[0];
  const letters = target.replace(/[^A-Za-z]/g, "");
  if (letters.length >= 3) return letters.slice(0, 3).toUpperCase();
  const alnum = raw.replace(/[^A-Za-z0-9]/g, "");
  if (alnum.length > 0) return alnum.slice(0, 3).toUpperCase();
  return `C${String(carIndex + 1).padStart(2, "0")}`;
}
