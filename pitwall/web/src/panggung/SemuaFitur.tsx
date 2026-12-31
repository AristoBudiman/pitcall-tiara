/** Semua kemampuan dalam bahasa sederhana, digabung dengan pencarian. "Tunjukkan" membawa kamera ke bendanya di garasi. */
import { td, tx, useBahasa } from "../bahasa";
import { useEffect, useMemo, useRef, useState } from "react";
import { DAFTAR } from "../panel/daftar";
import { css } from "../susunan/alat/umum";
import { PERAN } from "../tipe";
import { Gambar } from "./gambar";
import { KELOMPOK } from "./Rel";

export function SemuaFitur({ buka, tunjuk, tutup, tur }: { buka: (id: string) => void; tunjuk: (id: string) => void; tutup: () => void; tur: () => void }) {
  const [q, setQ] = useState(""), [i, setI] = useState(0), ref = useRef<HTMLInputElement>(null);
  useEffect(() => { const lalu = document.activeElement as HTMLElement | null; ref.current?.focus(); return () => lalu?.focus?.(); }, []);
  const b = useBahasa(), cocok = useMemo(() => {
    const kata = q.toLowerCase().split(/\s+/).filter(Boolean);
    return new Map(Object.entries(DAFTAR).map(([id, e]) => {
      const j = e.judul.toLowerCase(), semua = `${j} ${td("fitur", id, "guna").toLowerCase()} ${e.kata} ${PERAN[e.penjaga].nama.toLowerCase()}`;
      if (!kata.every((k) => semua.includes(k))) return [id, null] as const;
      return [id, { n: kata.reduce((s, k) => s + (j.startsWith(k) ? 0 : j.includes(k) ? 1 : semua.split(" ").some((w) => w.startsWith(k)) ? 2 : 3), 0), karena: kata.length ? e.kata.split(" ").filter((w) => kata.some((k) => w.startsWith(k))).slice(0, 3).join(", ") : "" }] as const;
    }));
  }, [q, b]); // eslint-disable-line react-hooks/exhaustive-deps
  const urut = useMemo(() => { const x = KELOMPOK.flatMap(([, isi]) => isi).filter((id) => cocok.get(id)); return q.trim() ? x.sort((a, b) => cocok.get(a)!.n - cocok.get(b)!.n) : x; }, [cocok, q]);
  const pilih = urut[Math.min(i, urut.length - 1)];
  return (
    <div className="semua" role="dialog" aria-modal="true" aria-label={tx("semua.judul")} onPointerDown={(e) => { if (e.target === e.currentTarget) tutup(); }}>
      <div className="semua-isi">
        <header>
          <h2>{tx("semua.judul")}</h2>
          <input ref={ref} value={q} onChange={(e) => { setQ(e.target.value); setI(0); }} placeholder={tx("semua.cari")} aria-label={tx("semua.cari_aria")} aria-controls="semua-daftar"
            onKeyDown={(e) => { if (e.key === "ArrowDown") { e.preventDefault(); setI((x) => Math.min(urut.length - 1, x + 1)); } else if (e.key === "ArrowUp") { e.preventDefault(); setI((x) => Math.max(0, x - 1)); } else if (e.key === "Enter" && pilih) { tutup(); buka(pilih); } else if (e.key === "Escape") { e.stopPropagation(); tutup(); } }} />
          <button type="button" onClick={tur}>{tx("semua.tur")}</button>
          <button type="button" className="semua-tutup" onClick={tutup}>{tx("umum.tutup")}</button>
        </header>
        <div id="semua-daftar" className="semua-daftar">
          {KELOMPOK.map(([p, isi]) => { const ada = isi.filter((id) => cocok.get(id)); return !!ada.length && (
            <section key={p} style={css({ "--peran": PERAN[p].warna })}>
              <img src={`${import.meta.env.BASE_URL}wajah/${p}.webp`} alt="" /><h3>{PERAN[p].nama}</h3>
              <ul>{ada.map((id) => (
                <li key={id} data-pilih={id === pilih || undefined}>
                  <Gambar id={id} />
                  <button type="button" className="semua-nama" onClick={() => { tutup(); buka(id); }}><b>{DAFTAR[id].judul}</b><span>{td("fitur", id, "guna")}{cocok.get(id)!.karena && <i> {tx("semua.cocok", { kata: cocok.get(id)!.karena })}</i>}</span></button>
                  <button type="button" className="semua-tunjuk" onClick={() => { tutup(); tunjuk(id); }}>{tx("semua.tunjuk")}</button>
                </li>))}</ul>
            </section>); })}
          {!urut.length && <p className="semua-kosong">{tx("semua.kosong", { q })}</p>}
        </div>
      </div>
    </div>
  );
}
