/** Setelan yang hanya ada di laptop: suara Race Engineer, akses dari HP, dan tombol khusus aplikasi desktop. */
import { tp, tx, type Teks } from "../bahasa";
import { useCallback, useEffect, useState } from "react";
import { pakai } from "../sumber/toko";

interface Status { suara: boolean; jaringan: { nyala: boolean; alamat: string | null; tetap: boolean }; pesan?: Teks | null }
export interface Desktop { bukaLog: () => Promise<void>; layarPenuh: () => Promise<void>; telemetri: () => Promise<{ hidup: boolean; milikku: boolean }>; nyalakanTelemetri: () => Promise<Teks | null>; layanan: (f: (x: { nama: string; selesai?: boolean; menyerah?: boolean }) => void) => () => void }
const desktop = (window as unknown as { pitwallDesktop?: Desktop }).pitwallDesktop;

export function Laptop() {
  const [s, setS] = useState<Status | null>(null), [sibuk, setSibuk] = useState(false), [kabar, setKabar] = useState<Teks | null>(null), [game, setGame] = useState<boolean | null>(null), mode = pakai((k) => k.mode);
  const lihat = useCallback(() => { void desktop?.telemetri().then((x) => setGame(x.hidup)); }, []);
  useEffect(() => { void fetch("/pitwall/status").then((r) => r.json()).then(setS).catch(() => {}); lihat(); return desktop?.layanan(lihat); }, [lihat]);
  const ubah = async (isi: object) => {
    setSibuk(true); setKabar(null);
    try { const r = await fetch("/pitwall/setelan", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(isi) }), x = (await r.json()) as Status; if (r.ok) setS(x); setKabar(r.ok ? x.pesan ?? null : tx("laptop.gagal")); } catch { setKabar(tx("laptop.diam")); }
    setSibuk(false);
  };
  if (!s?.jaringan) return null;
  return (
    <fieldset className="kendali-laptop"><legend>{tx("laptop.judul")}</legend>
      <label><input type="checkbox" checked={s.suara} disabled={sibuk} onChange={(e) => void ubah({ suara: e.target.checked })} />{tx("laptop.suara")}{mode === "live" ? "" : tx("laptop.hanya_live")}</label>
      <label><input type="checkbox" checked={s.jaringan.nyala} disabled={sibuk || s.jaringan.tetap} onChange={(e) => void ubah({ jaringan: e.target.checked })} />{tx("laptop.hp")}</label>
      {s.jaringan.nyala && <p>{tx("laptop.buka_hp")} <b className="kendali-alamat">{s.jaringan.alamat ?? tx("laptop.tanpa_alamat")}</b>{tx("laptop.izin")}</p>}
      {desktop && game === false && <p role="status">{tx("laptop.telemetri_mati")} <button type="button" className="taut" disabled={sibuk} onClick={() => { setSibuk(true); void desktop.nyalakanTelemetri().then((g) => { setKabar(g); setSibuk(false); lihat(); }); }}>{sibuk ? tx("laptop.menyalakan") : tx("laptop.nyalakan")}</button></p>}
      {desktop && <div className="deret"><button type="button" onClick={() => void desktop.layarPenuh()}>{tx("laptop.penuh")}</button><button type="button" onClick={() => void desktop.bukaLog()}>{tx("laptop.log")}</button></div>}
      {kabar && <p role="alert">{tp(kabar)}</p>}
    </fieldset>
  );
}
