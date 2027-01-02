/** Jawaban layar atas tekanan tombol, dan tanda keadaan yang tidak biasa.
 *  Stream deck hanya mengirim pintasan dan tidak menampilkan apa pun, jadi layar inilah yang memberi tahu bahwa tekanannya sampai, atau mengapa tidak berpengaruh. */
import { useEffect, useState, useSyncExternalStore } from "react";
import { td, tx } from "../bahasa";
import { baca, pakai } from "../sumber/toko";
import { ubah, useSetelan } from "../susunan/setelan";

interface Kabar { no: number; teks: string; kosong: boolean }
let kini: Kabar | null = null, no = 0; const L = new Set<() => void>();
/** kosong: tekanannya sampai tetapi tidak mengubah apa pun. */
export function kabarkan(teks: string, kosong = false) { kini = { no: ++no, teks, kosong }; L.forEach((f) => f()); }
export const kabarTerakhir = () => kini;
const dengar = (f: () => void) => { L.add(f); return () => { L.delete(f); }; };

export function JawabanTombol() {
  const k = useSyncExternalStore(dengar, kabarTerakhir, kabarTerakhir);
  useEffect(() => { if (!k) return; const id = setTimeout(() => { if (kini === k) { kini = null; L.forEach((f) => f()); } }, 1900); return () => clearTimeout(id); }, [k]);
  return <div className="jawab-tombol" role="status" aria-live="polite">{k && <p key={k.no} data-kosong={k.kosong || undefined}>{k.teks}</p>}</div>;
}

export function kirimBisu(bisu: boolean) {
  isikanBisu(bisu);
  void fetch("/pitwall/bisu", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ bisu }) }).catch(() => {});
}
let isikanBisu: (b: boolean) => void = () => {};
export const pasangBisu = (f: (b: boolean) => void) => { isikanBisu = f; };

/** Kru yang diam karena Windows belum punya suaranya. Sekali ditutup, tandanya tidak muncul lagi sampai suaranya pernah ada; keterangannya tetap di Pengaturan. */
const NANTI = "pitcall.suara-nanti";
const sudahNanti = () => { try { return localStorage.getItem(NANTI) === "1"; } catch { return false; } };
const simpanNanti = (x: boolean) => { try { if (x) localStorage.setItem(NANTI, "1"); else localStorage.removeItem(NANTI); } catch { /* tanpa penyimpanan, tandanya hanya ditutup untuk kali ini */ } };
export async function bukaSuaraWindows(): Promise<boolean> {
  const r = await fetch("/pitwall/pemasangan/suara/buka", { method: "POST" }).catch(() => null);
  if (!r?.ok) kabarkan(tx("galat.speech_gagal"), true);
  return !!r?.ok;
}

/** Yang terkunci, bisu, atau dimatikan selalu terbaca, beserta cara melepasnya. */
export function TandaKeadaan({ tulis }: { tulis: boolean }) {
  const S = useSetelan(), bisu = pakai((k) => k.bisu), tenang = pakai((k) => !!k.langsung?.voice?.tenang), kosong = pakai((k) => k.langsung?.voice?.tts_status?.suara_kosong), [nanti, setNanti] = useState(sudahNanti);
  useEffect(() => { if (kosong === false) { simpanNanti(false); setNanti(false); } }, [kosong]);
  const isi: { id: string; teks: string; lepas: string; kerja?: () => void; tutup?: () => void }[] = [];
  if (bisu) isi.push({ id: "bisu", teks: tx("tanda.bisu"), lepas: tx("tanda.bisu_lepas"), kerja: tulis ? () => kirimBisu(false) : undefined });
  if (kosong && !bisu && !nanti && tulis) isi.push({ id: "suara", teks: tx("tanda.suara"), lepas: tx("tanda.suara_buka"), kerja: () => void bukaSuaraWindows(), tutup: () => { simpanNanti(true); setNanti(true); } });
  if (S.kunci) isi.push({ id: "susunan", teks: tx("tanda.susunan", { nama: td("aksi", `susunan-${S.kunci}`, "label") }), lepas: tx("tanda.lepas"), kerja: () => ubah({ kunci: null }) });
  if (S.panggung !== "otomatis") isi.push({ id: "panggung", teks: tx("tanda.panggung", { nama: td("aksi", `panggung-${S.panggung}`, "label") }), lepas: tx("tanda.lepas"), kerja: () => ubah({ panggung: "otomatis" }) });
  if (S.cerewet === "diam") isi.push({ id: "obrolan", teks: tx("tanda.obrolan"), lepas: tx("tanda.obrolan_lepas"), kerja: () => ubah({ cerewet: "ramai" }) });
  if (tenang) isi.push({ id: "tenang", teks: tx("tanda.tenang"), lepas: tx("tanda.tenang_lepas") });
  if (!isi.length) return null;
  return <ul className="tanda" aria-label={tx("tanda.aria")}>{isi.map((x) => <li key={x.id} data-tanda={x.id}><span>{x.teks}</span>{x.kerja ? <button type="button" onClick={x.kerja}>{x.lepas}</button> : x.id === "tenang" && <small>{x.lepas}</small>}{x.tutup && <button type="button" onClick={x.tutup}>{tx("tanda.suara_nanti")}</button>}</li>)}</ul>;
}
export const bisuKini = () => baca().bisu;
