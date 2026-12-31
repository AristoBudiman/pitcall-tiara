/** Perkenalan setengah menit: kamera berkeliling dan menyebut apa ada di mana. Bisa dilewati kapan saja dan diputar lagi dari Semua fitur. */
import { tx, type Kunci } from "../bahasa";
import { useEffect, useState } from "react";
import { KunciAI } from "../susunan/KunciAI";
import { CaraTelemetri } from "../susunan/Pemasangan";
import { PilihBahasa } from "../susunan/PilihBahasa";
import { BISA } from "../sumber/mulai";
import { Logo } from "../gambar/Logo";
import type { Bidik } from "../kantor/Kamera";

const SEMUA: { bidik: Bidik; judul: Kunci; isi: Kunci; lama: number; tindakan?: "ai" | "game" }[] = [
  { bidik: { jenis: "semua" }, judul: "tur.awal.judul", isi: "tur.awal.isi", lama: 4 },
  { bidik: { jenis: "tempat", nama: "klasemen" }, judul: "tur.dinding.judul", isi: "tur.dinding.isi", lama: 3.5 },
  { bidik: { jenis: "tempat", nama: "lintasan" }, judul: "tur.meja.judul", isi: "tur.meja.isi", lama: 3.5 },
  { bidik: { jenis: "tempat", nama: "strategi" }, judul: "tur.papan.judul", isi: "tur.papan.isi", lama: 3 },
  { bidik: { jenis: "tempat", nama: "mobil" }, judul: "tur.mobil.judul", isi: "tur.mobil.isi", lama: 3 },
  { bidik: { jenis: "peran", peran: "performa" }, judul: "tur.performa.judul", isi: "tur.performa.isi", lama: 3 },
  { bidik: { jenis: "peran", peran: "engineer" }, judul: "tur.ai.judul", isi: "tur.ai.isi", lama: 3.5, tindakan: "ai" },
  { bidik: { jenis: "tempat", nama: "sim" }, judul: "tur.game.judul", isi: "tur.game.isi", lama: 3.5, tindakan: "game" },
  { bidik: { jenis: "semua" }, judul: "tur.baris.judul", isi: "tur.baris.isi", lama: 3 },
];
export const LAMA_TUR = SEMUA.reduce((s, x) => s + x.lama, 0);
export function Perkenalan({ arahkan, selesai }: { arahkan: (b: Bidik | null) => void; selesai: () => void }) {
  // baru dipasang: bahasa, AI, dan telemetri didahulukan dan menunggu dipilih; kelilingnya sesudah itu berjalan sendiri
  const pertama = BISA.terpasang && BISA.tulis;
  const [HENTI] = useState(() => { const x = SEMUA.filter((x) => !x.tindakan || BISA.server && BISA.tulis); return pertama ? [x[0], ...x.filter((y) => y.tindakan), ...x.slice(1).filter((y) => !y.tindakan)] : x; });
  const [i, setI] = useState(0), [ditahan, setDitahan] = useState(-1), h = HENTI[i], tahan = () => setDitahan(i), diam = pertama && (i === 0 || h.tindakan) ? i : ditahan;   // sedang memilih bahasa atau memasang key: turnya menunggu
  useEffect(() => { arahkan(h.bidik); if (diam === i) return; const id = setTimeout(() => (i + 1 < HENTI.length ? setI(i + 1) : selesai()), h.lama * 1000); return () => clearTimeout(id); }, [i, diam]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { const f = (e: KeyboardEvent) => { if (e.key === "Escape") { e.stopPropagation(); selesai(); } }; addEventListener("keydown", f, true); return () => { removeEventListener("keydown", f, true); arahkan(null); }; }, []); // eslint-disable-line react-hooks/exhaustive-deps
  return (
    <aside className="tur" role="dialog" aria-label={tx("tur.nama")} data-rel={i === HENTI.length - 1 || undefined}>
      <p aria-live="polite">{i === 0 && <span className="tur-logo"><Logo tinggi="26px" /></span>}<b>{tx(h.judul)}</b> {tx(h.isi)}</p>{i === 0 && <div className="tur-bahasa" onPointerDown={tahan} onFocus={tahan}><PilihBahasa /></div>}{h.tindakan && (diam === i ? <div className="tur-ai">{h.tindakan === "ai" ? <KunciAI ringkas /> : <CaraTelemetri />}</div> : <p><button type="button" className="taut" onClick={tahan}>{tx(`tur.${h.tindakan}.tombol`)}</button></p>)}
      <div><span aria-label={tx("tur.langkah", { i: i + 1, n: HENTI.length })}>{HENTI.map((_, n) => <i key={n} data-lewat={n <= i || undefined} />)}</span><button type="button" onClick={() => (i + 1 < HENTI.length ? setI(i + 1) : selesai())}>{i + 1 >= HENTI.length ? tx("tur.selesai") : pertama && h.tindakan === "ai" ? tx("tur.ai.lanjut") : tx("tur.lanjut")}</button><button type="button" onClick={selesai}>{tx("tur.lewati")}</button></div>
    </aside>
  );
}
