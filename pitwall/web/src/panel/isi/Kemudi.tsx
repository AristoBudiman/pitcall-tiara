/** Mengemudi: setirku sendiri, berputar bersama tangan, dengan jejak kaki yang mengalir di bawahnya dan lap yang sedang dibentangkan per sektor. */
import { bilangan, koma, tx } from "../../bahasa";
import { formatGear, formatSectorTime } from "@lama/utils/format";
import { useEffect, useRef } from "react";
import { RIWAYAT } from "../../sumber/riwayat";
import { pakai } from "../../sumber/toko";
import { useKotak } from "../../bagian/alat";
import { Kaya } from "../../bahasa/Tulisan";
import { css, desimal, useSesi, waktuLap } from "../../susunan/alat/umum";
import { tulisDelta } from "../../susunan/serempak";
import { Kosong } from "../bagian";

const SETIR = "M40 150 L40 74 Q42 34 84 26 L166 14 Q210 9 254 14 L336 26 Q378 34 380 74 L380 150 Q378 182 354 184 L330 148 Q320 134 300 138 L276 184 Q268 194 254 194 L166 194 Q152 194 144 184 L120 138 Q100 134 90 148 L66 184 Q42 182 40 150Z";

/** Gas di atas garis, rem di bawahnya, mengalir dari kanan. Empat belas detik terakhir. */
function JejakKaki() {
  const el = useRef<HTMLCanvasElement>(null);
  useEffect(() => { let id = 0; const f = () => { id = requestAnimationFrame(f); const e = el.current; if (!e) return; const w = e.clientWidth, h = e.clientHeight, r = Math.min(2, devicePixelRatio); if (!w) return; if (e.width !== Math.round(w * r)) { e.width = Math.round(w * r); e.height = Math.round(h * r); } const c = e.getContext("2d")!, K = RIWAYAT.kaki, z = K[K.length - 1]; c.setTransform(r, 0, 0, r, 0, 0); c.clearRect(0, 0, w, h); if (!z) return; const X = (t: number) => w - ((z.t - t) / 14) * w, m = h * 0.56;
    const isi = (v: (x: (typeof K)[number]) => number, arah: number, tinggi: number, warna: string) => { c.beginPath(); c.moveTo(X(K[0].t), m); K.forEach((x) => c.lineTo(X(x.t), m + arah * v(x) * tinggi)); c.lineTo(w, m); c.closePath(); c.fillStyle = warna; c.fill(); };
    isi((x) => x.gas, -1, m - 4, "#dfe6ea"); isi((x) => x.rem, 1, h - m - 4, "#ff6a50"); c.beginPath(); K.forEach((x) => c.lineTo(X(x.t), m - x.setir * (h * 0.4))); c.strokeStyle = getComputedStyle(document.documentElement).getPropertyValue("--tim"); c.lineWidth = 2.4; c.stroke(); }; f(); return () => cancelAnimationFrame(id); }, []);
  return <canvas ref={el} className="q-kaki" aria-hidden="true" />;
}
export function Mengemudi() {
  const { player: p, session: s } = useSesi(), kunci = pakai((x) => x.ambang.steering_lock_deg ?? 360), [ref, w, h] = useKotak<SVGSVGElement>();
  if (!p) return <Kosong>{tx("kemudi.kosong")}</Kosong>;
  const st = Math.max(-1, Math.min(1, p.steer)), sudut = st * ((kunci > 0 ? kunci : 360) / 2), b = Math.round(sudut), n = Math.round((Math.max(0, Math.min(100, p.rev_lights_percent)) / 100) * 15), L = s?.track_length || 1, maju = Math.max(0, Math.min(1, p.lap_distance / L));
  return (
    <div className="q-kemudi">
      <svg ref={ref} style={css({ "--k": w ? Math.min(w / 420, h / 208) : 1 })} viewBox="0 0 420 208" role="img" aria-label={tx("kemudi.setir", { n: b })} className="q-setir"><g transform={`rotate(${(sudut * 0.6).toFixed(1)} 210 104)`}>
        <path d={SETIR} className="q-badan" /><path d="M100 46h232v74H100z" className="q-layar" />
        {Array.from({ length: 15 }, (_, i) => <circle key={i} cx={126 + i * 12} cy="33" r="4" fill={i < n ? (i < 10 ? "#e9eef1" : "#62a9ff") : "#39434c"} />)}
        <text x="210" y="106" textAnchor="middle" className="q-gigi">{formatGear(p.gear)}</text><text x="176" y="86" textAnchor="end" className="q-laju">{p.speed}</text><text x="176" y="106" textAnchor="end" className="q-k">{tx("setir.satuan")}</text><text x="246" y="80" className="q-rpm">{bilangan(p.rpm)}</text><text x="246" y="102" className="q-k">{tx("kemudi.rpm", { n: bilangan(p.max_rpm) })}</text>
        <circle cx="180" cy="158" r="15" className="q-kenop" /><circle cx="240" cy="158" r="15" className="q-kenop" data-nyala={p.drs || undefined} />
      </g></svg>
      {/* tiap tulisan berada di sisi benda yang diaturnya */}
      <ul className="q-sekitar"><li><b>{b < 0 ? `−${-b}` : b}°</b> {tx("kemudi.putaran")} <small>({st < 0 ? "−" : "+"}{koma(Math.abs(st), 2)})</small></li><li data-nyala={p.drs || undefined}><b>{tx("klas.drs")}</b> {tx("kemudi.drs", { ada: p.drs ? "buka" : p.drs_allowed ? "boleh" : "tutup" })}</li><li><b>{p.front_brake_bias}%</b> {tx("kemudi.bias")}</li><li><Kaya x={tx("kemudi.mesin", { n: p.engine_temp })} /></li>{p.suggested_gear > 0 && <li><Kaya x={tx("kemudi.gigi", { n: p.suggested_gear })} /></li>}</ul>
      <div className="q-pedal"><JejakKaki /><p><span><Kaya x={tx("kemudi.gas", { n: Math.round(p.throttle * 100) })} /></span><span style={{ color: "var(--tim)" }}>{tx("kemudi.garis")}</span><span data-rem><Kaya x={tx("kemudi.rem", { n: Math.round(p.brake * 100) })} /></span></p></div>
      <section className="q-lap" data-judul={tx("kemudi.waktu")} data-sorot="delta">
        <p className="q-kini"><b>{waktuLap(p.current_lap_time_ms)}</b> {p.current_lap_invalid ? <strong data-nada="buruk">{tx("delta.batal")}</strong> : <Kaya x={tx("kemudi.delta", { d: tulisDelta(p.live_delta_s) })} el={{ k: (x) => <b data-arah={(p.live_delta_s ?? 0) <= 0 ? "baik" : "buruk"}>{x}</b> }} />}</p>
        <svg viewBox="0 0 600 60" className="q-sektor" aria-hidden="true"><path d="M0 34H196M202 34H398M404 34H600" /><path d={`M0 34H${(maju * 600).toFixed(0)}`} className="q-lewat" /><circle cx={maju * 600} cy="34" r="8" /></svg>
        <p className="q-tiga"><span><Kaya x={tx("kemudi.sektor", { n: 1, t: desimal(formatSectorTime(p.sector1_ms)) })} /></span><span><Kaya x={tx("kemudi.sektor", { n: 2, t: desimal(formatSectorTime(p.sector2_ms)) })} /></span><span><Kaya x={tx("kemudi.lap", { a: waktuLap(p.last_lap_time_ms), b: waktuLap(p.best_lap_ms) })} /></span></p>
      </section>
    </div>);
}
