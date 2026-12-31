/** Ban: keempat roda dilepas ke sudut-sudut mobil. Tiap roda dibelah: cakram rem di tengah, lapisan dalam, permukaan, dan telapak yang tersisa. */
import { td, tx } from "../../bahasa";
import { WHEEL_FL, WHEEL_FR, WHEEL_RL, WHEEL_RR } from "@lama/utils/format";
import { warnaPanas } from "../../bagian/BanAtas";
import { MobilAtas } from "../../gambar/Mobil2D";
import { pakai } from "../../sumber/toko";
import { Kaya } from "../../bahasa/Tulisan";
import { warnaKompon } from "../../susunan/alat/umum";
import { usePelan } from "../../susunan/serempak";
import { Kosong } from "../bagian";

const RODA = [["FL", WHEEL_FL], ["FR", WHEEL_FR], ["RL", WHEEL_RL], ["RR", WHEEL_RR]] as const;
const bara = (t: number, batas: number) => (t >= batas ? "#ff5a3d" : t >= batas * 0.75 ? "#d98a4a" : "#6a5a50");
export function Ban() {
  const p = usePelan(), a = pakai((x) => x.ambang), h = pakai((x) => x.hitungan?.ban ?? null);
  if (!p) return <Kosong>{tx("kemudi.kosong")}</Kosong>;
  if (!p.wheels.inner_temp.some((x) => x > 0)) return <Kosong>{tx("ban_p.kosong")}</Kosong>;
  const w = p.wheels, kompon = warnaKompon(p.tyre_compound_name);
  return (
    <div className="q-ban" data-sorot="ban">
      <div className="q-ban-mobil" aria-hidden="true"><svg viewBox="-110 -300 220 600"><g transform="rotate(-90)" opacity=".5"><MobilAtas warna="#4b555e" tanpaBan redup /></g></svg></div>
      <p className="q-ban-inti"><b style={{ color: kompon }}>{p.tyre_compound_name}</b><span>{tx("ban_p.dipakai", { n: p.tyre_age_laps })}</span>{h?.laju ? <span><Kaya x={tx("ban_p.laju", { n: h.laju.v })} /></span> : <span>{tx("ban_p.laju_belum")}</span>}{h?.sisa && <span><Kaya x={tx("ban_p.sisa", { n: Math.round(h.sisa.v) })} /></span>}</p>
      {RODA.map(([kode, i]) => {
        const n = td("roda", kode), aus = w.wear[i] / 100, dalam = w.inner_temp[i], luar = w.surface_temp[i], rem = w.brake_temp[i], habis = w.wear[i] >= a.tyre_wear_pct, kiri = kode[1] === "L", rusak = [["ban_p.blister", w.tyre_blisters[i] ?? 0], ["ban_p.rusak", w.tyre_damage[i] ?? 0], ["ban_p.rem", w.brake_damage[i] ?? 0]] as const, tebal = 15 * (1 - aus * 0.85);
        return (
          <section key={n} className="q-roda" data-sisi={kiri ? "kiri" : "kanan"} data-ujung={kode[0] === "F" ? "depan" : "belakang"} data-judul={n}>
            <svg viewBox="-70 -70 140 140" role="img" aria-label={tx("ban_p.aria", { roda: n, aus: w.wear[i] })}>
              <circle r="66" fill="none" stroke="#5d6973" strokeWidth="1.500" strokeDasharray="4 4" /><circle r={51 + tebal / 2} fill="none" stroke={habis ? "#ff5a3d" : warnaPanas(luar, a.tyre_temp_high_c)} strokeWidth={Math.max(2, tebal)} /><circle r="44" fill="none" stroke={warnaPanas(dalam, a.tyre_temp_high_c)} strokeWidth="13" opacity=".62" /><circle r="35" fill="none" stroke={kompon} strokeWidth="3" /><circle r="23" fill={bara(rem, a.brake_temp_high_c)} /><circle r="9" fill="var(--latar)" />
            </svg>
            <div><h3>{n}</h3><p className="q-aus" data-nada={habis ? "buruk" : undefined}><Kaya x={tx("ban_p.aus", { n: w.wear[i] })} /></p><p><Kaya x={tx("ban_p.suhu", { luar, dalam })} el={{ k: (x) => <b data-nada={dalam >= a.tyre_temp_high_c ? "buruk" : undefined}>{x}</b> }} /></p><p><Kaya x={tx("ban_p.suhu_rem", { n: rem })} el={{ k: (x) => <b data-nada={rem >= a.brake_temp_high_c ? "buruk" : undefined}>{x}</b> }} /></p><p><Kaya x={tx("ban_p.psi", { n: w.pressure[i] })} /></p><p className="q-kecil">{rusak.map(([m, v], j) => <span key={m} data-nada={v > 0 ? "awas" : undefined}>{j ? ", " : ""}{tx("ban_p.nilai", { nama: tx(m), v })}</span>)}</p></div>
          </section>);
      })}
    </div>);
}
