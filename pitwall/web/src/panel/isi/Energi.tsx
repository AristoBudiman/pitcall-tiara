/** Energi: isi perut mobil dari samping. Baterai terisi dari dua sumber dan mengalir ke roda; bensin diukur terhadap garis finis. */
import { tx } from "../../bahasa";
import { SAMPING } from "../../gambar/bentuk-mobil";
import { pakai } from "../../sumber/toko";
import { Kaya } from "../../bahasa/Tulisan";
import { css, useSesi } from "../../susunan/alat/umum";
import { usePelan } from "../../susunan/serempak";
import { useKotak } from "../../bagian/alat";
import { Kosong } from "../bagian";

const mj = (x: number) => tx("energi_p.mj", { n: x / 1e6 }), arus = (x: number) => Math.max(1.5, Math.min(15, (x / 4e6) * 15));
export function Energi() {
  const { session: s } = useSesi(), p = usePelan(), a = pakai((x) => x.ambang), [ref, w] = useKotak<HTMLDivElement>(), k = Math.max(1, 14.4 / 16 / Math.min(1, (w || 640) / 640)), turun = k > 1.15;   // di layar sempit hurufnya dihitung balik supaya tidak ikut mengecil
  if (!p) return <Kosong>{tx("kemudi.kosong")}</Kosong>;
  const f = p.fuel_remaining_laps, sisa = s?.total_laps ? Math.max(0.5, s.total_laps - p.lap_num + 1) : null, isi = p.fuel_capacity > 0 ? p.fuel_in_tank / p.fuel_capacity : 0, sampai = sisa ? Math.max(0, sisa + f) : null, lemah = p.ers_pct < 15;
  return (
    <div className="q-energi" ref={ref} style={css({ "--k": k })}>
      <svg viewBox={`0 0 640 ${turun ? 352 : 306}`} role="img" aria-label={tx("energi_p.aria", { n: Math.round(p.ers_pct), kg: p.fuel_in_tank })} data-sorot="ers">
        <g transform="translate(330 246) scale(1.120)"><path d={SAMPING.siluet} fill="#1b2128" stroke="#5d6973" strokeWidth="1.200" />{[-183, 160].map((x) => <circle key={x} cx={x} cy={-36} r="35" fill="#0c0f12" stroke="#5d6973" strokeWidth="1.500" />)}</g>
        {/* baterai: sepuluh sel di bawah tangki */}
        {Array.from({ length: 10 }, (_, i) => <rect key={i} x={222 + i * 15} y="212" width="12" height="20" fill={i < Math.round(p.ers_pct / 10) ? (lemah ? "#f4c04e" : "#8fd0ff") : "#2b343c"} />)}
        <path d="M250 142h108l14 58H236Z" className="e-tangki" /><clipPath id="e-isi"><path d="M250 142h108l14 58H236Z" /></clipPath><rect clipPath="url(#e-isi)" x="230" width="150" y={200 - 58 * isi} height="60" fill={f < 0 ? "#ff6a50" : f < a.fuel_laps_margin ? "#f4c04e" : "#cfd8de"} />
        {/* aliran: tebalnya sebanding dengan energinya */}
        <path d="M104 172C140 146 172 176 200 214L216 218" className="e-arus" style={{ strokeWidth: arus(p.ers_harvested_mguk) }} /><path d="M196 60C196 110 176 150 206 206L216 216" className="e-arus" style={{ strokeWidth: arus(p.ers_harvested_mguh) }} /><path d="M218 230C190 262 160 256 132 236" className="e-arus" data-keluar="" style={{ strokeWidth: arus(p.ers_deployed) }} />
        <text x="6" y="128" className="e-b">{mj(p.ers_harvested_mguk)}</text><text x="6" y={turun ? 156 : 150} className="e-k">{tx("energi_p.rem")}</text><text x="210" y={turun ? 32 : 42} className="e-b">{mj(p.ers_harvested_mguh)}</text><text x="210" y="64" className="e-k">{tx("energi_p.turbo")}</text><text x="128" y="278" className="e-b">{mj(p.ers_deployed)}</text><text x="128" y={turun ? 306 : 300} className="e-k">{tx("energi_p.roda", { mode: p.ers_deploy_mode_name })}</text>
        <text x="634" y={turun ? 340 : 278} textAnchor="end" className="e-b" data-nada={lemah ? "awas" : undefined}>{tx("energi_p.baterai", { n: p.ers_pct, mj: p.ers_store_energy / 1e6 })}</text>
      </svg>
      <section className="e-bensin" data-judul={tx("energi_p.bensin")} data-sorot="bbm">
        <p className="q-kalimat"><Kaya x={tx("energi_p.bensin_lap", { n: f, kurang: f < 0 })} el={{ k: (x) => <b data-nada={f < 0 ? "buruk" : f < a.fuel_laps_margin ? "awas" : undefined}>{x}</b> }} /></p>
        {sisa && sampai !== null && <svg viewBox="0 0 640 46" aria-hidden="true"><path d="M0 20H640" className="e-jarak" /><path d={`M0 20H${Math.min(640, (sampai / Math.max(sisa * 1.12, sampai)) * 640).toFixed(0)}`} className="e-jauh" data-kurang={f < 0 || undefined} /><path d={`M${((sisa / Math.max(sisa * 1.12, sampai)) * 640).toFixed(0)} 4v32`} className="e-finis" /><text x={(sisa / Math.max(sisa * 1.12, sampai)) * 640 - 8} y="44" textAnchor="end" className="e-k">{tx("energi_p.finis", { n: sisa })}</text></svg>}
        <p>{tx("energi_p.tangki", { kg: p.fuel_in_tank, mode: p.fuel_mix_name })}</p>
      </section>
    </div>);
}
