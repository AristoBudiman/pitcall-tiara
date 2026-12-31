/** Semua yang bisa diperintah, dari satu daftar (pitwall/aksi/daftar.json). Klik, papan ketik, pintasan global, dan stream deck lewat fungsi yang sama. */
import { BAHASA, gantiBahasa, pesan, pilihanBahasa, td, tx, type Teks } from "../bahasa";
import daftar from "../../../aksi/daftar.json";
import { keadaanFitur } from "../panggung/arti";
import { BISA } from "../sumber/mulai";
import { baca, isikan, type Radio } from "../sumber/toko";
import { setelan, ubah, type NamaSusunan } from "../susunan/setelan";
import { ucapanKini } from "../susunan/kini";
import { gulir, gulirTahan, ujungGulir, wadahGulir } from "./gulir";
import { kabarkan, kirimBisu, pasangBisu } from "./kabar";

export interface Aksi { id: string; kelompok: string; warna: string; ikon: string; pintasan: string; tombol?: string; jenis: "saklar" | "sekali" | "pilihan" | "gulir"; }
export const AKSI = daftar as Aksi[];
export type Fase = "tekan" | "tahan" | "lepas";
export interface KeadaanAksi { aktif: boolean; tersedia: boolean; teks: string; tingkat: 0 | 1 | 2; bisaNaik?: boolean; bisaTurun?: boolean }
/** Yang dipinjamkan Aplikasi: pintu ke panel dan susunannya. */
export interface Kendali {
  panel: () => { id: string; sematan: boolean }[]; penuh: () => boolean; dalam: () => boolean; susunan: () => NamaSusunan;
  buka: (id: string, asal?: HTMLElement) => void; tutup: (id: string) => void; kembali: () => "mundur" | "utama" | "sudah"; beranda: () => void; lebarkan: () => void; sematkan: () => void; semua: (buka: boolean) => void; semuaTerbuka: () => boolean; lapor: (peran: "engineer" | "strategi") => void;
}
export interface Pintasan { aktif: boolean; isi: { id: string; pintasan: string | null; gagal: boolean }[] }
interface Desktop { pintasan?: (isi?: { aktif?: boolean; id?: string; pintasan?: string | null; ulang?: boolean }) => Promise<Pintasan>; layarPenuh: () => Promise<void>; tampilkan?: () => Promise<void>; keadaanJendela?: () => { penuh: boolean; depan: boolean } }
export const desktop = (window as unknown as { pitwallDesktop?: Desktop }).pitwallDesktop;
let K: Kendali | null = null, cerewetLalu: "penting" | "ramai" = "ramai", tayang: { aksi: string; id: string; sampai: number } | null = null;
pasangBisu((bisu) => isikan({ bisu }));
export const pinjamkan = (k: Kendali) => { K = k; };
/** Panel yang sedang menutup sudah dianggap tertutup, supaya tombolnya langsung padam. */
const terbuka = (id: string) => !!K?.panel().some((p) => p.id === id) && !document.querySelector(`.panel[data-id="${id}"][data-tutup]`);
const FITUR = new Set(AKSI.filter((a) => a.kelompok === "fitur").map((a) => a.id)), KAMERA = { sutradara: "siaran", semua: "semua", mobilku: "ikuti", duel: "duel", atas: "atas" } as const;

// ---------- ucapan yang diminta: tampil di dekat engineer, dan diucapkan bila Live ----------
const TAYANG = 14000;
function sembunyikan() { if (!tayang) return; const id = tayang.id; tayang = null; const k = baca(); isikan({ radio: k.radio.filter((r) => r.id !== id) }); }
function ucapkan(aksi: string, teks: Teks, peran: "engineer" | "strategi", asal?: string) {
  const k = baca(), r: Radio = { id: `aksi-${aksi}-${Date.now()}`, teks, ...(asal && { bahasa: asal }), asal: "ptt", waktu: k.langsung?.session.session_time ?? 0 };
  sembunyikan(); tayang = { aksi, id: r.id, sampai: Date.now() + TAYANG }; isikan({ radio: [r, ...k.radio].slice(0, 20) }); K?.lapor(peran);
  setTimeout(() => { if (tayang?.id === r.id) sembunyikan(); }, TAYANG);
  if (BISA.tulis && k.mode === "live" && !k.bisu) void fetch("/pitwall/ucap", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ teks, ...(asal && { bahasa: asal }) }) }).catch(() => {});
}
/** Dua kalimat tentang keadaan sekarang, dari jawaban yang sama dengan yang tampil di layar. */
export function ringkasan(): Teks | null {
  const k = baca(), s = k.langsung, a = k.hitungan?.arti; if (!s?.connected || !a) return null;
  const J = (x: string) => a.jawab.find((y) => y.kunci === x), u = J(a.utama), d = (a.dukung ?? []).filter((x) => x !== a.utama).map(J).filter(Boolean)[0] ?? J(a.utama === "ban" ? "pit" : "ban");
  return u && d ? pesan("ucap.ringkasan", { posisi: s.player.position, lap: s.player.lap_num, dari: s.session.total_laps || null, satu: u.jawab, dua: d.jawab }) : null;
}
export function pendapatStrategi(): Teks | null { const p = baca().hitungan?.pit, j = baca().hitungan?.arti?.jawab.find((x) => x.kunci === "pit"); return !baca().langsung?.connected ? null : p ? pesan("ucap.strategi", { rencana: p.rencana, alasan: p.alasan }) : j ? pesan("ucap.strategi", { rencana: j.jawab, alasan: null }) : null; }
/** Hasilnya untuk jawaban layar: diucapkan, disembunyikan, atau memang belum ada isinya. */
type Hasil = "ucap" | "sembunyi" | "kosong";
const minta = (aksi: string, teks: Teks | null, peran: "engineer" | "strategi"): Hasil => { if (tayang?.aksi === aksi) { sembunyikan(); return "sembunyi"; } if (!teks) return "kosong"; ucapkan(aksi, teks, peran); return "ucap"; };
function ulangi(): Hasil { if (tayang?.aksi === "ulangi-ucapan") { sembunyikan(); return "sembunyi"; } const k = baca(), r = k.radio.find((x) => !x.id.startsWith("aksi-")); if (!r) return "kosong";
  // tulisan jadi dalam bahasa lain diulang apa adanya, supaya satu ucapan tidak mencampur dua bahasa
  const asal = typeof r.teks === "string" ? r.bahasa ?? "id" : undefined, asing = asal && asal !== pilihanBahasa().kru; ucapkan("ulangi-ucapan", asing || ucapanKini(k)?.id === r.id ? r.teks : pesan("ucap.tadi", { ucapan: r.teks }), "engineer", asal); return "ucap"; }

// ---------- pelaksana ----------
/** Lintasan sedang terlihat: di panggung, atau di panelnya. */
const lintasanTampak = () => terbuka("lintasan") || !!document.querySelector(".b-panggung .panel-lintasan");
/** Klik di layar (asal) sudah terjawab oleh bendanya sendiri; pintasan dan stream deck dijawab dengan tulisan besar. */
export function jalankan(id: string, { asal, fase = "tekan" }: { asal?: HTMLElement; fase?: Fase } = {}): boolean {
  const kata = (teks: string, kosong = false) => { if (!asal) kabarkan(teks, kosong); return true; };
  if (id === "gulir-naik" || id === "gulir-turun") {
    const arah = id === "gulir-naik" ? -1 : 1; if (fase !== "tekan") { gulirTahan(arah, fase === "tahan"); return true; }
    const w = wadahGulir(), u = ujungGulir(w); if (!w) { kata(tx("kabar.gulir_kosong"), true); return false; }
    if (arah < 0 ? !u.naik : !u.turun) kata(tx(arah < 0 ? "kabar.gulir_atas" : "kabar.gulir_bawah"), true);
    return gulir(arah);
  }
  if (fase !== "tekan") return true;   // hanya gulir yang mengenal tahan dan lepas
  const S = setelan(), k = K, label = () => td("aksi", id, "label"), sesi = !!baca().langsung?.connected; if (!k) return false;
  if (FITUR.has(id)) { const nama = td("aksi", id, "nama"); if (k.semuaTerbuka()) k.semua(false); if (terbuka(id)) { k.tutup(id); return kata(tx("kabar.tutup", { nama })); } k.buka(id, asal); return kata(tx("kabar.buka", { nama })); }
  // kamera, panggung, dan susunan adalah pilihan: ditekan lagi hasilnya sama, pulangnya lewat Utama
  if (id.startsWith("kamera-")) {
    ubah({ kamera: KAMERA[id.slice(7) as keyof typeof KAMERA], panggung: S.panggung === "mobil" && !terbuka("lintasan") ? "lintasan" : S.panggung });
    const dua = S.peta2d && terbuka("lintasan"); queueMicrotask(() => kata(tx(dua ? "kabar.kamera_2d" : lintasanTampak() || S.panggung === "mobil" ? "kabar.kamera" : "kabar.kamera_nanti", { nama: label() }), dua)); return true;
  }
  if (id.startsWith("susunan-")) { const m = id.slice(8); ubah({ kunci: m === "otomatis" ? null : (m as NamaSusunan) }); return kata(tx("kabar.susunan", { nama: m === "otomatis" ? tx("susunan.otomatis") : label() })); }
  if (id.startsWith("panggung-")) { ubah({ panggung: id.slice(9) as typeof S.panggung }); return kata(tx(k.susunan() === "santai" ? "kabar.panggung_nanti" : "kabar.panggung", { nama: label() })); }
  const hasil = (h: Hasil, nama: "ulangi" | "ringkasan" | "tanya") => { kata(h === "kosong" ? tx(`kabar.${nama}_kosong`) : h === "sembunyi" ? tx("kabar.sembunyi") : tx(`kabar.${nama}`), h === "kosong"); return h !== "kosong"; };
  switch (id) {
    case "beranda": k.beranda(); return kata(tx("kabar.utama"));
    case "kembali": if (k.semuaTerbuka()) { k.semua(false); return kata(tx("kabar.kembali")); } { const h = k.kembali(); return kata(tx(h === "sudah" ? "kabar.sudah_utama" : h === "utama" ? "kabar.utama" : "kabar.kembali"), h === "sudah"); }
    case "lebarkan": case "sematkan": {
      if (!k.panel().some((p) => terbuka(p.id))) { kata(tx("kabar.tanpa_panel"), true); return false; }
      if (id === "lebarkan") { const n = !k.penuh(); k.lebarkan(); return kata(tx("kabar.lebar", { nyala: n })); } const n = !k.panel().at(-1)?.sematan; k.sematkan(); return kata(tx("kabar.tahan", { nyala: n }));
    }
    case "semua-fitur": { const n = !k.semuaTerbuka(); k.semua(n); return kata(tx("kabar.semua", { nyala: n })); }
    case "spion": { const n = S.spion !== "nyala"; ubah({ spion: n ? "nyala" : "otomatis" }); return kata(tx("kabar.spion", { nyala: n })); }
    case "strip": ubah({ strip: !S.strip }); return kata(tx("kabar.strip", { nyala: !S.strip }));
    case "hemat": ubah({ hemat: !S.hemat }); return kata(tx("kabar.hemat", { nyala: !S.hemat }));
    case "cerewet": { const mati = S.cerewet === "diam"; if (!mati) cerewetLalu = S.cerewet as typeof cerewetLalu; ubah({ cerewet: mati ? cerewetLalu : "diam" }); return kata(tx("kabar.obrolan", { nyala: mati })); }
    case "ulangi-ucapan": return hasil(ulangi(), "ulangi");
    case "ringkasan": return hasil(minta(id, sesi ? ringkasan() : null, "engineer"), "ringkasan");
    case "tanya-strategi": return hasil(minta(id, pendapatStrategi(), "strategi"), "tanya");
    case "bisu": { const n = !baca().bisu; if (BISA.tulis) kirimBisu(n); else isikan({ bisu: n }); return kata(tx("kabar.bisu", { nyala: n })); }
    case "bahasa": { const b = BAHASA[(BAHASA.findIndex((x) => x.kode === pilihanBahasa().layar) + 1) % BAHASA.length]; if (BISA.server && !BISA.tulis) { kata(tx("kabar.bahasa_hp"), true); return false; } void gantiBahasa({ bahasa: b.kode }, BISA.server).then(() => kata(tx("kabar.bahasa", { nama: b.nama }))); return true; }
    case "layar-penuh": if (desktop) void desktop.layarPenuh(); else if (document.fullscreenElement) void document.exitFullscreen(); else void document.documentElement.requestFullscreen().catch(() => {}); return kata(tx("kabar.penuh"));
    case "tampilkan": if (!desktop?.tampilkan) { kata(tx("kabar.hanya_desktop"), true); return false; } void desktop.tampilkan(); return kata(tx("kabar.jendela"));
  }
  return false;
}

/** Keadaan satu aksi untuk tombol stream deck: menyala atau tidak, bisa dipakai atau tidak, dan teks pendeknya. */
export function keadaan(id: string): KeadaanAksi {
  const S = setelan(), k = K, x = (aktif: boolean, teks = "", tersedia = true, tingkat: 0 | 1 | 2 = 0): KeadaanAksi => ({ aktif, tersedia, teks, tingkat });
  if (!k) return x(false, "", false);
  if (FITUR.has(id)) { const f = keadaanFitur(id, baca(), null); return x(terbuka(id), f.teks, true, f.tingkat ?? 0); }
  if (id === "gulir-naik" || id === "gulir-turun") { const u = ujungGulir(wadahGulir()), ini = id === "gulir-naik" ? u.naik : u.turun; return { ...x(false, ini ? "" : tx("aksi_teks.mentok"), ini), bisaNaik: u.naik, bisaTurun: u.turun }; }
  if (id.startsWith("kamera-")) return x(S.kamera === KAMERA[id.slice(7) as keyof typeof KAMERA]);
  if (id.startsWith("susunan-")) { const m = id.slice(8); return x(m === "otomatis" ? S.kunci === null : S.kunci === m, m === "otomatis" ? td("aksi_teks", k.susunan()) : ""); }
  if (id.startsWith("panggung-")) return x(S.panggung === id.slice(9), id === "panggung-otomatis" ? (baca().hitungan?.panggung?.mode ? td("aksi_teks", baca().hitungan!.panggung!.mode) : "") : "");
  const sesi = !!baca().langsung?.connected;
  switch (id) {
    case "beranda": return x(false);
    case "kembali": return x(false, "", k.dalam() || k.semuaTerbuka());
    case "lebarkan": return x(k.penuh(), "", k.panel().some((p) => terbuka(p.id)));
    case "sematkan": return x(!!k.panel().at(-1)?.sematan, "", k.panel().some((p) => terbuka(p.id)));
    case "semua-fitur": return x(k.semuaTerbuka());
    case "spion": return x(S.spion === "nyala", S.spion === "mati" ? tx("aksi_teks.mati") : "");
    case "strip": return x(S.strip);
    case "hemat": return x(S.hemat);
    case "cerewet": return x(S.cerewet === "diam", td("aksi_teks", S.cerewet));
    case "bisu": return x(baca().bisu, baca().bisu ? tx("aksi_teks.bisu") : tx("aksi_teks.bersuara"));
    case "bahasa": return x(pilihanBahasa().layar !== "id", tx("bahasa.nama"));
    case "ulangi-ucapan": return x(tayang?.aksi === id, "", baca().radio.some((r) => !r.id.startsWith("aksi-")));
    case "ringkasan": case "tanya-strategi": return x(tayang?.aksi === id, "", sesi);
    case "layar-penuh": { const j = desktop?.keadaanJendela?.(); return x(j?.penuh ?? !!document.fullscreenElement, "", !!desktop); }
    case "tampilkan": return x(!!desktop?.keadaanJendela?.().depan, "", !!desktop?.tampilkan);
    default: return x(false);
  }
}

// ---------- sambungan ke server, terpisah dari sumber data supaya tetap bekerja saat replay ----------
let ws: WebSocket | null = null, jeda = 600, mati = false, lalu = new Map<string, string>();
function lapor(utuh = false) {
  if (ws?.readyState !== 1) return;
  if (utuh) lalu = new Map();
  const isi: Record<string, KeadaanAksi> = {};
  for (const a of AKSI) { const k = keadaan(a.id), t = JSON.stringify(k); if (lalu.get(a.id) !== t) { lalu.set(a.id, t); isi[a.id] = k; } }
  if (Object.keys(isi).length) ws.send(JSON.stringify({ jenis: "keadaan", isi }));
}
/** Setelah React menggambar. Bukan setTimeout: di jendela yang tertutup game, Chrome menahannya sampai satu detik. */
function sesudahGambar(f: () => void, n = 4) { const c = new MessageChannel(); c.port1.onmessage = () => { if (n-- > 0) c.port2.postMessage(0); else { c.port1.close(); f(); } }; c.port2.postMessage(0); }
export function sambungAksi(): () => void {
  mati = false; let id = 0, tunda = 0;
  const buka = () => {
    if (mati) return;
    if (!BISA.server) { tunda = window.setTimeout(buka, 1500); return; }
    if (!BISA.tulis) return;   // dari HP hanya melihat
    void fetch("/pitwall/status").then((r) => r.json()).then((s) => isikan({ bisu: !!s.bisu })).catch(() => {});
    ws = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/ws/aksi?peran=layar${desktop ? "&desktop=1" : ""}`);
    ws.onopen = () => { jeda = 600; lapor(true); };
    ws.onmessage = (e) => { const m = JSON.parse(e.data as string) as { jenis: string; id: string; fase: Fase; no: number }; if (m.jenis !== "aksi") return; try { jalankan(m.id, { fase: m.fase }); } finally { queueMicrotask(() => { lapor(); ws?.send(JSON.stringify({ jenis: "selesai", no: m.no })); }); sesudahGambar(lapor); setTimeout(lapor, 60); } };
    ws.onclose = () => { ws = null; if (!mati) { tunda = window.setTimeout(buka, jeda); jeda = Math.min(5000, jeda * 1.6); } };
  };
  buka(); id = window.setInterval(lapor, 250);
  return () => { mati = true; clearInterval(id); clearTimeout(tunda); ws?.close(); };
}
