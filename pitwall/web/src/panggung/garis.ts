/** Menata keterangan di kiri dan kanan mobil supaya garis penunjuknya tidak bersilangan. Paling banyak tiga, jadi semua susunan dicoba. */
/** x dan y: bagian mobil yang ditunjuk. jalur: garisnya bila harus menghindari badan mobil. */
export interface Tunjuk { id: string; x: number; y: number; w: number; h: number; jalur?: (awal: [number, number][]) => [number, number][] }
export interface Ruang { kiri: [number, number, number]; kanan: [number, number, number] }   // tepi luar x, atas, bawah
export interface Letak { id: string; sisi: "kiri" | "kanan"; x: number; y: number; garis: [number, number][] }
type S = [number, number, number, number];
const sudut = (a: number, b: number, c: number, d: number, e: number, f: number) => (c - a) * (f - b) - (d - b) * (e - a);
const silang = (p: S, q: S) => sudut(p[0], p[1], p[2], p[3], q[0], q[1]) * sudut(p[0], p[1], p[2], p[3], q[2], q[3]) < 0 && sudut(q[0], q[1], q[2], q[3], p[0], p[1]) * sudut(q[0], q[1], q[2], q[3], p[2], p[3]) < 0;
const ruas = (g: [number, number][]): S[] => g.slice(1).map((b, i) => [g[i][0], g[i][1], b[0], b[1]]);
export const bersilang = (L: Letak[]) => { let n = 0; L.forEach((a, i) => L.slice(i + 1).forEach((b) => ruas(a.garis).forEach((p) => ruas(b.garis).forEach((q) => { if (silang(p, q)) n++; })))); return n; };
const urutan = <T,>(a: T[]): T[][] => (a.length < 2 ? [a] : a.flatMap((x, i) => urutan([...a.slice(0, i), ...a.slice(i + 1)]).map((r) => [x, ...r])));

/** Panjang garis di atas kotak tulisan lain. */
const diTulisan = (g: [number, number][], x: number, y: number, w: number, h: number) => { let n = 0; for (const [a, b, c, d] of ruas(g)) for (let i = 0; i <= 20; i++) { const p = a + ((c - a) * i) / 20, q = b + ((d - b) * i) / 20; if (p > x - 6 && p < x + w + 6 && q > y - 4 && q < y + h + 4) n++; } return n; };
export function tata(T: Tunjuk[], R: Ruang): Letak[] {
  let baik: Letak[] = [], nilai = Infinity; const ingat = new Map<string, [number, number][]>();
  const garis = (t: Tunjuk, awal: [number, number][]) => { if (!t.jalur) return [...awal, [t.x, t.y] as [number, number]]; const k = `${t.id} ${awal.map((p) => p.map(Math.round).join()).join()}`; let g = ingat.get(k); if (!g) ingat.set(k, (g = t.jalur(awal))); return g; };
  for (let topeng = 0; topeng < 1 << T.length; topeng++) for (const u of urutan(T.map((_, i) => i))) {
    const L: Letak[] = []; let muat = true;
    for (const sisi of ["kiri", "kanan"] as const) {
      const isi = u.filter((i) => !!((topeng >> i) & 1) === (sisi === "kanan")), [tepi, atas, bawah] = R[sisi], total = isi.reduce((s, i) => s + T[i].h, 0), sela = isi.length ? Math.min(40, (bawah - atas - total) / isi.length) : 0;
      if (sela < 6 && isi.length) { muat = false; break; }
      let y = atas + Math.max(0, (bawah - atas - total - sela * (isi.length - 1)) / 2);
      for (const i of isi) { const t = T[i], x = sisi === "kiri" ? tepi : tepi - t.w, ax = sisi === "kiri" ? x + t.w + 8 : x - 8, ay = y + Math.min(18, t.h / 2), bx = ax + (sisi === "kiri" ? 26 : -26); L.push({ id: t.id, sisi, x, y, garis: garis(t, [[ax, ay], [bx, ay]]) }); y += t.h + sela; }
    }
    if (!muat) continue;
    const n = bersilang(L) * 1e5 + L.reduce((s, l) => { return s + ruas(l.garis).reduce((p, r) => p + Math.hypot(r[2] - r[0], r[3] - r[1]), 0) + (l.garis.length - 3) * 60 + L.reduce((p, q) => { const x = T.find((z) => z.id === q.id)!; return q === l ? p : p + diTulisan(l.garis, q.x, q.y, x.w, x.h) * 3e3; }, 0) + (l.sisi === "kanan" ? 600 : 0); }, 0);   // kanan hanya bila kirinya penuh; di sana ia menutupi mobilnya
    if (n < nilai) { nilai = n; baik = L; }
  }
  return baik;
}

// ---- kisi rintangan dan rute garis ----
type T2 = [number, number];
/** Kisi bit di layar: 1 badan, 2 4 8 16 keempat ban, 32 tulisan. */
export interface Kisi { w: number; h: number; k: number; n: number; m: number; sel: Uint8Array }
const SEL = 5;
function cembung(P: T2[]): T2[] {
  const A = [...P].sort((a, b) => a[0] - b[0] || a[1] - b[1]), putar = (o: T2, a: T2, b: T2) => (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0]), separuh = (Q: T2[]) => { const H: T2[] = []; for (const p of Q) { while (H.length > 1 && putar(H[H.length - 2], H[H.length - 1], p) <= 0) H.pop(); H.push(p); } H.pop(); return H; };
  return [...separuh(A), ...separuh(A.reverse())];
}
export function kisi(w: number, h: number, P: { bit: number; titik: T2[] }[]): Kisi {
  const n = Math.ceil(w / SEL), m = Math.ceil(h / SEL), sel = new Uint8Array(n * m);
  for (const { bit, titik } of P) {
    const H = cembung(titik); if (H.length < 3) continue;
    // tiap baris kisi diisi dari tepi kiri sampai tepi kanan bentuk cembungnya
    const Y = H.map((p) => p[1]), y0 = Math.max(0, Math.floor(Math.min(...Y) / SEL)), y1 = Math.min(m - 1, Math.floor(Math.max(...Y) / SEL));
    for (let j = y0; j <= y1; j++) { const y = (j + 0.5) * SEL; let a = Infinity, b = -Infinity; for (let i = 0; i < H.length; i++) { const p = H[i], q = H[(i + 1) % H.length]; if ((p[1] <= y) === (q[1] <= y)) continue; const x = p[0] + ((y - p[1]) / (q[1] - p[1])) * (q[0] - p[0]); a = Math.min(a, x); b = Math.max(b, x); } for (let i = Math.max(0, Math.floor(a / SEL)); i <= Math.min(n - 1, Math.floor(b / SEL)); i++) sel[j * n + i] |= bit; }
  }
  return { w, h, k: SEL, n, m, sel };
}
export const bitDi = (K: Kisi, x: number, y: number) => (x < 0 || y < 0 || x >= K.w || y >= K.h ? 0 : K.sel[Math.floor(y / K.k) * K.n + Math.floor(x / K.k)]);
/** Panjang garis (piksel) yang menutupi rintangan. Di atas ban yang dituju tidak dihitung; begitu juga 45 piksel terakhir menuju bagian badan. */
export function menutupi(K: Kisi, g: T2[], tuju = 0): number {
  let n = 0; const z = g[g.length - 1];
  for (let i = 1; i < g.length; i++) { const [a, b] = [g[i - 1], g[i]], p = Math.hypot(b[0] - a[0], b[1] - a[1]), l = Math.ceil(p / 3); for (let j = 0; j < l; j++) { const t = (j + 0.5) / l, u = a[0] + (b[0] - a[0]) * t, v = a[1] + (b[1] - a[1]) * t, x = bitDi(K, u, v); if (x && !(x & tuju) && (tuju || x & 32 || Math.hypot(u - z[0], v - z[1]) > 45)) n += p / l; } }
  return n;
}
/** Garis dari tulisan ke salah satu sasaran: lurus bila bersih, kalau tidak dibelokkan sekali lewat atas atau bawah mobil. */
export function rute(K: Kisi, awal: T2[], sasaran: T2[], tuju = 0): T2[] {
  let baik: T2[] = [...awal, sasaran[0]], nilai = Infinity; const B = awal[awal.length - 1];
  const coba = (g: T2[]) => { let p = 0; for (let i = 1; i < g.length; i++) p += Math.hypot(g[i][0] - g[i - 1][0], g[i][1] - g[i - 1][1]); const n = p + (g.length - awal.length - 1) * 90; if (n >= nilai) return; const t = n + menutupi(K, g, tuju) * 40; if (t < nilai) { nilai = t; baik = g; } };
  for (const s of sasaran) coba([...awal, s]);
  for (const s of sasaran) for (const dx of [0, -40, 40, -110]) for (let y = 14; y < K.h - 8; y += 22) { const x = s[0] + dx; if (Math.abs(x - B[0]) > 12) coba([...awal, [x, y], s]); }
  return baik;
}
