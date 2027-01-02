/** Lap yang sedang berjalan direkam di browser, di semua mode, supaya grafiknya selalu bisa dibuka. Tidak pernah ditulis ke database. */
import type { LiveSnapshot } from "../tipe";

export type Asal = "laptop" | "sesi" | "simulasi" | "replay" | "contoh";
export interface Jejak { d: number[]; t: number[]; laju: number[]; gas: number[]; rem: number[]; gigi: number[]; setir: number[]; x: number[]; z: number[] }
export interface LapRekam extends Jejak { id: number; lap: number; ms: number; asal: Asal; sah: boolean; pit: boolean; s1: number; s2: number; panjang: number; sudut: Sudut[]; uid: string }
export interface Sudut { nama: string; mulai: number; puncak: number; akhir: number }
const kosong = (): Jejak => ({ d: [], t: [], laju: [], gas: [], rem: [], gigi: [], setir: [], x: [], z: [] });
let nomor = -1;

export class Perekam {
  lap: LapRekam[] = []; kini = kosong(); private n = -1; private uid = ""; private pit = false; private s1 = 0; private s2 = 0; private sah = true;
  readonly asal: Asal;
  constructor(asal: Asal) { this.asal = asal; }
  /** True bila satu lap baru saja selesai. */
  terima(s: LiveSnapshot): boolean {
    const p = s.player, L = s.session.track_length, uid = s.session.session_uid;
    if (!s.connected || uid === "0" || !L) return false;
    let jadi = false;
    if (uid !== this.uid) { this.uid = uid; this.lap = this.lap.filter((x) => x.asal !== "sesi" && x.asal !== "simulasi"); this.mulai(p.lap_num); }
    if (p.lap_num !== this.n) { if (p.lap_num === this.n + 1) jadi = this.tutup(s); this.mulai(p.lap_num); }
    const k = this.kini, d = p.lap_distance, akhir = k.d[k.d.length - 1] ?? -1;
    if (d < 0) return jadi;
    if (d < akhir - 40) { this.kini = kosong(); this.sah = false; }   // flashback: jejak yang dibatalkan dibuang
    if (d > akhir + 2) { const c = s.cars.find((x) => x.is_player); k.d.push(d); k.t.push(p.current_lap_time_ms / 1000); k.laju.push(p.speed); k.gas.push(p.throttle); k.rem.push(p.brake); k.gigi.push(p.gear); k.setir.push(p.steer); k.x.push(c?.x ?? 0); k.z.push(c?.z ?? 0); }
    if (p.pit_status) this.pit = true;
    if (p.current_lap_invalid) this.sah = false;
    if (p.sector1_ms) this.s1 = p.sector1_ms; if (p.sector2_ms) this.s2 = p.sector2_ms;
    return jadi;
  }
  private mulai(n: number) { this.n = n; this.kini = kosong(); this.pit = false; this.s1 = this.s2 = 0; this.sah = true; }
  private tutup(s: LiveSnapshot): boolean {
    const k = this.kini, L = s.session.track_length, ms = s.player.last_lap_time_ms;
    // lap yang terpotong (halaman dibuka di tengah lap, atau replay dilompati) tidak dipakai
    if (ms <= 0 || k.d.length < 60 || k.d[0] > 120 || k.d[k.d.length - 1] < L * 0.95 || k.d.some((d, i) => i > 0 && d - k.d[i - 1] > 150)) return false;
    // ujungnya disamakan dengan garis start dan finis supaya total grafik sama dengan selisih waktu lap
    if (k.d[0] > 0) { k.d.unshift(0); k.t.unshift(0); for (const n of ["laju", "gas", "rem", "gigi", "setir", "x", "z"] as const) k[n].unshift(k[n][0]); }
    k.d.push(L); k.t.push(ms / 1000); for (const n of ["laju", "gas", "rem", "gigi", "setir", "x", "z"] as const) k[n].push(k[n][k[n].length - 1]);
    this.lap = [...this.lap, { ...k, id: nomor--, lap: this.n, ms, asal: this.asal, sah: this.sah, pit: this.pit, s1: this.s1, s2: this.s2, panjang: L, sudut: sudutDari(s), uid: this.uid }].slice(-40);
    return true;
  }
}
export const sudutDari = (s: LiveSnapshot): Sudut[] => (s.coach?.corners ?? []).map((c) => ({ nama: c.name, mulai: c.brake_start_m, puncak: c.apex_m, akhir: c.exit_end_m }));

// ---- satu gudang untuk seluruh halaman ----
let hidup = new Perekam("sesi"), tetap: LapRekam[] = [], versi = 0;
const L = new Set<() => void>(), kabari = () => { versi++; L.forEach((f) => f()); };
export const dengarLap = (f: () => void) => { L.add(f); return () => { L.delete(f); }; };
export const versiLap = () => versi;
export const lapRekaman = (): LapRekam[] => [...tetap, ...hidup.lap.filter((x) => !tetap.some((y) => y.lap === x.lap && y.uid === x.uid))];
export const jejakKini = () => hidup.kini;
export function rekam(s: LiveSnapshot, asal: Asal) { if (hidup.asal !== asal) { hidup = new Perekam(asal); if (asal !== "replay") tetap = []; kabari(); } if (hidup.terima(s)) kabari(); }
/** Replay sudah lengkap di browser, jadi semua lapnya langsung tersedia. */
export function pasangTetap(l: LapRekam[]) { tetap = l; hidup = new Perekam(l[0]?.asal ?? "replay"); kabari(); }
