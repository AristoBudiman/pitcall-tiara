import { formatLapTime } from "@lama/utils/format";
import { adaKunci, koma, td, tx } from "../../bahasa";
import type { CSSProperties } from "react";
import { KOMPON3 } from "../../kantor/Mobil";
import { dangkal, pakai } from "../../sumber/toko";
import type { CarRowPayload } from "../../tipe";

export type Buka = (tempat: string, asal?: HTMLElement) => void;
export const css = (v: Record<string, string | number | undefined>) => v as CSSProperties;
export { koma } from "../../bahasa";
/** Bilangan bertanda dengan tanda minus yang benar. */
export const tanda = (x: number, d = 1) => `${x < 0 ? "−" : "+"}${koma(Math.abs(x), d)}`;
export const detik = (ms: number | null | undefined) => (ms === null || ms === undefined ? "–" : koma(ms / 1000, ms < 99950 ? 1 : 0));
/** Waktu lap dengan koma atau titik menurut bahasanya; tanpa data hanya garis pendek. */
export const waktuLap = (ms: number | null | undefined, potong = 0) => (ms && ms > 0 ? formatLapTime(ms).replace(".", tx("bahasa.desimal")).slice(0, potong ? -potong : undefined) : "–");
/** Waktu yang sudah tersusun, memakai tanda desimal bahasanya; tanpa data hanya garis pendek. */
export const desimal = (s: string) => (/^-+[:.]/.test(s) ? "–" : s.replace(".", tx("bahasa.desimal")));
export const warnaKompon = KOMPON3;
export const hurufKompon = (n: string) => (/super/i.test(n) ? "SS" : (n[0] ?? "").toUpperCase());

const NOL = { hidup: false as const, player: null, session: null, cars: [] as CarRowPayload[] };
export const useSesi = () => pakai((k) => (k.langsung?.connected && k.langsung.session.session_uid !== "0" ? { hidup: true as const, player: k.langsung.player, session: k.langsung.session, cars: k.langsung.cars } : NOL), dangkal);
/** Nama cuaca dari game, dalam bahasa yang tampil. */
export const namaCuaca = (n: string | null | undefined) => { const k = (n ?? "").toLowerCase().replaceAll(" ", "_"); return adaKunci("cuaca", k) ? td("cuaca", k) : n || "–"; };
