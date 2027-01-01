/** Yang disiapkan sekali setelah memasang: telemetri di gamenya, tombol radio di setir, pengenal ucapan, dan siapa pembuatnya. */
import { useEffect, useState } from "react";
import { bilangan, tp, tx, type Teks } from "../bahasa";
import { Kaya } from "../bahasa/Tulisan";
import { BISA } from "../sumber/mulai";

interface Pengenal { keadaan: "ada" | "belum" | "unduh" | "gagal"; sudah: number; ukuran: number; sebab: Teks | null }
interface Isi { versi: string; terpasang: boolean; pengenal: Pengenal | null; tautan?: { dukung?: string; toko?: string } }
const desktop = (window as unknown as { pitwallDesktop?: { bukaLisensi?: () => Promise<void> } }).pitwallDesktop;
const mb = (b: number) => bilangan(Math.round(b / 1e6));
const minta = async <T,>(jalur = "", cara = "GET"): Promise<{ ok: boolean; x: T & { pesan?: Teks } } | null> => { try { const r = await fetch(`/pitwall/pemasangan${jalur}`, { method: cara }); return { ok: r.ok, x: await r.json() }; } catch { return null; } };
function usePemasangan(): [Isi | null, (x: Isi) => void] {
  const [k, setK] = useState<Isi | null>(null), jalan = k?.pengenal?.keadaan === "unduh";
  useEffect(() => { if (!BISA.server) return; const baca = () => void minta<Isi>().then((r) => { if (r?.ok) setK(r.x); }); baca(); if (!jalan) return; const id = setInterval(baca, 700); return () => clearInterval(id); }, [jalan]);
  return [k, setK];
}

/** Persis urutan di layar gamenya. Nilainya sama dengan bawaan PitCall. */
export function CaraTelemetri() {
  return <ol className="cara-game"><li><Kaya x={tx("pasang.game1")} /></li><li><Kaya x={tx("pasang.game2")} /></li><li><Kaya x={tx("pasang.game3")} /></li></ol>;
}

/** Tanpa Gemini, pertanyaan lewat radio dikenali di laptop. Modelnya terlalu besar untuk ikut installer, jadi diunduh sekali atas permintaan. */
export function PengenalUcapan() {
  const [k, setK] = usePemasangan(), [diam, setDiam] = useState(false), p = k?.pengenal; if (!p) return null;
  const kerja = (cara: string) => void minta<Isi>("/pengenal", cara).then((r) => { setDiam(!r?.ok); if (r?.ok) setK(r.x); });
  return (
    <div className="pengenal">
      <p>{p.keadaan === "ada" ? tx("pasang.ucapan_ada") : tx("pasang.ucapan", { mb: mb(p.ukuran) })}</p>
      {p.keadaan === "unduh" ? <><progress max={p.ukuran} value={p.sudah} aria-label={tx("pasang.ucapan_judul")} /><p role="status">{tx("pasang.mengunduh", { sudah: mb(p.sudah), mb: mb(p.ukuran) })} <button type="button" className="taut" onClick={() => kerja("DELETE")}>{tx("kunci.batal")}</button></p></>
        : p.keadaan !== "ada" && BISA.tulis && <button type="button" onClick={() => kerja("POST")}>{p.keadaan === "gagal" ? tx("pasang.ulang") : tx("pasang.unduh")}</button>}
      {p.keadaan === "gagal" && p.sebab && <p role="alert" data-nada="buruk">{tp(p.sebab)}</p>}
      {diam && <p role="alert" data-nada="buruk">{tx("pasang.diam")}</p>}
    </div>
  );
}

/** Nomor tombol tidak tertulis di setirnya, jadi pemakai cukup menekannya. */
export function TombolSetir({ hidup }: { hidup: boolean }) {
  const [cari, setCari] = useState(false), [kabar, setKabar] = useState<{ teks: Teks; baik?: boolean } | null>(null);
  const mulai = async () => {
    setCari(true); setKabar(null);
    const r = await minta<{ nama: string | null; tombol: number | null; perangkat: string[] }>("/setir", "POST"), x = r?.x; setCari(false);
    setKabar(!r?.ok || !x ? { teks: x?.pesan ?? tx("pasang.diam") } : x.nama !== null ? { teks: tx("pasang.setir_dapat", { n: (x.tombol ?? 0) + 1, nama: x.nama }), baik: true } : { teks: x.perangkat.length ? tx("pasang.setir_diam", { nama: x.perangkat.join(", ") }) : tx("pasang.setir_kosong") });
  };
  return (
    <div className="tombol-setir">
      <p>{tx("pasang.setir")}</p>
      <button type="button" disabled={cari || !hidup || !BISA.tulis} onClick={() => void mulai()}>{cari ? tx("pasang.setir_tekan") : tx("pasang.setir_cari")}</button>
      {!hidup && <p className="q-kecil">{tx("galat.telemetri_mati")}</p>}
      {kabar && <p role="status" data-nada={kabar.baik ? "baik" : "buruk"}>{tp(kabar.teks)}</p>}
    </div>
  );
}

const LUAR = (href: string) => ({ a: (isi: string) => <a href={href} target="_blank" rel="noreferrer">{isi}</a> });
const Cangkir = () => <svg viewBox="0 0 30 34" width="22" height="25" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M3 15h19v9a7 7 0 0 1-7 7h-5a7 7 0 0 1-7-7zM22 18h2.5a4 4 0 0 1 0 8H22M9 3.5c-2 2.3 2 3.7 0 6M16 3.5c-2 2.3 2 3.7 0 6" /></svg>;
/** Pintu kedua di menu pojok. Menu itu tertutup saat balapan, jadi tidak pernah muncul di layar balapannya. */
export function DukungMenu() {
  const [k] = usePemasangan(); return k?.tautan?.dukung ? <a className="dukung-menu" href={k.tautan.dukung} target="_blank" rel="noreferrer"><Cangkir />{tx("pasang.dukung")}</a> : null;
}
export function Tentang() {
  const [k] = usePemasangan();
  return (
    <div className="tentang">
      <p className="tentang-nama"><b>PitCall</b> {k?.versi} {tx("pasang.oleh")}</p>
      {k?.tautan?.dukung && <><a className="tombol-dukung" href={k.tautan.dukung} target="_blank" rel="noreferrer"><Cangkir />{tx("pasang.traktir")}</a><p className="q-kecil">{tx("pasang.tetap_gratis")}</p></>}
      <p>{tx("pasang.tak_resmi")}</p>
      <p><Kaya x={tx("pasang.mobil3d")} el={LUAR("https://creativecommons.org/licenses/by/4.0/")} /></p>
      {desktop?.bukaLisensi && k?.terpasang && <button type="button" className="taut" onClick={() => void desktop.bukaLisensi?.()}>{tx("pasang.lisensi")}</button>}
    </div>
  );
}
