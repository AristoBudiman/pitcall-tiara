/** Rekaman versi 1 berisi kalimat Indonesia. Di sini kalimatnya dibaca balik menjadi kunci dan nilai dengan pola yang sama dengan yang dulu menyusunnya,
 *  jadi bisa ditampilkan dalam bahasa yang aktif. Yang tidak dikenali (naskah Gemini, jawaban lisan) dibiarkan apa adanya. */
import type { Hitungan, Jawaban, Kejadian, Radio, Rapat } from "../sumber/toko";
import { katalogIndonesia as K, type Teks } from "./index";
import { urai, type Nilai, type Pesan } from "./susun";

type Tangkap = { x: string; jenis: "angka" | "bebas" | "daftar" | "pesan"; daftar?: string; };
type Tetap = [string, Nilai];
interface Pola { k: string; re: RegExp; t: Tangkap[]; tetap: Tetap[]; berat: number }
const aman = (s: string) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
const daftar = (n: string) => Object.entries(K).filter(([k]) => k.startsWith(`${n}.`)).map(([k, v]) => [k.slice(n.length + 1), v] as const);

/** Semua bentuk jadi sebuah pola: tiap cabang select dan plural menjadi satu bentuk. */
function bentuk(p: ReturnType<typeof urai>, lalu: { s: string; t: Tangkap[]; tetap: Tetap[]; berat: number }[] = [{ s: "", t: [], tetap: [], berat: 0 }], pagar = ""): typeof lalu {
  for (const b of p) {
    if (typeof b === "string") { lalu = lalu.map((l) => ({ ...l, s: l.s + aman(b).replaceAll("#", pagar || "#"), berat: l.berat + b.replace(/\s/g, "").length })); continue; }
    if (b.c) { lalu = Object.entries(b.c).flatMap(([n, isi]) => bentuk(isi, lalu.map((l) => ({ ...l, tetap: [...l.tetap, ...(n === "other" ? [] : [[b.x, n === "ya" ? true : n === "tidak" ? false : n === "kosong" ? null : n] as Tetap])] })), "(?:[\\d,]+)")); continue; }
    const jenis: Tangkap["jenis"] = b.b[0] === "@" ? "daftar" : /^n\d/.test(b.b) ? "angka" : b.b === "_" || b.b === "^" || b.x === "rencana" || b.x === "judul" ? "pesan" : "bebas", isi = b.b[0] === "@" ? daftar(b.b.slice(1)).map(([, v]) => aman(v)).join("|") : jenis === "angka" ? "[−+-]?\\d+(?:,\\d+)?" : ".+?";
    lalu = lalu.map((l) => ({ ...l, s: `${l.s}(${isi})`, t: [...l.t, { x: b.x, jenis, daftar: b.b[0] === "@" ? b.b.slice(1) : undefined }] }));
  }
  return lalu;
}
const siap = new Map<string, Pola[]>(), ingat = new Map<string, Teks>();
const pola = (awal: string) => { let P = siap.get(awal); if (!P) { P = Object.entries(K).filter(([k]) => k === awal || k.startsWith(`${awal}.`)).flatMap(([k, v]) => bentuk(urai(v)).filter((b) => b.berat >= 2 || b.t.some((t) => t.jenis === "pesan")).map((b) => ({ k, re: new RegExp(`^${b.s}$`, "i"), t: b.t, tetap: b.tetap, berat: b.berat }))).sort((a, b) => b.berat - a.berat); siap.set(awal, P); } return P; };
const bilangan = (s: string) => Number(s.replace("−", "-").replace(",", "."));

/** Pesan dari sebuah kalimat, atau kalimatnya sendiri. awal: bagian katalog yang boleh dipakai, yang paling khusus lebih dulu. */
export function angkat(x: Teks, ...awal: string[]): Teks {
  if (typeof x !== "string" || !x) return x;
  const kunci = `${awal.join()}|${x}`, ada = ingat.get(kunci); if (ada !== undefined) return ada;
  let out: Teks = x;
  cari: for (const a of awal) for (const p of pola(a)) {
    const m = p.re.exec(x); if (!m) continue;
    const n: Record<string, Nilai> = Object.fromEntries(p.tetap);
    let sah = true;
    p.t.forEach((c, i) => {
      const s = m[i + 1];
      if (c.jenis === "angka") n[c.x] = bilangan(s);
      else if (c.jenis === "daftar") n[c.x] = daftar(c.daftar!).find(([, v]) => v.toLowerCase() === s.toLowerCase())?.[0] ?? s;
      else if (c.jenis === "pesan") { const y = angkat(s[0].toUpperCase() + s.slice(1), "rencana", "alasan", "kejadian"); if (typeof y === "string") sah = false; n[c.x] = y; }
      else n[c.x] = /^\d+$/.test(s) ? Number(s) : angkat(s, "tempat");
    });
    if (!sah) continue;
    out = { k: p.k, n } satisfies Pesan; break cari;
  }
  ingat.set(kunci, out);
  return out;
}
const kode = (n: string, v: string) => daftar(n).find(([, x]) => x === v)?.[0] ?? v;
const jawaban = (j: Jawaban): Jawaban => ({ ...j, jawab: angkat(j.jawab, `arti.${j.kunci}`, "rencana"), lanjut: j.lanjut && angkat(j.lanjut, `arti.${j.kunci}`, "alasan"), bukti: j.bukti.map((b) => ({ ...b, nama: angkat(b.nama, "bukti"), nilai: angkat(b.nilai, "nilai"), banding: angkat(b.banding, "banding") })) });
const RADIO = ["rapat", "peringatan", "aba"];
export const angkatHitungan = (h: Hitungan): Hitungan => ({
  ...h, arti: h.arti && { ...h.arti, jawab: h.arti.jawab.map(jawaban) }, rusak: h.rusak.map((r) => ({ ...r, bagian: kode("bagian", r.bagian) })),
  ban: h.ban && { ...h.ban, terpanas: h.ban.terpanas && { ...h.ban.terpanas, roda: kode("roda", h.ban.terpanas.roda) } }, pit: h.pit && { ...h.pit, rencana: angkat(h.pit.rencana, "rencana"), alasan: angkat(h.pit.alasan, "alasan") },
  lap_selesai: h.lap_selesai && { ...h.lap_selesai, di: h.lap_selesai.di && angkat(h.lap_selesai.di, "tempat") }, ucapan: h.ucapan?.teks ? { ...h.ucapan, teks: angkat(h.ucapan.teks, ...RADIO) } : h.ucapan,
});
export const angkatKejadian = (e: Kejadian): Kejadian => ({ ...e, judul: angkat(e.judul, "kejadian") });
export const angkatRapat = (r: Rapat): Rapat => {
  const di = [`rapat.${r.kejadian}`, "rapat", "alasan"];
  return { ...r, judul: angkat(r.judul, "kejadian"), keputusan: angkat(r.keputusan, ...di), radio: angkat(r.radio, ...di), baris: r.baris.map((b) => ({ ...b, ucapan: angkat(b.ucapan, ...di), alasan: angkat(b.alasan, ...di) })) };
};
export const angkatRadio = (r: Radio): Radio => (r.asal === "ptt" ? r : { ...r, teks: angkat(r.teks, ...RADIO) });
