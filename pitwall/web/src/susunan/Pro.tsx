/** PitCall Pro: penjelasan singkat, memasang lisensi, memilih suasana garasi, dan tempat tren serta laporan. Modulnya dimuat dari server hanya bila lisensinya terpasang. */
import { useEffect, useRef, useState, useSyncExternalStore } from "react";
import { tp, tx, useBahasa, type Teks } from "../bahasa";
import { Kaya } from "../bahasa/Tulisan";
import { pakaiSuasana, sediakanSuasana, useSuasanaTersedia, type Suasana } from "../kantor/suasana";
import { BISA } from "../sumber/mulai";
import { pakai } from "../sumber/toko";
import { setelan, ubah, useSetelan } from "./setelan";

interface Status { ada: boolean; aktif: boolean; edisi: number | null }
interface Modul { suasana(bahasa: string): Suasana[]; pasang(el: HTMLElement, p: { bahasa: string; ambil: (nama: string, kueri: Record<string, string>) => Promise<unknown> }): () => void }
let status: Status | null = null, modul: Promise<Modul> | null = null, toko = ""; const L = new Set<() => void>();
const pakaiStatus = (s: Status | null) => { status = s; if (!s?.aktif) { modul = null; sediakanSuasana([], ""); } L.forEach((f) => f()); };
const useStatus = () => useSyncExternalStore((f) => { L.add(f); return () => { L.delete(f); }; }, () => status);
const muat = () => (modul ??= import(/* @vite-ignore */ new URL("/pitwall/pro/modul.js", location.href).href) as Promise<Modul>);
const siapkanSuasana = (bahasa: string) => { if (status?.aktif) void muat().then((m) => sediakanSuasana(m.suasana(bahasa), setelan().suasana)).catch(() => { modul = null; }); };
const ambil = async (nama: string, kueri: Record<string, string>) => { const r = await fetch(`/pitwall/pro/data/${nama}?${new URLSearchParams(kueri)}`); if (!r.ok) throw new Error(String(r.status)); return r.json(); };

/** Dipasang sekali di akar: membaca status lisensi, lalu menerapkan suasana yang tersimpan. */
export function PemuatPro() {
  const b = useBahasa().layar, s = useStatus(), sambung = pakai((k) => k.sambung);   // baru diketahui ada server sesudah tersambung
  useEffect(() => { if (BISA.server && !status) void Promise.all([fetch("/pitwall/pro"), fetch("/pitwall/pemasangan")]).then(async ([r, p]) => { toko = p.ok ? ((await p.json()) as { tautan?: { toko?: string } }).tautan?.toko ?? "" : ""; if (r.ok) pakaiStatus(await r.json() as Status); }).catch(() => {}); }, [sambung]);
  useEffect(() => siapkanSuasana(b), [b, s?.aktif]);
  return null;
}

export const useAdaPro = () => !!useStatus()?.ada;
export function AturPro() {
  const s = useStatus(), S = useSetelan(), daftar = useSuasanaTersedia(), [kode, setKode] = useState(""), [kabar, setKabar] = useState<Teks | null>(null); if (!s?.ada) return null;
  const kirim = async (cara: "POST" | "DELETE", k?: string) => { setKabar(null); try { const r = await fetch("/pitwall/pro", { method: cara, ...(k === undefined ? {} : { headers: { "content-type": "application/json" }, body: JSON.stringify({ kode: k }) }) }), x = await r.json() as Status & { pesan?: Teks }; if (r.ok) { setKode(""); pakaiStatus(x); } else setKabar(x.pesan ?? tx("pasang.diam")); } catch { setKabar(tx("pasang.diam")); } };
  const suasana = (id: string) => { ubah({ suasana: id }); pakaiSuasana(id); };
  if (s.aktif) return (
    <div className="pro-atur">
      <p>{tx("pro.aktif")}</p>
      {!!daftar.length && <div className="deret" role="group" aria-label={tx("pro.suasana")}>{[{ id: "", nama: tx("pro.senja") }, ...daftar].map((x) => <button key={x.id} type="button" aria-pressed={S.suasana === x.id} onClick={() => suasana(x.id)}>{x.nama}</button>)}</div>}
      {BISA.tulis && <button type="button" className="taut" onClick={() => void kirim("DELETE")}>{tx("pro.lepas")}</button>}
    </div>
  );
  return (
    <div className="pro-atur">
      <p>{tx("pro.buka")}</p>
      <ul className="p-butir"><li><Kaya x={tx("pro.isi_tren")} /></li><li><Kaya x={tx("pro.isi_laporan")} /></li><li><Kaya x={tx("pro.isi_suasana")} /></li></ul>
      {toko && <p><a className="tombol-toko" href={toko} target="_blank" rel="noreferrer">{tx("pro.toko")}</a></p>}
      {BISA.tulis && <><p>{tx("pro.punya")}</p><div className="p-tanya"><label className="pro-berkas">{tx("pro.berkas")}<input type="file" accept=".lisensi,text/plain" onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ""; if (f) void f.text().then((t) => kirim("POST", t.slice(0, 4000))); }} /></label><input value={kode} maxLength={4000} placeholder={tx("pro.kode")} aria-label={tx("pro.kode")} onChange={(e) => setKode(e.target.value)} /><button type="button" disabled={!kode.trim()} onClick={() => void kirim("POST", kode)}>{tx("pro.pakai")}</button></div></>}
      {kabar && <p role="alert" data-nada="buruk">{tp(kabar)}</p>}
    </div>
  );
}

/** Di panel Analisis. Tanpa lisensi cukup satu kalimat, tanpa menutupi apa pun. */
export function TrenPro({ buka }: { buka: () => void }) {
  const s = useStatus(), b = useBahasa().layar, el = useRef<HTMLDivElement>(null), [gagal, setGagal] = useState(false), aktif = !!s?.aktif;
  useEffect(() => { if (!aktif || !el.current) return; let lepas: (() => void) | null = null, hidup = true; muat().then((m) => { if (hidup && el.current) lepas = m.pasang(el.current, { bahasa: b, ambil }); }, () => { modul = null; if (hidup) setGagal(true); }); return () => { hidup = false; lepas?.(); }; }, [aktif, b]);
  if (!s?.ada) return null;
  return aktif ? <><div ref={el} />{gagal && <p>{tx("pasang.diam")}</p>}</> : <p className="p-tautan">{tx("pro.di_analisis")} <button type="button" onClick={buka}>{tx("pro.kenali")}</button></p>;
}
