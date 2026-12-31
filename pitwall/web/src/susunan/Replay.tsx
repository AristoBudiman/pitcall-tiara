/** Kendali replay: putar, kecepatan, dan garis waktu dengan tanda kejadian. */
import { tx } from "../bahasa";
import { aturLaju, keKejadian, lompat, mainkan, useReplay } from "../sumber/replay";
import { css } from "./alat/umum";

const jam = (t: number) => `${Math.floor(t / 60)}:${String(Math.floor(t % 60)).padStart(2, "0")}`;
export function BilahReplay() {
  const r = useReplay();
  if (!r.ada) return null;
  return (
    <div className="replay" role="group" aria-label={tx("replay.kendali")}>
      <button type="button" onClick={() => mainkan(!r.main)} aria-label={r.main ? tx("replay.jeda") : tx("replay.putar")}><svg viewBox="0 0 20 20" width="18" height="18" fill="currentColor" aria-hidden="true"><path d={r.main ? "M5 4h3.5v12H5zM11.5 4H15v12h-3.5z" : "M6 3.5v13l11-6.5z"} /></svg></button>
      <button type="button" onClick={() => aturLaju({ 1: 2, 2: 4, 4: 8, 8: 1 }[r.laju] ?? 1)} aria-label={tx("replay.laju", { n: r.laju })}>{r.laju}×</button>
      <button type="button" onClick={() => keKejadian(-1)} aria-label={tx("replay.sebelum")}>‹</button>
      <div className="replay-garis"><input type="range" min={0} max={Math.round(r.durasi)} step={1} value={Math.round(r.t)} onChange={(e) => lompat(+e.target.value)} aria-label={tx("replay.waktu")} aria-valuetext={jam(r.t)} style={css({ "--v": `${(r.t / Math.max(1, r.durasi)) * 100}%` })} />{r.tanda.map((x, i) => <i key={i} data-genting={x.tingkat === "genting" || undefined} style={css({ left: `${(x.t / r.durasi) * 100}%` })} title={tx("replay.tanda", { jam: jam(x.t), judul: x.judul })} />)}</div>
      <button type="button" onClick={() => keKejadian(1)} aria-label={tx("replay.berikut")}>›</button>
      <span>{jam(r.t)} / {jam(r.durasi)}</span>
    </div>
  );
}
