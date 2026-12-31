/** Lap ini sebagai lintasan yang dibentangkan: tikungan tetap berbelok, jejak gas dan rem menempel di aspal, dan bagian yang rugi menggembung. */
import { tx } from "../bahasa";
import { useEffect, useMemo, useRef } from "react";
import { fokuskan } from "../lap/AnalisisLap";
import { jejakKini } from "../lap/rekam";
import { trekSekarang, type Trek } from "../lintasan/bentuk";
import { baca, dangkal, pakai } from "../sumber/toko";
import type { Buka } from "../susunan/alat/umum";

/** Belokan jalan di tiap titik, dihaluskan, -1 sampai 1: kiri ke atas, kanan ke bawah. */
export function belok(T: Trek): Float32Array {
  const P = T.titik, n = P.length, a = new Float32Array(n), W = Math.max(2, Math.round(n / 90)), at = (i: number) => P[((i % n) + n) % n];
  for (let i = 0; i < n; i++) { const p = at(i - W), q = at(i), r = at(i + W), s = Math.atan2(r[2] - q[2], r[0] - q[0]) - Math.atan2(q[2] - p[2], q[0] - p[0]); a[i] = Math.atan2(Math.sin(s), Math.cos(s)); }
  let h = a; for (let z = 0; z < 3; z++) { const b = new Float32Array(n); for (let i = 0; i < n; i++) { let t = 0; for (let j = -W; j <= W; j++) t += h[((i + j) % n + n) % n]; b[i] = t / (2 * W + 1); } h = b; }
  let m = 0.001; h.forEach((x) => { m = Math.max(m, Math.abs(x)); }); return h.map((x) => Math.sign(x) * Math.pow(Math.abs(x) / m, 0.8));
}
export const useKabarLap = () => pakai((k) => k.hitungan?.lap_selesai ?? null, (a, b) => a === b || (!!a && !!b && dangkal(a, b)));
/** Strip hanya tampil bila berguna: latihan dan Time Trial, setelah lap yang rugi, atau bila disematkan. */
export const stripPerlu = (k: ReturnType<typeof baca>, sejakLap: number) => { const s = k.langsung?.session, l = k.hitungan?.lap_selesai; return !!s && (!s.total_laps || (!!l && (l.selisih ?? 0) > 0.25 && sejakLap < 22000)); };

export function Bentang({ buka }: { buka: Buka }) {
  const el = useRef<HTMLCanvasElement>(null), s = useKabarLap(), ada = pakai((k) => !!k.hitungan?.acuan), versi = pakai(() => trekSekarang()?.versi ?? 0), B = useMemo(() => { const T = trekSekarang(); return T?.tertutup && T.titik.length > 40 ? belok(T) : null; }, [versi]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    let id = 0, lalu = 0;
    const f = (t: number) => {
      id = requestAnimationFrame(f); if (t - lalu < 80) return; lalu = t;
      const e = el.current; if (!e) return;
      const w = e.clientWidth, h = e.clientHeight, r = Math.min(2, devicePixelRatio), c = e.getContext("2d")!, k = baca(), L = k.langsung?.session.track_length ?? 0, A = k.hitungan?.acuan, J = jejakKini();
      if (!w || !h) return;
      if (e.width !== Math.round(w * r) || e.height !== Math.round(h * r)) { e.width = Math.round(w * r); e.height = Math.round(h * r); }
      c.setTransform(r, 0, 0, r, 0, 0); c.clearRect(0, 0, w, h); if (!L) return;
      const G = getComputedStyle(document.documentElement), px = Math.max(15, 16 * +(G.getPropertyValue("--teks") || 1)), amp = h * 0.2, tengah = Math.min(h * 0.68, Math.max(h * 0.55, px * 1.15 + 14 + amp)),   // nama tikungan di atas jalan harus tetap muat di layar pendek
         X = (d: number) => 6 + (d / L) * (w - 12), Y = (d: number) => tengah - (B ? B[Math.min(B.length - 1, Math.max(0, Math.floor((d / L) * B.length)))] * amp : 0);
      const garis = (a: number, b: number) => { c.beginPath(); for (let d = a; d <= b; d += L / 420) c.lineTo(X(d), Y(d)); c.lineTo(X(b), Y(b)); };
      c.lineCap = "butt"; c.lineJoin = "round";
      garis(0, L); c.strokeStyle = "#56626d"; c.lineWidth = 15; c.stroke(); c.strokeStyle = "#242b32"; c.lineWidth = 12; c.stroke();
      // bagian yang lebih pelan dari lap terbaik menggembung keluar jalan, sebesar selisih lajunya
      const di = (d: number) => (A ? A.laju[Math.round(d / A.langkah)] ?? -1 : -1);
      for (const arah of [-1, 1]) { c.beginPath(); let buka_ = false; for (let i = 0; i < J.d.length; i++) { const a = di(J.d[i]), z = a > 0 ? (J.laju[i] - a) * arah : 0, q = z > 5 ? Math.min(h * 0.27, z * 0.62) : 0; if (q) { if (!buka_) { c.moveTo(X(J.d[i]), Y(J.d[i]) + 7); buka_ = true; } c.lineTo(X(J.d[i]), Y(J.d[i]) + 7 + q); } else if (buka_) { c.lineTo(X(J.d[i]), Y(J.d[i]) + 7); buka_ = false; } } if (buka_) c.lineTo(X(J.d[J.d.length - 1]), Y(J.d[J.d.length - 1]) + 7); c.fillStyle = arah < 0 ? "#ff6a50" : "#5fc586"; c.globalAlpha = arah < 0 ? 0.9 : 0.55; c.fill(); c.globalAlpha = 1; }
      // jejakku: gas terang dan tebal, rem merah, melayang tanpa keduanya hampir tidak tampak
      for (let i = 1; i < J.d.length; i++) { const g = J.gas[i] ?? 0, m = J.rem[i] ?? 0; c.beginPath(); c.moveTo(X(J.d[i - 1]), Y(J.d[i - 1])); c.lineTo(X(J.d[i]) + 0.4, Y(J.d[i])); c.strokeStyle = m > 0.05 ? "#ff6a50" : "#e8edf0"; c.lineWidth = m > 0.05 ? 2 + m * 5 : 1.2 + g * 4; c.globalAlpha = m > 0.05 ? 1 : 0.35 + g * 0.65; c.stroke(); } c.globalAlpha = 1;
      c.textAlign = "center"; let akhir = -99; const rugi = new Map((k.langsung?.coach?.corner_metrics ?? []).map((m) => [m.corner_number, m.time_loss_s]));
      const C = [...(k.langsung?.coach?.corners ?? [])].map((q) => ({ q, z: rugi.get(q.corner_number) ?? 0 })), pakai_: [number, number][] = [];
      for (const { q, z } of [...C].sort((a, b) => b.z - a.z)) { const besar = z >= 0.08, t = besar ? tx("bentang.rugi", { nama: q.name, s: Math.abs(z) }) : q.name; c.font = `${besar ? 700 : 500} ${besar ? px * 1.15 : px * 0.94}px "Barlow Condensed", sans-serif`; const l = c.measureText(t).width / 2 + 5, x = Math.min(w - l, Math.max(l, X(q.apex_m))); if (pakai_.some(([a, b]) => Math.abs(a - x) < b + l)) continue; pakai_.push([x, l]); c.fillStyle = besar ? "#ffab99" : "#98a4ad"; c.fillText(t, x, Math.max(px * 1.02, Math.min(Y(q.apex_m) - 13, h * 0.42))); akhir = x; } void akhir;
      const d0 = J.d[J.d.length - 1]; if (d0 !== undefined) { c.beginPath(); c.arc(X(d0), Y(d0), 6.5, 0, 7); c.fillStyle = G.getPropertyValue("--tim").trim() || "#d9773f"; c.fill(); c.lineWidth = 2.5; c.strokeStyle = "#fff"; c.stroke(); }
    };
    id = requestAnimationFrame(f); return () => cancelAnimationFrame(id);
  }, [B]);
  const rugi = (s?.selisih ?? 0) > 0;
  const kata = !s ? (ada ? tx("bentang.dibanding") : tx("bentang.tanpa_acuan")) : s.selisih === null ? tx("bentang.acuan", { lap: s.lap }) : rugi ? tx("bentang.lap_rugi", { lap: s.lap, s: Math.abs(s.selisih), di: s.di }) : tx("bentang.lap_terbaik", { lap: s.lap, s: Math.abs(s.selisih) });
  return (
    <button type="button" className="b-bentang" onClick={(e) => { if (s) fokuskan(s.meter && rugi ? s.meter : null, s.lap); buka("analisis", e.currentTarget); }}>
      <canvas ref={el} aria-hidden="true" /><b>{kata}</b><span>{s?.di && rugi ? tx("bentang.buka_di", { di: s.di }) : tx("bentang.buka")}</span>
    </button>
  );
}
