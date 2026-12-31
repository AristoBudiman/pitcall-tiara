/** Isi monitor di garasi, digambar ke kanvas dari toko data. Semua angka nyata; bila datanya tidak ada, ditulis apa adanya. */
import { koma, tp, tx } from "../bahasa";
import { formatGear, tyreCompoundShort, WHEEL_FL, WHEEL_FR, WHEEL_RL, WHEEL_RR } from "@lama/utils/format";
import type { Keadaan } from "../sumber/toko";
import { gapKini, jarak, serempak, tulisDelta, tulisGap } from "../susunan/serempak";
import { ATAS, SAMPING } from "../gambar/bentuk-mobil";
import { RODA_ATAS } from "../gambar/Mobil2D";
import { trekSekarang } from "../lintasan/bentuk";
import { peristiwa } from "../panel/peristiwa";
import { namaCuaca, waktuLap } from "../susunan/alat/umum";
import { KOMPON3 } from "./Mobil";

type C = CanvasRenderingContext2D;
export const UKURAN_LAYAR: Record<string, [number, number]> = {
  strategi: [900, 385], cuaca: [480, 726], analisis: [480, 286], pelatih: [480, 286], laptop: [320, 199], tv: [720, 399], sim: [480, 280], sim_kiri: [440, 280], sim_kanan: [440, 280],
  ...Object.fromEntries(["kecepatan", "ban", "energi", "gap", "klasemen", "peta", "cuaca2", "kejadian"].map((k) => [k, [560, 307]])),
};
const W = { latar: "#0d1115", panel: "#191f26", tinta: "#f1f4f5", redup: "#9aa7b0", garis: "#2e3841", baik: "#6fd08c", awas: "#f4c04e", buruk: "#ff6a55", sejuk: "#6db6f0", isi: "#d7dee3", aksen: "#d9773f", teksAksen: "#0d1014" };
export const aturAksenLayar = (utama: string, teks: string) => { W.aksen = utama; W.teksAksen = teks; };

function teks(c: C, s: string, x: number, y: number, px: number, warna = W.tinta, rata: CanvasTextAlign = "left", tebal = 700) {
  c.font = `${tebal} ${px}px "Barlow Condensed"`; c.fillStyle = warna; c.textAlign = rata; c.fillText(s, x, y);
}
const kotak = (c: C, x: number, y: number, w: number, h: number, warna: string, r = 4) => { c.fillStyle = warna; c.beginPath(); c.roundRect(x, y, Math.max(0, w), h, r); c.fill(); };
/** Monitor tanpa data tetap menyebut isinya dengan huruf yang terbaca dari pandangan umum, bukan layar hitam. */
const kosong = (c: C, w: number, h: number, judul: string, tunggu = tx("keadaan.menunggu")) => { const q = Math.min(1.25, w / 560); teks(c, judul, w / 2, h / 2 + 4 * q, 76 * q, "#c9d2d8", "center"); teks(c, tunggu, w / 2, h / 2 + 58 * q, 44 * q, W.redup, "center", 600); };
const kepala = (c: C, s: string, w: number, kanan = "", warna = W.redup) => { teks(c, s, 18, 36, 27, W.redup, "left", 600); if (kanan) teks(c, kanan, w - 18, 36, 27, warna, "right", 600); };

// mobil dari model yang sama dengan gambar 2D lainnya; satuan sentimeter, hidung ke kanan
const BENTUK = new Map<string, Path2D>();
const isiBentuk = (c: C, d: string, warna: string) => { let b = BENTUK.get(d); if (!b) BENTUK.set(d, (b = new Path2D(d))); c.fillStyle = warna; c.fill(b, "evenodd"); };
function mobilSamping(c: C, x: number, y: number, sk: number, warna: string, kompon: string) {
  c.save(); c.translate(x, y); c.scale(sk, sk); isiBentuk(c, SAMPING.siluet, "#1a1f25"); isiBentuk(c, SAMPING.gelap, "#30373e");
  for (const b of ["badan", "sidepod", "sayap_blk", "sayap_dkn"] as const) isiBentuk(c, SAMPING[b], warna); isiBentuk(c, SAMPING.aksen, "#eef1f2"); isiBentuk(c, SAMPING.halo, "#14181c");
  for (const r of [-183, 160]) { c.beginPath(); c.arc(r, -36, 35.5, 0, 7); c.fillStyle = "#0c0e10"; c.fill(); c.beginPath(); c.arc(r, -36, 27, 0, 7); c.fillStyle = "#3d444b"; c.fill(); c.lineWidth = 8; c.strokeStyle = kompon; c.stroke(); }
  c.restore();
}
function mobilAtas(c: C, x: number, y: number, sk: number, ban: string[]) {
  c.save(); c.translate(x, y); c.scale(sk, sk); isiBentuk(c, ATAS.siluet, "#262e36"); for (const b of ["badan", "sidepod", "sayap_blk", "sayap_dkr", "sayap_dkn"] as const) isiBentuk(c, ATAS[b], "#4b5660"); isiBentuk(c, ATAS.halo, "#14181c");
  RODA_ATAS.forEach(([a, b, pj, l], i) => { c.beginPath(); c.roundRect(a - pj * 0.68, b * 1.2 - l * 0.68, pj * 1.36, l * 1.36, 12); c.fillStyle = "#07090b"; c.fill(); c.lineWidth = 9; c.strokeStyle = ban[i]; c.stroke(); });
  c.restore();
}

type P = (c: C, w: number, h: number, k: Keadaan, t: number) => void;
const pemain = (k: Keadaan) => (k.langsung?.connected ? k.langsung.player : null), pelan = (k: Keadaan) => { const s = serempak(k); return s?.connected ? s.player : null; };

const kecepatan: P = (c, w, h, k) => {
  const p = pemain(k);
  if (!p) return kosong(c, w, h, tx("layar.kecepatan"));
  for (let i = 0; i < 15; i++) kotak(c, 18 + i * ((w - 36) / 15), 14, (w - 36) / 15 - 6, 16, i < Math.round((p.rev_lights_percent / 100) * 15) ? (i < 10 ? W.isi : W.sejuk) : W.garis, 3);
  teks(c, String(p.speed), 18, 168, 148); teks(c, tx("layar.kmh"), 22, 204, 28, W.redup, "left", 600);
  kotak(c, w - 172, 46, 154, 160, W.panel, 8); teks(c, formatGear(p.gear), w - 95, 180, 150, W.aksen, "center");
  const b = (y: number, v: number, warna: string) => { kotak(c, 18, y, w - 36, 22, W.garis, 3); kotak(c, 18, y, (w - 36) * v, 22, warna, 3); };
  b(228, p.throttle, W.isi); b(262, p.brake, W.isi);
};
const ban: P = (c, w, h, k) => {
  const p = pelan(k);
  if (!p || !p.wheels.inner_temp.some((x) => x > 0)) return kosong(c, w, h, tx("fitur.ban.rel"), p ? tx("layar.ban_belum") : undefined);
  const T = p.wheels.inner_temp, A = p.wheels.wear, batas = k.ambang.tyre_temp_high_c, nada = (i: number) => (T[i] >= batas || A[i] > k.ambang.tyre_wear_pct ? W.buruk : T[i] >= batas - 7 ? W.awas : W.isi);
  teks(c, p.tyre_compound_name, w / 2, 40, 36, KOMPON3(p.tyre_compound_name), "center"); teks(c, tx("ban.umur", { n: p.tyre_age_laps }), w / 2, h - 16, 34, W.redup, "center", 600);
  mobilAtas(c, w / 2, h / 2 + 4, 0.47, [0, 1, 2, 3].map(nada));
  // tiap angka di sudut yang sama dengan rodanya: hidung mobil ke kanan
  ([[WHEEL_RL, 0, 0], [WHEEL_RR, 0, 1], [WHEEL_FL, 1, 0], [WHEEL_FR, 1, 1]] as const).forEach(([i, kanan, bawah]) => { const x = kanan ? w - 16 : 16, y = bawah ? h - 62 : 78, r = kanan ? "right" : "left"; teks(c, `${T[i]}°`, x, y, 76, T[i] >= batas ? W.buruk : W.tinta, r); teks(c, tx("layar.aus", { n: Math.round(A[i]) }), x, y + 38, 34, A[i] > k.ambang.tyre_wear_pct ? W.buruk : W.redup, r, 600); });
};
const energi: P = (c, w, h, k) => {
  const p = pelan(k);
  if (!p) return kosong(c, w, h, tx("fitur.energi.judul"));
  teks(c, tx("layar.ers"), 18, 62, 40, W.redup, "left", 600); teks(c, `${Math.round(p.ers_pct)}%`, w - 18, 72, 74, W.tinta, "right");
  kotak(c, 18, 90, w - 36, 34, W.garis); kotak(c, 18, 90, ((w - 36) * p.ers_pct) / 100, 34, W.isi);
  const l = p.fuel_remaining_laps;
  teks(c, tx("layar.fuel"), 18, 200, 40, W.redup, "left", 600); teks(c, tx("layar.lap_lebih", { tanda: l >= 0 ? "+" : "−", n: koma(Math.abs(l)) }), w - 18, 208, 66, l < 0 ? W.buruk : l < k.ambang.fuel_laps_margin ? W.awas : W.tinta, "right");
  teks(c, p.ers_deploy_mode_name, 18, 276, 34, W.redup, "left", 600); teks(c, p.drs ? tx("layar.drs_aktif") : p.drs_allowed ? tx("layar.drs_siap") : tx("layar.drs_mati"), w - 18, 276, 34, p.drs || p.drs_allowed ? W.tinta : W.redup, "right", 600);
};
const gap: P = (c, w, h, k) => {
  const s = serempak(k), i = s?.cars.findIndex((x) => x.is_player) ?? -1;
  if (!s?.connected || i < 0) return kosong(c, w, h, tx("fitur.gap.rel"));
  const d = s.cars[i - 1], b = s.cars[i + 1], a = s.cars[i];
  teks(c, `P${a.position}`, 18, 196, 170, W.aksen);
  ([[d, gapKini(k, "depan"), "layar.tanpa_depan"], [b, gapKini(k, "belakang"), "layar.tanpa_belakang"]] as const).forEach(([m, g, n], j) => {
    const x = w * 0.43, y = j * (h / 2);
    if (!m) return teks(c, tx(n), x, y + 88, 34, W.redup, "left", 600);
    mobilSamping(c, x + 92, y + 136, 0.34, m.team_color ?? "#999", KOMPON3(m.tyre_compound_name)); teks(c, m.driver_short ?? "", x, y + 74, 56, W.tinta); const n1 = tulisGap(g ?? 0); teks(c, n1, w - 16, y + 104, n1.length > 4 ? 82 : 104, W.tinta, "right");
  });
  teks(c, tx("layar.lap", { lap: s.player.lap_num, n: s.session.total_laps || null }), 22, 262, 44, W.redup, "left", 600);
};
const klasemen: P = (c, w, h, k) => {
  const s = k.langsung?.connected ? serempak(k)!.cars : [], J = jarak(k);
  if (!s.length) return kosong(c, w, h, tx("fitur.klasemen.rel"));
  const i = s.findIndex((x) => x.is_player), m = Math.max(0, Math.min(s.length - 6, i - 2)), b = h / 6;
  s.slice(m, m + 6).forEach((x, n) => {
    const y = n * b; if (x.is_player) kotak(c, 6, y + 3, w - 12, b - 6, W.aksen, 5);
    const t = x.is_player ? W.teksAksen : W.tinta;
    teks(c, String(x.position), 48, y + 38, 37, x.is_player ? t : W.redup, "center", 600); kotak(c, 78, y + 12, 7, b - 24, x.team_color ?? "#999", 2);
    teks(c, x.driver_short ?? "", 98, y + 38, 38, t); c.fillStyle = KOMPON3(x.tyre_compound_name); c.beginPath(); c.arc(w * 0.5, y + b / 2, 12, 0, 7); c.fill();
    teks(c, x.pit_status ? tx("layar.pit") : x.position === 1 ? tx("lintas.leader") : `+${tulisGap(J.get(x.car_index)?.pemimpin ?? 0)}`, w - 20, y + 38, 36, t, "right", 600);
  });
};
const peta: P = (c, w, h, k) => {
  const trek = trekSekarang(), s = k.langsung;
  if (!trek || !s) return kosong(c, w, h, tx("fitur.lintasan.rel"), k.langsung?.connected ? tx("layar.trek_belum") : undefined);
  const { titik: T, batas: b } = trek, sk = Math.min((w - 60) / (b[2] - b[0]), (h - 50) / (b[3] - b[1])), X = (x: number) => w / 2 + (x - (b[0] + b[2]) / 2) * sk, Z = (z: number) => h / 2 + (z - (b[1] + b[3]) / 2) * sk;
  c.beginPath(); for (let i = 0; i < T.length; i += 2) c.lineTo(X(T[i][0]), Z(T[i][2])); if (trek.tertutup) c.closePath();
  c.lineJoin = "round"; c.lineWidth = 18; c.strokeStyle = W.garis; c.stroke(); c.lineWidth = 6; c.strokeStyle = W.tinta; c.stroke();
  for (const m of [...s.cars].sort((a, z) => +a.is_player - +z.is_player)) { if (!m.x && !m.z) continue; c.beginPath(); c.arc(X(m.x), Z(m.z), m.is_player ? 15 : 9, 0, 7); c.fillStyle = m.team_color ?? "#999"; c.fill(); c.lineWidth = m.is_player ? 4 : 2; c.strokeStyle = m.is_player ? "#fff" : W.latar; c.stroke(); }
};
const cuaca2: P = (c, w, h, k) => {
  const s = k.langsung?.session;
  if (!s || s.session_uid === "0") return kosong(c, w, h, tx("fitur.cuaca.rel"));
  kepala(c, tx("layar.trek"), w, tx("layar.udara"));
  teks(c, `${s.track_temperature}°`, 18, 150, 118); teks(c, `${s.air_temperature}°`, w - 18, 150, 118, W.tinta, "right");
  const m = Math.round(k.hitungan?.hujan?.persen?.v ?? Math.max(0, ...s.weather_forecast.slice(0, 4).map((x) => x.rain_percentage)));   // angka yang sama dengan kalimat Ahli Strategi
  teks(c, s.weather_forecast.length ? tx("layar.peluang") : tx("layar.tanpa_prakiraan"), 18, 214, 32, W.redup, "left", 600); if (s.weather_forecast.length) teks(c, `${m}%`, w - 18, 220, 48, m >= 50 ? W.sejuk : W.tinta, "right");
  kotak(c, 18, 246, w - 36, 26, W.garis); kotak(c, 18, 246, ((w - 36) * m) / 100, 26, W.sejuk);
};
const kejadian: P = (c, w, h, k) => {
  if (!k.langsung?.connected) return kosong(c, w, h, tx("layar.race_control"));
  const e = (k.langsung?.events ?? []).filter((x) => !/^(SPTP|BUTN|DRSE|DRSD)$/.test(x.code)).slice(0, 5);
  const sc = k.langsung?.session.safety_car_status ?? 0;
  kotak(c, 0, 0, w, 60, sc ? W.awas : W.panel, 0); teks(c, sc ? k.langsung!.session.safety_car_name : k.langsung?.connected ? tx("strat.hijau") : tx("layar.belum_sesi"), 18, 43, 38, sc ? "#16130a" : W.tinta);
  e.forEach((x, i) => { let s = peristiwa(x, k.langsung!.cars); c.font = '600 29px "Barlow Condensed"'; while (s.length > 4 && c.measureText(s).width > w - 36) s = `${s.slice(0, -2).trimEnd()}…`.replace("……", "…"); teks(c, s, 18, 102 + i * 46, 29, i ? W.redup : W.tinta, "left", 600); });
};
const strategi: P = (c, w, h, k) => {
  const s = k.langsung, p = pemain(k), H = k.hitungan;
  if (!s || !p) return kosong(c, w, h, tx("fitur.strategi.rel"));
  const n = s.session.total_laps, x0 = 210, L = w - x0 - 40, X = (l: number) => x0 + (l / Math.max(1, n)) * L;
  teks(c, H?.pit?.rencana ? tp(H.pit.rencana) : (s.session.pit_stop_window_ideal_lap ? tx("rencana.box_lap", { lap: s.session.pit_stop_window_ideal_lap }) : tx("layar.tanpa_rencana")), 24, 74, 68, W.aksen);
  teks(c, tx("layar.lap_dari", { lap: p.lap_num, n: n || null }), w - 24, 66, 40, W.redup, "right", 600);
  if (!n) return;
  // stint yang sudah dijalani, lalu jendela pit dari game
  teks(c, tx("layar.stint"), 24, 160, 36, W.redup, "left", 600);
  let a = 0;
  for (const st of p.stints?.length ? p.stints : [{ end_lap: 255, compound_name: p.tyre_compound_name }]) { const e = st.end_lap === 255 ? n : st.end_lap; kotak(c, X(a) + 2, 126, X(e) - X(a) - 4, 46, KOMPON3(st.compound_name), 5); if (st.end_lap === 255) kotak(c, X(p.lap_num) + 2, 126, X(n) - X(p.lap_num) - 4, 46, "rgba(13,17,21,.62)", 5); teks(c, tyreCompoundShort(st.compound_name), X(a) + 16, 161, 34, "#15181b"); a = e; }
  teks(c, tx("layar.jendela"), 24, 236, 36, W.redup, "left", 600); kotak(c, x0, 204, L, 42, W.panel, 5);
  const [i, j] = [s.session.pit_stop_window_ideal_lap, s.session.pit_stop_window_latest_lap];
  if (i) kotak(c, X(i - 1), 204, X(Math.max(i, j)) - X(i - 1), 42, W.isi, 5);
  kotak(c, X(p.lap_num - 1 + (s.session.track_length ? p.lap_distance / s.session.track_length : 0)) - 3, 112, 6, 148, W.tinta, 2);
  const u = H?.pit; teks(c, u?.loss ? tx("layar.loss", { n: Math.round(u.loss.v) }) : tx("layar.loss_belum"), 24, 330, 42, W.tinta, "left", 600); teks(c, u?.keluar ? tx("layar.keluar", { p: u.keluar.v }) : "", w - 24, 330, 42, W.tinta, "right", 600);
};
const cuaca: P = (c, w, _h, k, t) => {
  const s = k.langsung?.session;
  const f = s && s.session_uid !== "0" ? s.weather_forecast.slice(0, 5) : [];
  teks(c, f.length ? namaCuaca(s!.weather_name) : tx("layar.tanpa_prakiraan"), w / 2, 74, 58, W.tinta, "center");
  const m = Math.max(0, ...f.map((x) => x.rain_percentage)), cx = w / 2, cy = 268, r = 158;
  c.save(); c.beginPath(); c.arc(cx, cy, r, 0, 7); c.fillStyle = W.panel; c.fill(); c.clip();
  if (m > 8) for (const [a, b, q] of [[-0.5, -0.42, 0.42], [-0.2, -0.6, 0.3], [-0.72, -0.1, 0.28]]) { c.globalAlpha = 0.16 + m / 160; c.beginPath(); c.ellipse(cx + (a + Math.sin(t * 0.1) * 0.06 + m / 260) * r, cy + (b + m / 400) * r, q * r, q * r * 0.8, 0.5, 0, 7); c.fillStyle = W.sejuk; c.fill(); }
  c.globalAlpha = 1; c.strokeStyle = W.garis; c.lineWidth = 3; for (const q of [0.35, 0.68, 0.98]) { c.beginPath(); c.arc(cx, cy, r * q, 0, 7); c.stroke(); }
  c.beginPath(); c.moveTo(cx, cy); c.lineTo(cx + Math.cos(t * 0.8) * r, cy + Math.sin(t * 0.8) * r); c.lineWidth = 5; c.strokeStyle = W.aksen; c.stroke(); c.restore();
  if (!f.length) return;
  f.forEach((x, i) => { const bw = 62, xx = 30 + i * 88, y1 = 650, th = 8 + x.rain_percentage * 1.35; kotak(c, xx, y1 - th, bw, th, x.rain_percentage >= 30 ? W.sejuk : W.garis, 5); teks(c, `${x.rain_percentage}`, xx + bw / 2, y1 - th - 10, 32, W.tinta, "center"); teks(c, x.time_offset ? `+${x.time_offset}m` : tx("cuaca_p.sekarang"), xx + bw / 2, 694, 30, W.redup, "center", 600); });
};
const analisis: P = (c, w, h, k) => {
  const p = pemain(k);
  if (!p) return kosong(c, w, h, tx("fitur.analisis.rel"), tx("layar.buka"));
  kepala(c, tx("fitur.analisis.rel"), w);
  const d = p.live_delta_s;
  teks(c, tulisDelta(d), 18, 142, 92, d === null ? W.redup : d <= 0 ? W.baik : W.buruk);
  teks(c, tx("layar.terakhir"), 18, 206, 28, W.redup, "left", 600); teks(c, waktuLap(p.last_lap_time_ms), w - 18, 208, 42, W.tinta, "right");
  teks(c, tx("layar.terbaik"), 18, 258, 28, W.redup, "left", 600); teks(c, waktuLap(p.best_lap_ms), w - 18, 260, 42, W.tinta, "right");
};
const pelatih: P = (c, w, h, k) => {
  const m = k.langsung?.coach?.worst_corners ?? [];
  if (!m.length) return kosong(c, w, h, tx("fitur.pelatih.rel"), tx("layar.dua_lap"));
  kepala(c, tx("layar.terburuk"), w);
  m.slice(0, 3).forEach((x, i) => { teks(c, x.name, 18, 112 + i * 72, 54); kotak(c, 120, 80 + i * 72, 190 * Math.min(1, Math.max(0.04, x.time_loss_s / 0.3)), 32, W.buruk); teks(c, `+${koma(Math.max(0, x.time_loss_s), 2)}`, w - 18, 112 + i * 72, 50, W.tinta, "right"); });
};
const laptop: P = (c, w) => { kepala(c, tx("fitur.pengaturan.rel"), w); [0.7, 0.35, 0.85].forEach((v, i) => { kotak(c, 18, 74 + i * 40, w - 36, 10, W.garis, 5); c.beginPath(); c.arc(18 + (w - 36) * v, 79 + i * 40, 12, 0, 7); c.fillStyle = i ? W.tinta : W.aksen; c.fill(); }); };
const tv: P = (c, w, h, k, t) => {
  // siaran balapan dari tepi lintasan: dua mobil lewat berdampingan, pagar dan bukit bergeser di belakangnya
  const g = c.createLinearGradient(0, 0, 0, h); g.addColorStop(0, "#5a6f9c"); g.addColorStop(0.5, "#e0a27c"); c.fillStyle = g; c.fillRect(0, 0, w, h);
  c.fillStyle = "#4c6650"; c.beginPath(); c.moveTo(0, h); for (let x = 0; x <= w; x += 24) c.lineTo(x, h * 0.44 + Math.sin(x * 0.011 + t * 0.25) * 16 + Math.sin(x * 0.031 + t * 0.7) * 6); c.lineTo(w, h); c.fill();
  c.fillStyle = "#c9ced2"; for (let i = 0; i < 9; i++) c.fillRect((((i * 100 - t * 420) % 900) + 900) % 900 - 60, h * 0.5, 7, h * 0.1); c.fillRect(0, h * 0.51, w, 6);
  c.fillStyle = "#3f454c"; c.fillRect(0, h * 0.6, w, h * 0.4); c.fillStyle = "#eef0f1"; for (let i = 0; i < 6; i++) c.fillRect((((i * 170 - t * 900) % 1020) + 1020) % 1020 - 120, h * 0.79, 90, 7);
  const L = k.langsung?.connected ? k.langsung.cars : [], aku = L.findIndex((x) => x.is_player), lawan = L[aku ? aku - 1 : 1];
  mobilSamping(c, w * (0.66 + 0.05 * Math.sin(t * 0.5)), h * 0.76, 0.7, lawan?.team_color ?? "#c9d1d9", KOMPON3(lawan?.tyre_compound_name ?? "")); mobilSamping(c, w * (0.44 + 0.06 * Math.sin(t * 0.37 + 1)), h * 0.95, 0.92, W.aksen, KOMPON3(L[aku]?.tyre_compound_name ?? "medium"));
  const s = k.langsung?.connected ? k.langsung.cars.slice(0, 5) : [];
  if (s.length) { kotak(c, 18, 18, 176, 40 + s.length * 32, "rgba(13,17,21,.9)", 4); teks(c, tx("layar.tv_lap", { lap: s[0].lap_num, n: k.langsung!.session.total_laps || null }), 30, 48, 27, W.redup, "left", 600); s.forEach((x, i) => { teks(c, String(i + 1), 40, 82 + i * 32, 27, W.redup, "center", 600); kotak(c, 60, 61 + i * 32, 5, 24, x.team_color ?? "#999", 1); teks(c, x.driver_short ?? "", 74, 82 + i * 32, 27); }); }
};
const sim = (dx: number): P => (c, w, h, _k, t) => {
  const g = c.createLinearGradient(0, 0, 0, h); g.addColorStop(0, "#37517f"); g.addColorStop(0.5, "#d89a78"); g.addColorStop(0.505, "#3f5c46"); g.addColorStop(1, "#2b3d31"); c.fillStyle = g; c.fillRect(0, 0, w, h);
  const b = Math.sin(t * 0.35) * 170, X = (q: number, s: number) => w / 2 - dx * w * 1.03 + b * (1 - q) ** 2 + s * (18 + 560 * q * q);
  for (let i = 0; i < 18; i++) { const a = i / 18, z = (i + 1) / 18, fase = Math.floor(i * 0.9 - t * 9) % 2; for (const [s0, s1, warna] of [[-1.12, -1, fase ? "#dd4a40" : "#eceff0"], [1, 1.12, fase ? "#dd4a40" : "#eceff0"], [-1, 1, "#444a52"]] as [number, number, string][]) { c.fillStyle = warna; c.beginPath(); c.moveTo(X(a, s0), h * (0.5 + 0.5 * a * a)); c.lineTo(X(a, s1), h * (0.5 + 0.5 * a * a)); c.lineTo(X(z, s1), h * (0.5 + 0.5 * z * z)); c.lineTo(X(z, s0), h * (0.5 + 0.5 * z * z)); c.fill(); } }
  if (!dx) { kotak(c, w * 0.3, h * 0.86, w * 0.4, h * 0.2, "#17191c", 20); teks(c, String(180 + Math.round(70 * Math.sin(t * 0.9))), w / 2, h * 0.98, 34, W.tinta, "center"); }
};

const ISI: Record<string, P> = { kecepatan, ban, energi, gap, klasemen, peta, cuaca2, kejadian, strategi, cuaca, analisis, pelatih, laptop, tv, sim: sim(0), sim_kiri: sim(-1), sim_kanan: sim(1) };
export function lukis(konten: string, c: C, w: number, h: number, k: Keadaan, t: number) {
  c.fillStyle = W.latar; c.fillRect(0, 0, w, h);
  ISI[konten]?.(c, w, h, k, t);
}
