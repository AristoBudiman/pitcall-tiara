/** Daftar data yang bisa dibuka: letaknya di garasi, penjaganya, dan kata yang dipakai mencarinya. */
import { td } from "../bahasa";
import { createElement, lazy, useState, type ComponentType } from "react";
import type { Peran } from "../tipe";

export interface IsiProps { penuh: boolean; buka: (t: string, e?: HTMLElement) => void }
/** Bila modulnya sudah dipersiapkan, isi langsung tampil di bingkai pertama; lazy selalu menunggu satu putaran walau modulnya sudah ada. */
const muat = <T extends string>(f: () => Promise<Record<T, ComponentType<IsiProps>>>, n: T): ComponentType<IsiProps> => {
  const Tunggu = lazy(async () => ({ default: (await f())[n] }));
  return function Isi(p: IsiProps) { const [C] = useState(() => ((SIAP.get(f) as Record<T, ComponentType<IsiProps>> | undefined)?.[n] ?? Tunggu) as ComponentType<IsiProps>); return createElement(C, p); };
};
const SIAP = new Map<unknown, unknown>();
const baca = () => import("./isi/Baca"), balap = () => import("./isi/Balap"), lama = () => import("./isi/Lama");
import daftarAksi from "../../../aksi/daftar.json";
export interface Entri { judul: string; tempat: string; penjaga: Peran; isi: ComponentType<IsiProps>; kata: string; tombol?: string; lebar?: boolean }
const ISI: Record<string, Omit<Entri, "judul" | "kata">> = {
  mengemudi: { tempat: "mengemudi", penjaga: "engineer", isi: muat(baca, "Mengemudi") },
  ban: { tempat: "ban", penjaga: "ban", isi: muat(baca, "Ban") },
  energi: { tempat: "energi", penjaga: "performa", isi: muat(baca, "Energi") },
  klasemen: { tempat: "klasemen", penjaga: "strategi", isi: muat(balap, "Klasemen"), lebar: true },
  gap: { tempat: "gap", penjaga: "engineer", isi: muat(baca, "Gap") },
  lintasan: { tempat: "lintasan", penjaga: "strategi", isi: muat(balap, "Lintasan"), lebar: true },
  strategi: { tempat: "strategi", penjaga: "strategi", isi: muat(balap, "Strategi") },
  cuaca: { tempat: "cuaca", penjaga: "cuaca", isi: muat(balap, "Cuaca") },
  mobil: { tempat: "mobil", penjaga: "ban", isi: muat(baca, "Mobil") },
  analisis: { tempat: "analisis", penjaga: "performa", isi: muat(lama, "Analisis"), lebar: true },
  pelatih: { tempat: "pelatih", penjaga: "performa", isi: muat(lama, "Pelatih") },
  kejadian: { tempat: "kejadian", penjaga: "engineer", isi: muat(balap, "Kejadian") },
  radio: { tempat: "radio", penjaga: "engineer", isi: muat(balap, "PanelRadio") },
  pengaturan: { tempat: "pengaturan", penjaga: "engineer", isi: muat(lama, "Pengaturan"), lebar: true },
};
/** Judul dan kata carinya dibaca saat dipakai, jadi selalu dalam bahasa yang tampil. */
export const DAFTAR: Record<string, Entri> = Object.fromEntries(Object.entries(ISI).map(([id, e]) => [id, { ...e, tombol: (daftarAksi as { id: string; tombol?: string }[]).find((a) => a.id === id)?.tombol, get judul() { return td("fitur", id, "judul"); }, get kata() { return td("fitur", id, "kata"); } }]));
/** Benda lain di garasi yang membuka data yang sama. */
export const SAMA: Record<string, string> = { lintasan2d: "lintasan", cuaca_kecil: "cuaca", rakban: "ban", tv: "klasemen", sim: "pelatih" };
export const siapkan = () => { for (const f of [baca, balap, lama]) void f().then((m) => SIAP.set(f, m)); };
