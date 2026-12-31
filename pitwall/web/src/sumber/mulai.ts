/** Memilih dan menjalankan sumber data: server pit wall (live atau simulasi), replay, atau data contoh. */
import { pasangBahasa, pesan, tx, type Pilihan, type Teks } from "../bahasa";
import { catatMobil, lupakanMobil, serap, ulangTrek } from "../lintasan/bentuk";
import { rekam } from "../lap/rekam";
import type { LiveSnapshot } from "../tipe";
import { terapkan } from "./beda";
import { hentikanReplay, lompat, mainkan, muatReplay, radioRapat } from "./replay";
import { AMBANG, baca, isikan, type Hitungan, type Keadaan, type Kejadian, type Radio, type Rapat } from "./toko";

const A = import.meta.env.BASE_URL;
/** Semua sumber menyerahkan snapshot lewat sini supaya lintasan dan gerak mobil selalu ikut terisi. */
export function terima(s: LiveSnapshot, database: boolean, tambahan: object = {}) {
  // awal sesi: paket pertama belum membawa mobil. Itu bukan balapan dengan angka nol, jadi diperlakukan seperti antar sesi
  if (s.connected && !s.cars.length && !s.player.lap_num && !s.player.rpm) s = { ...s, connected: false };
  serap(s, database);
  if (s.connected) catatMobil(s.cars, performance.now()); else lupakanMobil();
  isikan({ langsung: s, ...tambahan });
  const m = baca().mode; if (m !== "contoh") rekam(s, m === "live" ? "sesi" : m);
}

let ws: WebSocket | null = null, mati = false, ulang = 0, jeda = 500, pakaiServer = false;
const detak: number[] = [];
/** Snapshot terakhir persis seperti dari server. `terima` bisa menandainya terputus untuk layar; selisih berikutnya tidak boleh diterapkan ke versi itu, karena server tidak mengirim ulang nilai yang menurutnya tidak berubah. */
let mentah: LiveSnapshot | null = null;

function sambung() {
  if (mati || !pakaiServer) return;
  isikan({ sambung: "menyambung" });
  ws = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/ws/pitwall`);
  ws.onopen = () => { jeda = 500; };
  ws.onmessage = (e) => { try { olah(JSON.parse(e.data as string)); } catch (g) { console.error("Pesan pit wall dilewati", g); } };
  ws.onclose = () => {
    if (mati || !pakaiServer) return;
    // data lama tidak dibiarkan tampak hidup saat server hilang
    const s = baca().langsung;
    isikan({ sambung: "putus", hz: 0, hulu: false, langsung: s ? { ...s, connected: false } : null, rapat: null });
    ulang = window.setTimeout(sambung, jeda);
    jeda = Math.min(5000, jeda * 1.6);
  };
}
function olah(p: { jenis: string; isi: unknown }) {
  const k = baca();
  switch (p.jenis) {
    case "utuh": {
      const i = p.isi as { mode: "live" | "simulasi"; hulu: boolean; telemetri?: Keadaan["telemetri"]; bahasa?: Pilihan; bisu?: boolean; langsung: LiveSnapshot | null; hitungan: Hitungan | null; kejadian: Kejadian[]; radio: Radio[]; rapat: Rapat | null; ambang: typeof AMBANG | null; kuota: never };
      pasangBahasa(i.bahasa); mentah = i.langsung;
      const isi = { mode: i.mode, hulu: i.hulu, telemetri: i.telemetri, bisu: !!i.bisu, sambung: "tersambung" as const, hitungan: i.hitungan, kejadian: i.kejadian, radio: i.radio, rapat: i.rapat, ambang: i.ambang ?? AMBANG, kuota: i.kuota };
      if (i.langsung) terima(i.hulu ? i.langsung : { ...i.langsung, connected: false }, i.mode === "live", isi); else { ulangTrek(); isikan({ ...isi, langsung: null }); }
      break;
    }
    case "langsung": {
      if (!mentah && !(p.isi as object && "=" in (p.isi as object))) return;
      const n = performance.now();
      detak.push(n); while (detak.length && n - detak[0] > 1000) detak.shift();
      mentah = terapkan<LiveSnapshot>(mentah, p.isi);
      terima(mentah, k.mode === "live", { hz: detak.length });
      break;
    }
    case "hitungan": isikan({ hitungan: p.isi as Hitungan }); break;
    case "kejadian": isikan({ kejadian: [p.isi as Kejadian, ...k.kejadian].slice(0, 60) }); break;
    case "rapat": isikan({ rapat: p.isi as Rapat }); break;
    case "radio": isikan({ radio: [p.isi as Radio, ...k.radio].slice(0, 20) }); break;
    case "ambang": isikan({ ambang: p.isi as typeof AMBANG }); break;
    case "status": { const { bahasa, ...i } = p.isi as { mode: "live" | "simulasi"; hulu: boolean; telemetri?: Keadaan["telemetri"]; bahasa?: Pilihan; kuota: never }; pasangBahasa(bahasa); isikan({ ...i, ...(i.hulu ? {} : { hz: 0, langsung: k.langsung ? { ...k.langsung, connected: false } : null }) }); break; }
  }
}
/** Kru memberi tahu bahwa Race Engineer mulai bicara; server lalu menyiarkan teks (dan suara bila aktif). */
export function radioMulai(n: { id: string; radio: Teks; bahasa?: string }) {
  if (pakaiServer && ws?.readyState === 1) ws.send(JSON.stringify({ jenis: "radio_mulai", id: n.id }));
  else if (!pakaiServer) radioRapat(n);
}

export const BISA = { server: false, tulis: false, terpasang: false };
export async function keServer(mode?: "live" | "simulasi"): Promise<string | null> {
  hentikanReplay();
  if (mode) {
    const r = await fetch("/pitwall/mode", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ mode }) }).catch(() => null);
    if (!r?.ok) return r?.status === 403 ? tx("galat.sumber_laptop") : tx("galat.server_diam");
  }
  ulangTrek();
  if (!pakaiServer) { pakaiServer = true; sambung(); }
  return null;
}
export async function keReplay(alamat: string): Promise<string | null> {
  try { pakaiServer = false; clearTimeout(ulang); ws?.close(); ws = null; await muatReplay(alamat); return null; } catch (e) { return (e as Error).message; }
}
export const REPLAY_CONTOH = `${A}replay/contoh.json.gz`;

async function contoh(susunan: string) {
  const s = (await (await fetch(`${A}contoh/langsung.json`)).json()) as LiveSnapshot;
  const e = (v: number) => ({ v, est: true }), i = s.cars.findIndex((c) => c.is_player), d = s.cars[i - 1], b = s.cars[i + 1];
  const H: Hitungan = {
    suasana: "siaga", ban: { aus: { v: 20.8 }, laju: e(3.5), sisa: e(11), terpanas: null },
    gap: { depan: { kode: d.driver_short!, nama: d.driver_name, car_index: d.car_index, ms: { v: s.cars[i].gap_front_ms }, tren: e(-0.3), ban: d.tyre_compound_name, umur: d.tyre_age_laps }, belakang: { kode: b.driver_short!, nama: b.driver_name, car_index: b.car_index, ms: { v: b.gap_front_ms }, tren: e(-0.1), ban: b.tyre_compound_name, umur: b.tyre_age_laps } },
    pit: { loss: e(19.6), keluar: e(8), undercut: null, rencana: pesan("rencana.box_lap", { lap: 8 }), alasan: pesan("alasan.jendela"), aksi: "jadwal", sebab: "jendela", lap: e(8), lap_hujan: null, ban: "Hard" }, hujan: null, bbm: null, ers: null, rusak: [], lap: null,
  };
  const R: Rapat = { id: "contoh", kejadian: "hujan", judul: pesan("kejadian.hujan"), keputusan: pesan("rapat.hujan.putus"), radio: pesan("rapat.hujan.radio", { menit: 10 }), sumber: "aturan", waktu: 0, baris: [{ agent: "cuaca", ucapan: pesan("rapat.hujan.awan1.u", { menit: 10, persen: 60 }), alasan: pesan("rapat.hujan.awan.a"), data: [] }, { agent: "strategi", ucapan: pesan("rapat.hujan.rugi1.u"), alasan: pesan("rapat.hujan.rugi.a"), data: [] }] };
  if (susunan === "santai") { isikan({ mode: "contoh", sambung: "tersambung", langsung: null }); return; }
  const kirim = (rapat: boolean) => terima(structuredClone(s), false, { mode: "contoh", sambung: "tersambung", hitungan: H, ...(rapat && susunan === "rapat" ? { rapat: R } : {}), radio: [{ id: "1", teks: pesan("contoh.radio"), asal: "otomatis", waktu: 0 }] });
  kirim(true); setTimeout(() => kirim(false), 250); setTimeout(() => kirim(false), 500);
}

export function mulaiSumber(): () => void {
  const q = new URLSearchParams(location.search);
  mati = false;
  void (async () => {
    if (q.has("contoh")) return contoh(q.get("contoh") || "balapan");
    // server hanya dicari bila halaman dibuka dari laptop atau alamat jaringan; situs demo tidak perlu bertanya
    const r = !/^(localhost|\[|[\d.]+$)/.test(location.hostname) ? null : await fetch("/pitwall/status").then((x) => (x.ok && /json/.test(x.headers.get("content-type") ?? "") ? x.json() : null)).catch(() => null) as { mode: string; boleh_tulis: boolean; pemasangan?: string } | null;
    BISA.server = !!r; BISA.tulis = !!r?.boleh_tulis; BISA.terpasang = r?.pemasangan === "terpasang";
    if (q.has("replay")) { const n = q.get("replay"); const g = await keReplay(!n || n === "contoh" ? REPLAY_CONTOH : n === "rekaman" ? `${A}replay/rekaman.json.gz` : `/pitwall/replay/${encodeURIComponent(n)}`); if (!g && q.has("t")) { lompat(+q.get("t")! - 2); setTimeout(() => mainkan(false), 2000); } return; }
    if (!r) { if (await keReplay(REPLAY_CONTOH)) { pakaiServer = true; sambung(); } return; } // situs statis
    const m = q.get("mode");
    await keServer(m === "simulasi" || m === "live" ? (m === r.mode ? undefined : m) : undefined);
  })();
  return () => { mati = true; clearTimeout(ulang); ws?.close(); hentikanReplay(); };
}
