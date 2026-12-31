/** Riwayat pendek di memori peramban untuk panel: gap ke tetangga, dan jejak kaki. Hilang saat sesi berganti atau replay digeser mundur. */
import { gapKini } from "../susunan/serempak";
import { baca, dengar } from "./toko";

export interface TitikGap { t: number; d: number | null; b: number | null; kd: string; kb: string }
export interface TitikKaki { t: number; gas: number; rem: number; setir: number }
export const RIWAYAT = { gap: [] as TitikGap[], kaki: [] as TitikKaki[], uid: "" };
const G_LAMA = 480, K_LAMA = 14;   // detik
export function catatRiwayat() {
  const k = baca(), s = k.langsung; if (!s?.connected || s.session.session_uid === "0") return;
  const t = s.session.session_time, G = RIWAYAT.gap, K = RIWAYAT.kaki, a = G[G.length - 1], z = K[K.length - 1];
  if (RIWAYAT.uid !== s.session.session_uid || (z && (t < z.t - 0.5 || t > z.t + 20))) { RIWAYAT.uid = s.session.session_uid; G.length = K.length = 0; }
  if (!z || t - z.t >= 0.08) { K.push({ t, gas: s.player.throttle, rem: s.player.brake, setir: s.player.steer }); while (K.length && K[0].t < t - K_LAMA) K.shift(); }
  if (!a || t - a.t >= 1 || t < a.t) { const i = s.cars.findIndex((c) => c.is_player); G.push({ t, d: gapKini(k, "depan"), b: gapKini(k, "belakang"), kd: s.cars[i - 1]?.driver_short ?? "", kb: s.cars[i + 1]?.driver_short ?? "" }); while (G.length && G[0].t < t - G_LAMA) G.shift(); }
}
dengar(catatRiwayat);
