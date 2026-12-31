/** Jawaban layar atas tekanan tombol, dan tanda keadaan yang tidak biasa.
 *  Stream deck hanya mengirim pintasan dan tidak menampilkan apa pun, jadi layar inilah yang memberi tahu bahwa tekanannya sampai, atau mengapa tidak berpengaruh. */
import { useEffect, useSyncExternalStore } from "react";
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

/** Yang terkunci, bisu, atau dimatikan selalu terbaca, beserta cara melepasnya. */
export function TandaKeadaan({ tulis }: { tulis: boolean }) {
  const S = useSetelan(), bisu = pakai((k) => k.bisu), tenang = pakai((k) => !!k.langsung?.voice?.tenang);
  const isi: { id: string; teks: string; lepas: string; kerja?: () => void }[] = [];
  if (bisu) isi.push({ id: "bisu", teks: tx("tanda.bisu"), lepas: tx("tanda.bisu_lepas"), kerja: tulis ? () => kirimBisu(false) : undefined });
  if (S.kunci) isi.push({ id: "susunan", teks: tx("tanda.susunan", { nama: td("aksi", `susunan-${S.kunci}`, "label") }), lepas: tx("tanda.lepas"), kerja: () => ubah({ kunci: null }) });
  if (S.panggung !== "otomatis") isi.push({ id: "panggung", teks: tx("tanda.panggung", { nama: td("aksi", `panggung-${S.panggung}`, "label") }), lepas: tx("tanda.lepas"), kerja: () => ubah({ panggung: "otomatis" }) });
  if (S.cerewet === "diam") isi.push({ id: "obrolan", teks: tx("tanda.obrolan"), lepas: tx("tanda.obrolan_lepas"), kerja: () => ubah({ cerewet: "ramai" }) });
  if (tenang) isi.push({ id: "tenang", teks: tx("tanda.tenang"), lepas: tx("tanda.tenang_lepas") });
  if (!isi.length) return null;
  return <ul className="tanda" aria-label={tx("tanda.aria")}>{isi.map((x) => <li key={x.id} data-tanda={x.id}><span>{x.teks}</span>{x.kerja ? <button type="button" onClick={x.kerja}>{x.lepas}</button> : x.id === "tenang" && <small>{x.lepas}</small>}</li>)}</ul>;
}
export const bisuKini = () => baca().bisu;
