/** Penyusun kalimat dari kunci dan nilai. Pasangan dari bahasa/susun.py; bentuk polanya dijelaskan di sana, dan keduanya diuji dengan contoh yang sama. */
export type Nilai = string | number | boolean | null | undefined | Pesan | readonly Nilai[];
export interface Pesan { k: string; n?: Record<string, Nilai> }
export type Katalog = Record<string, string>;
type Potong = string | { x: string; b: string; c?: Record<string, Potong[]>; h?: string };

export const ratakan = (x: object, awal = "", out: Katalog = {}): Katalog => { for (const [k, v] of Object.entries(x)) if (typeof v === "string") out[awal + k] = v; else ratakan(v as object, `${awal}${k}.`, out); return out; };
export const adalahPesan = (x: unknown): x is Pesan => !!x && typeof x === "object" && typeof (x as Pesan).k === "string";

const tutup = (s: string, j: number) => { let d = 1, q = j + 1; while (d && q < s.length) { d += s[q] === "{" ? 1 : s[q] === "}" ? -1 : 0; q++; } if (d) throw new Error(`kurung tidak ditutup: ${s}`); return q; };
function pecah(s: string): string[] {
  const out: string[] = []; let d = 0, a = 0;
  for (let i = 0; i < s.length; i++) { const c = s[i]; if (c === "{") d++; else if (c === "}") d--; else if (c === "," && !d && out.length < 2) { out.push(s.slice(a, i).trim()); a = i + 1; } }
  return [...out, s.slice(a).trim()];
}
function cabang(s: string): Record<string, Potong[]> {
  const out: Record<string, Potong[]> = {}; let i = 0;
  while (i < s.length) { const j = s.indexOf("{", i); if (j < 0) break; const q = tutup(s, j); out[s.slice(i, j).trim()] = urai(s.slice(j + 1, q - 1)); i = q; }
  return out;
}
const ingat = new Map<string, Potong[]>();
export function urai(s: string): Potong[] {
  const ada = ingat.get(s); if (ada) return ada;
  const out: Potong[] = []; let i = 0;
  while (i < s.length) {
    const j = s.indexOf("{", i);
    if (j < 0) { out.push(s.slice(i)); break; }
    if (j > i) out.push(s.slice(i, j));
    const q = tutup(s, j), [x, b = "", h] = pecah(s.slice(j + 1, q - 1));
    out.push(b === "plural" || b === "select" ? { x, b, c: cabang(h) } : { x, b, h });
    i = q;
  }
  ingat.set(s, out);
  return out;
}

const huruf = (s: string, cara: string) => (cara === "^" ? s.slice(0, 1).toUpperCase() : s.slice(0, 1).toLowerCase()) + s.slice(1);
export function angka(x: number, gaya: string, desimal: string): string {
  const tanda = gaya.slice(2); let a = Math.abs(x).toFixed(+gaya[1]);
  if (tanda.includes("~") && a.includes(".")) a = a.replace(/0+$/, "").replace(/\.$/, "");
  const nol = !/[1-9]/.test(a), depan = tanda.includes("|") ? "" : x < 0 && !nol ? "−" : tanda.includes("+") ? "+" : "";
  return depan + a.replace(".", desimal);
}
export function waktuLap(ms: number, desimal: string, ringkas = false): string {
  const n = ringkas ? Math.floor((Math.round(ms) + 50) / 100) * 100 : Math.round(ms), m = Math.floor(n / 60000), s = n % 60000, d = Math.floor(s / 1000), r = String(s % 1000).padStart(3, "0").slice(0, ringkas ? 1 : 3);
  return m ? `${m}:${String(d).padStart(2, "0")}${desimal}${r}` : `${d}${desimal}${r}`;
}

export interface Susun { (k: string | Pesan, n?: Record<string, Nilai>): string; teks(x: Nilai): string; desimal: string }
/** cadangan: katalog bahasa utama, dipakai bila kuncinya belum ada; test memastikan itu tidak pernah terjadi. */
export function penyusun(isi: Katalog, cadangan: Katalog = isi, ucap = false): Susun {
  const desimal = isi["bahasa.desimal"], satu = isi["bahasa.jamak"] === "satu";
  const teks = (x: Nilai): string => (x === null || x === undefined ? "" : adalahPesan(x) ? f(x) : Array.isArray(x) ? x.map(teks).join(", ") : typeof x === "number" ? (Number.isInteger(x) ? String(x) : String(x).replace(".", desimal)).replace("-", "−") : String(x));
  const bagian = (b: Potong[], n: Record<string, Nilai>, pagar?: string): string => { let s = ""; for (const x of b) s += typeof x !== "string" ? nilai(x, n) : pagar === undefined ? x : x.replaceAll("#", pagar); return s; };
  function nilai({ x, b, c, h }: Exclude<Potong, string>, n: Record<string, Nilai>): string {
    const v = n[x];
    if (b === "plural") { const t = teks(v); return bagian(c![`=${t}`] ?? c![satu && v === 1 ? "one" : "other"] ?? c!.other, n, t); }
    if (b === "select") return bagian((v === null || v === undefined || v === "" ? c!.kosong : c![v === true ? "ya" : v === false ? "tidak" : String(v)]) ?? c!.other, n);
    if (v === null || v === undefined) return "";
    if (b === "^" || b === "_") return huruf(teks(v), b);
    let s: string;
    if (b[0] === "@") s = f(`${b.slice(1)}.${v as string}`);
    else if (b === "lap" || b === "lap1") s = waktuLap(v as number, desimal, b === "lap1");
    else if (b === "daftar") { const y = (v as Nilai[]).map(teks); s = y.length < 2 ? y[0] ?? "" : `${y.slice(0, -1).join(", ")} ${isi["bahasa.dan"]} ${y[y.length - 1]}`; }
    else if (/^n\d/.test(b)) s = angka(v as number, b, desimal);
    else s = teks(v);
    return h ? huruf(s, h) : s;
  }
  const f = ((k: string | Pesan, n?: Record<string, Nilai>): string => {
    if (typeof k !== "string") { n = k.n; k = k.k; }
    const pola = (ucap ? isi[`${k}#ucap`] : undefined) ?? isi[k];
    return pola === undefined ? cadangan[k] ?? `[${k}]` : bagian(urai(pola), n ?? {});
  }) as Susun;
  f.teks = teks; f.desimal = desimal;
  return f;
}

const AKSEN: Record<string, string> = { a: "á", e: "é", i: "í", o: "ó", u: "ú", A: "Á", E: "É", I: "Í", O: "Ó", U: "Ú" };
/** Bahasa semu untuk uji: 40 persen lebih panjang, dan semua huruf hidupnya beraksen sehingga tulisan yang belum lewat katalog langsung terlihat. */
export function semu(isi: Katalog): Katalog {
  const panjangkan = (s: string) => { let utang = 0; return s.replace(/<\/?\w+>|[A-Za-z]+/g, (w) => { if (w[0] === "<") return w; utang += w.length * 0.4; const n = Math.floor(utang); utang -= n; return w.replace(/[aeiouAEIOU]/g, (c) => AKSEN[c]) + "é".repeat(n); }); };
  const ulang = (s: string): string => { let out = "", i = 0; while (i < s.length) { const j = s.indexOf("{", i); if (j < 0) return out + panjangkan(s.slice(i)); const q = tutup(s, j), [x, b = "", h] = pecah(s.slice(j + 1, q - 1)); out += panjangkan(s.slice(i, j)); if (b === "plural" || b === "select") { let c = "", a = 0; while (a < h.length) { const p = h.indexOf("{", a); if (p < 0) break; const z = tutup(h, p); c += `${h.slice(a, p)}{${ulang(h.slice(p + 1, z - 1))}}`; a = z; } out += `{${x}, ${b}, ${c}}`; } else out += s.slice(j, q); i = q; } return out; };
  return Object.fromEntries(Object.entries(isi).map(([k, v]) => [k, k.startsWith("bahasa.") || k.startsWith("tetap.") ? v : ulang(v)]));
}
