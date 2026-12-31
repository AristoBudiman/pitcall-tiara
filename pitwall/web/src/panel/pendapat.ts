/** Satu kalimat pendapat penjaga data, disusun dari hitungan server. Tanpa data, tidak ada pendapat. */
import { tx } from "../bahasa";
import type { Keadaan } from "../sumber/toko";
import { jarak } from "../susunan/serempak";

export function pendapat(id: string, k: Keadaan): string | null {
  const h = k.hitungan, s = k.langsung;
  if (!s?.connected || !h) return null;
  const p = s.player, b = h.ban, g = h.gap;
  switch (id) {
    case "ban": return b?.aus ? (b.aus.v >= k.ambang.tyre_wear_pct ? tx("pendapat.ban_lewat") : b.sisa ? tx("pendapat.ban_kuat", { ban: p.tyre_compound_name, lap: Math.round(b.sisa.v) }) : tx("pendapat.ban_belum")) : null;
    case "gap": case "klasemen": { const d = g.depan; if (!d?.ms) return p.position === 1 ? tx("pendapat.memimpin") : null; return d.tren && Math.abs(d.tren.v) >= 0.05 ? tx("pendapat.gap_tren", { kode: d.kode, dekat: d.tren.v < 0, s: Math.abs(d.tren.v) }) : tx("pendapat.gap_stabil", { kode: d.kode }); }
    case "strategi": return h.pit ? tx("pendapat.strategi", { rencana: h.pit.rencana, alasan: h.pit.alasan }) : tx("pendapat.tanpa_pit");
    case "cuaca": return !h.hujan ? tx("pendapat.tanpa_prakiraan") : h.hujan.tingkat === "hujan" ? tx("pendapat.trek_basah") : h.hujan.menit ? tx("pendapat.hujan_menit", { menit: Math.round(h.hujan.menit.v) }) : tx("pendapat.tanpa_hujan");
    case "energi": return !h.bbm ? null : h.bbm.status === "kurang" ? tx("pendapat.bbm_kurang") : h.bbm.status === "tipis" ? tx("pendapat.bbm_tipis") : tx("pendapat.bbm_aman");
    case "mobil": return h.rusak.length ? tx("pendapat.rusak", { bagian: h.rusak[0].bagian, pct: h.rusak[0].pct, ganti: h.rusak[0].pct >= 40 }) : tx("pendapat.mobil_utuh");
    case "mengemudi": case "analisis": return h.lap?.selisih ? (h.lap.selisih.v <= 0.05 ? tx("pendapat.lap_setara") : tx("pendapat.lap_lambat", { s: h.lap.selisih.v })) : null;
    case "pelatih": { const c = s.coach?.worst_corners?.[0]; return c && c.time_loss_s > 0.03 ? tx("pendapat.rugi_di", { di: c.name }) : null; }
    case "kejadian": { const e = k.kejadian[0]; return e ? tx("pendapat.kejadian", { judul: e.judul, lap: e.lap }) : tx("pendapat.kejadian_kosong"); }
    case "radio": return s.voice?.ptt_pressed ? tx("pendapat.mendengar") : tx("pendapat.tanya");
    case "lintasan": { const sc = s.session.safety_car_status; if (sc === 1 || sc === 2) return tx("pendapat.tidak_hijau"); const J = jarak(k), j = s.cars.findIndex((c) => c.is_player), dekat = s.cars.filter((c, i) => i !== j && Math.abs(i - j) <= 3 && Math.abs(J.get(c.car_index)?.aku ?? 1e9) < 3000).length; return dekat ? tx("pendapat.dekat", { n: dekat }) : tx("pendapat.sendiri"); }
    case "pengaturan": return tx("pendapat.pengaturan");
    default: return null;
  }
}
