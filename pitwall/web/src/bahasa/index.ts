/** Bahasa yang sedang tampil. Semua tulisan di layar lewat tx() atau tp(); katalognya di pitwall/bahasa/, satu berkas untuk satu bahasa. */
import { useSyncExternalStore } from "react";
import en from "../../../bahasa/en.json";
import id from "../../../bahasa/id.json";
import suara from "../../../bahasa/suara.json";
import { adalahPesan, penyusun, ratakan, semu, type Nilai, type Pesan, type Susun } from "./susun";

export { adalahPesan, type Nilai, type Pesan };
/** Pesan (kunci dan nilai) atau tulisan jadi: naskah Gemini, jawaban lisan, dan rekaman lama. */
export type Teks = Pesan | string;
type Jalur<T, A extends string = ""> = { [K in keyof T & string]: T[K] extends string ? `${A}${K}` : Jalur<T[K], `${A}${K}.`> }[keyof T & string];
/** Kunci yang salah tulis atau belum ada di katalog menggagalkan build. */
export type Kunci = Jalur<typeof id>;
/** Bahasa ketiga: tambahkan berkasnya di pitwall/bahasa/, lalu impor di sini. Langkah lengkapnya di docs/BAHASA.md. */
const KATALOG: Record<string, Record<string, string>> = { id: ratakan(id), en: ratakan(en) };
const S: Record<string, Susun> = Object.fromEntries(Object.entries(KATALOG).map(([k, v]) => [k, penyusun(v, KATALOG.id)]));
export const BAHASA = Object.keys(KATALOG).map((kode) => ({ kode, nama: KATALOG[kode]["bahasa.nama"] }));
export const katalogIndonesia = KATALOG.id;

/** Pilihan suara Edge per bahasa. Indonesia tidak ada di sini: suaranya mengikuti setelan aplikasi telemetri. */
export const SUARA = suara as Record<string, { id: string; nama: string; aksen: string }[]>;

export interface Pilihan { pilih: string; layar: string; pilih_kru: string; kru: string; windows: string; suara?: string }
const SIMPAN = "pitwall-bahasa", paksa = new URLSearchParams(location.search).get("bahasa");
if (paksa === "semu") S.semu = penyusun(semu(KATALOG.id), KATALOG.id);
const peramban = () => (navigator.languages ?? [navigator.language]).map((x) => x.slice(0, 2)).find((x) => S[x]) ?? "en";
const utuh = (p: Partial<Pilihan>): Pilihan => {
  const windows = p.windows && S[p.windows] ? p.windows : peramban(), pilih = p.pilih && S[p.pilih] ? p.pilih : "otomatis", layar = p.layar && S[p.layar] ? p.layar : pilih === "otomatis" ? windows : pilih, pilih_kru = p.pilih_kru && S[p.pilih_kru] ? p.pilih_kru : "sama";
  return { pilih, layar, pilih_kru, kru: pilih_kru === "sama" ? layar : pilih_kru, windows, suara: p.suara ?? "" };
};
let kini: Pilihan = (() => { try { return utuh(JSON.parse(localStorage.getItem(SIMPAN) ?? "{}")); } catch { return utuh({}); } })();
let T: Susun = S[paksa ?? ""] ?? S[kini.layar], kode = S[paksa ?? ""] ? paksa! : kini.layar;
const L = new Set<() => void>();
const tandai = () => { document.documentElement.lang = kode === "semu" ? "id" : kode; };
tandai();

/** Dipakai setiap ada kabar dari server. Tanpa muat ulang: hanya tulisannya yang digambar lagi. */
export function pasangBahasa(p: Partial<Pilihan> | undefined) {
  if (!p) return;
  const baru = utuh(p); if (JSON.stringify(baru) === JSON.stringify(kini)) return;
  kini = baru;
  try { localStorage.setItem(SIMPAN, JSON.stringify(kini)); } catch { /* penyimpanan penuh atau diblokir */ }
  if (!S[paksa ?? ""]) { kode = kini.layar; T = S[kode]; tandai(); }
  L.forEach((f) => f());
}
export const dengarBahasa = (f: () => void) => { L.add(f); return () => { L.delete(f); }; };
export const pilihanBahasa = () => kini;
export const bahasa = () => kode;
/** Akar aplikasi dan komponen memo memanggil ini supaya ikut digambar lagi saat bahasanya berganti. */
export const useBahasa = (): Pilihan => useSyncExternalStore(dengarBahasa, pilihanBahasa, pilihanBahasa);

export const tx = (k: Kunci, n?: Record<string, Nilai>): string => T(k, n);
/** Kunci yang baru diketahui saat berjalan, misalnya dari kode fitur: td("aksi", id, "nama"). */
export const td = (...k: (string | number)[]): string => T(k.join("."));
export const adaKunci = (...k: (string | number)[]): boolean => k.join(".") in KATALOG.id;
/** Pesan dari server, atau tulisan jadi yang ditampilkan apa adanya. */
export const tp = (x: Nilai): string => T.teks(x);
export const pesan = (k: Kunci, n?: Record<string, Nilai>): Pesan => (n ? { k, n } : { k });
export const koma = (x: number, d = 1): string => x.toFixed(d).replace(".", T.desimal);
export const bilangan = (x: number): string => x.toLocaleString(T("bahasa.lokal"));
export const tanggal = (x: number | string | Date, o?: Intl.DateTimeFormatOptions): string => new Date(x).toLocaleString(T("bahasa.lokal"), o);
/** Bahasa asal sebuah tulisan jadi bila berbeda dari yang tampil; null bila tidak perlu ditandai. */
export const asalBahasa = (x: Teks | null | undefined, dari?: string): string | null => { const b = typeof x === "string" ? dari ?? "id" : null; return b && b !== (kode === "semu" ? "id" : kode) ? b : null; };

/** Ganti bahasa untuk semua layar server ini; di situs statis hanya untuk peramban ini. */
export async function gantiBahasa(p: { bahasa?: string; bahasa_kru?: string; suara_kru?: string }, server: boolean): Promise<boolean> {
  if (server) {
    const r = await fetch("/pitwall/setelan", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(p) }).catch(() => null);
    if (!r?.ok) return false;
    pasangBahasa((await r.json() as { bahasa: Pilihan }).bahasa); return true;
  }
  pasangBahasa({ pilih: p.bahasa ?? kini.pilih, pilih_kru: p.bahasa_kru ?? kini.pilih_kru }); return true;
}
/** Sebelum gambar pertama: tanya server supaya layar tidak sempat tampil dalam bahasa lain. */
export async function siapkanBahasa() {
  if (!/^(localhost|\[|[\d.]+$)/.test(location.hostname)) return;
  const r = await fetch("/pitwall/status", { signal: AbortSignal.timeout(900) }).then((x) => (x.ok && /json/.test(x.headers.get("content-type") ?? "") ? x.json() : null)).catch(() => null) as { bahasa?: Pilihan } | null;
  pasangBahasa(r?.bahasa);
}
