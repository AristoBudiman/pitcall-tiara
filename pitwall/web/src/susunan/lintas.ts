/** Mobil di sekitar pemain di lintasan, digabung dengan urutan klasemen. Yang tertinggal atau unggul satu lap bukan lawan posisi,
 *  jadi di layar selalu bertanda tulisan ("−1 LAP"), garis putus-putus, dan bentuk yang berbeda; tidak pernah hanya lewat warna. */
import { pakai, type Keadaan } from "../sumber/toko";
import type { CarRowPayload } from "../tipe";
import { gapKini, serempak, tetangga } from "./serempak";

export interface Sekitar { c: CarRowPayload; /** milidetik ke mobilku */ ms: number | null; /** minus = tertinggal sekian lap dariku, plus = unggul, 0 = lawan posisi */ lap: number; beriring: number }
const cari = (k: Keadaan, id: number) => serempak(k)?.cars.find((c) => c.car_index === id) ?? null;
/** Yang paling dekat di depan atau belakangku di lintasan. Lawan posisi tetap dipakai bila ia memang lebih dekat. */
export function sekitar(k: Keadaan, arah: "depan" | "belakang"): Sekitar | null {
  const x = k.hitungan?.lintas, t = tetangga(k, arah), ms = gapKini(k, arah), y = x && x.jenis === "balap" ? x[arah] : null;
  if (y && y.beda >= 1 && (arah === "belakang" ? x!.biru || y.detik <= 5 || ms === null || y.detik * 1000 < ms : ms === null || y.detik * 1000 < ms)) {
    const c = cari(k, y.car_index);
    if (c) return { c, ms: y.detik * 1000, lap: arah === "depan" ? -y.beda : y.beda, beriring: arah === "depan" ? x!.beriring : 1 };
  }
  return t ? { c: t, ms, lap: 0, beriring: 1 } : null;
}
const sama = (a: Sekitar | null, b: Sekitar | null) => a === b || !!a && !!b && a.c === b.c && a.ms === b.ms && a.lap === b.lap && a.beriring === b.beriring;
export const useSekitar = (arah: "depan" | "belakang") => pakai((k) => sekitar(k, arah), sama);

let akhir: { s: unknown; h: unknown; isi: Map<number, number> } | null = null;
/** Selisih lap tiap mobil terhadapku: penuh satu putaran, atau yang memang sedang di dekatku dan akan disusul atau menyusul. */
export function bedaLap(k: Keadaan): Map<number, number> {
  const s = serempak(k), h = k.hitungan;
  if (akhir && akhir.s === s && akhir.h === h) return akhir.isi;
  const isi = new Map<number, number>(), L = s?.session.track_length ?? 0, t = s?.session.session_type ?? 0, aku = s?.cars.find((c) => c.is_player);
  if (s?.connected && aku && L && t >= 15 && t <= 17 && !s.final_classification?.length) {
    const T = (c: CarRowPayload) => (c.lap_num - 1) * L + c.lap_distance;
    for (const c of s.cars) if (c !== aku) { const n = Math.trunc((T(c) - T(aku)) / L); if (n) isi.set(c.car_index, n); }
    for (const a of ["depan", "belakang"] as const) { const x = sekitar(k, a); if (x?.lap) isi.set(x.c.car_index, x.lap); }
  }
  akhir = { s, h, isi };
  return isi;
}
