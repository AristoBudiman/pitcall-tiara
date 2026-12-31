/** Obrolan santai. Pendek, bervariasi, dan sengaja tanpa angka balapan. Kalimatnya di katalog bahasa bagian "obrolan"; di sini hanya jumlah barisnya. */
import type { Teks } from "../../bahasa";
import type { Peran } from "../../tipe";

const satu = (jalur: string, n: number): Teks[] => Array.from({ length: n }, (_, i) => ({ k: `obrolan.${jalur}.${i}` }));
const grup = (jalur: string, n: number[]): Teks[][] => n.map((m, i) => satu(`${jalur}.${i}`, m));
export const UMUM = grup("umum", [3, 2, 2, 2, 2, 3, 2, 2, 2, 2, 2, 2, 2, 3]);
export const KHAS: Partial<Record<Peran, Teks[][]>> = { cuaca: grup("khas.cuaca", [3, 2]), performa: grup("khas.performa", [2, 2]), ban: grup("khas.ban", [2, 2]), strategi: grup("khas.strategi", [3, 2]), engineer: grup("khas.engineer", [2, 2]) };
/** Ucapan sendirian. */
export const SENDIRI: Partial<Record<Peran, Teks[]>> = { cuaca: satu("sendiri.cuaca", 2), performa: satu("sendiri.performa", 2), ban: satu("sendiri.ban", 2), strategi: satu("sendiri.strategi", 2), engineer: satu("sendiri.engineer", 2) };
export const TELEPON = satu("telepon", 4);
