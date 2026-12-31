/** Pemutar replay di browser. Berkasnya sama untuk situs statis dan replay lokal, tanpa backend. */
import { useSyncExternalStore } from "react";
import { tx, type Teks } from "../bahasa";
import { angkatHitungan, angkatKejadian, angkatRadio, angkatRapat } from "../bahasa/angkat";
import { lupakanMobil, ulangTrek } from "../lintasan/bentuk";
import type { LiveSnapshot } from "../tipe";
import { pasangTetap, Perekam, type LapRekam } from "../lap/rekam";
import { terapkan } from "./beda";
import { terima } from "./mulai";
import { isikan, type Hitungan, type Kejadian, type Radio, type Rapat } from "./toko";

interface Berkas { versi: number; judul: string; trek: string; total_lap: number; durasi: number; bingkai: [number, unknown][]; hitungan: [number, unknown][]; kejadian: [number, Kejadian][]; rapat: [number, Rapat][]; radio: [number, Radio][] }
export interface KeadaanReplay { ada: boolean; judul: string; t: number; durasi: number; main: boolean; laju: number; tanda: { t: number; judul: Teks; tingkat: Kejadian["tingkat"] }[] }

let k: KeadaanReplay = { ada: false, judul: "", t: 0, durasi: 0, main: true, laju: 1, tanda: [] };
const L = new Set<() => void>();
const ubah = (p: Partial<KeadaanReplay>) => { k = { ...k, ...p }; L.forEach((f) => f()); };
export const useReplay = () => useSyncExternalStore((f) => { L.add(f); return () => { L.delete(f); }; }, () => k, () => k);

let B: Berkas | null = null, snap: LiveSnapshot | null = null, H: Hitungan | null = null, iB = 0, iH = 0, iK = 0, iR = 0, iS = 0, jam = 0, lalu = 0;

function maju(sampai: number, lompat: boolean) {
  if (!B) return;
  const awalB = iB;
  while (iB < B.bingkai.length && B.bingkai[iB][0] <= sampai) snap = terapkan(snap, B.bingkai[iB++][1]);
  const awalH = iH;
  while (iH < B.hitungan.length && B.hitungan[iH][0] <= sampai) H = terapkan(H, B.hitungan[iH++][1]);
  const p: Record<string, unknown> = {};
  if (iH !== awalH) p.hitungan = H && B.versi < 2 ? angkatHitungan(H) : H;
  const K = B.kejadian, awalK = iK;
  while (iK < K.length && K[iK][0] <= sampai) iK++;
  if (iK !== awalK || lompat) p.kejadian = K.slice(0, iK).map((x) => x[1]).reverse().slice(0, 60);
  // radio hasil rapat diucapkan kru saat adegannya sampai di sana, jadi di sini hanya radio lainnya
  const S = B.radio.filter((x) => x[1].asal !== "rapat"), awalS = iS;
  while (iS < S.length && S[iS][0] <= sampai) iS++;
  if (lompat) p.radio = B.radio.filter((x) => x[0] <= sampai).map((x) => x[1]).reverse().slice(0, 20);
  let R: Rapat | null = null;
  while (iR < B.rapat.length && B.rapat[iR][0] <= sampai) R = B.rapat[iR++][1];
  if (R && !lompat) p.rapat = R; else if (lompat) p.rapat = null;
  if (snap && (iB !== awalB || lompat)) terima(snap, false, p); else if (Object.keys(p).length) isikan(p);
  if (!lompat && iS !== awalS) for (const [, r] of S.slice(awalS, iS)) isikan(tambahRadio(r));
}
const kotak: Radio[] = [];
function tambahRadio(r: Radio) { kotak.unshift(r); kotak.length = Math.min(kotak.length, 20); return { radio: [...kotak] }; }
/** Dipanggil kru saat Race Engineer mulai bicara sebagai hasil rapat. */
export function radioRapat(r: { id: string; radio: Teks; bahasa?: string }) { isikan(tambahRadio({ id: `r-${r.id}`, teks: r.radio, bahasa: r.bahasa, asal: "rapat", waktu: snap?.session.session_time ?? 0 })); }

export function lompat(t: number) {
  if (!B) return;
  t = Math.max(0, Math.min(B.durasi, t));
  let i = 0;
  for (let j = 0; j < B.bingkai.length && B.bingkai[j][0] <= t; j++) if (typeof B.bingkai[j][1] === "object" && "=" in (B.bingkai[j][1] as object)) i = j;
  iB = i; snap = null; iH = 0; H = null; iK = iR = iS = 0;
  lupakanMobil();
  kotak.length = 0;
  kotak.push(...B.radio.filter((x) => x[0] <= t).map((x) => x[1]).reverse().slice(0, 20));
  maju(t, true);
  ubah({ t });
}
export const mainkan = (main: boolean) => { if (main && k.t >= k.durasi - 0.1) lompat(0); ubah({ main }); };
export const aturLaju = (laju: number) => ubah({ laju });
export const keKejadian = (arah: 1 | -1) => { const t = k.tanda.map((x) => x.t - 3), q = arah > 0 ? t.find((x) => x > k.t + 1) : [...t].reverse().find((x) => x < k.t - 4); if (q !== undefined) lompat(q); };

/** Semua lap utuh di dalam satu berkas replay. */
function lapBerkas(b: Berkas, asal: "replay" | "contoh"): LapRekam[] {
  const P = new Perekam(asal); let s: LiveSnapshot | null = null;
  for (const [, x] of b.bingkai) { s = terapkan(s, x); if (s) P.terima(s); }
  return P.lap;
}
async function berkas(alamat: string): Promise<Berkas> {
  const r = await fetch(alamat);
  if (!r.ok || !r.body) throw new Error(tx("galat.replay_kosong"));
  // sebagian server sudah membuka gzip sendiri; dikenali dari dua byte pertama
  const u = new Uint8Array(await r.arrayBuffer()), gz = u[0] === 0x1f && u[1] === 0x8b;
  return JSON.parse(gz ? await new Response(new Blob([u]).stream().pipeThrough(new DecompressionStream("gzip"))).text() : new TextDecoder().decode(u)) as Berkas;
}
/** Rekaman lama dinaikkan ke bentuk berkunci sekali saja, saat dibuka. Hitungannya berupa selisih, jadi dinaikkan saat diputar. */
const naikkan = (b: Berkas): Berkas => (b.versi >= 2 ? b : { ...b, kejadian: b.kejadian.map(([t, e]) => [t, angkatKejadian(e)]), rapat: b.rapat.map(([t, r]) => [t, angkatRapat(r)]), radio: b.radio.map(([t, r]) => [t, angkatRadio(r)]) });
let contohnya: Promise<LapRekam[]> | null = null;
/** Lap fiktif bawaan, supaya grafiknya bisa dicoba walau belum ada lap sendiri. */
export const lapContoh = () => (contohnya ??= berkas(`${import.meta.env.BASE_URL}replay/contoh.json.gz`).then((b) => lapBerkas(b, "contoh")).catch(() => { contohnya = null; return []; }));

export async function muatReplay(alamat: string): Promise<void> {
  B = naikkan(await berkas(alamat));
  pasangTetap(lapBerkas(B, "replay"));
  ulangTrek();
  isikan({ mode: "replay", sambung: "tersambung", hulu: true, kejadian: [], rapat: null, radio: [], hitungan: null, kuota: null });
  ubah({ ada: true, judul: B.judul, durasi: B.durasi, main: true, laju: 1, tanda: B.kejadian.filter(([, e]) => e.tingkat !== "info").map(([t, e]) => ({ t, judul: e.judul, tingkat: e.tingkat })) });
  lompat(0);
  clearInterval(jam);
  lalu = performance.now();
  jam = window.setInterval(() => {
    const n = performance.now(), dt = Math.min(1, (n - lalu) / 1000);
    lalu = n;
    if (!k.main || !B) return;
    const t = Math.min(B.durasi, k.t + dt * k.laju);
    maju(t, false);
    ubah({ t, main: t < B.durasi });
  }, 50);
}
export function hentikanReplay() { clearInterval(jam); B = null; ubah({ ada: false }); }
