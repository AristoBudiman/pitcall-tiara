/** Gambar kecil tiap fitur, satu keluarga: kotak 28, garis 1,8, ujung bulat, satu isi pekat. Mobil dan setirnya dari bentuk aslinya; sebagian hidup mengikuti data. */
import { tx } from "../bahasa";
import { useMemo } from "react";
import { ATAS } from "../gambar/bentuk-mobil";
import { trekSekarang } from "../lintasan/bentuk";
import { pakai, type Keadaan } from "../sumber/toko";
import { warnaKompon } from "../susunan/alat/umum";

const G = { fill: "none", stroke: "currentColor", strokeWidth: 1.8, strokeLinecap: "round", strokeLinejoin: "round" } as const;
const P = (k: Keadaan) => (k.langsung?.connected ? k.langsung.player : null);
const Atas = ({ x, y, s, isi = "currentColor", rot = -90 }: { x: number; y: number; s: number; isi?: string; rot?: number }) => <path d={ATAS.siluet} transform={`translate(${x} ${y}) rotate(${rot}) scale(${s}) translate(-15 0)`} fill={isi} stroke="none" />;

const A = "var(--tim)";   // satu aksen tiap gambar, di bagian yang bermakna

function Setir() { const s = pakai((k) => Math.round((P(k)?.steer ?? 0) * 40)); return <g {...G} transform={`rotate(${s} 14 14)`}><path d="M4 17.500V11C4 7.500 6 6 9 6h10c3 0 5 1.500 5 5v6.500c0 3-1 5-2.600 5S19 20.500 18.500 18.500 17 16.500 14 16.500s-4 0-4.500 2-1.300 4-2.900 4S4 20.500 4 17.500Z" /><path d="M10.500 11h7" stroke={A} strokeWidth="3.200" /></g>; }
function Bendera() { const sc = pakai((k) => k.langsung?.session.safety_car_status ?? 0); return <g {...G}><path d="M6 24.500V4" /><path d="M6 5c5-2.500 9 2.500 16 0v10c-7 2.500-11-2.500-16 0" fill={sc === 1 || sc === 2 ? "var(--awas)" : "none"} /><path d="M6 10c5-2.500 9 2.500 16 0" stroke={A} /></g>; }
function Trek() {
  const versi = pakai(() => trekSekarang()?.versi ?? 0), pos = pakai((k) => { const c = k.langsung?.cars.find((x) => x.is_player); return c ? `${Math.round(c.x / 12)},${Math.round(c.z / 12)}` : ""; });
  const t = useMemo(() => { const q = trekSekarang(); if (!q) return null; const [a, b, c, d] = q.batas, s = 23 / Math.max(c - a, d - b), X = (x: number) => 14 + (x - (a + c) / 2) * s, Z = (z: number) => 14 + (z - (b + d) / 2) * s; return { d: q.titik.filter((_, i) => i % 6 === 0).map((p, i) => `${i ? "L" : "M"}${X(p[0]).toFixed(1)} ${Z(p[2]).toFixed(1)}`).join("") + (q.tertutup ? "Z" : ""), X, Z }; }, [versi]); // eslint-disable-line react-hooks/exhaustive-deps
  if (!t) return <g {...G}><path d="M6 19C2 13 7 6 12 8s4 7 8 5 6 6 2 9-12 2-16-3Z" /><path d="M13 20v5" stroke={A} /></g>;
  const [x, z] = pos.split(",").map((v) => +v * 12);
  return <g {...G}><path d={t.d} />{pos && <circle cx={t.X(x)} cy={t.Z(z)} r="3" fill={A} stroke="none" />}</g>;
}
/** Slick polos untuk ban kering; alur hanya pada Inters dan Wet. Cincinnya warna kompon, dan menipis bersama keausannya. */
function Ban() { const n = pakai((k) => P(k)?.tyre_compound_name ?? ""), a = pakai((k) => Math.round(Math.max(0, ...(P(k)?.wheels.wear ?? [0])) / 5) * 5); return <g {...G}><circle cx="14" cy="14" r="10.800" /><circle cx="14" cy="14" r="6.800" stroke={n && n !== "-" ? warnaKompon(n) : A} strokeWidth={1.4 + (2.200 * (100 - a)) / 100} /><circle cx="14" cy="14" r="1.900" fill="currentColor" stroke="none" />{/Inter|Wet/.test(n) && [30, 90, 150, 210, 270, 330].map((q) => <path key={q} d="M14 3.200l1.500 3" transform={`rotate(${q} 14 14)`} />)}</g>; }
function Awan() { const m = pakai((k) => { const h = k.hitungan?.hujan; return !h ? 0 : h.tingkat === "hujan" ? 3 : Math.min(3, Math.round((h.persen?.v ?? 0) / 32)); }); return <g {...G}><path d="M8 17a4.500 4.500 0 0 1 .400-9 6 6 0 0 1 11.400 1.200A4 4 0 0 1 20 17Z" />{[9.500, 14.500, 19.500].map((x, i) => <path key={x} d={`M${x} 20.500l-1.500 4`} stroke={i < m ? A : "currentColor"} opacity={i < m ? 1 : 0.28} />)}</g>; }
/** Balapan sebagai stint dan pit: dua ruas ban, dan tempat berhentinya di antaranya. */
function Stint() { const f = pakai((k) => { const s = k.langsung, n = s?.session.total_laps ?? 0, l = k.hitungan?.pit?.lap?.v ?? 0; return n && l ? Math.max(0.28, Math.min(0.72, l / n)) : 0.52; }), x = 3 + 22 * f; return <g {...G} strokeWidth="3.400"><path d={`M3.500 18.500H${x - 3.200}M${x + 3.200} 18.500H24.500`} /><path d={`M${x} 14.500V8m-3.200 3.200 3.200 3.300 3.200-3.300`} stroke={A} strokeWidth="1.900" /></g>; }
/** Kotak start yang berselang-seling; milikku terisi. */
function Grid() { const p = pakai((k) => k.langsung?.cars.find((c) => c.is_player)?.position ?? 2), n = Math.min(4, Math.max(1, p)); return <g {...G}>{[[4, 4], [16, 8], [4, 14], [16, 18]].map(([x, y], i) => (i + 1 === n ? <path key={i} d={`M${x} ${y + 5.500}V${y}h8v5.500`} stroke={A} strokeWidth="2.800" /> : <path key={i} d={`M${x} ${y + 5.500}V${y}h8v5.500`} />))}</g>; }
function Aki() { const e = pakai((k) => (P(k)?.ers_pct ?? 60) / 100); return <g {...G}><path d="M3.500 8.500h18.500v11H3.500ZM25 12v4" /><path d={`M6.800 11.800v4.400`} stroke="none" /><rect x="6" y="11" width={Math.max(1, 13.500 * e)} height="6" fill={A} stroke="none" /></g>; }
const DIAM: Record<string, React.ReactNode> = {
  gap: <g {...G}><Atas x={7.500} y={7.500} s={0.027} /><Atas x={7.500} y={21} s={0.027} /><path d="M19 3.500v21M15.500 3.500h7M15.500 24.500h7" stroke={A} /></g>,
  mobil: <><Atas x={14} y={14} s={0.049} /><ellipse cx="14" cy="14.800" rx="1.900" ry="3" fill={A} /></>,
  radio: <g {...G}><path d="M5 17v-3a9 9 0 0 1 18 0v3" /><path d="M5 16.500v5M23 16.500v5" strokeWidth="3.600" /><path d="M23 23c0 1.600-2 2.200-5 2.200" /><path d="M15.500 25.200h1.500" stroke={A} strokeWidth="3.200" /></g>,
  pengaturan: <g {...G}><path d="M4 9.500h20M4 18.500h20" /><circle cx="18" cy="9.500" r="3" fill={A} stroke="none" /><circle cx="10" cy="18.500" r="3" fill="currentColor" stroke="none" /></g>,
  analisis: <g {...G}><path d="M3.500 20c4.500-13 7-13 10-5s6 5 11-8" /><path d="M3.500 24h21" opacity=".45" /><circle cx="8.700" cy="10.500" r="2.900" fill={A} stroke="none" /></g>,
  pelatih: <g {...G}><path d="M4 25C5 12.500 12.500 5 25 4M13.500 25C14.300 19 19 14.300 25 13.500" /><path d="M7 25C10 17 16 11 25 8.500" stroke={A} strokeDasharray="3 2.800" /></g>,
};
const HIDUP: Record<string, () => React.ReactNode> = { mengemudi: Setir, kejadian: Bendera, lintasan: Trek, ban: Ban, cuaca: Awan, strategi: Stint, klasemen: Grid, energi: Aki };
export function Gambar({ id }: { id: string }) { const X = HIDUP[id]; return <svg viewBox="0 0 28 28" className="gambar" aria-hidden="true">{X ? <X /> : DIAM[id]}</svg>; }

/** Tanda tingkat untuk daftar padat: bulatan kosong, segitiga, atau kotak bertanda seru. Terbaca tanpa warna. */
export function Tanda({ t }: { t: 0 | 1 | 2 | null }) {
  return <svg viewBox="0 0 20 20" className="tanda" data-t={t ?? "x"} role="img" aria-label={t === 2 ? tx("tingkat.2") : t === 1 ? tx("tingkat.1") : t === 0 ? tx("tingkat.0") : tx("tingkat.belum")}>{t === 2 ? <><rect x="1" y="1" width="18" height="18" /><path d="M10 4.500v7M10 14.200v1.3" stroke="#12161c" strokeWidth="2.8" /></> : t === 1 ? <path d="M10 2 19 18H1Z" /> : <circle cx="10" cy="10" r="6.5" fill="none" strokeWidth="2.4" strokeDasharray={t === null ? "3 3.4" : undefined} />}</svg>;
}
