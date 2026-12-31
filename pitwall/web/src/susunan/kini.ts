/** Satu sumber untuk angka dan ucapan yang tampil di beberapa tempat sekaligus: kalimat utama, garis duel, monitor di garasi, dan panel. */
import { tx } from "../bahasa";
import type { Keadaan, Radio } from "../sumber/toko";

/** Keadaan sumber data dalam kata biasa. siap: tinggal menunggu game. tingkat 2: butuh tindakan. */
export interface Sumber { kata: string; judul: string; rinci: string; tingkat: 0 | 1 | 2; siap: boolean }
export function sumberKini(k: Keadaan): Sumber {
  const x = (kata: string, judul: string, rinci: string, tingkat: 0 | 1 | 2 = 0, siap = false): Sumber => ({ kata, judul, rinci, tingkat, siap });
  if (k.mode !== "replay" && k.sambung === "menyambung") return x(tx("sumber.menyambung.kata"), tx("sumber.menyambung.judul"), tx("sumber.menyambung.rinci"), 1);
  if (k.mode !== "replay" && k.sambung === "putus") return x(tx("sumber.putus.kata"), tx("sumber.putus.judul"), tx("sumber.putus.rinci"), 2);
  if (k.mode === "live") {
    const t = k.telemetri;
    if (!k.hulu) return t?.keadaan === "gagal" ? x(tx("sumber.gagal.kata"), tx("sumber.gagal.judul"), tx("sumber.gagal.rinci", { sebab: t.sebab }), 2) : x(tx("sumber.menyala.kata"), tx("sumber.menyala.judul"), t?.sebab ? tx("sumber.menyala.sebab", { sebab: t.sebab }) : tx("sumber.menyala.rinci"), 1);
    if (!k.langsung?.connected) return x(tx("sumber.game.kata"), tx("sumber.game.judul"), tx("sumber.game.rinci"), 0, true);
    if (k.langsung.session.session_uid === "0") return x(tx("sumber.sesi.kata"), tx("sumber.sesi.judul"), tx("sumber.sesi.rinci"), 0, true);
  }
  return x("", tx("sumber.istirahat.judul"), tx("sumber.istirahat.rinci"));
}

/** Ucapan terakhir selama masih benar. Server menilainya terhadap data; tanpa penilaian, hanya umurnya yang dihitung. */
export function ucapanKini(k: Keadaan): Radio | null {
  const r = k.radio[0], u = k.hitungan?.ucapan;
  if (!r || !k.langsung?.connected) return null;
  if (u && u.id === r.id) return u.benar ? r : null;
  const umur = k.langsung.session.session_time - r.waktu; return umur >= -1 && umur < 20 ? r : null;
}
/** Kejadian terakhir yang masih menggambarkan keadaan sekarang; posisi lama tidak ditulis seolah posisi sekarang. */
export function kejadianKini(k: Keadaan) {
  const s = k.langsung; if (!s?.connected) return null;
  const P = s.cars.find((c) => c.is_player)?.position, sc = s.session.safety_car_status;
  return k.kejadian.find((e) => { const umur = s.session.session_time - e.waktu; if (umur < -1 || umur > 60) return false; if (e.jenis === "posisi") return e.data.ke === P; if (e.jenis === "safety_car") return sc === 1 || sc === 2; if (e.jenis === "hijau") return !sc; return true; }) ?? null;
}
