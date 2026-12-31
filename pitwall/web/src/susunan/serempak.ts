/** Satu sumber dan satu pembulatan untuk angka yang tampil di beberapa tempat sekaligus.
 *  Snapshot datang 20 kali sedetik, sedangkan hitungan server (kalimat, rel, garis duel) dua kali. Bila sebagian layar membaca snapshot dan sebagian lagi hitungan, layar bisa menulis 0,7 dan 0,8 bersamaan.
 *  Karena itu gap, ban, bensin, dan baterai dibaca dari snapshot yang dibekukan saat hitungan terakhir datang. */
import { koma } from "../bahasa";
import { pakai, type Keadaan } from "../sumber/toko";
import type { CarRowPayload, LiveSnapshot } from "../tipe";

let beku: { h: unknown; s: LiveSnapshot; urut: string } | null = null, akhir: { l: unknown; h: unknown; s: LiveSnapshot | null } | null = null;
const urutan = (s: LiveSnapshot) => s.cars.map((c) => c.car_index).join();
/** Snapshot yang sezaman dengan hitungan. Diperbarui saat hitungan baru datang, urutan mobil berubah, atau sudah lewat 1,2 detik. */
export function serempak(k: Keadaan): LiveSnapshot | null {
  const L = k.langsung, h = k.hitungan;
  if (akhir && akhir.l === L && akhir.h === h) return akhir.s;
  let s = L;
  if (L?.connected && h) {
    const u = urutan(L), umur = beku ? L.session.session_time - beku.s.session.session_time : 0;
    if (beku && beku.h === h && beku.urut === u && beku.s.session.session_uid === L.session.session_uid && umur >= 0 && umur < 1.2) s = beku.s; else beku = { h, s: L, urut: u };
  } else beku = null;
  akhir = { l: L, h, s };
  return s;
}

export interface JarakMobil { /** ke mobil tepat di depannya */ depan: number; pemimpin: number; /** ke mobilku; minus berarti ia di depan */ aku: number }
let tabel: { s: LiveSnapshot | null; h: unknown; isi: Map<number, JarakMobil> } | null = null;
/** Jarak semua mobil, milidetik. Tetangga pemain memakai angka hitungan, sama persis dengan kalimatnya. */
export function jarak(k: Keadaan): Map<number, JarakMobil> {
  const s = serempak(k), h = k.hitungan;
  if (tabel && tabel.s === s && tabel.h === h) return tabel.isi;
  const C = s?.cars ?? [], i = C.findIndex((c) => c.is_player), D = C.map((c) => c.gap_front_ms), P = C.map((c) => c.gap_leader_ms), dekat = (m: number, arah: "depan" | "belakang") => { const g = h?.gap[arah], c = C[m]; return g?.ms && c && g.car_index === c.car_index ? g.ms.v : null; };
  if (i > 0) D[i] = dekat(i - 1, "depan") ?? D[i];
  if (i >= 0 && i + 1 < C.length) D[i + 1] = dekat(i + 1, "belakang") ?? D[i + 1];
  // jarak ke pemimpin disusun dari angka yang sama, supaya selisih dua baris klasemen cocok dengan gapnya
  if (C.length > 1) P[0] = 0;
  if (i === 1) P[1] = D[1];
  if (i > 1) { P[i - 1] = P[i] - D[i]; if (i === 2) D[1] = P[1]; }
  if (i >= 0 && i + 1 < C.length) P[i + 1] = P[i] + D[i + 1];
  const isi = new Map(C.map((c, j) => [c.car_index, { depan: D[j], pemimpin: P[j], aku: i < 0 ? 0 : P[j] - P[i] }]));
  tabel = { s, h, isi };
  return isi;
}
/** Gap ke mobil tepat di depan atau belakangku, milidetik. */
export function gapKini(k: Keadaan, arah: "depan" | "belakang"): number | null {
  const m = tetangga(k, arah), t = m && jarak(k), i = m && t ? t.get(arah === "depan" ? serempak(k)!.cars.find((c) => c.is_player)!.car_index : m.car_index) : undefined;
  return i ? i.depan : null;
}
export function tetangga(k: Keadaan, arah: "depan" | "belakang"): CarRowPayload | null { const C = serempak(k)?.cars ?? [], i = C.findIndex((c) => c.is_player); return i < 0 ? null : C[arah === "depan" ? i - 1 : i + 1] ?? null; }

/** Satu-satunya cara gap ditulis: detik dengan satu angka desimal, berkoma atau bertitik menurut bahasanya. Server memakai pembulatan yang sama (server/tulis.py). */
export const tulisGap = (ms: number) => koma(Math.abs(ms) / 1000);
export const tulisSelisih = (ms: number) => `${ms < 0 ? "−" : "+"}${tulisGap(ms)}`;
/** Selisih dengan lap terbaik, dua angka di belakang koma di semua tempat. */
export const tulisDelta = (d: number | null | undefined) => (d === null || d === undefined ? "–" : `${Math.abs(d) < 0.005 ? "" : d < 0 ? "−" : "+"}${koma(Math.abs(d), 2)}`);
/** Data mobilku yang sezaman dengan kalimatnya: untuk ban, bensin, dan baterai, bukan untuk laju dan pedal. */
export const usePelan = () => pakai((k) => { const s = serempak(k); return s?.connected && s.session.session_uid !== "0" ? s.player : null; });
