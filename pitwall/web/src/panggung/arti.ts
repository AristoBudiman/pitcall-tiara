/** Membaca jawaban server untuk tampilan, dan keadaan singkat tiap fitur untuk rel. */
import { adaKunci, td, tp, tx, type Nilai } from "../bahasa";
import { useSyncExternalStore } from "react";
import { dengarLap, lapRekaman, versiLap } from "../lap/rekam";
import { BISA } from "../sumber/mulai";
import { dangkal, pakai, type Jawaban, type Keadaan, type KunciArti } from "../sumber/toko";
import { gapKini, tetangga } from "../susunan/serempak";

export const useArti = () => pakai((k) => (k.langsung?.connected ? k.hitungan?.arti ?? null : null));
export const cari = (a: { jawab: Jawaban[] } | null | undefined, k: KunciArti) => a?.jawab.find((x) => x.kunci === k) ?? null;
/** Trek basah atau ban hujan: lap kering bukan pembanding yang adil. */
export const lapBasah = (k: Keadaan) => (k.langsung?.session.weather ?? 0) >= 3 || /Inter|Wet/i.test(k.langsung?.player.tyre_compound_name ?? "");
/** Selisih laju dengan lap terbaik di titik trek yang sama; null bila belum ada pembanding. */
export function bedaLaju(k: Keadaan): number | null {
  const p = k.langsung?.player, a = k.hitungan?.acuan;
  if (lapBasah(k) || !p || !a || p.lap_distance < 0 || p.pit_status) return null;
  const f = p.lap_distance / a.langkah, i = Math.floor(f), x = a.laju[i], y = a.laju[i + 1];
  return x === undefined || x < 0 ? null : Math.round(p.speed - (y === undefined || y < 0 ? x : x + (y - x) * (f - i)));
}

export type Tingkat = 0 | 1 | 2 | null;
export interface KeadaanFitur { teks: string; tingkat: Tingkat }
/** Nama terakhir dari kunci jawaban: "arti.ban.habis" menjadi "habis". Logika tidak pernah membaca kalimatnya. */
const sebutan = (j: Jawaban | null) => (j && typeof j.jawab !== "string" ? j.jawab.k.slice(j.jawab.k.lastIndexOf(".") + 1) : "");
const nilaiJawab = (j: Jawaban | null): Record<string, Nilai> => (j && typeof j.jawab !== "string" ? j.jawab.n ?? {} : {});

/** Satu frasa pendek yang benar-benar menggambarkan keadaan fitur saat ini. */
export function keadaanFitur(id: string, k: Keadaan, lap: number | null): KeadaanFitur {
  const s = k.langsung, hidup = !!s?.connected && s.session.session_uid !== "0", a = k.hitungan?.arti, h = k.hitungan, t = (n: KunciArti): Tingkat => cari(a, n)?.tingkat ?? null;
  const diam = (x: string): KeadaanFitur => ({ teks: x, tingkat: null });
  if (id === "pengaturan") return { teks: k.mode === "live" && BISA.tulis ? tx("keadaan.suara") : tx("keadaan.tampilan"), tingkat: 0 };
  // sepertiga lap pertama: kabar lap yang baru selesai, juga saat strip grafiknya mengalah pada keadaan genting
  const L = h?.lap_selesai; if (id === "analisis" && hidup && L && s && L.selisih !== null && L.lap === s.player.lap_num - 1 && s.player.lap_distance < s.session.track_length / 3) return { teks: tx("keadaan.lap_rugi", { lap: L.lap, rugi: L.selisih > 0, s: Math.abs(L.selisih) }), tingkat: L.selisih > 0.25 ? 1 : 0 };
  if (id === "analisis") return { teks: lap && lap > 1 ? tx("keadaan.lap_siap", { n: lap }) : tx("keadaan.lap_contoh"), tingkat: 0 };
  if (id === "radio") { const r = k.radio[0], bicara = !!s?.voice?.ptt_pressed; return { teks: bicara ? tx("keadaan.mendengar") : r && s && s.session.session_time - r.waktu < 12 ? tx("keadaan.bicara") : tx("keadaan.siap"), tingkat: bicara ? 1 : 0 }; }
  if (!hidup || !s) return diam(tx("keadaan.menunggu"));
  const p = s.player, i = s.cars.findIndex((c) => c.is_player), saya = s.cars[i], sc = s.session.safety_car_status;
  switch (id) {
    case "mengemudi": { const d = bedaLaju(k); return { teks: p.pit_status ? tx("keadaan.di_pit") : d === null ? tx("keadaan.gigi", { g: p.gear < 0 ? "R" : p.gear || "N" }) : Math.abs(d) < 3 ? tx("keadaan.setara") : tx("keadaan.beda_laju", { n: Math.abs(d), cepat: d > 0 }), tingkat: 0 }; }
    case "gap": { const x = Math.max(t("keadaan") ?? 0, t("ancaman") ?? 0) as 0 | 1 | 2; const arah = (t("ancaman") ?? 0) > (t("keadaan") ?? 0) || !tetangga(k, "depan") ? "belakang" : "depan", ms = gapKini(k, arah); return { teks: ms ? tx("keadaan.gap", { kode: tetangga(k, arah)!.driver_short, s: Math.abs(ms) / 1000 }) : tx("keadaan.sendirian"), tingkat: sc ? 0 : x }; }
    case "kejadian": { const e = k.kejadian[0]; return { teks: e ? (adaKunci("keadaan.kejadian", e.jenis) ? td("keadaan.kejadian", e.jenis) : tx("keadaan.kejadian.lain", { judul: e.judul })) : tx("keadaan.tenang"), tingkat: e && s.session.session_time - e.waktu < 15 ? (e.tingkat === "genting" ? 2 : e.tingkat === "penting" ? 1 : 0) : 0 }; }
    case "klasemen": { const awal = (s.lap_positions?.series as { car_index: number; positions: number[] }[] | undefined)?.find((x) => x.car_index === p.car_index)?.positions?.[0], d = awal ? awal - (saya?.position ?? awal) : 0; return { teks: tx("keadaan.posisi", { p: saya?.position ?? "–", arah: d > 0 ? "naik" : d < 0 ? "turun" : null, n: Math.abs(d) }), tingkat: 0 }; }
    case "lintasan": return { teks: sc === 1 ? tx("keadaan.sc") : sc === 2 ? tx("keadaan.vsc") : tx("keadaan.hijau"), tingkat: sc === 1 || sc === 2 ? 2 : 0 };
    case "strategi": { const g = h?.pit; return { teks: !g ? tx("keadaan.tanpa_pit") : g.aksi === "box" ? tx("keadaan.box") : g.aksi === "tahan" ? tx("keadaan.tahan") : g.aksi === "jadwal" ? tx("keadaan.jadwal", { rencana: g.rencana }) : g.aksi === "lanjut" ? tx("keadaan.finis") : tx("umum.menunggu_data"), tingkat: t("pit") }; }
    case "ban": { const j = cari(a, "ban"), b = sebutan(j); return { teks: !j || j.tingkat === null ? tx("umum.menunggu_data") : j.tingkat === 2 ? (b === "basah" ? tx("keadaan.ban_salah") : tx("keadaan.ban_habis")) : j.tingkat === 1 ? (b === "panas" ? tx("keadaan.ban_panas") : tx("keadaan.ban_hemat")) : b === "segar" ? tx("keadaan.ban_segar") : b === "aman_finis" ? tx("keadaan.ban_finis") : b === "aman" ? tx("keadaan.ban_sampai", { lap: nilaiJawab(j).lap }) : tp(j.jawab), tingkat: j?.tingkat ?? null }; }
    case "mobil": { const r = h?.rusak[0]; return { teks: r ? tx("keadaan.rusak", { bagian: r.bagian, pct: r.pct }) : t("mobil") ? tx("keadaan.gangguan") : tx("keadaan.utuh"), tingkat: t("mobil") }; }
    case "cuaca": { const c = h?.hujan; return { teks: !c ? tx("keadaan.tanpa_prakiraan") : c.tingkat === "hujan" ? tx("keadaan.hujan_kini") : c.menit ? tx("keadaan.hujan_menit", { n: Math.round(c.menit.v) }) : c.persen && c.persen.v >= 25 ? tx("keadaan.hujan_mungkin", { n: Math.round(c.persen.v) }) : tx("keadaan.kering"), tingkat: c && c.tingkat !== "aman" ? 1 : 0 }; }
    case "energi": { const j = cari(a, "energi"), b = sebutan(j); return { teks: !j || j.tingkat === null ? tx("umum.menunggu_data") : j.tingkat === 0 ? tx("keadaan.cukup") : b === "kurang" || b === "tipis" ? tx("keadaan.bbm") : tx("keadaan.baterai"), tingkat: j?.tingkat ?? null }; }
    case "pelatih": { const j = cari(a, "waktu"), n = nilaiJawab(j); return { teks: n.di && n.rugi !== undefined ? tx("keadaan.rugi_di", { di: n.di, rugi: n.rugi }) : j?.tingkat === null || !j ? tx("keadaan.dua_lap") : tx("keadaan.rapi"), tingkat: j?.tingkat ?? null }; }
    default: return diam("");
  }
}
/** Jumlah lap yang grafiknya siap dibuka dari sesi, simulasi, atau replay yang berjalan. */
export function useJumlahLap(): number { useSyncExternalStore(dengarLap, versiLap, versiLap); return lapRekaman().length; }
export const samaFitur = dangkal;
