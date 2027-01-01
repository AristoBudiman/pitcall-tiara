/** Pilihan bahasa: Ikuti Windows, Indonesia, atau English. Satu pilihan untuk tampilan dan suara; bahasa kru yang berbeda ada di Pengaturan. */
import { useState } from "react";
import { BAHASA, gantiBahasa, pilihanBahasa, SUARA, td, tx, useBahasa } from "../bahasa";
import { BISA } from "../sumber/mulai";
import { pakai } from "../sumber/toko";

export function PilihBahasa({ kru }: { kru?: boolean }) {
  const p = useBahasa(), edge = pakai((k) => !!k.langsung?.voice?.tts_status?.edge), [gagal, setGagal] = useState(false), nama = (k: string) => BAHASA.find((b) => b.kode === k)?.nama ?? k;
  const ganti = (x: Parameters<typeof gantiBahasa>[0]) => { setGagal(false); void gantiBahasa(x, BISA.server).then((ok) => setGagal(!ok)); };
  // HP mengikuti laptop: satu server, satu bahasa
  if (BISA.server && !BISA.tulis) return <p>{tx("kendali.bahasa_hp")}</p>;
  return (
    <>
      <div className="deret" role="group" aria-label={tx("kendali.bahasa")}>
        <button type="button" aria-pressed={p.pilih === "otomatis"} data-bahasa="otomatis" onClick={() => ganti({ bahasa: "otomatis" })}>{tx("kendali.bahasa_otomatis", { nama: nama(pilihanBahasa().windows) })}</button>
        {BAHASA.map((b) => <button key={b.kode} type="button" lang={b.kode} data-bahasa={b.kode} aria-pressed={p.pilih === b.kode} onClick={() => ganti({ bahasa: b.kode })}>{b.nama}</button>)}
      </div>
      {kru && BISA.server && <label className="pilih-kru"><span>{tx("kendali.bahasa_kru")}</span> <select value={p.pilih_kru} onChange={(e) => ganti({ bahasa_kru: e.target.value })}><option value="sama">{tx("kendali.bahasa_sama")}</option>{BAHASA.map((b) => <option key={b.kode} value={b.kode} lang={b.kode}>{b.nama}</option>)}</select></label>}
      {kru && BISA.server && edge && SUARA[p.kru] && <label className="pilih-kru"><span>{tx("kendali.suara_kru")}</span> <select value={p.suara} data-suara onChange={(e) => ganti({ suara_kru: e.target.value })}>{SUARA[p.kru].map((x) => <option key={x.id} value={x.id}>{`${x.nama}, ${td("suara_aksen", x.aksen)}`}</option>)}</select></label>}
      {gagal && <p role="alert">{tx("kendali.bahasa_gagal")}</p>}
    </>
  );
}
