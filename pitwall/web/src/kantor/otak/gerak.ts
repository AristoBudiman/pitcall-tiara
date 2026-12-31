/** Keadaan tampilan satu karakter. Otak menulis, komponen 3D membaca tiap bingkai. */
import type { Peran, V3 } from "../../tipe";

export type Benda = "" | "cangkir" | "telepon" | "tablet";
export interface Gerak {
  x: number; z: number; rot: number;
  klip: string; tempo: number;
  /** Naik turun badan di luar tinggi telapak klip (jok simulator lebih rendah dari lantai duduk biasa). */
  naik: number;
  benda: Benda;
  pandang: V3 | null;
  bicara: boolean;
  status: string;
}
export interface GerakKursi { x: number; z: number; rot: number }
export type SemuaGerak = Record<Peran, Gerak>;
export const SEKALI = new Set(["Duduk_Masuk", "Duduk_Keluar", "Ambil", "Setuju", "Minum", "Peregangan"]);
export interface UkuranKlip { sol: number; pantat: number; pinggulY: number; durasi: number; laju?: number }
export type Ukuran = Record<"f" | "m", Record<string, UkuranKlip>>;
