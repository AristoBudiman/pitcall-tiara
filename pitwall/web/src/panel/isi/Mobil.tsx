/** Kerusakan dan setup: gambar teknik mobilku. Angka berdiri di samping bagiannya; yang rusak menyala dan paling besar. */
import { td, tx, type Kunci } from "../../bahasa";
import { WHEEL_FL, WHEEL_FR, WHEEL_RL, WHEEL_RR } from "@lama/utils/format";
import { useKotak } from "../../bagian/alat";
import { MobilAtas } from "../../gambar/Mobil2D";
import { SAMPING } from "../../gambar/bentuk-mobil";
import { Kaya } from "../../bahasa/Tulisan";
import { koma, useSesi } from "../../susunan/alat/umum";
import { Kosong } from "../bagian";

const RODA = [["FL", WHEEL_FL], ["FR", WHEEL_FR], ["RL", WHEEL_RL], ["RR", WHEEL_RR]] as const;
const nada = (v: number) => (v > 50 ? "buruk" : v > 0 ? "awas" : undefined), cat = (v: number) => (v > 50 ? "#ff5a3d" : v > 0 ? "#f4b63e" : undefined);
export function Mobil() {
  const { player: p } = useSesi(), [ref, w] = useKotak<HTMLDivElement>();
  if (!p) return <Kosong>{tx("kemudi.kosong")}</Kosong>;
  const d = p.damage, r = p.wheels, s = p.setup, x = p.motion_ex, sk = Math.min(1, (w - 24) / 640), sempit = w < 520;
  const B: [string, number, number, number, number, number][] = [["front_left_wing", d.front_left_wing, 236, -60, 1, -1], ["front_right_wing", d.front_right_wing, 236, 60, 1, 1], ["sidepod", d.sidepod, -20, -56, 0, -1], ["floor", d.floor, -90, 76, 0, 1], ["rear_wing", d.rear_wing, -236, -40, -1, -1], ["diffuser", d.diffuser, -222, 34, -1, 1]];
  const K: [Kunci, number][] = [["mobil_p.gearbox", d.gearbox], ["mobil_p.mesin", d.engine], ["mobil_p.ice", d.engine_ice_wear], ["mobil_p.mguk", d.engine_mguk_wear], ["mobil_p.mguh", d.engine_mguh_wear], ["mobil_p.turbo", d.engine_tc_wear], ["mobil_p.baterai", d.engine_es_wear], ["mobil_p.elektronik", d.engine_ce_wear]];
  const fault = ([["mobil_p.drs", d.drs_fault], ["mobil_p.ers", d.ers_fault], ["mobil_p.meledak", d.engine_blown], ["mobil_p.macet", d.engine_seized]] as const).filter(([, a]) => a), S = (n: Kunci, a: React.ReactNode, b: React.ReactNode) => [n, a, b] as const;
  const setel = s ? [S("mobil_p.sayap", s.front_wing, s.rear_wing), S("mobil_p.camber", `${koma(s.front_camber, 2)}°`, `${koma(s.rear_camber, 2)}°`), S("mobil_p.toe", `${koma(s.front_toe, 2)}°`, `${koma(s.rear_toe, 2)}°`), S("mobil_p.suspensi", s.front_suspension, s.rear_suspension), S("mobil_p.arb", s.front_anti_roll_bar, s.rear_anti_roll_bar), S("mobil_p.tinggi", s.front_suspension_height, s.rear_suspension_height)] : [];
  return (
    <div className="q-mobil" ref={ref}>
      <section data-judul={tx("mobil_p.bodi")} data-sorot="rusak">
        <svg width="100%" height={300 * sk + (sempit ? 150 : 90)} aria-label={tx("mobil_p.bodi_aria")}>{w > 0 && <g transform={`translate(${w / 2} ${150 * sk + (sempit ? 75 : 45)})`}>
          <g transform={`scale(${sk})`}><MobilAtas warna="#69747d" redup rusak={{ sayap_dkr: cat(d.front_left_wing), sayap_dkn: cat(d.front_right_wing), sayap_blk: cat(d.rear_wing), sidepod: cat(d.sidepod), gelap: cat(Math.max(d.floor, d.diffuser)) }} /></g>
          {B.map(([n, v, bx, by, ax, ay]) => { const X = bx * sk, Y = by * sk, naik = ax === 0 ? 24 : 0, ty = ay * (118 * sk + 22 + naik), xt = ax > 0 ? Math.min(w / 2 - 4, X + 30) : ax < 0 ? Math.max(-w / 2 + 4, X - 30) : X; return <g key={n} data-nada={nada(v)} className="m-tunjuk"><path d={`M${X} ${Y}L${X} ${ty - ay * 18}`} /><text x={xt} y={ty + (ay > 0 ? 12 : 0)} textAnchor={ax > 0 ? "end" : ax < 0 ? "start" : "middle"}><tspan className={v > 0 ? "m-besar" : ""}>{Math.round(v)}%</tspan> {td("bagian", n)}</text></g>; })}
        </g>}</svg>
      </section>
      <section data-judul={tx("mobil_p.penggerak")} className="m-mesin"><p className="q-kalimat">{fault.length ? <b data-nada="buruk">{tx("mobil_p.gangguan", { isi: fault.map(([n]) => tx(n)) })}</b> : tx("mobil_p.tanpa_gangguan")}</p>
        {/* poros penggerak: tiap komponen satu cincin yang terkikis menurut keausannya */}
        <ul>{K.map(([n, v]) => <li key={n} data-nada={v > 75 ? "buruk" : undefined}><svg viewBox="-24 -24 48 48" aria-hidden="true"><circle r="19" className="m-dasar" /><circle r="19" className="m-sisa" pathLength="100" strokeDasharray={`${Math.max(0, 100 - v)} 200`} transform="rotate(-90)" /></svg><b>{Math.round(v)}%</b> {tx(n)}</li>)}</ul></section>
      <section data-judul={tx("mobil_p.setup")} className="m-setup">{!s ? <Kosong>{tx("mobil_p.setup_kosong")}</Kosong> : <>
        <svg viewBox="-290 -122 580 130" aria-hidden="true"><path d={SAMPING.siluet} transform="scale(-1 1)" /></svg>
        <div className="m-dua"><dl><dt>{tx("mobil_p.depan")}</dt>{setel.map(([n, a]) => <dd key={n}><b>{a}</b> {tx(n)}</dd>)}</dl><dl><dt>{tx("mobil_p.belakang")}</dt>{setel.map(([n, , b]) => <dd key={n}><b>{b}</b> {tx(n)}</dd>)}</dl></div>
        <p><Kaya x={tx("mobil_p.setel", { a: s.on_throttle, b: s.off_throttle, c: s.brake_pressure, d: s.brake_bias, e: s.engine_braking, f: s.fuel_load })} /></p></>}</section>
      <section data-judul={tx("mobil_p.roda")} className="m-roda">{RODA.map(([n, i]) => { const v = x?.wheel_slip_ratio[i] ?? 0, l = v <= -0.25 ? tx("mobil_p.kunci") : v >= 0.25 ? tx("mobil_p.selip") : null; return <p key={n}><b>{td("roda", n)}</b>{x ? <><span data-nada={l ? "awas" : undefined}>{tx("mobil_p.slip", { keadaan: l ?? tx("mobil_p.cengkeram"), n: v * 100 })}</span><span>{tx("mobil_p.gerak", { mm: x.suspension_position[i] ?? 0, v: x.suspension_velocity[i] ?? 0 })}</span></> : null}<span>{tx("mobil_p.aus", { a: r.wear[i], b: r.tyre_damage[i], c: r.brake_damage[i], d: r.tyre_blisters[i] })}</span></p>; })}
        {x ? <p><b>{tx("mobil_p.badan")}</b><span>{tx("mobil_p.aero", { a: x.front_aero_height * 1000, b: x.rear_aero_height * 1000 })}</span><span>{tx("mobil_p.roll", { a: x.front_roll_angle, b: x.rear_roll_angle })}</span></p> : <Kosong>{tx("mobil_p.gerak_kosong")}</Kosong>}</section>
    </div>);
}
