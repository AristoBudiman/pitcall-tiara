/** Peta lantai: kisi 8 cm, A* dengan jarak aman ke perabot, lalu jalur diluruskan dan dibulatkan. */
export type Titik = [number, number];
export type Rintang = [number, number, number, number];
export interface Cakram { x: number; z: number; r: number }
const S = 0.08, BADAN = 0.21;

export class Peta {
  x0: number; z0: number; w: number; h: number;
  /** Jarak bebas (meter) dari tiap sel ke rintangan terdekat, dibatasi 0,6. */
  luang: Float32Array;
  constructor(batas: Rintang, rintangan: Rintang[], cakram: Cakram[]) {
    [this.x0, this.z0] = batas;
    this.w = Math.ceil((batas[2] - batas[0]) / S); this.h = Math.ceil((batas[3] - batas[1]) / S);
    this.luang = new Float32Array(this.w * this.h);
    for (let j = 0; j < this.h; j++) for (let i = 0; i < this.w; i++) {
      const x = this.x0 + (i + 0.5) * S, z = this.z0 + (j + 0.5) * S;
      let d = Math.min(0.6, x - batas[0], batas[2] - x, z - batas[1], batas[3] - z);
      for (const r of rintangan) d = Math.min(d, Math.hypot(Math.max(r[0] - x, 0, x - r[2]), Math.max(r[1] - z, 0, z - r[3])) || -1);
      for (const c of cakram) d = Math.min(d, Math.hypot(c.x - x, c.z - z) - c.r);
      this.luang[j * this.w + i] = d;
    }
  }
  jarak(x: number, z: number): number {
    const i = Math.floor((x - this.x0) / S), j = Math.floor((z - this.z0) / S);
    return i < 0 || j < 0 || i >= this.w || j >= this.h ? -1 : this.luang[j * this.w + i];
  }
  bebas(x: number, z: number, orang: Cakram[] = []): boolean {
    return this.jarak(x, z) >= BADAN && !orang.some((c) => (c.x - x) ** 2 + (c.z - z) ** 2 < c.r * c.r);
  }
  garis(a: Titik, b: Titik, orang: Cakram[]): boolean {
    const n = Math.ceil(Math.hypot(b[0] - a[0], b[1] - a[1]) / (S * 0.7));
    for (let k = 0; k <= n; k++) if (!this.bebas(a[0] + ((b[0] - a[0]) * k) / n, a[1] + ((b[1] - a[1]) * k) / n, orang)) return false;
    return true;
  }
  /** Garis dari a tidak memotong perabot. Titik awal boleh sudah menempel (baru bangun dari kursi), asal tidak makin masuk. */
  private lolos(a: Titik, x: number, z: number): boolean {
    const n = Math.ceil(Math.hypot(x - a[0], z - a[1]) / (S * 0.6)), min = Math.min(0.13, this.jarak(a[0], a[1]) - 0.01);
    for (let k = 1; k <= n; k++) if (this.jarak(a[0] + ((x - a[0]) * k) / n, a[1] + ((z - a[1]) * k) / n) < min) return false;
    return true;
  }
  /** Sel bebas terdekat dari sebuah titik. */
  private dekat(p: Titik, orang: Cakram[], maks = 14): number {
    const i0 = Math.floor((p[0] - this.x0) / S), j0 = Math.floor((p[1] - this.z0) / S);
    let hasil = -1, d = Infinity;
    for (let j = j0 - maks; j <= j0 + maks; j++) for (let i = i0 - maks; i <= i0 + maks; i++) {
      if (i < 0 || j < 0 || i >= this.w || j >= this.h) continue;
      const q = (i - i0) ** 2 + (j - j0) ** 2;
      const x = this.x0 + (i + 0.5) * S, z = this.z0 + (j + 0.5) * S;
      if (q < d && this.bebas(x, z, orang) && this.lolos(p, x, z)) { d = q; hasil = j * this.w + i; }
    }
    return hasil;
  }
  cari(a: Titik, b: Titik, orang: Cakram[] = []): Titik[] | null {
    const W = this.w, dari = this.dekat(a, orang), ke = this.dekat(b, orang, 5);
    if (dari < 0 || ke < 0) return null;
    const tx = ke % W, tz = (ke / W) | 0, g = new Map<number, number>([[dari, 0]]), asal = new Map<number, number>(), tutup = new Set<number>();
    const T: [number, number][] = [[0, dari]];
    const naik = (v: [number, number]) => { let i = T.push(v) - 1; while (i) { const p = (i - 1) >> 1; if (T[p][0] <= v[0]) break; T[i] = T[p]; i = p; } T[i] = v; };
    const ambil = () => { const o = T[0], v = T.pop()!; if (T.length) { let i = 0; for (;;) { let c = 2 * i + 1; if (c >= T.length) break; if (c + 1 < T.length && T[c + 1][0] < T[c][0]) c++; if (T[c][0] >= v[0]) break; T[i] = T[c]; i = c; } T[i] = v; } return o; };
    while (T.length) {
      const [, k] = ambil();
      if (k === ke) break;
      if (tutup.has(k)) continue;
      tutup.add(k);
      const i = k % W, j = (k / W) | 0;
      for (let dj = -1; dj <= 1; dj++) for (let di = -1; di <= 1; di++) {
        if (!di && !dj) continue;
        const x = i + di, z = j + dj, q = z * W + x;
        if (x < 0 || z < 0 || x >= W || z >= this.h || tutup.has(q) || !this.bebas(this.x0 + (x + 0.5) * S, this.z0 + (z + 0.5) * S, orang)) continue;
        // sedikit menjauh dari perabot supaya tidak menyerempet
        const biaya = g.get(k)! + Math.hypot(di, dj) * (1 + Math.max(0, 0.42 - this.luang[q]) * 3.2);
        if (biaya < (g.get(q) ?? Infinity)) { g.set(q, biaya); asal.set(q, k); naik([biaya + Math.hypot(x - tx, z - tz), q]); }
      }
    }
    if (!g.has(ke)) return null;
    const sel: Titik[] = [];
    for (let k: number | undefined = ke; k !== undefined; k = asal.get(k)) sel.push([this.x0 + ((k % W) + 0.5) * S, this.z0 + (((k / W) | 0) + 0.5) * S]);
    sel.reverse();
    sel[0] = a;
    if (this.bebas(b[0], b[1], orang)) sel[sel.length - 1] = b; else sel.push(b);
    return this.haluskan(this.luruskan(sel, orang), orang);
  }
  private luruskan(p: Titik[], orang: Cakram[]): Titik[] {
    const o: Titik[] = [p[0]];
    for (let i = 0; i < p.length - 1;) { let j = p.length - 1; while (j > i + 1 && !this.garis(p[i], p[j], orang)) j--; o.push(p[j]); i = j; }
    return o;
  }
  /** Potong sudut (Chaikin) hanya bila hasilnya tetap bebas. */
  private haluskan(p: Titik[], orang: Cakram[]): Titik[] {
    for (let n = 0; n < 2 && p.length > 2; n++) {
      const o: Titik[] = [p[0]];
      for (let i = 1; i < p.length - 1; i++) {
        const q = (a: Titik, b: Titik, t: number): Titik => [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t];
        const t = Math.min(0.3, 0.45 / Math.max(0.1, Math.hypot(p[i][0] - p[i - 1][0], p[i][1] - p[i - 1][1]))), s = Math.min(0.3, 0.45 / Math.max(0.1, Math.hypot(p[i + 1][0] - p[i][0], p[i + 1][1] - p[i][1])));
        const a = q(p[i], p[i - 1], t), b = q(p[i], p[i + 1], s);
        if (this.garis(a, b, orang)) o.push(a, b); else o.push(p[i]);
      }
      o.push(p[p.length - 1]);
      p = o;
    }
    return p;
  }
}
