/** Panel Analisis Lap. Grafiknya langsung tampak, di mode apa pun: lap dari laptop, dari sesi atau replay yang berjalan, atau contoh fiktif. */
import { tanggal, tx, useBahasa, type Kunci } from "../bahasa";
import { MiniSectorTrackMap } from "@lama/components/MiniSectorTrackMap";
import type { LapCompareResponse, LapSummary, SessionSummary } from "@lama/types/telemetry";
import { formatSectorTime } from "@lama/utils/format";
import { useCallback, useEffect, useMemo, useRef, useState, useSyncExternalStore } from "react";
import { MINI } from "../lintasan/Trek3D";
import type { IsiProps } from "../panel/daftar";
import { lapContoh } from "../sumber/replay";
import { baca, pakai } from "../sumber/toko";
import { waktuLap } from "../susunan/alat/umum";
import { bandingkan, ceritaLap, ruasLap, type Ruas } from "./banding";
import { GrafikLap } from "./GrafikLap";
import { dengarLap, lapRekaman, sudutDari, versiLap, type LapRekam, type Sudut } from "./rekam";

/** Permintaan membuka grafik tepat di satu tempat, misalnya dari kabar lap selesai. */
export const FOKUS = { meter: null as number | null, lap: null as number | null, no: 0 };
const dengarFokus = new Set<() => void>();
export function fokuskan(meter: number | null, lap: number | null) { FOKUS.meter = meter; FOKUS.lap = lap; FOKUS.no++; dengarFokus.forEach((f) => f()); }

interface Pilihan { id: number; lap: number; ms: number; sah: boolean; pit: boolean; separuh?: boolean }
interface Grup { kunci: string; nama: string; fiktif: boolean; isi: Pilihan[]; trek: number }
const RAKIT: Record<string, [Kunci, boolean]> = { sesi: ["lap.sesi", false], simulasi: ["lap.simulasi", true], replay: ["lap.replay", false], contoh: ["lap.contoh", true] };

export function AnalisisLap({ penuh }: IsiProps) {
  const v = useSyncExternalStore(dengarLap, versiLap, versiLap), fokus = useSyncExternalStore((f) => { dengarFokus.add(f); return () => { dengarFokus.delete(f); }; }, () => FOKUS.no), judulReplay = pakai((k) => k.langsung?.session.track_name ?? "");
  const bhs = useBahasa(), [db, setDb] = useState<Grup[]>([]), [contoh, setContoh] = useState<LapRekam[]>([]), [muat, setMuat] = useState(0), [grup, setGrup] = useState<string | null>(null), [a, setA] = useState<number | null>(null), [b, setB] = useState<number | null>(null), [mini, setMini] = useState(75);
  const [data, setData] = useState<LapCompareResponse | null>(null), [sudut, setSudut] = useState<Sudut[]>([]), [galat, setGalat] = useState<string | null>(null), [rentang, setRentang] = useState<[number, number] | null>(null), terakhir = useRef(0);
  const rekaman = useMemo(() => lapRekaman(), [v]); // eslint-disable-line react-hooks/exhaustive-deps
  // lap yang tersimpan di laptop; di situs statis alamat ini tidak ada dan bagiannya dilewati
  useEffect(() => {
    let jalan = true;
    const j = (u: string) => fetch(u).then((r) => (r.ok && /json/.test(r.headers.get("content-type") ?? "") ? r.json() : Promise.reject(new Error("tidak ada"))));
    void Promise.all([j("/api/sessions?limit=50"), j("/api/laps?with_trace=true")]).then(([s, l]) => { if (!jalan) return; const S = s as SessionSummary[], P = l as LapSummary[]; setDb(S.map((x) => ({ kunci: `db-${x.session_uid}`, nama: tx("lap.milik", { trek: x.track_id, tanggal: tanggal((x as unknown as { started_at: string }).started_at, { day: "numeric", month: "short" }) }), fiktif: false, trek: x.track_id, isi: P.filter((q) => q.session_uid === x.session_uid).map((q) => ({ id: q.id, lap: q.lap_number, ms: q.lap_time_ms, sah: q.is_valid === 1, pit: !!q.is_pit_lap, separuh: (q as { trace_complete?: boolean }).trace_complete === false })) })).filter((x) => x.isi.length > 1)); }).catch(() => { if (jalan) setDb([]); });
    return () => { jalan = false; };
  }, [muat, v, bhs]);
  useEffect(() => { if (rekaman.length < 2) void lapContoh().then(setContoh); }, [rekaman.length]);
  const grupnya = useMemo<Grup[]>(() => {
    const m = (l: LapRekam[], k: string): Grup[] => (l.length > 1 ? [{ kunci: k, nama: k === "replay" ? tx("lap.replay_nama", { nama: judulReplay || tx("lap.rekaman") }) : tx(RAKIT[k][0]), fiktif: RAKIT[k][1] || (k === "replay" && judulReplay === "Teluk Kencana"), trek: -1, isi: l.map((x) => ({ id: x.id, lap: x.lap, ms: x.ms, sah: x.sah, pit: x.pit })) }] : []);
    return [...m(rekaman, rekaman[0]?.asal ?? "sesi"), ...db, ...(rekaman.length < 2 ? m(contoh, "contoh") : [])];
  }, [rekaman, db, contoh, judulReplay, bhs]); // eslint-disable-line react-hooks/exhaustive-deps
  const G = grupnya.find((x) => x.kunci === grup) ?? grupnya[0], bersih = (x: Pilihan[]) => { const y = x.filter((q) => q.sah && !q.pit && !q.separuh && q.ms > 0); return y.length ? y : x; };
  const terbaik = useCallback((x: Pilihan[]) => bersih(x).reduce((p, q) => (q.ms < p.ms ? q : p)), []);
  const terbaikLawanTerakhir = useCallback((g: Grup) => { const t = terbaik(g.isi), n = [...g.isi].reverse().find((q) => q.id !== t.id && !q.pit && !q.separuh) ?? g.isi[g.isi.length - 1]; setA(t.id); setB(n.id); setRentang(null); }, [terbaik]);
  // pilihan awal: lap terbaik lawan lap terakhir sebelum saat ini
  useEffect(() => {
    if (!G) return;
    if (G.isi.some((x) => x.id === a) && G.isi.some((x) => x.id === b)) return;
    const kini = G.kunci === "replay" ? baca().langsung?.player.lap_num ?? 99 : 99, lewat = G.isi.filter((x) => x.lap < kini), P = lewat.length > 1 ? lewat : G.isi, t = terbaik(P), n = [...P].reverse().find((q) => q.id !== t.id && !q.pit && !q.separuh) ?? P[P.length - 1];
    setA(t.id); setB(n.id); setRentang(null);
  }, [G, a, b, terbaik]);
  // dibuka dari kabar lap selesai: lap itu lawan yang terbaik, langsung di tikungannya
  useEffect(() => {
    if (!fokus || terakhir.current === fokus || !G) return;
    const x = G.isi.find((q) => q.lap === FOKUS.lap), lewat = G.isi.filter((q) => FOKUS.lap === null || q.lap <= FOKUS.lap), t = lewat.length ? terbaik(lewat) : null;
    terakhir.current = fokus;
    if (x && t && t.id !== x.id) { setA(t.id); setB(x.id); }
    if (FOKUS.meter !== null) setRentang([Math.max(0, FOKUS.meter - 330), FOKUS.meter + 330]);
  }, [fokus, G, terbaik]);
  useEffect(() => {
    if (a === null || b === null) return;
    let jalan = true; setGalat(null);
    if (a < 0 && b < 0) { const S = [...rekaman, ...contoh], x = S.find((q) => q.id === a), y = S.find((q) => q.id === b); if (x && y) { setData(bandingkan(x, y, mini)); setSudut(y.sudut); } return; }
    void fetch(`/api/laps/compare?lap_a=${a}&lap_b=${b}&mini_sector_m=${mini}`).then((r) => { if (!r.ok) throw new Error(tx("lap.tak_bisa", { kode: r.status })); return r.json(); }).then((x: LapCompareResponse) => { if (jalan) setData(x); }).catch((e: Error) => { if (jalan) setGalat(e.message); });
    if (G && G.trek >= 0) void fetch(`/api/tracks/${G.trek}/corners`).then((r) => (r.ok ? r.json() : [])).then((c: { corner_number: number; name: string; brake_start_m: number; apex_m: number; exit_end_m: number }[]) => { if (jalan) setSudut(c.map((q) => ({ nama: q.name || `T${q.corner_number}`, mulai: q.brake_start_m, puncak: q.apex_m, akhir: q.exit_end_m }))); }).catch(() => { if (jalan) setSudut([]); });
    return () => { jalan = false; };
  }, [a, b, mini, rekaman, contoh, G]);
  useEffect(() => { if (!data) return; MINI.nilai = data.mini_sectors.map((x) => ({ dari: x.start_m, sampai: x.end_m, status: x.status })); MINI.versi++; }, [data]);
  const ruas = useMemo<Ruas[]>(() => (data ? ruasLap(data, sudut.length ? sudut : baca().langsung ? sudutDari(baca().langsung!) : []) : []), [data, sudut, bhs]); // eslint-disable-line react-hooks/exhaustive-deps
  if (!G) return <p className="p-kosong">{tx("lap.menyiapkan")}</p>;
  const total = data?.delta_s[data.delta_s.length - 1] ?? 0, D = data?.distances ?? [0, 1], R: [number, number] = rentang ? [Math.max(D[0], rentang[0]), Math.min(D[D.length - 1], rentang[1])] : [D[0], D[D.length - 1]];
  const opsi = (x: Pilihan) => <option key={x.id} value={x.id}>{tx("lap.opsi", { lap: x.lap, ms: x.ms, terbaik: x.id === terbaik(G.isi).id, batal: !x.sah, pit: x.pit, separuh: !!x.separuh })}</option>, terburuk = [...ruas].filter((r) => r.selisih > 0.03).sort((p, q) => q.selisih - p.selisih).slice(0, 4), untung = [...ruas].filter((r) => r.selisih < -0.03).sort((p, q) => p.selisih - q.selisih).slice(0, 3);
  const L = G.isi.find((x) => x.id === b);
  return (
    <div className="analisis" data-penuh={penuh || undefined}>
      <p className="a-cerita"><b>{L ? tx("lap.kepala", { lap: L.lap }) : ""}{ceritaLap(total, ruas)}</b>{G.fiktif && <em>{tx("lap.fiktif")}</em>}</p>
      <div className="a-ruas">{terburuk.map((r) => <button key={r.nama} type="button" data-arah="buruk" onClick={() => setRentang([r.dari - 60, r.sampai + 60])}>▲ {tx("lap.ruas_rugi", { nama: r.nama, s: Math.abs(r.selisih) })}</button>)}{untung.map((r) => <button key={r.nama} type="button" data-arah="baik" onClick={() => setRentang([r.dari - 60, r.sampai + 60])}>▼ {tx("lap.ruas_untung", { nama: r.nama, s: Math.abs(r.selisih) })}</button>)}</div>
      <div className="a-pilih">
        <label><span>{tx("lap.dari")}</span><select id="session-select" value={G.kunci} onChange={(e) => { setGrup(e.target.value); setA(null); setB(null); }}>{grupnya.map((x) => <option key={x.kunci} value={x.kunci}>{tx("lap.grup", { nama: x.nama, n: x.isi.length })}</option>)}</select></label>
        <label><span>{tx("lap.dengan")}</span><select id="lap-a-select" value={a ?? ""} onChange={(e) => setA(+e.target.value)}>{G.isi.map(opsi)}</select></label>
        <label data-pertama=""><span>{tx("lap.banding")}</span><select id="lap-b-select" value={b ?? ""} onChange={(e) => setB(+e.target.value)}>{G.isi.map(opsi)}</select></label>
        <button type="button" onClick={() => terbaikLawanTerakhir(G)}>{tx("lap.terbaik_terakhir")}</button>
        <button type="button" onClick={() => setRentang(null)} disabled={!rentang}>{tx("lap.seluruh")}</button>
        <button type="button" onClick={() => setMuat((x) => x + 1)}>{tx("umum.muat_ulang")}</button>
      </div>
      {galat && <p role="alert">{galat}</p>}
      {G.isi.some((x) => x.separuh && (x.id === a || x.id === b)) && <p className="p-kosong">{tx("lap.separuh")}</p>}
      {data && data.distances.length > 10 && <GrafikLap data={data} ruas={ruas} rentang={R} aturRentang={setRentang} />}
      {data && <section className="p-bagian a-bawah" data-judul={tx("lap.sektor")}>
        <header><h3>{tx("lap.sektor")}</h3><label>{tx("lap.panjang")} <select id="minisector-select" value={mini} onChange={(e) => setMini(+e.target.value)}><option value={50}>50 m</option><option value={75}>75 m</option><option value={100}>100 m</option></select></label></header>
        <div className="a-dua">
          <table className="t compare-summary-grid"><thead><tr><th>{tx("lap.lap")}</th><th>{tx("lap.waktu")}</th><th>{tx("lap.s1")}</th><th>{tx("lap.s2")}</th><th>{tx("lap.s3")}</th></tr></thead><tbody>{([["lap.acuan", data.lap_a], ["lap.dilihat", data.lap_b]] as const).map(([n, x]) => <tr key={n}><td>{tx("lap.baris", { nama: tx(n), lap: x.lap_number })}</td><td>{waktuLap(x.lap_time_ms)}</td>{[x.sector1_ms, x.sector2_ms, x.sector3_ms].map((s, i) => <td key={i}>{s ? formatSectorTime(s).replace(".", tx("bahasa.desimal")) : "–"}</td>)}</tr>)}</tbody></table>
          <div className="lama"><MiniSectorTrackMap miniSectors={data.mini_sectors} onSelectRange={(r) => setRentang([r[0] - 40, r[1] + 40])} /></div>
        </div>
      </section>}
    </div>
  );
}
