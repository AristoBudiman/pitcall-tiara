/** Key Gemini milik pemakai: pasang, coba, ganti, hapus, dan batas harian. Key hanya lewat satu permintaan ke server di laptop ini;
 *  halaman tidak menyimpannya, dan sesudahnya hanya tahu "terpasang" beserta empat huruf terakhir. */
import { useEffect, useState, type FormEvent } from "react";
import { td, tp, tx, type Teks } from "../bahasa";
import { Kaya } from "../bahasa/Tulisan";
import { BISA } from "../sumber/mulai";

interface Kunci { terpasang: boolean; asal?: "aplikasi" | "env" | null; ekor?: string; hari_ini: number; batas: number; bisa_simpan: boolean }
const BUAT = "https://aistudio.google.com/apikey", KETENTUAN = "https://ai.google.dev/gemini-api/terms";
const tautan = (href: string) => ({ a: (isi: string) => <a href={href} target="_blank" rel="noreferrer">{isi}</a> });
const minta = async (jalur: string, cara: string, isi?: object): Promise<{ ok: boolean; x: Kunci & { hasil?: string; pesan?: Teks } } | null> => {
  try { const r = await fetch(`/pitwall/kunci${jalur}`, { method: cara, ...(isi ? { headers: { "content-type": "application/json" }, body: JSON.stringify(isi) } : {}) }); return { ok: r.ok, x: await r.json() }; } catch { return null; }
};

export function KunciAI({ ringkas }: { ringkas?: boolean }) {
  const [k, setK] = useState<Kunci | null>(null), [buka, setBuka] = useState(false), [yakin, setYakin] = useState(false), [sibuk, setSibuk] = useState(false), [kabar, setKabar] = useState<{ teks: Teks; baik?: boolean } | null>(null), [batas, setBatas] = useState("");
  useEffect(() => { if (BISA.server) void minta("", "GET").then((r) => { if (r?.ok) { setK(r.x); setBatas(String(r.x.batas)); } }); }, []);
  if (!BISA.server || !k) return ringkas ? null : <><p>{tx("kunci.tanpa")}</p></>;
  const kerja = async (f: () => Promise<void>) => { setSibuk(true); setKabar(null); setYakin(false); await f(); setSibuk(false); };
  const coba = async () => { const r = await minta("/coba", "POST", {}), h = r?.x.hasil; setKabar(h ? { teks: td("kunci.hasil", h), baik: h === "berhasil" } : { teks: r?.x.pesan ?? tx("kunci.diam") }); };
  const pasang = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault(); const f = e.currentTarget, isian = f.elements.namedItem("key") as HTMLInputElement, key = isian.value;
    void kerja(async () => { const r = await minta("", "POST", { key }); if (!r?.ok) return setKabar({ teks: r?.x.pesan ?? tx("kunci.diam") }); isian.value = ""; setK(r.x); setBuka(false); await coba(); });
  };
  const hapus = () => kerja(async () => { const r = await minta("", "DELETE"); if (r?.ok) setK(r.x); else setKabar({ teks: r?.x.pesan ?? tx("kunci.diam") }); });
  const simpanBatas = () => { const n = Math.round(Number(batas)); if (!Number.isFinite(n) || batas.trim() === "" || n === k.batas) return setBatas(String(k.batas)); void kerja(async () => { const r = await minta("/batas", "POST", { batas: n }); if (r?.ok) { setK(r.x); setBatas(String(r.x.batas)); } else setKabar({ teks: r?.x.pesan ?? tx("kunci.diam") }); }); };
  const milik = k.asal === "aplikasi", isian = buka || !k.terpasang;
  return (
    <div className="kunci-ai">
      {!ringkas && <><p>{tx("kunci.tanpa")}</p><p>{tx("kunci.tambah")}</p></>}
      <p className="kunci-status" role="status">{milik ? <Kaya x={tx("kunci.terpasang", { ekor: k.ekor || "····" })} /> : k.terpasang ? tx("kunci.terpasang_env") : tx("kunci.belum")}</p>
      {!BISA.tulis ? <p>{tx("kunci.belum_hp")}</p> : <>
        {isian && k.bisa_simpan && <>
          <p><Kaya x={tx("kunci.buat")} el={tautan(BUAT)} /></p>
          <form onSubmit={pasang} autoComplete="off"><label><span>{tx("kunci.isian")}</span> <input name="key" type="password" autoComplete="off" spellCheck={false} placeholder={tx("kunci.tempel")} disabled={sibuk} required /></label><button type="submit" disabled={sibuk}>{tx("kunci.pasang")}</button>{buka && <button type="button" onClick={() => setBuka(false)}>{tx("kunci.batal")}</button>}</form>
          <p className="q-kecil">{tx("kunci.simpan_di")} <Kaya x={tx("kunci.data")} el={tautan(KETENTUAN)} /></p>
        </>}
        {k.terpasang && <div className="deret"><button type="button" disabled={sibuk} onClick={() => void kerja(coba)}>{tx("kunci.coba")}</button>{!buka && <button type="button" disabled={sibuk} onClick={() => { setBuka(true); setKabar(null); }}>{milik ? tx("kunci.ganti") : tx("kunci.pasang")}</button>}{milik && (yakin ? <button type="button" data-nada="buruk" disabled={sibuk} onClick={() => void hapus()}>{tx("kunci.hapus_yakin")}</button> : <button type="button" disabled={sibuk} onClick={() => setYakin(true)}>{tx("kunci.hapus")}</button>)}</div>}
        {sibuk ? <p role="status">{tx("kunci.mencoba")}</p> : kabar && <p role="alert" data-nada={kabar.baik ? "baik" : "buruk"}>{tp(kabar.teks)}</p>}
        {!ringkas && k.terpasang && <p>{tx("kunci.pakai", { n: k.hari_ini, batas: k.batas })} <label className="kunci-batas"><span>{tx("kunci.batas")}</span> <input type="number" min={0} max={5000} value={batas} disabled={sibuk} onChange={(e) => setBatas(e.target.value)} onBlur={simpanBatas} onKeyDown={(e) => { if (e.key === "Enter") e.currentTarget.blur(); }} /></label> {tx("kunci.batas_isi")}</p>}
        {!ringkas && <p className="q-kecil">{tx("kunci.langganan")}</p>}
      </>}
    </div>
  );
}
