/** Menggambar jalur-jalur grafik lap di kanvas: delta, laju, gas, rem, gigi, dan setir di atas jarak lap yang sama. */
import { koma, tx, type Kunci } from "../bahasa";
import type { LapCompareResponse } from "@lama/types/telemetry";
import type { Ruas } from "./banding";

export interface Jalur { nama: Kunci; kunci: "delta" | "speed" | "throttle" | "brake" | "gear" | "steer"; bobot: number }
export const JALUR: Jalur[] = [{ nama: "jalur.waktu", kunci: "delta", bobot: 1.5 }, { nama: "jalur.laju", kunci: "speed", bobot: 2.3 }, { nama: "jalur.gas", kunci: "throttle", bobot: 0.85 }, { nama: "jalur.rem", kunci: "brake", bobot: 0.85 }, { nama: "jalur.gigi", kunci: "gear", bobot: 0.85 }, { nama: "jalur.setir", kunci: "steer", bobot: 0.85 }];
export const KIRI = 54, ATAS = 30, BAWAH = 22, W = { a: "#7f8d98", b: "#f4f6f7", rugi: "#ff7d66", untung: "#6fd08c", garis: "#2a333c", redup: "#a7b3bc", tinta: "#f1f4f5" };
const angka = (x: number, d = 1) => koma(x, d).replace("-", "−");
export function lukisLap(c: CanvasRenderingContext2D, w: number, h: number, data: LapCompareResponse, ruas: Ruas[], [x0, x1]: [number, number], kursor: number | null, warna: string, px: number) {
  const D = data.distances, X = (d: number) => KIRI + ((d - x0) / (x1 - x0)) * (w - KIRI - 8), total = JALUR.reduce((s, j) => s + j.bobot, 0), tinggi = h - ATAS - BAWAH, sela = 7;
  let i0 = D.findIndex((d) => d >= x0), i1 = D.length - 1; if (i0 < 0) i0 = 0; i0 = Math.max(0, i0 - 1); while (i1 > i0 && D[i1] > x1) i1--; i1 = Math.min(D.length - 1, i1 + 1);
  const langkah = Math.max(1, Math.floor((i1 - i0) / (w * 0.8)));
  c.clearRect(0, 0, w, h); c.font = `600 ${px}px "Barlow Semi Condensed", "Barlow Condensed", sans-serif`; c.textBaseline = "alphabetic";
  // ruas untung dan rugi: pita berwarna, nama tikungan, dan panah naik atau turun supaya terbaca tanpa warna
  const batas = 0.03; let kananLabel = -99;
  for (const r of ruas) {
    if (r.sampai < x0 || r.dari > x1) continue;
    const a = Math.max(KIRI, X(r.dari)), b = Math.min(w - 8, X(r.sampai)), nyata = Math.abs(r.selisih) >= batas, rugi = r.selisih > 0;
    if (nyata) { c.fillStyle = rugi ? "rgba(255,110,84,.13)" : "rgba(96,200,130,.12)"; c.fillRect(a, ATAS, b - a, tinggi); }
    c.strokeStyle = W.garis; c.lineWidth = 1; c.beginPath(); c.moveTo(Math.round(b) + 0.5, ATAS); c.lineTo(Math.round(b) + 0.5, h - BAWAH); c.stroke();
    const teks = nyata ? `${rugi ? "▲" : "▼"} ${r.nama} ${rugi ? "+" : "−"}${koma(Math.abs(r.selisih), 2)}` : r.nama, lt = c.measureText(teks).width, m = Math.max(KIRI + lt / 2, Math.min(w - 8 - lt / 2, X(Math.max(x0, Math.min(x1, r.puncak)))));
    if (m - lt / 2 > kananLabel + 7) { c.textAlign = "center"; c.fillStyle = nyata ? (rugi ? W.rugi : W.untung) : W.redup; c.fillText(teks, m, 19); kananLabel = m + lt / 2; }
  }
  let y = ATAS;
  for (const j of JALUR) {
    const t = (tinggi * j.bobot) / total, atas = y + sela / 2, bawah = y + t - sela / 2, A = j.kunci === "delta" ? null : data.a[j.kunci], B = j.kunci === "delta" ? data.delta_s : data.b[j.kunci];
    let lo = 0, hi = 1;
    if (j.kunci === "delta") { lo = Math.min(0, ...B.slice(i0, i1 + 1)); hi = Math.max(0, ...B.slice(i0, i1 + 1)); const s = Math.max(0.06, (hi - lo) * 0.12); lo -= s; hi += s; } else if (j.kunci === "speed") { lo = Math.min(...B.slice(i0, i1 + 1), ...A!.slice(i0, i1 + 1)) - 10; hi = Math.max(...B.slice(i0, i1 + 1), ...A!.slice(i0, i1 + 1)) + 8; } else if (j.kunci === "gear") hi = 8.4; else if (j.kunci === "steer") { const m = Math.max(0.1, ...B.slice(i0, i1 + 1).map(Math.abs), ...A!.slice(i0, i1 + 1).map(Math.abs)); lo = -m; hi = m; } else hi = 1.04;
    const Y = (v: number) => bawah - ((v - lo) / (hi - lo)) * (bawah - atas), garis = (v: number[], w2: string, tebal: number, putus?: number[]) => { c.beginPath(); for (let i = i0; i <= i1; i += langkah) { const q = X(D[i]), z = Y(v[i]); if (i === i0) c.moveTo(q, z); else c.lineTo(q, z); } c.strokeStyle = w2; c.lineWidth = tebal; c.setLineDash(putus ?? []); c.lineJoin = "round"; c.stroke(); c.setLineDash([]); };
    c.save(); c.beginPath(); c.rect(KIRI, atas - 1, w - KIRI - 8, bawah - atas + 2); c.clip();
    if (j.kunci === "delta") {
      for (const [p, n] of [[W.rugi, 1], [W.untung, -1]] as const) { c.beginPath(); c.moveTo(X(D[i0]), Y(0)); for (let i = i0; i <= i1; i += langkah) c.lineTo(X(D[i]), Y(n > 0 ? Math.max(0, B[i]) : Math.min(0, B[i]))); c.lineTo(X(D[i1]), Y(0)); c.closePath(); c.globalAlpha = 0.34; c.fillStyle = p; c.fill(); c.globalAlpha = 1; }
      c.fillStyle = "#6a7680"; c.fillRect(KIRI, Y(0), w, 1); garis(B, W.b, 1.8);
    } else {
      if (j.kunci === "throttle" || j.kunci === "brake") { c.beginPath(); c.moveTo(X(D[i0]), bawah); for (let i = i0; i <= i1; i += langkah) c.lineTo(X(D[i]), Y(B[i])); c.lineTo(X(D[i1]), bawah); c.closePath(); c.fillStyle = j.kunci === "brake" ? "rgba(255,110,84,.34)" : "rgba(210,220,226,.24)"; c.fill(); }
      garis(A!, W.a, 1.6, [5, 4]); garis(B, warna, 2);
    }
    c.restore();
    c.strokeStyle = W.garis; c.beginPath(); c.moveTo(KIRI, Math.round(y + t) + 0.5); c.lineTo(w - 8, Math.round(y + t) + 0.5); c.stroke();
    c.textAlign = "left"; c.fillStyle = W.tinta; c.fillText(tx(j.nama), 2, atas + px);
    if (t > 62) { c.fillStyle = W.redup; const n = j.kunci === "delta" ? [`${angka(hi, 1)}`, `${angka(lo, 1)}`] : [`${Math.round(hi)}`, `${Math.round(Math.max(0, lo))}`]; c.textAlign = "right"; c.fillText(n[0], KIRI - 6, atas + px * 2.1); c.fillText(n[1], KIRI - 6, bawah - 2); }
    y += t;
  }
  c.fillStyle = W.redup; c.textAlign = "center"; const rentang = x1 - x0, st = [50, 100, 200, 250, 500, 1000].find((q) => rentang / q <= w / 90) ?? 1000;
  for (let q = Math.ceil(x0 / st) * st; q <= x1; q += st) { if (X(q) < KIRI + 16 || X(q) > w - 30) continue; c.fillText(q >= 1000 ? `${koma(q / 1000, st < 1000 ? 2 : 0).replace(/0$/, "")} km` : `${q} m`, X(q), h - 5); }
  if (kursor !== null && kursor >= x0 && kursor <= x1) { c.fillStyle = "#ffffff"; c.fillRect(Math.round(X(kursor)), ATAS, 1.5, tinggi); }
}
export const jarakDari = (px: number, w: number, [x0, x1]: [number, number]) => x0 + ((px - KIRI) / (w - KIRI - 8)) * (x1 - x0);
