/** Nama karakter. Tersembunyi supaya monitor tidak tertutup; muncul untuk yang dipilih, berbicara, atau disorot. */
import { useEffect, useRef, type RefObject } from "react";
import type { TitikLabel } from "../kantor/Garasi";
import { PERAN, URUT_PERAN, type Peran } from "../tipe";

export function Label({ tampil, titik, pilih, aktif, bicara }: { tampil: boolean; titik: RefObject<Partial<Record<Peran, TitikLabel>>>; pilih: (p: Peran) => void; aktif: Peran | null; bicara: Peran | null }) {
  const el = useRef<Partial<Record<Peran, HTMLButtonElement | null>>>({});
  useEffect(() => {
    if (!tampil) return;
    let id = 0;
    const f = () => {
      const urut = URUT_PERAN.filter((p) => titik.current[p]?.tampil).sort((a, b) => titik.current[a]!.y - titik.current[b]!.y), pakai: [number, number, number][] = [];
      for (const p of URUT_PERAN) if (!urut.includes(p) && el.current[p]) el.current[p]!.style.visibility = "hidden";
      for (const p of [...urut].reverse()) {
        const e = el.current[p], t = titik.current[p]!;
        if (!e) continue;
        if (!e.dataset.tampak && !e.matches(":hover, :focus-visible")) { e.style.visibility = "visible"; e.style.transform = `translate(${t.x.toFixed(1)}px, ${(t.y + t.tinggi).toFixed(1)}px) translate(-50%, -100%)`; e.style.setProperty("--lb", `${Math.max(26, t.tinggi * 0.42).toFixed(0)}px`); e.style.setProperty("--tg", `${t.tinggi.toFixed(0)}px`); continue; }
        const w = e.offsetWidth / 2 + 4;
        let y = t.y - 6;
        for (let k = 0; k < 5; k++) { const q = pakai.find(([a, b, c]) => Math.abs(a - t.x) < c + w && Math.abs(b - y) < 28); if (!q) break; y = q[1] - 29; }
        pakai.push([t.x, y, w]);
        e.style.visibility = "visible";
        e.style.transform = `translate(${Math.min(innerWidth - e.offsetWidth / 2 - 8, Math.max(e.offsetWidth / 2 + 8, t.x)).toFixed(1)}px, ${y.toFixed(1)}px) translate(-50%, -100%)`;
      }
      id = requestAnimationFrame(f);
    };
    f();
    return () => cancelAnimationFrame(id);
  }, [tampil, titik]);
  return (
    <div className="lapis-label" hidden={!tampil}>
      {URUT_PERAN.map((p) => <button key={p} ref={(e) => { el.current[p] = e; }} type="button" className="label" data-peran={p} aria-pressed={aktif === p} data-tampak={aktif === p || bicara === p || undefined} onClick={() => pilih(p)} style={{ "--peran": PERAN[p].warna, visibility: "hidden" } as React.CSSProperties} title={PERAN[p].bidang}><i aria-hidden="true" /><span>{PERAN[p].nama}</span></button>)}
    </div>
  );
}
