/** Gap: dua garis yang mendekat atau menjauh dari garisku sepanjang delapan menit terakhir. Pita di tengah adalah jarak DRS. */
import { tx } from "../../bahasa";
import { useEffect, useState } from "react";
import { teksTim, useKotak } from "../../bagian/alat";
import { RIWAYAT } from "../../sumber/riwayat";
import { dangkal, pakai } from "../../sumber/toko";
import { gapKini, jarak, tulisGap } from "../../susunan/serempak";
import { Kaya } from "../../bahasa/Tulisan";
import { useSesi, waktuLap, warnaKompon } from "../../susunan/alat/umum";
import { Kosong } from "../bagian";
import type { IsiProps } from "../daftar";

export function Gap({ buka }: IsiProps) {
  const { cars } = useSesi(), H = pakai((x) => x.hitungan?.gap ?? null), u = pakai((x) => x.hitungan?.pit?.undercut ?? null), i = cars.findIndex((c) => c.is_player), [ref, w, h] = useKotak<SVGSVGElement>(), [, detak] = useState(0), J = pakai(jarak), kini = pakai((x) => ({ depan: gapKini(x, "depan"), belakang: gapKini(x, "belakang") }), dangkal);
  useEffect(() => { const id = setInterval(() => detak((x) => x + 1), 1000); return () => clearInterval(id); }, []);
  if (i < 0) return <Kosong>{tx("kemudi.kosong")}</Kosong>;
  const R = RIWAYAT.gap, z = R[R.length - 1], lama = Math.max(60, z && R[0] ? z.t - R[0].t : 60), kanan = w - 118, X = (t: number) => kanan - ((z.t - t) / lama) * (kanan - 6), maks = Math.max(3, Math.min(9, ...[Math.max(...R.slice(-120).map((x) => Math.max(x.d ?? 0, x.b ?? 0))) / 1000])), Y = (s: number) => h / 2 - (Math.sign(s) * Math.min(Math.abs(s), maks) * (h / 2 - 22)) / maks;
  // garis putus saat tetangganya berganti orang
  const garis = (m: "d" | "b") => { let o = "", lalu = ""; for (const x of R) { const v = x[m], kode = m === "d" ? x.kd : x.kb; if (v === null) { lalu = ""; continue; } o += `${kode === lalu ? "L" : "M"}${X(x.t).toFixed(1)} ${Y(((m === "d" ? 1 : -1) * v) / 1000).toFixed(1)}`; lalu = kode; } return o; };
  const ujung = (m: "depan" | "belakang") => { const c = cars[m === "depan" ? i - 1 : i + 1], g = H?.[m], v = kini[m]; if (!c || !v || !z) return null; const y = Y(((m === "depan" ? 1 : -1) * v) / 1000), t = g?.tren?.v ?? 0, ty = m === "depan" ? Math.min(y, h / 2 - 20) : Math.max(y, h / 2 + 8); return <g className="g-ujung" data-sorot={`gap-${m}`}><circle cx={kanan} cy={y} r="6" fill={teksTim(c.team_color)} /><text x={kanan + 14} y={ty + (m === "depan" ? -2 : 12)} style={{ fill: teksTim(c.team_color) }} className="g-nama">{c.driver_short} {tulisGap(v)}</text><text x={kanan + 14} y={ty + (m === "depan" ? 17 : 31)} className="g-k">{Math.abs(t) < 0.05 ? tx("gap_p.tetap") : tx("gap_p.tren", { dekat: t < 0, s: Math.abs(t) })}</text></g>; };
  return (
    <div className="q-gap" data-sorot="gap">
      <svg ref={ref} className="q-gap-grafik" role="img" aria-label={tx("gap_p.aria")}>{w > 0 && z && <>
        <rect x="0" width={kanan} y={Y(1)} height={Y(-1) - Y(1)} className="g-drs" /><text x="6" y={Y(1) + 17} className="g-k">{tx("gap_p.drs")}</text><path d={`M0 ${h / 2}H${kanan}`} className="g-aku" /><text x={kanan - 8} y={h / 2 - 9} textAnchor="end" className="g-nama" style={{ fill: "var(--tim)" }}>{tx("gap_p.kamu")}</text>
        <path d={garis("d")} className="g-garis" /><path d={garis("b")} className="g-garis" /><text x="6" y="16" className="g-k">{tx("gap_p.depan")}</text><text x="6" y={h - 6} className="g-k">{tx("gap_p.belakang", { n: Math.round(lama / 60) })}</text>{ujung("depan")}{ujung("belakang")}
      </>}</svg>
      <div className="q-tiga-mobil" data-judul={tx("gap_p.banding")}>{[cars[i - 1], cars[i], cars[i + 1]].filter(Boolean).map((c) => <p key={c.car_index} data-saya={c.is_player || undefined}><b style={{ color: c.is_player ? "var(--tim)" : teksTim(c.team_color) }}>{c.driver_short}</b><span>{c.position === 1 ? tx("klas.pemimpin") : `+${tulisGap(J.get(c.car_index)?.depan ?? 0)}`}</span><span><Kaya x={tx("gap_p.lap_terakhir", { t: waktuLap(c.last_lap_ms) })} /></span><span>{tx("gap_p.lap_ini", { t: waktuLap(c.current_lap_ms) })}</span><span><i style={{ color: warnaKompon(c.tyre_compound_name) }}>{c.tyre_compound_name}</i> {tx("ban.umur", { n: c.tyre_age_laps })}</span></p>)}</div>
      <p className="q-kalimat" data-judul={tx("gap_p.judul_undercut")}>{u ? <><Kaya x={tx("gap_p.undercut", { pakai: u.dipakai, kode: u.kode, untung: u.untung?.v ?? null })} /> {!u.dipakai && tx("gap_p.ditahan")}</> : tx("gap_p.belum")} <button type="button" className="taut" onClick={(e) => buka("strategi", e.currentTarget)}>{tx("gap_p.strategi")}</button></p>
    </div>);
}
