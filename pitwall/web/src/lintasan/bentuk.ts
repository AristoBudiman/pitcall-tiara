/** Bentuk trek dan posisi mobil, tanpa three.js.
 *
 * Urutan sumber bentuk: outline live, jejak lap dari database, lalu digambar bertahap dari posisi mobil sendiri.
 * Tidak ada titik yang dikarang; bila data belum cukup, treknya memang belum utuh.
 */
import type { CarRowPayload, LiveSnapshot } from "../tipe";

export type Sumber = "live" | "database" | "bertahap";
export interface Trek { titik: [number, number, number][]; batas: [number, number, number, number]; tertutup: boolean; sumber: Sumber; versi: number; tinggi: boolean }

let trek: Trek | null = null, versi = 0;
let uid = "", trekId = -99, panjang = 0;
const jejak = new Map<number, [number, number]>();
const tinggi = new Map<number, number>();
let dbMinta = "", tinggiDipasang = 0;
export const trekSekarang = () => trek;

export function batasDari(t: readonly (readonly number[])[], iz: number): Trek["batas"] {
  const b: Trek["batas"] = [Infinity, Infinity, -Infinity, -Infinity];
  for (const p of t) { b[0] = Math.min(b[0], p[0]); b[1] = Math.min(b[1], p[iz]); b[2] = Math.max(b[2], p[0]); b[3] = Math.max(b[3], p[iz]); }
  return b;
}
/** Sampel ulang berjarak sama; kurva Catmull-Rom supaya outline 200 titik tidak bersudut. */
export function sampel(asal: [number, number][], n: number, tutup: boolean): [number, number][] {
  const m = asal.length, seg = tutup ? m : m - 1, halus: [number, number][] = [];
  const di = (i: number) => (tutup ? asal[((i % m) + m) % m] : asal[Math.max(0, Math.min(m - 1, i))]);
  const kali = Math.max(2, Math.ceil((n * 2) / seg));
  for (let i = 0; i < seg; i++) for (let k = 0; k < kali; k++) {
    const u = k / kali, [a, b, c, d] = [di(i - 1), di(i), di(i + 1), di(i + 2)];
    halus.push([0, 1].map((j) => 0.5 * (2 * b[j] + (c[j] - a[j]) * u + (2 * a[j] - 5 * b[j] + 4 * c[j] - d[j]) * u * u + (3 * b[j] - a[j] - 3 * c[j] + d[j]) * u ** 3)) as [number, number]);
  }
  halus.push(tutup ? halus[0] : asal[m - 1]);
  const s = [0];
  for (let i = 1; i < halus.length; i++) s.push(s[i - 1] + Math.hypot(halus[i][0] - halus[i - 1][0], halus[i][1] - halus[i - 1][1]));
  const L = s[s.length - 1], out: [number, number][] = [];
  for (let i = 0, k = 0; i < n; i++) {
    const t = (i / (tutup ? n : n - 1)) * L;
    while (k < s.length - 2 && s[k + 1] < t) k++;
    const u = (t - s[k]) / Math.max(1e-6, s[k + 1] - s[k]);
    out.push([halus[k][0] + (halus[k + 1][0] - halus[k][0]) * u, halus[k][1] + (halus[k + 1][1] - halus[k][1]) * u]);
  }
  return out;
}

function pasang(asal: [number, number][], tutup: boolean, sumber: Sumber) {
  const xz = sampel(asal, tutup ? 420 : Math.max(12, Math.min(420, asal.length * 2)), tutup);
  tengah.kali = 0; tengah.versi = -1;
  trek = { titik: xz.map(([x, z]) => [x, 0, z]), batas: batasDari(xz, 1), tertutup: tutup, sumber, versi: ++versi, tinggi: false };
  tinggiDipasang = 0;
  pasangTinggi();
}
/** Ketinggian hanya dipakai bila posisi y benar-benar dikirim dan sudah mencakup hampir seluruh trek. */
function pasangTinggi() {
  if (!trek || !panjang || tinggi.size < (panjang / 25) * 0.85 || tinggi.size < tinggiDipasang + 4) return;
  tinggiDipasang = tinggi.size;
  const n = Math.round(panjang / 25), kisi = Array.from({ length: n }, (_, i) => { for (let j = 0; j < n; j++) for (const q of [i + j, i - j]) { const v = tinggi.get(((q % n) + n) % n); if (v !== undefined) return v; } return 0; });
  const lo = Math.min(...kisi), T = trek.titik;
  // titik trek dicocokkan ke jarak lap lewat jejak terdekat
  const J = [...jejak.entries()];
  if (J.length < 40) return;
  trek = { ...trek, versi: ++versi, tinggi: true, titik: T.map(([x, , z]) => { let d = Infinity, k = 0; for (const [i, p] of J) { const q = (p[0] - x) ** 2 + (p[1] - z) ** 2; if (q < d) { d = q; k = i; } } const f = (k * 10) / 25; return [x, kisi[Math.floor(f) % n] * (1 - (f % 1)) + kisi[(Math.floor(f) + 1) % n] * (f % 1) - lo, z]; }) };
}

/** Garis satu lap hanya jalur satu mobil pada satu lap. Setelah cukup banyak mobil lewat, garisnya digeser ke tengah-tengah jalur semua mobil. */
const tengah = { versi: -1, isi: [] as number[][], n: 0, kali: 0, petak: new Map<number, number>() }, MUAT = 48, SYARAT = [6, 16, 40];
function kumpulkan(s: LiveSnapshot) {
  if (!trek?.tertutup || trek.sumber === "bertahap" || tengah.kali >= SYARAT.length) return;
  const T = trek.titik, n = T.length; if (tengah.versi !== trek.versi) { tengah.isi = Array.from({ length: n }, () => []); tengah.versi = trek.versi; tengah.n = 0; tengah.petak.clear(); }
  for (const c of s.cars) {
    if (c.pit_status || !(c.x || c.z) || c.lap_num < 1 || (c.lap_num === 1 && c.lap_distance < 300)) continue;
    let d = Infinity, k = 0; const awal = tengah.petak.get(c.car_index), cek = (i: number) => { const q = ((i % n) + n) % n, e = (T[q][0] - c.x) ** 2 + (T[q][2] - c.z) ** 2; if (e < d) { d = e; k = q; } };
    if (awal !== undefined) for (let i = awal - 4; i <= awal + 12; i++) cek(i); if (d > 900) for (let i = 0; i < n; i++) cek(i);
    tengah.petak.set(c.car_index, k); const a = T[(k + n - 1) % n], b = T[(k + 1) % n], l = Math.hypot(b[0] - a[0], b[2] - a[2]) || 1, geser = ((c.x - T[k][0]) * -(b[2] - a[2]) + (c.z - T[k][2]) * (b[0] - a[0])) / l;
    if (Math.abs(geser) < 9) { const q = tengah.isi[k]; q.push(geser); if (q.length > MUAT) q.shift(); tengah.n++; }   // lebih jauh dari itu: pit lane atau keluar jalur
  }
  if (tengah.n < n * SYARAT[tengah.kali] || tengah.n % 97 > 24) return;
  const cukup = tengah.isi.filter((q) => q.length >= SYARAT[tengah.kali] * 0.5).length; if (cukup < n * 0.9) return;
  const med = tengah.isi.map((q) => { const x = [...q].sort((a, b) => a - b); return x.length ? x[x.length >> 1] : 0; }), rata = med.map((_, i) => [-3, -2, -1, 0, 1, 2, 3].reduce((q, j) => q + med[(i + j + n) % n], 0) / 7);
  const baru = T.map((p, i) => { const a = T[(i + n - 1) % n], b = T[(i + 1) % n], l = Math.hypot(b[0] - a[0], b[2] - a[2]) || 1; return [p[0] - ((b[2] - a[2]) / l) * rata[i], p[1], p[2] + ((b[0] - a[0]) / l) * rata[i]] as [number, number, number]; });
  tengah.kali++; trek = { ...trek, titik: baru, batas: batasDari(baru, 2), versi: ++versi };
}

const SAMA_OUTLINE = { n: 0, a: 0 };
/** Server hanya mengganti outline dengan yang lebih benar. Yang sudah tampil diganti bila bentuknya memang lain, misalnya tadinya lewat pit lane; selisih jalur balap dibiarkan supaya tidak berkedip. */
function beda(o: readonly (readonly number[])[]): boolean {
  const T = trek!.titik, jauh = (x: number, z: number, t: readonly (readonly number[])[], iz: number) => { let d = Infinity; for (let i = 0; i < t.length; i++) { const a = t[i], b = t[(i + 1) % t.length], dx = b[0] - a[0], dz = b[iz] - a[iz], u = Math.max(0, Math.min(1, ((x - a[0]) * dx + (z - a[iz]) * dz) / (dx * dx + dz * dz || 1))); d = Math.min(d, Math.hypot(a[0] + dx * u - x, a[iz] + dz * u - z)); } return d; };
  return o.filter((p) => jauh(p[0], p[1], T, 2) > 12).length > 2 || T.filter((p) => jauh(p[0], p[2], o, 1) > 12).length > 4;
}
/** Dipanggil tiap snapshot masuk. */
export function serap(s: LiveSnapshot, bolehDatabase: boolean) {
  const u = s.session.session_uid, id = s.session.track_id, L = s.session.track_length;
  if (!s.connected || u === "0") return;
  if (id !== trekId || Math.abs(L - panjang) > 40) { trek = null; versi++; jejak.clear(); tinggi.clear(); trekId = id; panjang = L; dbMinta = ""; SAMA_OUTLINE.n = 0; }
  if (u !== uid) { uid = u; tengah.kali = 0; tengah.versi = -1; }
  kumpulkan(s);
  const p = s.cars.find((c) => c.is_player) as (CarRowPayload & { y?: number }) | undefined;
  if (p && (p.x || p.z) && !p.pit_status && p.lap_distance > 0) {
    jejak.set(Math.round(p.lap_distance / 10), [p.x, p.z]);
    if (typeof p.y === "number") tinggi.set(Math.round(p.lap_distance / 25), p.y);
  }
  const o = s.track_outline;
  if (o.length > 40) {
    let tanda = 0; for (const p of o) tanda += p[0] + 2 * p[1];
    if (trek?.sumber !== "live" || SAMA_OUTLINE.n !== o.length || Math.abs(SAMA_OUTLINE.a - tanda) > 0.5) { SAMA_OUTLINE.n = o.length; SAMA_OUTLINE.a = tanda; if (trek?.sumber !== "live" || beda(o)) pasang(o, true, "live"); }
    else if (!trek.tinggi || tinggi.size > tinggiDipasang + 20) pasangTinggi();
    return;
  }
  if (bolehDatabase && id >= 0 && dbMinta !== String(id)) { dbMinta = String(id); void dariDatabase(id, L); }
  if (trek?.sumber === "database") return;
  // lap pertama tanpa data tersimpan: gambar sejauh yang sudah dilewati
  if (jejak.size > 6 && jejak.size % 5 === 0) {
    const urut = [...jejak.entries()].sort((a, b) => a[0] - b[0]), putus: [number, number][] = [];
    for (let i = 0; i < urut.length; i++) { if (i && urut[i][0] - urut[i - 1][0] > 25) putus.length = 0; putus.push(urut[i][1]); }
    if (putus.length > 6) pasang(putus, L > 0 && jejak.size * 10 > L * 0.93, "bertahap");
  }
}

/** Jejak lap utuh dari trek yang sama di database, hanya dibaca. Server yang menilai utuh tidaknya (trace_complete). */
async function dariDatabase(id: number, L: number) {
  try {
    const r = await fetch(`/api/laps?track_id=${id}&with_trace=true`);
    if (!r.ok) return;
    const lap = ((await r.json()) as { id: number; track_id: number; is_valid: number; is_pit_lap: number; lap_time_ms: number; trace_complete?: boolean }[]).filter((l) => l.track_id === id && l.trace_complete !== false && !l.is_pit_lap && l.lap_time_ms > 0).sort((a, b) => b.is_valid - a.is_valid || a.lap_time_ms - b.lap_time_ms);
    for (const l of lap.slice(0, 3)) {
      const j = await fetch(`/api/laps/${l.id}/trace`);
      if (!j.ok) continue;
      const d = (await j.json()) as { x?: number[]; z?: number[]; trace?: { x: number[]; z: number[] } };
      const x = d.x ?? d.trace?.x ?? [], z = d.z ?? d.trace?.z ?? [];
      const t = x.map((v, i) => [v, z[i]] as [number, number]).filter(([a, b], i) => i % 5 === 0 && Number.isFinite(a) && (a !== 0 || b !== 0));
      const pjg = t.reduce((s, p, i) => (i ? s + Math.hypot(p[0] - t[i - 1][0], p[1] - t[i - 1][1]) : 0), 0);
      if (t.length < 80 || pjg < L * 0.9 || trekId !== id || trek?.sumber === "live") continue;
      pasang(t, true, "database");
      return;
    }
  } catch { /* database tidak terjangkau: tetap digambar bertahap */ }
}
export function ulangTrek() { trek = null; versi++; jejak.clear(); tinggi.clear(); trekId = -99; panjang = 0; dbMinta = ""; }

// ---------- gerak mobil ----------
interface Jejak { x: number; z: number; y: number; hx: number; hz: number; titik: { t: number; x: number; z: number }[]; muncul: number }
const mobil = new Map<number, Jejak>();
let selang = 100, terakhir = 0;
const LOMPAT = 160; // meter antar-data; lebih dari ini berarti flashback, teleport, atau sesi baru

export function catatMobil(cars: CarRowPayload[], t: number) {
  if (terakhir) selang += (Math.min(1200, Math.max(20, t - terakhir)) - selang) * 0.1;
  terakhir = t;
  const ada = new Set<number>();
  for (const c of cars) {
    if (!c.x && !c.z) continue;
    ada.add(c.car_index);
    let m = mobil.get(c.car_index);
    if (!m) mobil.set(c.car_index, (m = { x: c.x, z: c.z, y: 0, hx: 1, hz: 0, titik: [], muncul: t }));
    const q = m.titik[m.titik.length - 1];
    if (q && Math.hypot(c.x - q.x, c.z - q.z) > Math.max(LOMPAT, (t - q.t) * 0.13)) { m.titik.length = 0; m.muncul = t; m.x = c.x; m.z = c.z; }
    if (!q || c.x !== q.x || c.z !== q.z || t - q.t > 400) m.titik.push({ t, x: c.x, z: c.z });
    if (m.titik.length > 8) m.titik.shift();
  }
  for (const k of mobil.keys()) if (!ada.has(k)) mobil.delete(k);
}
/** Posisi halus pada waktu t: sedikit di belakang data terbaru, jadi selalu ada dua titik untuk disambung.
 *  Bila data berhenti, mobil diperkirakan maju sebentar lalu kembali ke posisi terakhir yang benar-benar diterima. */
export function posisiMobil(id: number, t: number): Jejak | null {
  const m = mobil.get(id);
  if (!m?.titik.length) return null;
  const T = m.titik, w = t - selang * 1.6;
  let i = T.length - 1;
  while (i > 0 && T[i - 1].t > w) i--;
  if (i === 0 || T.length < 2) { m.x = T[0].x; m.z = T[0].z; }
  else {
    const a = T[i - 1], b = T[i], c = T[i + 1] ?? b, z = T[i - 2] ?? a, d = Math.max(1, b.t - a.t), lama = w - b.t, u = Math.max(0, lama > selang * 1.5 ? 1 + 0.25 * Math.max(0, 1 - (lama - selang * 1.5) / 600) : Math.min(1.25, (w - a.t) / d));
    const h = (p0: number, p1: number, p2: number, p3: number) => { const m1 = (p2 - p0) / 2, m2 = (p3 - p1) / 2, q = Math.min(1, u); return u > 1 ? p2 + (p2 - p1) * (u - 1) : (2 * q ** 3 - 3 * q * q + 1) * p1 + (q ** 3 - 2 * q * q + q) * m1 + (-2 * q ** 3 + 3 * q * q) * p2 + (q ** 3 - q * q) * m2; };
    m.x = h(z.x, a.x, b.x, c.x); m.z = h(z.z, a.z, b.z, c.z);
    const dx = b.x - a.x, dz = b.z - a.z, l = Math.hypot(dx, dz);
    if (l > 0.8) { m.hx += (dx / l - m.hx) * 0.2; m.hz += (dz / l - m.hz) * 0.2; }
  }
  return m;
}
export const lupakanMobil = () => { mobil.clear(); terakhir = 0; };
