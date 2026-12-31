/** Gulir tanpa kursor: selalu mengenai bagian yang sedang dibuka. Tekanan cepat terkumpul menjadi satu tujuan, jadi tidak ada yang hilang. */
const LANGKAH = 0.75;
const gulirnya = (e: Element) => e.scrollHeight - e.clientHeight > 4 && /auto|scroll/.test(getComputedStyle(e).overflowY);

/** Yang bisa digulir sekarang: daftar fitur, panel teratas, menu, lalu kolom HP. Bila isinya punya beberapa, yang paling luas. */
export function wadahGulir(): HTMLElement | null {
  for (const akar of [".semua", ".kendali-isi", ".tweaks", ".panel:not([data-lama]):not([data-tutup])", ".balapan"]) {
    const semua = [...document.querySelectorAll<HTMLElement>(akar)], e = semua[semua.length - 1]; if (!e) continue;
    const isi = [e, ...e.querySelectorAll<HTMLElement>("*")].filter(gulirnya).sort((a, b) => b.clientWidth * b.clientHeight - a.clientWidth * a.clientHeight);
    if (isi[0]) return isi[0]; if (akar.startsWith(".panel") || akar === ".semua") return null;
  }
  return null;
}
export const ujungGulir = (e: HTMLElement | null) => ({ naik: !!e && e.scrollTop > 2, turun: !!e && e.scrollTop < e.scrollHeight - e.clientHeight - 2 });

let tujuan: { e: HTMLElement; y: number } | null = null, jam = 0, tahan = 0, ulangi = 0;
function langkah() {
  jam = 0; const t = tujuan; if (!t || !t.e.isConnected) { tujuan = null; return; }
  const maks = t.e.scrollHeight - t.e.clientHeight; t.y = Math.max(0, Math.min(maks, t.y));
  const d = t.y - t.e.scrollTop; if (Math.abs(d) < 1.5) { t.e.scrollTop = t.y; tujuan = null; return; }
  const lalu = t.e.scrollTop; t.e.scrollTop = lalu + Math.sign(d) * Math.max(1.5, Math.abs(d) * 0.24);
  if (t.e.scrollTop === lalu) t.e.scrollTop = t.y;
  // setTimeout, bukan requestAnimationFrame: jendela yang tertutup game tetap harus bergulir
  jam = window.setTimeout(langkah, 14);
}
export function gulir(arah: 1 | -1, bagian = LANGKAH): boolean {
  const e = wadahGulir(); if (!e) return false;
  if (!tujuan || tujuan.e !== e) tujuan = { e, y: e.scrollTop };
  tujuan.y = Math.max(0, Math.min(e.scrollHeight - e.clientHeight, tujuan.y + arah * e.clientHeight * bagian));
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) { e.scrollTop = tujuan.y; tujuan = null; } else if (!jam) langkah();
  return true;
}
/** Ditahan berarti terus bergulir. Berhenti sendiri setelah enam detik bila tanda lepasnya hilang di jalan. */
export function gulirTahan(arah: 1 | -1, mulai: boolean) {
  clearTimeout(tahan); clearInterval(ulangi); if (!mulai) return;
  ulangi = window.setInterval(() => gulir(arah, 0.16), 90); tahan = window.setTimeout(() => clearInterval(ulangi), 6000);
}
