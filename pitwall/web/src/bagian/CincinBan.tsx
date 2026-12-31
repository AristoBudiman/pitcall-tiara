/** Cincin ban: satu segmen berarti satu lap lagi yang disarankan untuk ban itu. Arti yang sama di semua tempat; huruf komponnya di tengah. */
import { hurufKompon, warnaKompon } from "../susunan/alat/umum";
import type { LiveSnapshot } from "../tipe";

/** Umur pakai tiap kompon menurut game (dari daftar set ban pemain). Lawan memakai angka kompon yang sama, jadi itu perkiraan. */
export function umurPakai(s: LiveSnapshot | null | undefined, kompon: string): number | null { const x = s?.player.tyre_sets?.sets.filter((q) => q.compound_name === kompon).map((q) => q.usable_life) ?? []; const m = Math.max(0, ...x); return m || null; }
export function CincinBan({ x, y, r, kompon, umur, sisa }: { x: number; y: number; r: number; kompon: string; umur: number; sisa: number | null }) {
  const w = warnaKompon(kompon), n = sisa === null ? 0 : Math.min(40, Math.max(1, Math.round(umur + sisa))), nyala = sisa === null ? 0 : Math.max(0, Math.round(sisa)), t = r * 0.27, q = r - t / 2, sela = n > 26 ? 0.05 : 0.09;
  const busur = (i: number) => { const a = (i / n) * Math.PI * 2 - Math.PI / 2 + sela / 2 + 0.01, b = ((i + 1) / n) * Math.PI * 2 - Math.PI / 2 - sela / 2; return `M${(q * Math.cos(a)).toFixed(2)} ${(q * Math.sin(a)).toFixed(2)}A${q} ${q} 0 0 1 ${(q * Math.cos(b)).toFixed(2)} ${(q * Math.sin(b)).toFixed(2)}`; };
  return (
    <g transform={`translate(${x.toFixed(1)} ${y.toFixed(1)})`} fill="none" strokeWidth={t}>
      {sisa === null || n < 2 ? <circle r={q} stroke={w} strokeWidth={t * 0.6} /> : Array.from({ length: n }, (_, i) => <path key={i} d={busur(i)} stroke={w} opacity={i < n - nyala ? 0.24 : 1} />)}
      <text y={Math.max(14, r * 0.92) * 0.335} textAnchor="middle" style={{ fontSize: Math.max(14, r * 0.92), fontWeight: 700, fill: w }}>{hurufKompon(kompon.replace("-", ""))}</text>
    </g>);
}
