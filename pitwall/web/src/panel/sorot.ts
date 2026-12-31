/** Menghubungkan ucapan agent dengan data: nama data di naskah menjadi elemen dan mobil yang disorot. */
import { SOROT } from "../lintasan/Trek3D";
import { baca, type Rapat } from "../sumber/toko";

const PETA: [RegExp, string][] = [[/^(aus_ban|laju_aus|sisa_umur|ban$|umur_ban$|kejadian_aus)/, "ban"], [/_depan/, "gap-depan"], [/_belakang/, "gap-belakang"], [/^(pit_loss|keluar_pit|lap_box|ban_berikutnya|kejadian_(ideal|terakhir|untung))/, "pit"], [/^(hujan|cuaca|suhu_trek)/, "cuaca"], [/^fuel/, "bbm"], [/^ers/, "ers"], [/^kejadian_(pct|bagian)/, "rusak"]];
export function sorotBaris(r: Rapat | null, i: number) {
  const b = r?.baris[i], s = new Set((b?.data ?? []).flatMap((n) => PETA.filter(([p]) => p.test(n)).map(([, k]) => k)));
  document.querySelectorAll<HTMLElement>("[data-sorot]").forEach((e) => { if (s.has(e.dataset.sorot!)) e.dataset.nyala = ""; else delete e.dataset.nyala; });
  // lintasan: lawan yang dibahas dan perkiraan tempat keluar pit
  const k = baca(), L = k.langsung, d = (r as (Rapat & { data?: Record<string, unknown> }) | null)?.data, cars = L?.cars ?? [], aku = cars.findIndex((c) => c.is_player), mobil: number[] = [];
  if (r && typeof d?.car_index === "number") mobil.push(d.car_index);
  if (s.has("gap-depan") && aku > 0) mobil.push(cars[aku - 1].car_index);
  if (s.has("gap-belakang") && cars[aku + 1]) mobil.push(cars[aku + 1].car_index);
  let keluar: number | null = null;
  const loss = k.hitungan?.pit?.loss?.v, lap = L?.player.last_lap_time_ms;
  if (r && loss && lap && L!.session.track_length && ["undercut", "jendela_pit", "ban_kritis", "safety_car"].includes(r.kejadian)) keluar = L!.player.lap_distance / L!.session.track_length - loss / (lap / 1000);
  SOROT.nilai = { mobil: [...new Set(mobil)].slice(0, 3), keluar };
}
