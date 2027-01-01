/** Pilihan pengguna, disimpan di browser. */
import { useSyncExternalStore } from "react";

export type NamaSusunan = "santai" | "balapan" | "rapat";
export type PanelBalapan = "klasemen" | "radio";
export type PilihPanggung = "otomatis" | "lintasan" | "mobil";
export interface Setelan {
  tim: string; // "otomatis" atau warna hex
  porsi: number; // persen lebar garasi saat Balapan
  kunci: NamaSusunan | null;
  otomatis: boolean;
  panel: Record<PanelBalapan, boolean>;
  sutradara: boolean;
  kecerahan: number; teks: number; putar: number;
  cerewet: "diam" | "penting" | "ramai";
  suasana: string; // suasana garasi dari PitCall Pro; kosong = bawaan
  hemat: boolean; fps: 0 | 30 | 60; peta2d: boolean;
  panggung: PilihPanggung; spion: "otomatis" | "nyala" | "mati"; strip: boolean; // panggung dikunci atau mengikuti keadaan, spion, dan strip grafik yang disematkan
  kamera: "siaran" | "semua" | "ikuti" | "duel" | "atas"; kenal: boolean; // kenal: perkenalan sudah pernah tampil
}
const AWAL: Setelan = { tim: "otomatis", porsi: 39, kunci: null, otomatis: true, panel: { klasemen: true, radio: true }, sutradara: true, kecerahan: 1, teks: 1, putar: 0, cerewet: "ramai", suasana: "", hemat: false, fps: 60, peta2d: false, panggung: "otomatis", spion: "otomatis", strip: false, kamera: "siaran", kenal: false };
const KUNCI = "pitwall-setelan";
let s: Setelan = (() => { try { const j = JSON.parse(localStorage.getItem(KUNCI) ?? "{}"); if ("rancangan" in j) return { ...AWAL, kenal: !!j.kenal }; /* sekali saja, permintaan pemakai 31 Des 2026: "rancangan" hanya ada di setelan lama dan tidak ditulis lagi */ return { ...AWAL, ...j, panel: { ...AWAL.panel, ...j.panel } }; } catch { return AWAL; } })();
const L = new Set<() => void>();
export const setelan = () => s;
export function ubah(p: Partial<Setelan>) { s = { ...s, ...p }; try { localStorage.setItem(KUNCI, JSON.stringify(s)); } catch { /* penyimpanan penuh atau diblokir */ } L.forEach((f) => f()); }
/** Yang dikembalikan tombol Utama. Suara, bahasa, mode hemat, kecerahan, dan ukuran teks sengaja tidak termasuk. */
const UTAMA: Partial<Setelan> = { kunci: null, otomatis: true, panggung: "otomatis", kamera: "siaran", spion: "otomatis", strip: false };
export const pulangkan = () => ubah(UTAMA);
export const diUtama = () => (Object.keys(UTAMA) as (keyof Setelan)[]).every((k) => s[k] === UTAMA[k]);
export const ulangSetelan = () => ubah(AWAL);
export const useSetelan = () => useSyncExternalStore((f) => { L.add(f); return () => { L.delete(f); }; }, setelan, setelan);
