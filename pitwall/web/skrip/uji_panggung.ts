/** Uji tanpa peramban: garis penunjuk tidak bersilangan dan tidak saling tindih, dan sutradara kamera tidak bolak-balik. Pakai: node skrip/uji_panggung.ts */
import { bersilang, tata } from "../src/panggung/garis.ts";
import { Sutradara } from "../src/panggung/sutradara.ts";
let benih = 7; const acak = (a: number, b: number) => { benih = (benih * 16807) % 2147483647; return a + (benih / 2147483647) * (b - a); };
let gagal = 0; const cek = (n: string, v: boolean, x = "") => { if (!v) gagal++; console.log(v ? "ok   " : "GAGAL", n, x); };
// ruang dan ukuran keterangan seperti di 1440x900; titik di badan mobil
let silang = 0, hilang = 0, tindih = 0;
for (let i = 0; i < 6000; i++) {
  const n = 1 + (i % 3), L = tata(Array.from({ length: n }, (_, k) => ({ id: String(k), x: acak(250, 650), y: acak(230, 470), w: 210, h: acak(40, 92) })), { kiri: [34, 200, 520], kanan: [856, 330, 520] });
  if (L.length !== n) hilang++; silang += bersilang(L);
  L.forEach((a, p) => L.slice(p + 1).forEach((b) => { if (a.sisi === b.sisi && Math.abs(a.y - b.y) < 40) tindih++; }));
}
cek("garis: 6000 susunan tanpa silang", silang === 0, String(silang)); cek("garis: semua keterangan mendapat tempat", hilang === 0, String(hilang)); cek("garis: keterangan tidak saling tindih", tindih === 0, String(tindih));
const S = new Sutradara(), G: number[] = []; let lalu = S.mode, keluar = 0, t = 0;
for (let i = 0; i < 36000; i++) { t += 100; const duel = Math.sin(t / 30000) > 0 && t % 1300 >= 200, F = S.pilih({ t, saya: 1, depan: duel ? 2 + (Math.floor(t / 5000) % 2) : null, belakang: null, boleh: true }); if (S.mode !== lalu) { G.push(t); if (S.mode === "semua" && duel) keluar++; lalu = S.mode; } if (F.length && F[0] !== 1) keluar += 100; }
cek("sutradara: berganti, tetapi paling cepat setiap 8 detik", G.length > 6 && G.slice(1).every((x, i) => x - G[i] >= 8000), `${G.length} kali dalam satu jam`); cek("sutradara: tidak meninggalkan duel, pemain selalu dibingkai", keluar === 0, String(keluar));
S.pilih({ t: 5, saya: 1, depan: null, belakang: null, boleh: true }); cek("sutradara: replay digeser mundur tidak membekukan kamera", (() => { for (let q = 0; q < 200; q++) S.pilih({ t: 10 + q * 100, saya: 1, depan: null, belakang: null, boleh: true }); return S.mode === "semua"; })());
process.exit(gagal ? 1 : 0);
