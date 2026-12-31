/** Balon ucapan di atas kepala. Letaknya mengikuti karakter dan menghindar dari tepi garasi. */
import { tp, useBahasa } from "../bahasa";
import { useEffect, useRef, useState, type RefObject } from "react";
import type { TitikLabel } from "../kantor/Garasi";
import type { Balon as Isi, Kru } from "../kantor/otak/kru";
import { TATA } from "../kantor/tata";
import { PERAN, type Peran } from "../tipe";

export function Balon({ kru, titik, tampil, cerewet }: { kru: RefObject<Kru | null>; titik: RefObject<Partial<Record<Peran, TitikLabel>>>; tampil: boolean; cerewet: "diam" | "penting" | "ramai" }) {
  useBahasa(); const [isi, setIsi] = useState<Isi[]>([]), el = useRef(new Map<string, HTMLDivElement>());
  useEffect(() => {
    if (!tampil) { setIsi([]); return; }
    let id = 0, lalu: string | null = null;   // null: isi lama harus diperiksa ulang, juga bila sekarang kosong
    const f = () => {
      // radio panjang sudah tampil besar di bawah, jadi balonnya cukup saat rapat dan obrolan
      const b = (kru.current?.balon ?? []).filter((x) => x.jenis !== "radio" && (cerewet === "ramai" || (cerewet === "penting" && x.jenis === "rapat"))), tanda = b.map((x) => x.peran + x.sejak).join();
      if (tanda !== lalu) { lalu = tanda; setIsi([...b]); }
      const G = TATA.garasi, A = TATA.aman;
      for (const x of b) {
        const e = el.current.get(x.peran), t = titik.current[x.peran];
        if (!e) continue;
        const w = e.offsetWidth / 2 + 8, h = e.offsetHeight, ada = !!t?.tampil;
        const cx = Math.max(G.x + w, Math.min(G.x + G.w - w - 6, t?.x ?? 0)), atas = cx - w < 330 ? 66 : 12, cy = Math.max(G.y + h + atas, Math.min(G.y + G.h - A[2] * 0.6, (t?.y ?? 0) - 12));
        e.style.visibility = ada ? "visible" : "hidden";
        e.style.setProperty("--ekor", `${Math.max(12, Math.min(e.offsetWidth - 24, (t?.x ?? 0) - cx + e.offsetWidth / 2 - 6))}px`);
        e.style.transform = `translate(${cx.toFixed(1)}px, ${cy.toFixed(1)}px) translate(-50%, -100%)`;
      }
      id = requestAnimationFrame(f);
    };
    f();
    return () => cancelAnimationFrame(id);
  }, [kru, titik, tampil, cerewet]);
  return <div className="lapis-label">{isi.map((b) => <div key={b.peran} ref={(e) => { if (e) el.current.set(b.peran, e); else el.current.delete(b.peran); }} className="balon" data-jenis={b.jenis} style={{ "--peran": PERAN[b.peran].warna, visibility: "hidden" } as React.CSSProperties}><small>{PERAN[b.peran].pendek}</small><p>{tp(b.teks)}</p></div>)}</div>;
}
