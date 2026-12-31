/** Panel tentang balapan: klasemen, lintasan, strategi, cuaca, kejadian, dan radio. */
import { tp, tx, type Teks } from "../../bahasa";
import type { VoiceInteractionItem as Lisan } from "@lama/types/telemetry";
import { formatSessionClock } from "@lama/utils/format";
import { useState, type RefObject } from "react";
import { kameraLintasanAwal, type KameraLintasan } from "../../lintasan/AdeganLintasan";
import { Peta2D } from "../../lintasan/Peta2D";
import { PanelLintasan } from "../../lintasan/PanelLintasan";
import { useSetelan, ubah } from "../../susunan/setelan";
import { bedaLap } from "../../susunan/lintas";
import { jarak, tulisGap, usePelan } from "../../susunan/serempak";
import { css, hurufKompon, namaCuaca, useSesi, waktuLap, warnaKompon } from "../../susunan/alat/umum";
import { mampat, teksTim, useKotak } from "../../bagian/alat";
import { CincinBan } from "../../bagian/CincinBan";
import { MobilAtas } from "../../gambar/Mobil2D";
import { PERAN, type CarRowPayload } from "../../tipe";
import { Kaya, TandaBahasa, Tulisan } from "../../bahasa/Tulisan";
import { dangkal, pakai } from "../../sumber/toko";
import { Bagian, Kosong } from "../bagian";
import type { IsiProps } from "../daftar";
import { peristiwa } from "../peristiwa";

function GrafikPosisi() {
  const l = pakai((x) => x.langsung?.lap_positions ?? null), cars = pakai((x) => x.langsung?.cars ?? []);
  if (!l || !l.num_laps || !l.series.length) return <Kosong>{tx("klas.grafik_kosong")}</Kosong>;
  const W = 720, H = 300, maks = Math.max(20, ...l.series.flatMap((s) => s.positions)), X = (i: number) => 34 + (l.num_laps <= 1 ? 0.5 : i / (l.num_laps - 1)) * (W - 90), Y = (p: number) => 12 + ((p - 1) / Math.max(1, maks - 1)) * (H - 40);
  return (
    <svg className="p-grafik" viewBox={`0 0 ${W} ${H}`} role="img" aria-label={tx("klas.grafik")}>
      {[1, 5, 10, 15, 20].map((p) => <g key={p}><line x1={34} x2={W - 56} y1={Y(p)} y2={Y(p)} /><text x={26} y={Y(p) + 5} textAnchor="end">{p}</text></g>)}
      {[...l.series].sort((a, b) => +a.is_player - +b.is_player).map((s) => { const c = cars.find((x) => x.car_index === s.car_index), t = s.positions.map((p, i) => (p > 0 ? `${X(i).toFixed(1)},${Y(p).toFixed(1)}` : "")).filter(Boolean), akhir = [...s.positions].reverse().find((p) => p > 0); return t.length ? <g key={s.car_index} data-saya={s.is_player || undefined}><polyline points={t.length > 1 ? t.join(" ") : `${t[0]} ${t[0]}`} />{(s.is_player || (akhir ?? 99) <= 3) && <text x={X(l.num_laps - 1) + 8} y={Y(akhir!) + 5}>{c?.driver_short ?? s.driver_name.slice(0, 3).toUpperCase()}</text>}</g> : null; })}
      <text x={X(0)} y={H - 6} textAnchor="middle">{tx("klas.lap", { n: l.lap_start + 1 })}</text>{l.num_laps > 1 && <text x={X(l.num_laps - 1)} y={H - 6} textAnchor="middle">{tx("klas.lap", { n: l.lap_start + l.num_laps })}</text>}
    </svg>
  );
}

/** Klasemen: rombongan dilihat dari atas. Tiap mobil bergeser ke kiri sejauh ketinggalannya, jadi kelompok yang bertarung tampak sebagai kelompok. */
export function Klasemen({ penuh, buka }: IsiProps) {
  const cars = pakai((x) => x.langsung?.cars ?? []), J = pakai(jarak), beda = pakai(bedaLap), pemimpin = (c: { car_index: number }) => J.get(c.car_index)?.pemimpin ?? 0, akhir = pakai((x) => x.langsung?.final_classification ?? []), maks = Math.max(8, ...cars.map((c) => mampat(pemimpin(c) / 1000))), X = (ms: number) => 100 - (mampat(ms / 1000) / maks) * 82;
  return (
    <>
      {!!akhir.length && <Bagian judul={tx("klas.akhir")}><div className="t-gulir"><table className="t"><thead><tr><th>{tx("klas.pos")}</th><th>{tx("klas.pembalap")}</th><th>{tx("klas.grid")}</th><th>{tx("lap.lap")}</th><th>{tx("klas.pit")}</th><th>{tx("klas.terbaik")}</th><th>{tx("klas.poin")}</th></tr></thead><tbody>{akhir.map((r) => <tr key={r.car_index} data-saya={r.is_player || undefined}><td>{r.position}</td><td>{r.driver_name}</td><td>{r.grid_position}</td><td>{r.num_laps}</td><td>{r.num_pit_stops}</td><td>{waktuLap(r.best_lap_time_ms)}</td><td>{r.points}</td></tr>)}</tbody></table></div></Bagian>}
      <Bagian sorot="klasemen">{!cars.length ? <Kosong>{tx("klas.kosong")}</Kosong> : (
        <ol className="q-rombongan" data-penuh={penuh || undefined}>{cars.map((c) => <li key={c.car_index} data-saya={c.is_player || undefined} data-pit={c.pit_status ? "" : undefined}>
          <b className="r-pos">{c.position}</b>
          <span className="r-jalan" aria-hidden="true"><svg viewBox="-290 -115 580 230" style={{ left: `${X(pemimpin(c))}%` }}><MobilAtas warna={c.is_player ? "var(--tim)" : teksTim(c.team_color)} redup /></svg></span>
          <span className="r-nama" style={{ color: c.is_player ? undefined : teksTim(c.team_color) }}>{penuh ? c.driver_name : c.driver_short}{c.is_teammate && <small> {tx("klas.setim")}</small>}</span>
          <span className="r-gap">{c.position === 1 ? tx("klas.pemimpin") : `+${tulisGap(pemimpin(c))}`}{c.position > 1 && <small> +{tulisGap(J.get(c.car_index)?.depan ?? 0)}</small>}</span>
          <span className="r-lap">{waktuLap(c.last_lap_ms)}{penuh && <small> {waktuLap(c.current_lap_ms)}</small>}</span>
          <span className="r-ban"><i style={{ color: warnaKompon(c.tyre_compound_name) }}>{hurufKompon(c.tyre_compound_name)}</i> {c.tyre_age_laps}</span>
          <span className="r-cat">{[beda.get(c.car_index) ? <em key="l" className="tanda-lap">{tx("umum.beda_lap", { n: beda.get(c.car_index)! })}</em> : null, c.pit_status ? <strong key="p">{tx("klas.di_pit", { n: c.num_pit_stops })}</strong> : c.num_pit_stops ? <span key="p">{tx("klas.n_pit", { n: c.num_pit_stops })}</span> : null, c.penalties_s > 0 && c.penalties_s !== 255 ? <strong key="h">{tx("klas.penalti", { n: c.penalties_s })}</strong> : null, c.warnings > 0 ? <span key="w">{tx("klas.peringatan", { n: c.warnings })}</span> : null, c.drs ? <span key="d">{tx("klas.drs")}</span> : null]}</span>
        </li>)}</ol>)}</Bagian>
      <Bagian judul={tx("klas.per_lap")}><GrafikPosisi /></Bagian>
      <p className="p-tautan"><button type="button" onClick={(e) => buka("kejadian", e.currentTarget)}>{tx("klas.kejadian")}</button></p>
    </>
  );
}

const kamPanel: RefObject<KameraLintasan> = { current: kameraLintasanAwal() };
export function Lintasan() {
  const { peta2d } = useSetelan(), utama = (window as unknown as { __kamLintas?: RefObject<KameraLintasan> }).__kamLintas ?? kamPanel;
  return (
    <div className="p-lintasan">
      <div className="l-kamera" role="group" aria-label={tx("lintas.bentuk")}><button type="button" aria-pressed={!peta2d} onClick={() => ubah({ peta2d: false })}>3D</button><button type="button" aria-pressed={peta2d} onClick={() => ubah({ peta2d: true })}>{tx("lintas.hemat")}</button></div>
      {peta2d ? <Peta2D /> : <PanelLintasan kendali={utama} besar />}
      <p className="p-legenda"><span data-m="saya">{tx("lintas.mobilmu")}</span><span data-m="kawan">{tx("lintas.teammate")}</span><span>{tx("lintas.warna")}</span></p>
    </div>
  );
}

/** Strategi: papan pit yang ditunjukkan ke pembalap, lalu balapannya sebagai jejak ban dari lap ke lap, dan rak set ban yang tersisa. */
export function Strategi() {
  const { session: s, player: hidup } = useSesi(), p = usePelan() ?? hidup, h = pakai((x) => x.hitungan?.pit ?? null), a = pakai((x) => x.ambang), sisa = pakai((x) => x.hitungan?.ban?.sisa ?? null), [ref, w] = useKotak<SVGSVGElement>();
  if (!p || !s) return <Kosong>{tx("strat.kosong")}</Kosong>;
  const i = s.pit_stop_window_ideal_lap, j = s.pit_stop_window_latest_lap, n = p.lap_num, aus = Math.max(0, ...p.wheels.wear), N = Math.max(s.total_laps || 0, n, 1), X = (l: number) => (l / N) * (w - 8) + 4;
  const jendela = !i ? tx("strat.tanpa_jendela") : n > j && j > 0 ? tx("strat.jendela_lewat", { i, j }) : n >= i ? tx("strat.jendela_buka", { i, j: j || null }) : tx("strat.jendela_nanti", { i, j: j || null });
  const keluar = h?.keluar?.v ?? (s.pit_stop_rejoin_position || null), aksi = h?.aksi === "box" ? tx("papan.box") : h?.aksi === "tahan" ? tx("papan.tahan") : h?.aksi === "jadwal" ? tx("papan.nanti") : tx("papan.lanjut"), lapBox = h?.lap ? Math.round(h.lap.v) : null;
  const S = p.stints?.length ? p.stints.map((x, q, A) => ({ a: q ? A[q - 1].end_lap : 0, b: x.end_lap === 255 ? n - 1 + Math.min(1, Math.max(0, p.lap_distance / (s.track_length || 1))) : x.end_lap, n: x.compound_name })) : [{ a: Math.max(0, n - 1 - p.tyre_age_laps), b: n, n: p.tyre_compound_name }];
  return (
    <>
      <div className="q-papan" data-sorot="pit">
        <svg viewBox="0 0 250 218" role="img" aria-label={tx("papan.aria", { aksi })}><path d="M125 176v42" className="pp-tiang" /><rect x="6" y="6" width="238" height="172" className="pp-papan" /><path d="M6 64H244M6 122H244" className="pp-rel" /><text x="125" y="51" textAnchor="middle" data-t={h?.aksi === "box" ? 2 : h?.aksi === "tahan" ? 1 : 0}>{aksi}</text><text x="125" y="109" textAnchor="middle">{lapBox && h?.aksi !== "lanjut" ? tx("papan.lap", { lap: lapBox }) : tx("papan.sisa", { n: Math.max(0, N - n) })}</text><text x="125" y="167" textAnchor="middle" style={{ fill: h?.ban ? warnaKompon(h.ban) : undefined }}>{h?.ban && h.aksi !== "lanjut" ? h.ban.toUpperCase() : `P${keluar ?? p.position}`}</text></svg>
        <div><p className="q-kalimat">{jendela} <Kaya x={tx("strat.loss", { s: h?.loss ? Math.round(h.loss.v) : null, keluar })} /></p>
          {h?.undercut && <p><Kaya x={tx("strat.undercut", { pakai: h.undercut.dipakai, kode: h.undercut.kode, untung: h.undercut.untung?.v ?? null })} /> {!h.undercut.dipakai && tx("strat.tak_dipakai", { alasan: h.alasan })}</p>}</div>
      </div>
      <Bagian judul={tx("strat.stint")}>
        <svg ref={ref} width="100%" height="96" aria-label={tx("finis.lap", { lap: n, n: N })}>{w > 0 && <><path d={`M4 44H${w - 4}`} className="pp-jalan" />{!!i && <path d={`M${X(i - 1)} 18V12H${X(j || i)}V18`} className="pp-jendela" />}{!!i && <text x={(X(i - 1) + X(j || i)) / 2} y="8" textAnchor="middle" className="pp-k">{tx("strat.jendela")}</text>}{S.map((x, q) => <g key={q}><path d={`M${X(x.a) + 2} 44H${Math.max(X(x.a) + 4, X(x.b) - 2)}`} stroke={warnaKompon(x.n)} className="pp-stint" /><text x={X(x.a) + 8} y="50" className="pp-dalam">{x.n}</text></g>)}<path d={`M${X(n - 1 + Math.min(1, Math.max(0, p.lap_distance / (s.track_length || 1))))} 24v40`} className="pp-kini" />{Array.from({ length: N + 1 }, (_, l) => l).filter((l) => l && (l === N || l % Math.ceil(N / 10) === 0 && N - l > N / 20)).map((l) => <text key={l} x={X(l)} y="88" textAnchor={l === N ? "end" : "middle"} className="pp-k">{l}</text>)}</>}</svg>
        <p><Kaya x={tx("strat.lap", { lap: n, n: s.total_laps || null, ban: p.tyre_compound_name, umur: p.tyre_age_laps, aus, sisa: sisa ? Math.round(sisa.v) : null, kg: p.fuel_in_tank, lebih: p.fuel_remaining_laps })} el={{ k: (x) => <b data-nada={aus >= a.tyre_wear_pct ? "buruk" : undefined}>{x}</b> }} />{p.stints?.length ? ` ${tx("strat.stint_daftar", { isi: p.stints.map((x) => tx("strat.stint_satu", { no: x.stint, ban: x.compound_name, akhir: x.end_lap === 255 ? null : x.end_lap })).join(", ") })}` : ""}</p>
      </Bagian>
      <Bagian judul={tx("strat.set")}>{p.tyre_sets?.sets.length ? <ul className="q-rak">{p.tyre_sets.sets.map((x) => <li key={x.index} data-pakai={x.fitted || undefined} data-habis={(!x.fitted && !x.available) || undefined}><svg viewBox="-30 -30 60 60" aria-hidden="true"><CincinBan x={0} y={0} r={28} kompon={x.compound_name} umur={Math.max(0, x.usable_life - x.life_span)} sisa={x.life_span} /></svg><span>{tx("strat.set_satu", { n: x.index + 1, aus: x.wear })}</span><span>{tx("strat.set_umur", { a: x.life_span, b: x.usable_life })}</span><span>{tx("strat.set_beda", { s: x.lap_delta_ms / 1000 })}</span><b>{x.fitted ? tx("strat.terpasang") : x.available ? "" : tx("strat.terpakai")}</b></li>)}</ul> : <Kosong>{tx("strat.set_kosong")}</Kosong>}<p className="q-kecil">{tx("strat.segmen")}</p></Bagian>
      <Bagian judul={tx("strat.bendera")}><p><b data-nada={s.safety_car_status ? "awas" : undefined}>{s.safety_car_status ? s.safety_car_name : tx("strat.hijau")}</b>. {tx("strat.sesi", { sc: s.num_safety_car_periods, vsc: s.num_virtual_safety_car_periods, merah: s.num_red_flag_periods, laju: s.pit_speed_limit })}</p></Bagian>
    </>
  );
}

/** Cuaca: langit dari sekarang sampai prakiraan terakhir. Hujannya turun di menitnya, dan suhu berjalan di bawahnya. */
export function Cuaca() {
  const { session: s } = useSesi(), a = pakai((x) => x.ambang), [ref, w] = useKotak<SVGSVGElement>(), T = [tx("cuaca_p.naik"), tx("cuaca_p.turun"), ""];
  if (!s) return <Kosong>{tx("cuaca_p.kosong")}</Kosong>;
  const F = s.weather_forecast, n = Math.max(1, F.length), lebar = w && w < 420 ? 62 : 78, L = Math.max(w, n * lebar), X = (i: number) => ((i + 0.5) / n) * L, dekat = F.find((x) => x.time_offset <= a.rain_warning_min && x.rain_percentage >= 30), suhu = F.flatMap((x) => [x.track_temperature, x.air_temperature]), lo = Math.min(...suhu) - 1, hi = Math.max(...suhu) + 1, Y = (t: number) => 280 - ((t - lo) / Math.max(1, hi - lo)) * 44;
  return (
    <div className="q-cuaca" data-sorot="cuaca">
      <p className="q-kalimat"><Kaya x={tx("cuaca_p.kini", { cuaca: namaCuaca(s.weather_name), trek: s.track_temperature, udara: s.air_temperature, dekat: dekat ? dekat.time_offset : null })} el={{ k: (x) => <b data-nada="awas">{x}</b> }} /> <small>{s.forecast_accuracy === 0 ? tx("cuaca_p.tepat") : tx("cuaca_p.meleset")}</small></p>
      {!F.length ? <Kosong>{tx("cuaca_p.tanpa")}</Kosong> : <div className="t-gulir" data-judul={tx("cuaca_p.judul")}><svg ref={ref} width="100%" height="342" style={{ minWidth: n * lebar }} role="img" aria-label={tx("cuaca_p.aria")}>{w > 0 && <>
        <defs><linearGradient id="c-langit" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stopColor="#273446" /><stop offset="1" stopColor="#12161c" /></linearGradient></defs><rect width={L} height="176" fill="url(#c-langit)" />
        {F.map((x, i) => { const q = x.rain_percentage / 100, lain = x.session_type !== s.session_type, b = L / n, basah = /Rain|Storm/.test(x.weather_name); return <g key={i} opacity={lain ? 0.45 : 1}>
          <path d={`M${X(i) - b * 0.62} 40c${b * 0.1} ${-22 - q * 14} ${b * 0.42} ${-26 - q * 12} ${b * 0.6} -4s${b * 0.5} -8 ${b * 0.64} 6v${14 + q * 26}h${-b * 1.24}Z`} fill={`rgb(${150 - q * 86},${164 - q * 82},${178 - q * 72})`} opacity={0.14 + q * 0.8} />
          {Array.from({ length: Math.round(q * 13) }, (_, m) => <path key={m} d={`M${X(i) - b * 0.42 + ((m * 37) % 84) * b * 0.0100} ${84 + ((m * 29) % 60)}l-4 ${12 + q * 12}`} className="c-tetes" style={{ animationDelay: `${-m * 0.07}s` }} data-deras={basah || undefined} />)}
          <text x={X(i)} y="68" textAnchor="middle" className="c-b">{x.rain_percentage}%</text><text x={X(i)} y="198" textAnchor="middle" className="c-w">{x.time_offset ? `+${x.time_offset}` : tx("cuaca_p.sekarang")}</text>
          <text x={X(i)} y={Y(x.track_temperature) - 9} textAnchor="middle" className="c-k">{x.track_temperature}° {T[x.track_temperature_change] ?? ""}</text><text x={X(i)} y={Y(x.air_temperature) + 19} textAnchor="middle" className="c-k">{x.air_temperature}° {T[x.air_temperature_change] ?? ""}</text>{F[i - 1]?.weather_name !== x.weather_name && <text x={i ? X(i) - b * 0.4 : 4} y="334" textAnchor={i === n - 1 && n > 1 ? "end" : "start"} dx={i === n - 1 && n > 1 ? b * 0.86 : 0} className="c-k">{namaCuaca(x.weather_name).toLowerCase()}</text>}</g>; })}
        <path d={F.map((x, i) => `${i ? "L" : "M"}${X(i)} ${Y(x.track_temperature)}`).join("")} className="c-trek" /><path d={F.map((x, i) => `${i ? "L" : "M"}${X(i)} ${Y(x.air_temperature)}`).join("")} className="c-udara" />
      </>}</svg></div>}
      {!!F.length && <p className="q-kecil"><span style={{ color: "#f0a878" }}>{tx("cuaca_p.trek")}</span>, <span style={{ color: "#8fc1ee" }}>{tx("cuaca_p.udara")}</span>{tx("cuaca_p.waktu")}{F.some((x) => x.session_type !== s.session_type) ? tx("cuaca_p.redup") : ""}</p>}
    </div>
  );
}

const KOSONG: CarRowPayload[] = [];
/** Kejadian: buku harian balapan. Nomor lap besar di tepi, ceritanya di sampingnya. */
export function Kejadian() {
  const s = pakai((x) => (x.langsung?.connected ? x.langsung.session : null)), hz = pakai((x) => x.hz), e = pakai((x) => x.langsung?.events ?? []), kj = pakai((x) => x.kejadian), mobil = pakai((x) => x.langsung?.cars ?? KOSONG, dangkal), [semua, setSemua] = useState(false), rutin = e.filter((x) => x.code === "BUTN").length, tampil = semua ? e : e.filter((x) => x.code !== "BUTN");
  const laps = [...new Set(kj.slice(0, 20).map((x) => x.lap))];
  return (
    <>
      {s && <p className="q-kalimat"><Kaya x={tx("kej.kepala", { trek: s.track_name, sesi: s.session_type_name, jam: formatSessionClock(s.session_time), km: s.track_length / 1000, format: String(s.packet_format), hz: hz > 0 ? hz : 0 })} el={{ k: (x) => <small>{x}</small> }} /></p>}
      {!!kj.length && <section className="q-harian" data-judul={tx("kej.rapat")}>{laps.map((l) => <div key={l}><b className="h-lap">{l}</b><ul>{kj.slice(0, 20).filter((x) => x.lap === l).map((x) => <li key={x.id} data-t={x.tingkat}>{tp(x.judul)}</li>)}</ul></div>)}</section>}
      <Bagian judul={tx("kej.dari_game", { n: tampil.length })} anak={rutin ? <button type="button" className="p-kecil" onClick={() => setSemua(!semua)}>{tx("kej.tombol", { semua, n: rutin })}</button> : undefined}>{!tampil.length ? <Kosong>{tx("kej.kosong")}</Kosong> : <ol className="p-daftar">{tampil.map((x, i) => <li key={`${x.frame_identifier}-${x.code}-${i}`}><time>{formatSessionClock(x.session_time)}</time><span>{peristiwa(x, mobil)}</span><small>{x.code}</small></li>)}</ol>}</Bagian>
    </>
  );
}

/** pesan dan bahasa hanya ada bila pit wall menyala. */
type VoiceInteractionItem = Lisan & { pesan?: Teks; bahasa?: string };
const Jawaban = ({ x }: { x: VoiceInteractionItem }) => (
  <li><span>{tx("rad.kamu", { teks: x.transcript || tx("rad.tak_jelas") })}<br /><b><Tulisan x={x.pesan ?? x.answer} bahasa={x.bahasa} /></b></span><small data-nada={x.latency.within_target ? undefined : "awas"}>{tx("rad.latensi", { stt: x.latency.stt_s, llm: x.latency.llm_s, tts: x.latency.tts_start_s, mesin: x.latency.tts_engine || null, total: x.latency.total_s, target: x.latency.target_s })}</small></li>
);
/** Panjang ucapannya terlihat sebelum dibaca: satu garis tiap kata, setinggi panjang katanya. */
const Gelombang = ({ teks }: { teks: string }) => { const K = teks.split(/\s+/).filter(Boolean); return <svg className="o-suara" width={K.length * 6} height="18" aria-hidden="true">{K.map((k, i) => { const t = Math.min(16, 3 + k.length * 1.5); return <path key={i} d={`M${i * 6 + 2} ${9 - t / 2}v${t}`} />; })}</svg>; };
export function PanelRadio() {
  const v = pakai((x) => x.langsung?.voice ?? null), r = pakai((x) => x.radio), R = pakai((x) => x.rapat), [tanya, setTanya] = useState(""), [kirim, setKirim] = useState<"" | "jalan" | string>("");
  const ajukan = async () => {
    if (!tanya.trim()) return;
    setKirim("jalan");
    const q = await fetch("/api/engineer/ask", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ question: tanya.trim() }) }).catch(() => null);
    setKirim(q?.ok ? `“${((await q.json()) as VoiceInteractionItem).answer}”` : q?.status === 403 ? tx("rad.hanya_laptop") : tx("rad.mati"));
  };
  return (
    <div className="q-radio">
      <form className="q-tanya" data-judul={tx("rad.judul_tanya")} onSubmit={(e) => { e.preventDefault(); void ajukan(); }}><input value={tanya} onChange={(e) => setTanya(e.target.value)} placeholder={tx("rad.contoh")} aria-label={tx("rad.pertanyaan")} /><button type="submit" disabled={kirim === "jalan"}>{kirim === "jalan" ? tx("rad.menunggu") : tx("rad.tanya")}</button></form>
      {v?.ptt_pressed && <p className="q-kalimat" data-nada="awas">{tx("pendapat.mendengar")}</p>}{kirim && kirim !== "jalan" && <p className="q-kalimat" aria-live="polite">{kirim}</p>}
      {/* percakapan: engineer di kiri dengan suara besar, pertanyaanku menjorok ke kanan */}
      <ol className="q-obrol" data-judul={tx("rad.percakapan")}>{r.length ? r.map((x) => <li key={x.id}>{x.tanya && <p className="o-aku">{x.tanya}</p>}<p className="o-dia"><Tulisan x={x.teks} bahasa={x.bahasa} /><small><Gelombang teks={tp(x.teks)} />{formatSessionClock(x.waktu)}{x.asal !== "ptt" && x.asal !== "santai" ? `, ${x.asal === "rapat" ? tx("ucapan.rapat") : tx("rad.otomatis")}` : ""}</small></p></li>) : <li><Kosong>{tx("rad.kosong")}</Kosong></li>}</ol>
      {R && <section className="q-naskah" data-judul={tx("rad.rapat")}><h3>{tx("rad.rapat_judul", { judul: tp(R.judul) })} <TandaBahasa x={R.judul} bahasa={R.bahasa} /></h3>{R.baris.map((b, i) => <p key={i} style={css({ "--peran": PERAN[b.agent].warna })}><b>{PERAN[b.agent].pendek}</b><span>{tp(b.ucapan)} <small>{tp(b.alasan)}</small></span></p>)}<p className="q-putus">{tp(R.keputusan)}</p></section>}
      {!!v?.recent_interactions.length && <Bagian judul={tx("rad.jawaban")}><ol className="p-daftar p-radio">{v.recent_interactions.map((x) => <Jawaban key={x.message_id} x={x} />)}</ol></Bagian>}
    </div>
  );
}
