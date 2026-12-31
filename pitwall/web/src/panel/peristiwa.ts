/** Kejadian dari game disusun dari kode dan rinciannya, jadi bahasanya ikut layar. Kode yang tidak dikenal memakai ringkasan asli gamenya. */
import { adaKunci, tx, type Kunci } from "../bahasa";
import type { CarRowPayload, EventPayload } from "../tipe";

/** Lampiran spesifikasi "Penalty types". Waktu 255 berarti tidak ada nilai waktu. */
const JENIS = ["drive_through", "stop_go", "grid", "ingat", "waktu", "steward", "dsq", "lain", "lain", "lain", "lap", "lap", "lap", "lap", "lap", "lap", "keluar", "hitam"];
export function peristiwa(x: EventPayload, cars: CarRowPayload[]): string {
  const d = x.details as Record<string, number | undefined>, kunci = `peristiwa.${x.code}`;
  if (!adaKunci(kunci)) return x.summary || tx("peristiwa.lain", { kode: x.code });
  const nama = (i: number | undefined) => { const c = i === undefined ? null : cars.find((q) => q.car_index === i); return c ? c.driver_name : null; };
  const a = nama(d.overtaking_vehicle_idx ?? d.vehicle1_idx ?? d.vehicle_idx), b = nama(d.being_overtaken_vehicle_idx ?? d.vehicle2_idx);
  // tanpa nama mobilnya, ringkasan asli lebih berguna daripada kalimat yang bolong
  if (!a && /^(FTLP|RTMT|TMPT|RCWN|PENA|SPTP|OVTK|DTSV|SGSV)$/.test(x.code) || (x.code === "OVTK" && !b)) return x.summary;
  return tx(kunci as Kunci, { a, b: a ? b : null, s: d.time && d.time < 255 ? d.time : null, jenis: x.code === "PENA" ? JENIS[d.penalty_type ?? 4] ?? "lain" : null, v: d.speed ?? null, ms: d.lap_time ? Math.round(d.lap_time * 1000) : null, n: d.num_lights ?? null, vsc: d.safety_car_type === 2, tahap: d.event_type ?? 0 });
}
