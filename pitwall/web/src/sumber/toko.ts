/** Satu toko data untuk seluruh aplikasi. Pengisinya (WebSocket atau pemutar replay) ada di berkas lain. */
import { useRef, useSyncExternalStore } from "react";
import type { Teks } from "../bahasa";
import type { AlertThresholds, LiveSnapshot, Peran } from "../tipe";

export type Mode = "live" | "simulasi" | "replay" | "contoh";
export type Suasana = "santai" | "siaga" | "kerja";
/** Angka turunan server. `est` = perkiraan; null = datanya tidak ada. */
export type Angka = { v: number; est?: boolean } | null;

export type Roda = "RL" | "RR" | "FL" | "FR";
export type KunciArti = "keadaan" | "ancaman" | "ban" | "pit" | "waktu" | "energi" | "mobil";
export interface Bukti { nama: Teks; nilai: Teks; banding: Teks; arah?: "baik" | "buruk" }
/** Jawaban server atas satu pertanyaan pembalap. tingkat: 0 aman, 1 perhatikan, 2 bertindak, null belum tahu. */
export interface Jawaban { kunci: KunciArti; penjaga: Peran; panel: string; tingkat: 0 | 1 | 2 | null; jawab: Teks; lanjut: Teks; bobot: number; bukti: Bukti[] }
export interface Hitungan {
  arti?: { utama: KunciArti; dukung?: KunciArti[]; jawab: Jawaban[] } | null;
  /** Panggung yang dipilih server, bagian mobil yang dibahas, dan apakah ucapan radio terakhir masih benar. */
  panggung?: { mode: "lintasan" | "mobil"; sebab: string; bagian: KunciArti[] };
  ucapan?: { id: string; benar: boolean; teks?: Teks; bahasa?: string } | null;
  acuan?: { langkah: number; ms: number; laju: number[]; gas: number[]; rem: number[] } | null;
  /** Lap yang baru selesai, dan tempat waktunya paling banyak hilang. selisih null = lap acuan pertama. */
  lap_selesai?: { lap: number; ms: number; selisih: number | null; di: Teks | null; meter: number | null; rugi: number | null } | null;
  suasana: Suasana;
  ban: { aus: Angka; laju: Angka; sisa: Angka; terpanas: { roda: Roda | string; suhu: number } | null } | null;
  gap: Record<"depan" | "belakang", { kode: string; nama: string; car_index: number; ms: Angka; tren: Angka; ban: string; umur: number } | null>;
  pit: { loss: Angka; keluar: Angka; undercut: { kode: string; car_index: number; untung: Angka; dipakai: boolean } | null; rencana: Teks; alasan: Teks; aksi: "box" | "jadwal" | "tahan" | "lanjut" | "pantau"; sebab: string; lap: Angka; lap_hujan: Angka; ban: string } | null;
  hujan: { persen: Angka; menit: Angka; tingkat: "aman" | "waspada" | "dekat" | "hujan" } | null;
  bbm: { lebih: Angka; status: "aman" | "tipis" | "kurang" } | null;
  ers: { pct: Angka } | null;
  rusak: { /** kunci "bagian.*" */ bagian: string; pct: number }[];
  lap: { selisih: Angka } | null;
  /** Mobil terdekat di lintasan, terpisah dari klasemen. beda: lap tertinggal dariku (depan) atau unggul atasku (belakang). Tidak ada di replay lama. */
  lintas?: { jenis: "balap" | "latihan"; depan: MobilLintas | null; belakang: MobilLintas | null; beriring: number; biru: boolean; rugi?: number | null; tempat?: number | null; dilap: number; melewati: number; salip: number; disalip: number } | null;
}
export interface MobilLintas { kode: string; nama: string; car_index: number; posisi: number; beda: number; meter: number; detik: number }
export interface Kejadian { id: string; jenis: string; judul: Teks; waktu: number; lap: number; tingkat: "info" | "penting" | "genting"; agent: Peran[]; data: Record<string, number | string | null> }
export interface Baris { agent: Peran; ucapan: Teks; alasan: Teks; data: string[] }
export interface Rapat { id: string; kejadian: string; judul: Teks; baris: Baris[]; keputusan: Teks; radio: Teks; sumber: "aturan" | "gemini"; /** bahasa naskah jadi dari Gemini */ bahasa?: string; waktu: number }
export interface Radio { id: string; teks: Teks; /** bahasa teks jadi */ bahasa?: string; asal: "rapat" | "ptt" | "otomatis" | "santai"; tanya?: string; waktu: number }

export interface Keadaan {
  mode: Mode;
  sambung: "menyambung" | "tersambung" | "putus";
  /** Sumber data di balik server (aplikasi lama) menyala atau tidak. */
  hulu: boolean;
  /** Dari server: aplikasi telemetri sedang menyala, siap, atau gagal beserta sebabnya. */
  telemetri?: { keadaan: "menyala" | "siap" | "gagal"; sebab: Teks | null };
  langsung: LiveSnapshot | null;
  /** Suara kru dibisukan; dari server, jadi sama di semua layar. */
  bisu: boolean;
  hz: number;
  ambang: AlertThresholds;
  hitungan: Hitungan | null;
  kejadian: Kejadian[];
  rapat: Rapat | null;
  radio: Radio[];
  kuota: { balapan: number; batas_balapan: number; hari: number; batas_hari: number; status: Teks } | null;
}

export const AMBANG: AlertThresholds = { tyre_wear_pct: 60, tyre_temp_high_c: 110, brake_temp_high_c: 1000, fuel_laps_margin: 0.3, drs_gap_s: 1, rain_warning_min: 5, steering_lock_deg: 360 };

let isi: Keadaan = { mode: "contoh", sambung: "menyambung", hulu: false, bisu: false, langsung: null, hz: 0, ambang: AMBANG, hitungan: null, kejadian: [], rapat: null, radio: [], kuota: null };
const pendengar = new Set<() => void>();

export const baca = () => isi;
export function isikan(p: Partial<Keadaan>) {
  isi = { ...isi, ...p };
  pendengar.forEach((f) => f());
}
export const dengar = (f: () => void) => { pendengar.add(f); return () => { pendengar.delete(f); }; };

/** Baca sebagian toko; komponen hanya menggambar ulang bila hasil pilihannya berubah. */
/** Dua daftar kosong dianggap sama. Tanpa itu `?? []` selalu tampak baru dan React berputar tanpa akhir selama datanya belum ada. */
const setara = (a: unknown, b: unknown) => Object.is(a, b) || (Array.isArray(a) && Array.isArray(b) && !a.length && !b.length);
export function pakai<T>(pilih: (k: Keadaan) => T, sama: (a: T, b: T) => boolean = setara): T {
  const lalu = useRef<{ v: T } | null>(null);
  const ambil = () => {
    const v = pilih(isi);
    if (lalu.current && sama(lalu.current.v, v)) return lalu.current.v;
    lalu.current = { v };
    return v;
  };
  return useSyncExternalStore(dengar, ambil, ambil);
}
export const dangkal = <T extends object>(a: T, b: T) => a === b || (!!a && !!b && Object.keys(a).length === Object.keys(b).length && (Object.keys(a) as (keyof T)[]).every((k) => setara(a[k], b[k])));
