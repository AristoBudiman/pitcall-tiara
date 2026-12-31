/** Santai: satu kalimat tentang keadaan sekarang, langsung di atas lantai garasi. Tanpa legenda, karena kru dan fiturnya sudah ada di rel. */
import { Kaya, TandaBahasa } from "../bahasa/Tulisan";
import { tx } from "../bahasa";
import { Bernama } from "../bagian/Tajuk";
import { keServer } from "../sumber/mulai";
import { dangkal, pakai } from "../sumber/toko";
import { useSesi, type Buka } from "./alat/umum";
import { sumberKini, ucapanKini } from "./kini";
import { gapKini, tulisGap } from "./serempak";

const desktop = (window as unknown as { pitwallDesktop?: { nyalakanTelemetri: () => Promise<unknown>; bukaLog: () => Promise<void> } }).pitwallDesktop;
export function Pita({ buka, santai, cobaSantai }: { buka: Buka; santai: boolean; cobaSantai: (v: boolean) => void }) {
  const { session: s, player: p, cars } = useSesi(), S = pakai(sumberKini, dangkal), mode = pakai((k) => k.mode), r = pakai(ucapanKini, (a, b) => a === b || (!!a && !!b && dangkal(a, b))), depan = cars[cars.findIndex((c) => c.is_player) - 1], gap = pakai((k) => gapKini(k, "depan"));
  if (s && p) return (
    <footer className="pita">
      <button type="button" className="pita-judul" onClick={(e) => buka("klasemen", e.currentTarget)}>{s.track_name}<Kaya x={s.total_laps ? tx("pita.trek_lap", { lap: p.lap_num, n: s.total_laps }) : tx("pita.trek_ke", { lap: p.lap_num })} /></button>
      <p><Kaya x={tx("pita.posisi", { p: p.position, kode: depan?.driver_short, gap: gap === null ? "–" : tulisGap(gap) })} el={{ p: (x) => <b className="pita-pos">{x}</b>, k: (x) => <b><Bernama teks={x} /></b> }} /> {p.best_lap_ms ? <><Kaya x={tx("pita.terbaik", { ms: p.best_lap_ms })} /> </> : ""}{r && <>{tx("pita.ucapan", { teks: r.teks })} <TandaBahasa x={r.teks} bahasa={r.bahasa} /> </>}{santai && <button type="button" className="taut" onClick={() => cobaSantai(false)}>{tx("pita.kerja")}</button>}</p>
    </footer>);
  return (
    <footer className="pita" data-t={S.tingkat}>
      <h1 className="pita-judul">{S.judul}</h1>
      <p>{S.rinci} {S.tingkat === 2 && desktop && mode === "live" && <><button type="button" className="taut" onClick={() => void desktop.nyalakanTelemetri()}>{tx("pita.nyalakan")}</button> <button type="button" className="taut" onClick={() => void desktop.bukaLog()}>{tx("laptop.log")}</button> </>}{mode === "live" && <button type="button" className="taut" onClick={() => void keServer("simulasi")}>{tx("pita.simulasi")}</button>}</p>
    </footer>);
}
