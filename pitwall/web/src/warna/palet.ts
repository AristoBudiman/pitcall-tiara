/** Palet dari satu warna tim. Perhitungan di OKLCH supaya terang dan kontrasnya bisa diatur tanpa mengubah rona. */
export const TEMBAGA = "#d9773f";
export const DASAR = "#12161c";
export const PUTIH_LOGO = "#f2efe6";

type T3 = [number, number, number];
const keLin = (c: number) => (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4);
const keS = (c: number) => (c <= 0.0031308 ? c * 12.92 : 1.055 * c ** (1 / 2.4) - 0.055);
export const rgb = (h: string): T3 => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16) / 255) as T3;
const hex = (c: T3) => `#${c.map((x) => Math.round(Math.min(1, Math.max(0, x)) * 255).toString(16).padStart(2, "0")).join("")}`;

export function keOklch(h: string): T3 {
  const [r, g, b] = rgb(h).map(keLin);
  const l = Math.cbrt(0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b), m = Math.cbrt(0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b), s = Math.cbrt(0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b);
  const A = 1.9779984951 * l - 2.428592205 * m + 0.4505937099 * s, B = 0.0259040371 * l + 0.7827717662 * m - 0.808675766 * s;
  return [0.2104542553 * l + 0.793617785 * m - 0.0040720468 * s, Math.hypot(A, B), Math.atan2(B, A)];
}
export function dariOklch([L, C, H]: T3): string {
  // kecilkan kroma sampai masuk gamut sRGB
  for (let c = C; ; c -= 0.004) {
    const A = c * Math.cos(H), B = c * Math.sin(H);
    const l = (L + 0.3963377774 * A + 0.2158037573 * B) ** 3, m = (L - 0.1055613458 * A - 0.0638541728 * B) ** 3, s = (L - 0.0894841775 * A - 1.291485548 * B) ** 3;
    const o: T3 = [4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s, -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s, -0.0041960863 * l - 0.7034186147 * m + 1.707614701 * s];
    if (c <= 0 || o.every((x) => x >= -0.0005 && x <= 1.0005)) return hex(o.map(keS) as T3);
  }
}
export const luminans = (h: string) => { const [r, g, b] = rgb(h).map(keLin); return 0.2126 * r + 0.7152 * g + 0.0722 * b; };
export const kontras = (a: string, b: string) => { const [x, y] = [luminans(a), luminans(b)].sort((p, q) => q - p); return (x + 0.05) / (y + 0.05); };

export interface Palet { asal: string; utama: string; gelap: string; teks: string; cat: string; led: string; tua: string; logo: string }

export function palet(asal: string): Palet {
  const [L, C, H] = keOklch(/^#[0-9a-f]{6}$/i.test(asal) ? asal : TEMBAGA);
  const c = Math.min(C, 0.17);
  // aksen UI harus terbaca di atas panel gelap
  let l = Math.min(0.8, Math.max(0.64, L));
  let utama = dariOklch([l, c, H]);
  while (kontras(utama, DASAR) < 5 && l < 0.9) utama = dariOklch([(l += 0.01), c, H]);
  // jalur pit di logo: terbaca di atas gelap, dan tetap terpisah dari bagian putihnya walau warna timnya pucat
  let ll = l, logo = utama;
  while (kontras(logo, PUTIH_LOGO) < 1.9 && ll > 0.5) logo = dariOklch([(ll -= 0.01), Math.min(C, 0.19), H]);
  const teks = kontras("#0d1014", utama) >= 4.5 ? "#0d1014" : "#ffffff";
  return {
    asal, utama, teks, logo,
    gelap: dariOklch([0.36, c * 0.62, H]),
    tua: dariOklch([0.25, c * 0.34, H]),
    cat: dariOklch([Math.min(0.76, Math.max(0.46, L)), Math.min(C, 0.19), H]),
    led: dariOklch([Math.min(0.82, Math.max(0.66, L)), Math.min(C, 0.2), H]),
  };
}

/** Pilihan manual. Warna dari tabel tim aplikasi lama; hanya nama dan warna, tanpa logo. */
export const PILIHAN_TIM: { nama: string; warna: string }[] = [
  { nama: "Tembaga", warna: TEMBAGA }, { nama: "Ferrari", warna: "#E80020" }, { nama: "Mercedes", warna: "#27F4D2" }, { nama: "McLaren", warna: "#FF8000" },
  { nama: "Red Bull Racing", warna: "#3671C6" }, { nama: "Williams", warna: "#64C4FF" }, { nama: "Aston Martin", warna: "#229971" }, { nama: "Alpine", warna: "#0093CC" },
  { nama: "RB", warna: "#6692FF" }, { nama: "Haas", warna: "#B6BABD" }, { nama: "Sauber", warna: "#52E252" }, { nama: "F1 Custom Team", warna: "#A855F7" },
];
/** Nama tim tetap; hanya warna bawaan yang punya nama dalam tiap bahasa. */
