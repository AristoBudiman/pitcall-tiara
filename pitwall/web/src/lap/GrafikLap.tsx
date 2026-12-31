/** Grafik perbandingan dua lap: seret untuk memperbesar, arahkan untuk membaca angkanya. */
import { Kaya } from "../bahasa/Tulisan";
import { tx } from "../bahasa";
import type { LapCompareResponse } from "@lama/types/telemetry";
import { useEffect, useRef, useState } from "react";
import type { Ruas } from "./banding";
import { jarakDari, lukisLap } from "./lukis";

const koma = (x: number, d = 0) => x.toFixed(d).replace(".", ",").replace("-", "−");
export function GrafikLap({ data, ruas, rentang, aturRentang }: { data: LapCompareResponse; ruas: Ruas[]; rentang: [number, number]; aturRentang: (r: [number, number] | null) => void }) {
  const el = useRef<HTMLCanvasElement>(null), [ukuran, setUkuran] = useState({ w: 0, h: 0 }), [kursor, setKursor] = useState<number | null>(null), tarik = useRef<{ x: number; kini: number } | null>(null), [blok, setBlok] = useState<[number, number] | null>(null);
  useEffect(() => { const e = el.current!.parentElement!, o = new ResizeObserver(() => setUkuran({ w: e.clientWidth, h: e.clientHeight })); o.observe(e); return () => o.disconnect(); }, []);
  useEffect(() => {
    const e = el.current!, r = Math.min(2, devicePixelRatio), c = e.getContext("2d")!;
    if (!ukuran.w || !ukuran.h) return;
    if (e.width !== Math.round(ukuran.w * r) || e.height !== Math.round(ukuran.h * r)) { e.width = Math.round(ukuran.w * r); e.height = Math.round(ukuran.h * r); }
    c.setTransform(r, 0, 0, r, 0, 0);
    const g = getComputedStyle(document.documentElement);
    lukisLap(c, ukuran.w, ukuran.h, data, ruas, rentang, kursor, g.getPropertyValue("--tim").trim() || "#fff", Math.max(14, 15 * +(g.getPropertyValue("--teks") || 1)));
    if (blok) { c.fillStyle = "rgba(255,255,255,.16)"; c.fillRect(Math.min(...blok), 0, Math.abs(blok[1] - blok[0]), ukuran.h); }
  }, [data, ruas, rentang, kursor, ukuran, blok]);
  const px = (e: React.PointerEvent) => e.clientX - e.currentTarget.getBoundingClientRect().left, D = data.distances;
  const i = kursor === null ? -1 : Math.min(D.length - 1, Math.max(0, Math.round((kursor - D[0]) / Math.max(1e-6, D[1] - D[0])))), r = kursor === null ? null : ruas.find((x) => kursor >= x.dari && kursor < x.sampai);
  return (
    <div className="g-lap">
      <p className="g-baca" aria-live="off">{i < 0 ? <>{tx("lap.petunjuk", { n: D.length, m: data.step_m })}</> : <><b>{r?.nama ?? ""}</b> {koma(D[i])} m <span><Kaya x={tx("lap.laju", { b: data.b.speed[i], a: data.a.speed[i] })} /></span><span><Kaya x={tx("lap.gas", { b: data.b.throttle[i] * 100, a: data.a.throttle[i] * 100 })} /></span><span><Kaya x={tx("lap.rem", { b: data.b.brake[i] * 100, a: data.a.brake[i] * 100 })} /></span><span><Kaya x={tx("lap.gigi", { b: data.b.gear[i], a: data.a.gear[i] })} /></span><span><Kaya x={tx("lap.beda", { s: data.delta_s[i] })} /></span></>}</p>
      <div className="g-kanvas"><canvas ref={el} role="img" aria-label={tx("lap.grafik")} data-rentang={rentang.map(Math.round).join("-")}
        onPointerDown={(e) => { e.currentTarget.setPointerCapture(e.pointerId); tarik.current = { x: px(e), kini: px(e) }; }}
        onPointerMove={(e) => { const x = px(e); setKursor(Math.max(rentang[0], Math.min(rentang[1], jarakDari(x, ukuran.w, rentang)))); if (tarik.current) { tarik.current.kini = x; if (Math.abs(x - tarik.current.x) > 5) setBlok([tarik.current.x, x]); } }}
        onPointerUp={() => { const t = tarik.current; tarik.current = null; setBlok(null); if (!t || Math.abs(t.kini - t.x) < 9) return; const a = jarakDari(Math.min(t.x, t.kini), ukuran.w, rentang), b = jarakDari(Math.max(t.x, t.kini), ukuran.w, rentang); if (b - a > 40) aturRentang([Math.max(D[0], a), Math.min(D[D.length - 1], b)]); }}
        onPointerLeave={() => { if (!tarik.current) setKursor(null); }} onDoubleClick={() => aturRentang(null)} /></div>
    </div>
  );
}
