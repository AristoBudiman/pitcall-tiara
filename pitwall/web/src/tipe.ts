/** Tipe bersama. Tipe telemetri diambil dari dashboard lama supaya hanya ada satu sumber. */
import { td } from "./bahasa";
export type { AlertThresholds, CarRowPayload, EventPayload, LiveSnapshot, PlayerPayload, SessionPayload, VoiceStatusPayload } from "@lama/types/telemetry";

export type Peran = "engineer" | "strategi" | "ban" | "cuaca" | "performa";
export const URUT_PERAN: Peran[] = ["engineer", "strategi", "ban", "cuaca", "performa"];
/** Nama dan bidangnya dibaca saat dipakai, jadi selalu dalam bahasa yang tampil. */
const peran = (p: Peran, x: { warna: string; tubuh: "f" | "m" }) => ({ ...x, get nama() { return td("peran", p, "nama"); }, get pendek() { return td("peran", p, "pendek"); }, get bidang() { return td("peran", p, "bidang"); } });
export const PERAN: Record<Peran, ReturnType<typeof peran>> = {
  engineer: peran("engineer", { warna: "#f2efe6", tubuh: "m" }),
  strategi: peran("strategi", { warna: "#f0b63f", tubuh: "f" }),
  ban: peran("ban", { warna: "#ff8a75", tubuh: "m" }),
  cuaca: peran("cuaca", { warna: "#7fc1f2", tubuh: "f" }),
  performa: peran("performa", { warna: "#9fd48b", tubuh: "m" }),
};

export type V2 = [number, number];
export type V3 = [number, number, number];
export interface TitikPos { p: V2; rot: number; jenis: "berdiri" | "duduk" | "sim"; klip?: string; kursi?: string; sofa?: boolean }
export interface DataKursi { p: V2; rot: number; mundur: number; putar: number }
export interface Tempat { p: V3; n: V3; w: number; h: number; penjaga: Peran }
export interface DataGarasi {
  batas: [number, number, number, number]; pintu: V3; sekat: number; tinggi: number; pit: V2;
  pos: Record<string, TitikPos>;
  kursi: Record<string, DataKursi>;
  rintangan: [number, number, number, number][];
  tempat: Record<string, Tempat>;
  benda: { langit: { p: V3; w: number; h: number }; meja: { p: V3; w: number; h: number }; mobil: { p: V3 }; lintasan_pit: { x: number; z0: number; z1: number; lantai: number; henti: number; luar: number } };
  lampu: { pos: V3; warna: string; kuat: number; jarak: number }[];
  halo: { pos: V3; r: number; warna: string; kuat: number }[];
  lightmap: Record<"Garasi" | "Istirahat" | "Luar", number>;
  aksen: Record<"Garasi" | "Istirahat" | "Luar", number>;
}
