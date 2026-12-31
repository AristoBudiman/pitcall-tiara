/** Membandingkan dua lap meter demi meter. Bentuk hasilnya sama dengan /api/laps/compare, jadi grafiknya satu untuk semua sumber. */
import { tx } from "../bahasa";
import type { LapCompareResponse } from "@lama/types/telemetry";
import type { Jejak, LapRekam, Sudut } from "./rekam";

const contoh = (d: number[], v: number[], q: number, i: { n: number }) => { while (i.n < d.length - 2 && d[i.n + 1] < q) i.n++; const u = Math.max(0, Math.min(1, (q - d[i.n]) / Math.max(1e-6, d[i.n + 1] - d[i.n]))); return v[i.n] + (v[i.n + 1] - v[i.n]) * u; };
function kanal(l: Jejak, D: number[]) {
  const o = { times_s: [] as number[], speed: [] as number[], throttle: [] as number[], brake: [] as number[], steer: [] as number[], gear: [] as number[], rpm: [] as number[], x: [] as number[], z: [] as number[] }, i = { n: 0 };
  for (const q of D) { const f = (v: number[]) => contoh(l.d, v, q, i); o.times_s.push(f(l.t)); o.speed.push(f(l.laju)); o.throttle.push(f(l.gas)); o.brake.push(f(l.rem)); o.steer.push(f(l.setir)); o.gear.push(Math.round(f(l.gigi))); o.rpm.push(0); o.x.push(f(l.x)); o.z.push(f(l.z)); }
  return o;
}
const ringkas = (l: LapRekam) => ({ id: l.id, session_uid: l.uid, lap_number: l.lap, lap_time_ms: l.ms, sector1_ms: l.s1, sector2_ms: l.s2, sector3_ms: l.s1 && l.s2 ? l.ms - l.s1 - l.s2 : 0, is_valid: l.sah ? 1 : 0, is_pit_lap: l.pit ? 1 : 0 });
export function bandingkan(a: LapRekam, b: LapRekam, mini = 75): LapCompareResponse {
  const L = Math.min(a.panjang, b.panjang), step = 5, D: number[] = []; for (let q = Math.max(a.d[0], b.d[0]); q <= L; q += step) D.push(q); if (D[D.length - 1] < L) D.push(L);
  const A = kanal(a, D), B = kanal(b, D), delta = D.map((_, i) => B.times_s[i] - A.times_s[i]), n = Math.max(1, Math.round(L / mini)), P = Math.floor(D.length / n), M = [];
  for (let i = 0; i < n; i++) { const p = i * P, q = i === n - 1 ? D.length - 1 : (i + 1) * P, x = delta[q] - delta[p]; M.push({ index: i, start_m: D[p], end_m: D[q], time_a_s: A.times_s[q] - A.times_s[p], time_b_s: B.times_s[q] - B.times_s[p], delta_s: x, status: x < -0.005 ? "faster" : x > 0.005 ? "slower" : "neutral", points: Array.from({ length: Math.min(12, q - p + 1) }, (_, k) => { const j = p + Math.round((k * (q - p)) / Math.max(1, Math.min(11, q - p))); return [A.x[j], A.z[j]]; }) }); }
  return { lap_a: ringkas(a), lap_b: ringkas(b), step_m: step, track_length_m: L, distances: D, delta_s: delta, a: A, b: B, mini_sectors: M } as unknown as LapCompareResponse;
}

export interface Ruas { nama: string; dari: number; sampai: number; puncak: number; selisih: number }
/** Delta dibagi per tikungan. Tiap tikungan memiliki ruas sejak keluar tikungan sebelumnya, jadi seluruh lap terbagi habis. */
export function ruasLap(c: LapCompareResponse, sudut: Sudut[]): Ruas[] {
  const D = c.distances; if (D.length < 10) return [];
  const di = (m: number) => { let a = 0, b = D.length - 1; while (a < b) { const q = (a + b) >> 1; if (D[q] < m) a = q + 1; else b = q; } return c.delta_s[a]; }, akhir = D[D.length - 1];
  const S: Sudut[] = sudut.length ? [...sudut].sort((x, y) => x.puncak - y.puncak) : Array.from({ length: Math.round(akhir / 450) }, (_, i) => { const m = ((i + 0.5) * akhir) / Math.round(akhir / 450); return { nama: tx("tempat.km", { x: m / 1000 }), mulai: m, puncak: m, akhir: ((i + 1) * akhir) / Math.round(akhir / 450) }; });
  let p = D[0]; return S.map((s, i) => { const q = i === S.length - 1 ? akhir : Math.min(akhir, s.akhir), r = { nama: s.nama, dari: p, sampai: q, puncak: s.puncak, selisih: di(q) - di(p) }; p = q; return r; }).filter((r) => r.sampai - r.dari > 20);
}
/** Satu kalimat: untung atau rugi berapa, dan paling banyak di mana. */
export function ceritaLap(total: number, r: Ruas[]): string {
  if (Math.abs(total) < 0.02) return tx("lap.sama");
  const rugi = total > 0, x = [...r].sort((p, q) => (rugi ? q.selisih - p.selisih : p.selisih - q.selisih)), a = x[0], b = x[1];
  const ikut = a && b && Math.abs(b.selisih) > 0.04 && Math.sign(b.selisih) === Math.sign(total);
  return tx("lap.cerita", { rugi, s: Math.abs(total), a: a?.nama, as: Math.abs(a?.selisih ?? 0), b: ikut ? b.nama : null, bs: Math.abs(b?.selisih ?? 0) });
}
