/** Panel yang tumbuh dari benda di garasi. Isinya bisa dilebarkan, disematkan, dan ditutup kembali ke asalnya. */
import { tp, tx } from "../bahasa";
import { Suspense, useEffect, useLayoutEffect, useRef, useState, type RefObject } from "react";
import { pakai } from "../sumber/toko";
import { css } from "../susunan/alat/umum";
import { PERAN, type Peran } from "../tipe";
import { ujungGulir, wadahGulir } from "../aksi/gulir";
import { DAFTAR } from "./daftar";
import { pendapat } from "./pendapat";

export interface Terbuka { id: string; sematan: boolean; asal: DOMRect | null; no: number }
const Ikon = ({ d }: { d: string }) => <svg viewBox="0 0 20 20" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={d} /></svg>;

/** Menyebut bagian yang belum terlihat, supaya pengguna tahu ada apa di bawah sana. Kliknya menggulir ke bagian itu. */
function JugaDiSini({ wadah, kunci }: { wadah: RefObject<HTMLDivElement | null>; kunci: string }) {
  const [sisa, setSisa] = useState<string[]>([]);
  useEffect(() => {
    const w = wadah.current;
    if (!w) return;
    const cek = () => { const b = w.getBoundingClientRect(), n = [...w.querySelectorAll<HTMLElement>("[data-judul], h3")].map((e) => [e.dataset.judul ?? e.textContent?.replace(/\s*\(.*?\)/g, "").trim() ?? "", (e.dataset.judul ? e.querySelector("h3") ?? e : e).getBoundingClientRect().top] as const).filter(([t, y]) => t && t.length < 34 && y > b.bottom - 30).map(([t]) => t); setSisa((l) => { const u = [...new Set(n)].slice(0, 6); return l.join() === u.join() ? l : u; }); };
    cek(); const id = setInterval(cek, 900); w.addEventListener("scroll", cek, { passive: true }); return () => { clearInterval(id); w.removeEventListener("scroll", cek); };
  }, [wadah, kunci]);
  if (!sisa.length) return null;
  const ke = (t: string) => { const e = [...(wadah.current?.querySelectorAll<HTMLElement>("[data-judul], h3") ?? [])].find((x) => (x.dataset.judul ?? x.textContent?.replace(/\s*\(.*?\)/g, "").trim()) === t); e?.scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth", block: "start" }); };
  return <p className="p-juga">{tx("panel.juga")} {sisa.map((t, i) => <span key={t}>{i ? ", " : ""}<button type="button" onClick={() => ke(t)}>{t.toLowerCase()}</button></span>)}</p>;
}

/** Tanda bahwa isinya masih berlanjut ke atas atau ke bawah; terbaca dari jauh, karena yang menggulir adalah tombol stream deck. */
function Lanjutan({ wadah, kunci }: { wadah: RefObject<HTMLDivElement | null>; kunci: string }) {
  const [u, setU] = useState({ naik: false, turun: false });
  useEffect(() => { const cek = () => { const e = ujungGulir(wadahGulir() ?? wadah.current); setU((l) => (l.naik === e.naik && l.turun === e.turun ? l : e)); }; cek(); const w = wadah.current, id = setInterval(cek, 300); w?.addEventListener("scroll", cek, { passive: true, capture: true }); return () => { clearInterval(id); w?.removeEventListener("scroll", cek, { capture: true }); }; }, [wadah, kunci]);
  return <><i className="p-lanjut" data-arah="atas" hidden={!u.naik} aria-hidden="true"><svg viewBox="0 0 40 14"><path d="M4 11 20 3l16 8" /></svg></i><i className="p-lanjut" data-arah="bawah" hidden={!u.turun} aria-hidden="true"><svg viewBox="0 0 40 14"><path d="m4 3 16 8 16-8" /></svg></i></>;
}

export function Panel({ x, penuh, tutup, lebar, semat, buka, lihat, bisaSemat, tujuan, lama }: { x: Terbuka; penuh: boolean; tutup: () => void; lebar: () => void; semat: () => void; buka: (t: string, e?: HTMLElement) => void; lihat: (p: Peran) => void; bisaSemat: boolean; tujuan: () => DOMRect | null; lama?: boolean }) {
  const e = DAFTAR[x.id], ref = useRef<HTMLElement>(null), kata = pakai((k) => pendapat(x.id, k)), Isi = e.isi, [pergi, setPergi] = useState(false);
  // benda di luar layar (sering di HP): panel tumbuh dari tepi terdekat, bukan melayang dari luar
  const dalam = (r: DOMRect) => { const w = Math.min(r.width, innerWidth * 0.8), h = Math.min(r.height, innerHeight * 0.5); return new DOMRect(Math.max(0, Math.min(innerWidth - w, r.x)), Math.max(0, Math.min(innerHeight - h, r.y)), w, h); };
  const dari = (r0: DOMRect | null) => { const r = r0 && dalam(r0); const el = ref.current!, t = el.getBoundingClientRect(); return r && t.width ? `translate(${r.x - t.x}px, ${r.y - t.y}px) scale(${Math.max(0.05, r.width / t.width)}, ${Math.max(0.05, r.height / t.height)})` : "translateY(18px)"; };
  const halus = { duration: matchMedia("(prefers-reduced-motion: reduce)").matches ? 0 : 420, easing: "cubic-bezier(.22,.8,.24,1)" };
  useLayoutEffect(() => { ref.current!.animate([{ transform: dari(x.asal), opacity: 0.35 }, { opacity: 1, offset: 0.55 }, { transform: "none", opacity: 1 }], halus); }, []); // eslint-disable-line
  useEffect(() => { ref.current?.focus({ preventScroll: true }); }, []);
  const usai = () => { if (pergi) return; setPergi(true); const a = ref.current!.animate([{ transform: "none", opacity: 1 }, { opacity: 0.9, offset: 0.5 }, { transform: dari(tujuan() ?? x.asal), opacity: 0 }], { ...halus, duration: halus.duration * 0.75, fill: "forwards" }); let sudah = false; const akhiri = () => { if (!sudah) { sudah = true; tutup(); } }; a.onfinish = akhiri; setTimeout(akhiri, halus.duration * 0.75 + 80); };   // jendela yang tertutup game tidak menjalankan animasinya
  // geser ke kanan menutup panel di HP
  const g = useRef<{ x: number; y: number } | null>(null), isi = useRef<HTMLDivElement>(null);
  return (
    <section ref={ref} className="panel" data-id={x.id} data-penuh={penuh || undefined} tabIndex={-1} aria-label={e.judul} style={css({ "--peran": PERAN[e.penjaga].warna })} data-tutup={pergi || undefined} data-lama={lama || undefined} inert={lama || undefined}
      onTouchStart={(t) => { g.current = { x: t.touches[0].clientX, y: t.touches[0].clientY }; }} onTouchEnd={(t) => { const a = g.current; g.current = null; if (a && t.changedTouches[0].clientX - a.x > 90 && Math.abs(t.changedTouches[0].clientY - a.y) < 60) usai(); }}>
      <header className="p-kepala">
        <button type="button" className="p-siapa" onClick={() => lihat(e.penjaga)} title={PERAN[e.penjaga].nama} aria-label={tx("rel.lihat", { nama: PERAN[e.penjaga].nama })}><img src={`${import.meta.env.BASE_URL}wajah/${e.penjaga}.webp`} alt="" /></button>
        <div><p className="p-kata">{kata ? tp(kata) : tx("panel.urus", { nama: PERAN[e.penjaga].nama })}</p><h2>{e.judul}</h2></div>
        <nav>
          {bisaSemat && <button type="button" aria-pressed={x.sematan} onClick={semat} title={x.sematan ? tx("panel.lepas") : tx("panel.semat")} aria-label={x.sematan ? tx("panel.lepas") : tx("panel.semat_panel")}><Ikon d="M7 3h6l-1 6 3 3H5l3-3-1-6zM10 12v5" /></button>}
          <button type="button" className="p-lebar" onClick={lebar} title={penuh ? tx("panel.kecil") : tx("panel.lebar")} aria-label={penuh ? tx("panel.kecil_panel") : tx("panel.lebar_panel")}><Ikon d={penuh ? "M8 3v5H3M12 17v-5h5M3 3l5 5M17 17l-5-5" : "M12 3h5v5M8 17H3v-5M17 3l-6 6M3 17l6-6"} /></button>
          <button type="button" onClick={usai} title={tx("panel.tutup")} aria-label={tx("panel.tutup_panel")} data-tutup-panel><Ikon d="M5 5l10 10M15 5 5 15" /></button>
        </nav>
      </header>
      <div className="p-isi" ref={isi}><Suspense fallback={<p className="p-kosong">{tx("panel.siap")}</p>}><Isi penuh={penuh} buka={buka} /></Suspense></div>
      <Lanjutan wadah={isi} kunci={`${x.id}-${penuh}`} />
      <JugaDiSini wadah={isi} kunci={`${x.id}-${penuh}`} />
    </section>
  );
}
