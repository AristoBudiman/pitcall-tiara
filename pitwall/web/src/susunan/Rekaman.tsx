/** Dua perekam yang dulu tertukar: replay garasi (kecil, untuk ditonton lagi) dan rekaman mentah (besar, untuk mencari sebab).
 *  Tidak ada yang dihapus sebelum pemakai memilih jumlahnya dan menyetujui berapa yang hilang sekarang. */
import { useEffect, useState } from "react";
import { bilangan, tx } from "../bahasa";
import { BISA } from "../sumber/mulai";

interface Satu { jumlah: number; ukuran: number; simpan: number; aktif?: boolean }
interface Isi { garasi: Satu; mentah: Satu; pilihan: number[] }
type Jenis = "garasi" | "mentah";
const besar = (b: number) => (b >= 1e9 ? `${bilangan(Math.round(b / 1e8) / 10)} GB` : `${bilangan(Math.round(b / 1e5) / 10)} MB`);
const kirim = async (jalur: string, cara: string, isi: object) => { try { const r = await fetch(jalur, { method: cara, headers: { "content-type": "application/json" }, body: JSON.stringify(isi) }); return r.ok ? await r.json() : null; } catch { return null; } };

export function Rekaman({ hidup }: { hidup: boolean }) {
  const [k, setK] = useState<Isi | null>(null), [mentah, setMentah] = useState<{ enabled: boolean; folder: string } | null>(null), [yakin, setYakin] = useState<{ j: Jenis; n: number } | null>(null), [ulang, setUlang] = useState(false), [gagal, setGagal] = useState(false);
  useEffect(() => {
    if (!BISA.server) return;
    void fetch("/pitwall/rekaman").then((r) => (r.ok ? r.json() : null)).then(setK).catch(() => {});
    void fetch("/api/settings").then((r) => (r.ok ? r.json() : null)).then((x) => setMentah(x?.recorder ?? null)).catch(() => {});
  }, [hidup]);
  if (!k) return null;
  const atur = async (isi: object) => { setYakin(null); const x = await kirim("/pitwall/rekaman", "POST", isi); setGagal(!x); if (x) setK(x as Isi); };
  const pilih = (j: Jenis, n: number) => (n && k[j].jumlah > n ? setYakin({ j, n }) : void atur({ simpan: { [j]: n } }));
  // rekaman mentah milik aplikasi telemetri, jadi sakelarnya lewat pengaturannya sendiri
  const saklarMentah = async () => { const x = await kirim("/api/settings", "PUT", { recorder: { ...mentah, enabled: !mentah!.enabled } }); setGagal(!x); if (x) { setMentah(x.settings.recorder); setUlang(!!x.restart_required); } };
  const baris = (j: Jenis, nyala: boolean, bisa: boolean, ganti: () => void) => (
    <div className="rekaman" key={j}>
      <label className="centang"><input type="checkbox" checked={nyala} disabled={!bisa} onChange={ganti} /> <strong>{tx(`rekaman.${j}`)}</strong></label>
      <p>{tx(`rekaman.${j}_isi`)} {tx("rekaman.ukuran", { n: k[j].jumlah, mb: besar(k[j].ukuran) })}</p>
      <label className="rekaman-lama"><span>{tx("rekaman.simpan")}</span> <select value={yakin?.j === j ? yakin.n : k[j].simpan} disabled={!BISA.tulis} onChange={(e) => pilih(j, Number(e.target.value))}>{k.pilihan.map((n) => <option key={n} value={n}>{n ? tx("rekaman.simpan_n", { n }) : tx("rekaman.simpan_semua")}</option>)}</select></label>
      {yakin?.j === j && <p role="alert" data-nada="buruk">{tx("rekaman.yakin", { n: k[j].jumlah - yakin.n })} <button type="button" onClick={() => void atur({ simpan: { [j]: yakin.n } })}>{tx("rekaman.ya")}</button> <button type="button" onClick={() => setYakin(null)}>{tx("rekaman.batal")}</button></p>}
    </div>);
  return (
    <>
      {baris("garasi", !!k.garasi.aktif, BISA.tulis, () => void atur({ garasi: !k.garasi.aktif }))}
      {baris("mentah", !!mentah?.enabled, BISA.tulis && hidup && !!mentah, () => void saklarMentah())}
      {ulang ? <p role="status">{tx("rekaman.ulang")}</p> : !hidup && <p className="q-kecil">{tx("rekaman.mentah_mati")}</p>}
      {gagal && <p role="alert" data-nada="buruk">{tx("rekaman.gagal")}</p>}
    </>);
}
