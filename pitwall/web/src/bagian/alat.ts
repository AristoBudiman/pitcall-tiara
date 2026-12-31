/** Alat kecil yang dipakai bersama oleh bagian-bagian layar balapan. */
import { useCallback, useRef, useState, type RefCallback } from "react";
import { palet } from "../warna/palet";

/** Ukuran kotak dalam piksel, supaya gambar SVG memakai huruf seukuran layar. */
export function useKotak<T extends Element>(): [RefCallback<T>, number, number] {
  const [u, setU] = useState([0, 0]), amati = useRef<ResizeObserver | null>(null);
  // dipasang saat unsurnya muncul, bukan saat komponennya: sebagian gambar baru ada setelah datanya masuk
  const ref = useCallback((e: T | null) => {
    amati.current?.disconnect(); amati.current = null; if (!e) return;
    // ukuran tata letak, bukan kotak di layar: panel sedang membesar dari bendanya saat pertama diukur
    const f = () => { const w = e.clientWidth, h = e.clientHeight; setU((l) => (l[0] === w && l[1] === h ? l : [w, h])); };
    f(); amati.current = new ResizeObserver(f); amati.current.observe(e);
  }, []);
  return [ref, u[0], u[1]];
}
const TEKS = new Map<string, string>();
/** Warna tim yang tetap terbaca sebagai huruf di atas gelap. */
export function teksTim(w: string | null | undefined): string { const k = w ?? "#9aa6af"; let t = TEKS.get(k); if (!t) TEKS.set(k, (t = palet(k).utama)); return t; }
/** Warna cat di atas aspal: sedikit lebih terang dari aslinya bila timnya gelap. */
export const catTim = teksTim;
export const jepit = (x: number, a: number, b: number) => Math.min(b, Math.max(a, x));
/** Gap besar dimampatkan supaya tetap muat; di bawah tiga detik jaraknya sebanding. */
export const mampat = (s: number) => (s <= 3 ? s : 3 + Math.log1p(s - 3) * 0.9);
