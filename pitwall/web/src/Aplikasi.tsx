/** Akar aplikasi: satu garasi, satu layar yang menata ulang dirinya. Tidak ada halaman atau tab. */
import { PemuatPro } from "./susunan/Pro";
import { adaKunci, td, tp, tx, useBahasa, type Pesan } from "./bahasa";
import { AKSI, jalankan, pinjamkan, sambungAksi } from "./aksi/aksi";
import { JawabanTombol, kabarkan, TandaKeadaan } from "./aksi/kabar";
import { Canvas, events as ev } from "@react-three/fiber";
import { Component, lazy, Suspense, useCallback, useEffect, useMemo, useRef, useState, type CSSProperties, type ReactNode } from "react";
import * as THREE from "three";
import { Garasi, type Mutu, type TitikLabel } from "./kantor/Garasi";
import type { Bidik, KendaliKamera } from "./kantor/Kamera";
import { arahkanWarna } from "./kantor/bahan";
import { aturAksenLayar } from "./kantor/layar";
import type { GerakKursi, SemuaGerak, Ukuran } from "./kantor/otak/gerak";
import { TATA } from "./kantor/tata";
import { useKru } from "./kantor/useKru";
import { kameraLintasanAwal, type KameraLintasan } from "./lintasan/AdeganLintasan";
import { trekSekarang } from "./lintasan/bentuk";
import { MINI } from "./lintasan/Trek3D";
import { DAFTAR, SAMA, siapkan } from "./panel/daftar";
import { DISOROT } from "./kantor/Nama";
import { useArti } from "./panggung/arti";
import { Perkenalan } from "./panggung/Perkenalan";
import { Balapan } from "./panggung/Balapan";
import { Rel } from "./panggung/Rel";
import { SemuaFitur } from "./panggung/SemuaFitur";
import { Panel, type Terbuka } from "./panel/Panel";
import { sorotBaris } from "./panel/sorot";
import { BISA, mulaiSumber } from "./sumber/mulai";
import "./sumber/riwayat";
import { lompat, useReplay } from "./sumber/replay";
import { baca, isikan, pakai } from "./sumber/toko";
import { Balon } from "./susunan/Balon";
import { Kendali } from "./susunan/Kendali";
import { Label } from "./susunan/Label";
import { Pita } from "./susunan/Pita";
import { UcapanRadio } from "./susunan/Radio";
import { BilahReplay } from "./susunan/Replay";
import { diUtama, pulangkan, setelan, ubah, useSetelan, type NamaSusunan } from "./susunan/setelan";
import type { DataGarasi, Peran } from "./tipe";
import { palet, TEMBAGA } from "./warna/palet";
import { pasangPenerjemah } from "@lama/utils/bahasa";
import "./aplikasi.css";
import "./panel/panel.css";
import "./panggung/balapan.css";
import "./hp.css";

// halaman dashboard lama di dalam garasi ikut berganti bahasa
pasangPenerjemah({ teks: (k, bawaan) => (adaKunci(k) ? td(k) : bawaan), pesan: (x) => tp(x as Pesan) });

const A = import.meta.env.BASE_URL;
const Tweaks = lazy(async () => ({ default: (await import("./susunan/Tweaks")).Tweaks }));
class Pagar extends Component<{ children: ReactNode }, { galat: string | null }> {
  state = { galat: null as string | null };
  static getDerivedStateFromError(e: Error) { return { galat: e.message }; }
  render() { return this.state.galat ? <div className="tunggu" role="alert"><p>{tx("akar.gagal", { galat: this.state.galat })}</p><button type="button" onClick={() => location.reload()}>{tx("umum.muat_ulang")}</button></div> : this.props.children; }
}
const useUkuranLayar = () => {
  const [u, setU] = useState(() => ({ w: innerWidth, h: innerHeight }));
  useEffect(() => { const f = () => setU({ w: innerWidth, h: innerHeight }); addEventListener("resize", f); return () => removeEventListener("resize", f); }, []);
  return u;
};
interface Tampilan { panel: Terbuka[]; penuh: boolean; peran: Peran | null }
const AWAL_LINTAS = kameraLintasanAwal();
const KOSONG: Tampilan = { panel: [], penuh: false, peran: null };
let nomor = 0;

export function Aplikasi() {
  useBahasa();   // seluruh pohon digambar lagi saat bahasanya berganti; tidak ada yang dipasang ulang
  const [data, setData] = useState<{ d: DataGarasi; u: Ukuran } | null>(null), [galat, setGalat] = useState<string | null>(null), [siap, setSiap] = useState(false);
  const { w, h } = useUkuranLayar(), hp = w < 760, S = useSetelan(), putarUlang = useReplay();
  const gerak = useRef<SemuaGerak>(null!), kursi = useRef<Record<string, GerakKursi>>({}), kendali = useRef<KendaliKamera | null>(null), kamLintas = useRef<KameraLintasan>(kameraLintasanAwal()), label = useRef<Partial<Record<Peran, TitikLabel>>>({});
  const [dom, setDom] = useState<HTMLDivElement | null>(null);

  useEffect(() => {
    const j = (f: string) => fetch(A + f).then((r) => { if (!r.ok) throw new Error(`${f} tidak ada`); return r.json(); });
    Promise.all([j("ruang/garasi.json"), j("model/ukuran-f.json"), j("model/ukuran-m.json"), document.fonts.load('700 40px "Barlow Condensed"'), document.fonts.load('600 40px "Barlow Condensed"')])
      .then(([d, f, m]) => setData({ d, u: { f, m } })).catch((e: Error) => setGalat(e.message));
    return mulaiSumber();
  }, []);
  // panel dimuat setelah garasi tampil, jadi tidak ada layar kosong saat pertama dibuka
  useEffect(() => { if (siap) { const id = setTimeout(siapkan, 600); return () => clearTimeout(id); } }, [siap]);

  const [cobaSantai, setCobaSantai] = useState(false), kru = useKru(data, cobaSantai);
  if (kru.current) { gerak.current = kru.current.gerak; kursi.current = kru.current.kursiGerak; }

  // ---- warna tim: ikut game atau pilihan manual ----
  const warnaGame = pakai((k) => k.langsung?.cars.find((c) => c.is_player)?.team_color ?? null);
  const uji = new URLSearchParams(location.search).get("tim"), warna = uji ? `#${uji}` : S.tim === "otomatis" ? warnaGame ?? TEMBAGA : S.tim, P = useMemo(() => palet(warna), [warna]);
  useEffect(() => {
    arahkanWarna(P); aturAksenLayar(P.utama, P.teks);
    const r = document.documentElement.style;
    r.setProperty("--tim", P.utama); r.setProperty("--tim-teks", P.teks); r.setProperty("--tim-gelap", P.gelap); r.setProperty("--tim-tua", P.tua); r.setProperty("--logo", P.logo);
  }, [P]);

  // ---- yang dibuka pengguna; riwayatnya satu tumpukan ----
  const kini = useRef<{ T: Tampilan; cari: boolean; susunan: NamaSusunan }>({ T: KOSONG, cari: false, susunan: "santai" }), [pulang, setPulang] = useState(0);
  const [arah, setArah] = useState<Bidik | null>(null), [perkenalan, setPerkenalan] = useState(() => !S.kenal && !/[?&](contoh|mode|t|tim)=/.test(location.search));
  const [T, setT] = useState<Tampilan>(KOSONG), riwayat = useRef<Tampilan[]>([]), [cari, setCari] = useState(false), [tweaks, setTweaks] = useState(false);
  const pindah = useCallback((f: (t: Tampilan) => Tampilan) => setT((t) => { const b = f(t); if (b === t) return t; riwayat.current.push(t); if (riwayat.current.length > 30) riwayat.current.shift(); return b; }), []);
  // panel yang digantikan atau dikembalikan lewat Esc memudar sebentar, tidak hilang mendadak
  const ditutup = useRef("");   // yang ditutup lewat tombolnya sudah punya animasi sendiri
  const [jejakPanel, setJejakPanel] = useState(T.panel), [sisa, setSisa] = useState<Terbuka[]>([]);
  if (jejakPanel !== T.panel) { setJejakPanel(T.panel); setSisa(jejakPanel.filter((p) => p.id !== ditutup.current && !T.panel.some((q) => q.no === p.no))); }
  useEffect(() => { if (!sisa.length) return; const id = setTimeout(() => setSisa([]), 420); return () => clearTimeout(id); }, [sisa]);
  /** Kotak benda di layar, supaya panel tumbuh dari sana. */
  const kotakBenda = useCallback((n: string): DOMRect | null => {
    const t = data?.d.tempat[n], w3 = (window as unknown as { __pitwall?: { camera?: THREE.PerspectiveCamera } }).__pitwall?.camera;
    if (!t || !w3) return null;
    const L = TATA.luas, v = new THREE.Vector3(), a = Math.atan2(t.n[0], t.n[2]);
    let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
    for (const [i, j] of [[-1, -1], [1, -1], [1, 1], [-1, 1]]) { v.set(t.p[0] + (i * t.w * Math.cos(a)) / 2, t.p[1] + (j * t.h) / 2, t.p[2] - (i * t.w * Math.sin(a)) / 2).project(w3); const x = L.x + ((v.x + 1) / 2) * L.w, y = L.y + ((1 - v.y) / 2) * L.h; x0 = Math.min(x0, x); x1 = Math.max(x1, x); y0 = Math.min(y0, y); y1 = Math.max(y1, y); }
    return Number.isFinite(x0) ? new DOMRect(x0, y0, x1 - x0, y1 - y0) : null;
  }, [data]);
  const buka = useCallback((tempat: string, asal?: HTMLElement) => {
    const id = SAMA[tempat] ?? tempat;
    if (!DAFTAR[id]) return;
    const r = asal?.getBoundingClientRect() ?? kotakBenda(tempat) ?? null;
    kendali.current?.simpan();
    pindah((t) => {
      if (t.panel.some((p) => p.id === id)) return { ...t, peran: null, panel: [...t.panel.filter((p) => p.id !== id), t.panel.find((p) => p.id === id)!] };
      const tetap = t.panel.filter((p) => p.sematan).slice(-2);
      return { panel: [...tetap, { id, sematan: false, asal: r, no: ++nomor }], penuh: t.penuh && !tetap.length && !!DAFTAR[id].lebar, peran: null };
    });
  }, [kotakBenda, pindah]);
  const lihatPeran = useCallback((p: Peran) => { kendali.current?.simpan(); pindah((t) => ({ ...t, peran: t.peran === p ? null : p })); }, [pindah]);
  // satu tempat pulang: dari keadaan apa pun, hasilnya selalu tampilan yang sama
  const beranda = useCallback(() => {
    riwayat.current = []; setT(KOSONG); setCari(false); setTweaks(false); setArah(null); DISOROT.nama = null; setPerkenalan((x) => { if (x) ubah({ kenal: true }); return false; });
    pulangkan(); Object.assign(kamLintas.current, { putar: AWAL_LINTAS.putar, miring: AWAL_LINTAS.miring, jauh: 1 }); kendali.current?.pulih(); setPulang((x) => x + 1);
    (document.activeElement as HTMLElement | null)?.blur?.();
  }, []);
  /** Mundur satu langkah. Langkah terakhir berhenti di tampilan utama, tidak berputar ke panel yang dulu pernah dibuka. */
  const kembali = useCallback((): "mundur" | "utama" | "sudah" => {
    const T0 = kini.current.T, sama = (a: Tampilan, b: Tampilan) => a.penuh === b.penuh && a.peran === b.peran && a.panel.map((p) => p.id).join() === b.panel.map((p) => p.id).join();
    let t = riwayat.current.pop(); while (t && sama(t, T0)) t = riwayat.current.pop();
    if (!t && sama(T0, KOSONG)) { if (diUtama()) return "sudah"; beranda(); return "utama"; }
    t ??= KOSONG; setT(t); kendali.current?.pulih(); return sama(t, KOSONG) && diUtama() ? "utama" : "mundur";
  }, [beranda]);
  const tutup = useCallback((id: string) => { ditutup.current = id; setTimeout(() => { ditutup.current = ""; }, 60); setT((t) => ({ ...t, panel: t.panel.filter((p) => p.id !== id), penuh: false })); riwayat.current = kini.current.T.panel.every((p) => p.id === id) ? [] : riwayat.current.filter((t) => t.panel.every((p) => p.id !== id)); if (!riwayat.current.length) kendali.current?.pulih(); }, []);

  // ---- susunan mengikuti keadaan sesi; panel yang sedang dibaca tidak diganggu ----
  const balapan = pakai((k) => !!k.langsung?.connected && k.langsung.session.session_uid !== "0"), rapat = pakai((k) => k.rapat), membaca = T.panel.length > 0 || T.peran !== null;
  const otomatis: NamaSusunan = !balapan ? "santai" : rapat && !membaca ? "rapat" : "balapan";
  const susunan: NamaSusunan = S.kunci ?? (S.otomatis ? otomatis : "santai"), santai = susunan === "santai"; kini.current = { T, cari, susunan };
  // kuncian susunan milik satu sesi; sesi berikutnya mulai dari tampilan otomatis
  const uid = pakai((k) => (k.langsung?.connected && k.langsung.session.session_uid !== "0" ? k.langsung.session.session_uid : "")), uidLalu = useRef("");
  useEffect(() => { if (!uid) return; if (uidLalu.current && uidLalu.current !== uid && setelan().kunci) { ubah({ kunci: null }); kabarkan(tx("kabar.sesi_baru")); } uidLalu.current = uid; }, [uid]);
  useEffect(() => { document.documentElement.dataset.susunan = susunan; document.documentElement.style.setProperty("--teks", String(S.teks)); }, [susunan, S.teks]);

  // ---- siapa yang bicara, baris mana, dan data apa yang disorot ----
  const [diGarasi, setDiGarasi] = useState(false);
  const [bicara, setBicara] = useState<Peran | null>(null), [berlabel, setBerlabel] = useState<Peran | null>(null);
  useEffect(() => {
    let baris = "";
    const id = setInterval(() => {
      const k = kru.current;
      setBicara(k?.pembicara ?? null);
      setBerlabel(k?.pembicara && !k.balon.some((b) => b.peran === k.pembicara && b.jenis !== "radio") ? k.pembicara : null);
      const t = `${k?.rapat?.n.id}-${k?.rapat?.fase}-${k?.rapat?.i}-${T.panel.length}`;
      if (t !== baris) { baris = t; const r = baca().rapat; sorotBaris(r && r.id === k?.rapat?.n.id && k?.rapat.fase === "bicara" ? r : null, k?.rapat?.i ?? -1); }
    }, 180);
    return () => clearInterval(id);
  }, [kru, T.panel.length]);

  // ---- perkenalan dan "Tunjukkan" ----
  const tunjuk = useCallback((id: string) => { const n = DAFTAR[id].tempat; setT(KOSONG); riwayat.current = []; setArah(data?.d.tempat[n] ? { jenis: "tempat", nama: n } : { jenis: "peran", peran: DAFTAR[id].penjaga }); DISOROT.nama = n; setTimeout(() => { setArah(null); DISOROT.nama = null; }, 5200); }, [data]);
  const arti = useArti(), utama = arti?.jawab.find((x) => x.kunci === arti.utama), penjaga = !santai && utama && (utama.tingkat ?? 0) > 0 ? utama.penjaga : null;
  // orang yang bertanggung jawab ikut menyampaikan kalimat utamanya
  useEffect(() => { if (penjaga) kru.current?.lapor(penjaga, 5); }, [kru, penjaga, utama?.kunci]);
  const hpPanel = hp && T.panel.length > 0;

  // ---- porsi garasi beranimasi; semua kotak dihitung dari sini ----
  const adaPanel = T.panel.length > 0;
  const tujuan = hp ? 1 : santai ? (adaPanel ? (T.penuh ? 0.27 : 1 - Math.max(520, w * 0.4) / w) : 1) : T.penuh && adaPanel ? 0.2 : S.porsi / 100;   // saat rapat kamera yang mendekat; letak data mengemudi tidak bergeser
  const [porsi, setPorsi] = useState(tujuan), vPorsi = useRef(tujuan);
  useEffect(() => {
    let id = 0, lalu = performance.now();
    const f = (t: number) => { const dt = Math.min(0.05, (t - lalu) / 1000); lalu = t; let v = vPorsi.current; v += (tujuan - v) * (1 - Math.exp(-dt * 7)); if (Math.abs(tujuan - v) < 0.0008) v = tujuan; vPorsi.current = v; setPorsi(v); if (v !== tujuan) id = requestAnimationFrame(f); };
    if (vPorsi.current !== tujuan) id = requestAnimationFrame(f);
    return () => cancelAnimationFrame(id);
  }, [tujuan]);
  const bilah = putarUlang.ada ? 46 : 0, rel = Math.round(Math.max(74, Math.min(92, h * 0.09))), jl = Math.round(Math.max(98, Math.min(142, h * 0.138))), kk = Math.round(Math.max(104, Math.min(158, h * 0.15))), fn = Math.round(Math.max(70, Math.min(92, h * 0.09))), gj = Math.round(Math.max(84, Math.min(118, h * 0.108))), hl = rel;
  const gw = hp ? w : Math.round(w * porsi), gh = hp ? Math.round((h - rel - bilah) * (santai && !adaPanel ? 1 : 0.34)) : h - hl - bilah;
  TATA.garasi = { x: 0, y: 0, w: gw, h: gh };
  const memudar = hp || gw >= w ? 0 : 40;
  TATA.luas = { x: 0, y: 0, w: hp ? w : Math.min(w, gw + memudar), h: hp ? gh : santai ? h - bilah : gh };
  TATA.data = hp && !(santai && !adaPanel) ? { x: 0, y: gh, w, h: h - gh } : null;
  TATA.tirai = hp || (santai && !adaPanel) ? null : { x0: gw - Math.min(130, gw * 0.2), atas: gw + (adaPanel ? 0 : memudar), bawah: gw + (adaPanel ? 0 : 4), y0: santai ? h * 3 : gh - 170, y1: santai ? h * 4 : gh - 2 };
  const tur = perkenalan && siap;
  DISOROT.semua = santai || cari || tur || diGarasi;
  TATA.aman = hp ? (santai && !adaPanel ? [24, 0, 290, 0] : [40, 6, 60, 6]) : santai ? [30, 30, 120, 30] : [40, 30, 34, 20];

  const bidik = useMemo<Bidik>(() => {
    if (arah) return arah;
    const p = T.panel[T.panel.length - 1];
    if (T.peran) return { jenis: "peran", peran: T.peran };
    if (p) { const e = DAFTAR[p.id]; return T.penuh || !data?.d.tempat[e.tempat] ? { jenis: "peran", peran: e.penjaga } : { jenis: "tempat", nama: e.tempat }; }
    return santai ? { jenis: "semua" } : susunan === "rapat" ? { jenis: "rapat", aktif: S.sutradara ? bicara : null } : { jenis: "konsol", aktif: null };
  }, [T, santai, susunan, bicara, S.sutradara, data, arah]);

  // ---- pintasan ----
  useEffect(() => {
    const f = (e: KeyboardEvent) => {
      const di = (e.target as HTMLElement).closest?.("input, select, textarea");
      if ((e.key === "k" && (e.ctrlKey || e.metaKey)) || (e.key === "/" && !di)) { e.preventDefault(); setCari(true); return; }
      if (e.key === "Escape" && !cari) { if (di) (di as HTMLElement).blur(); else jalankan("kembali"); return; }
      if (di || e.ctrlKey || e.metaKey || e.altKey) return;
      const a = AKSI.find((x) => x.tombol === e.key);
      if (a && a.id !== "kembali" && a.id !== "semua-fitur") { e.preventDefault(); jalankan(a.id); } else if (e.key === "t") setTweaks((x) => !x); else if (e.key === " " && putarUlang.ada && !(e.target as HTMLElement).closest?.("button")) { e.preventDefault(); void import("./sumber/replay").then((r) => r.mainkan(!putarUlang.main)); }
    };
    addEventListener("keydown", f);
    return () => removeEventListener("keydown", f);
  }, [cari, kembali, buka, T.panel, putarUlang]);
  // satu pintu untuk klik, papan ketik, pintasan global, dan stream deck
  useEffect(() => { pinjamkan({
    panel: () => kini.current.T.panel, penuh: () => kini.current.T.penuh, dalam: () => kini.current.T.panel.length > 0 || kini.current.T.peran !== null, susunan: () => kini.current.susunan,
    buka, tutup: (id) => { const e = document.querySelector<HTMLElement>(`.panel[data-id="${id}"]:not([data-lama]) [data-tutup-panel]`); if (e) e.click(); else tutup(id); }, kembali, beranda,
    lebarkan: () => setT((t) => { if (!t.panel.length) return t; const p = t.panel[t.panel.length - 1]; return { ...t, penuh: !t.penuh, panel: t.penuh ? t.panel : [p] }; }), sematkan: () => setT((t) => ({ ...t, panel: t.panel.map((q, i) => (i === t.panel.length - 1 ? { ...q, sematan: !q.sematan } : q)) })),
    semua: setCari, semuaTerbuka: () => kini.current.cari, lapor: (p) => kru.current?.lapor(p, 5),
  }); }, [buka, tutup, kembali, beranda, kru]);
  useEffect(sambungAksi, []);
  const bukaAksi = useCallback((id: string, asal?: HTMLElement) => { if (AKSI.some((a) => a.id === id)) jalankan(id, { asal }); else buka(id, asal); }, [buka]);
  // tombol kembali peramban dan geser di HP ikut satu tumpukan
  const dalam = T.panel.length + (T.peran ? 1 : 0) > 0;
  useEffect(() => { if (!dalam) return; history.pushState({ pitwall: 1 }, ""); const f = () => kembali(); addEventListener("popstate", f); return () => { removeEventListener("popstate", f); if (history.state?.pitwall) history.back(); }; }, [dalam]); // eslint-disable-line

  useEffect(() => { Object.assign(window, { __kamLintas: kamLintas, __pitwall: { ...(window as unknown as { __pitwall?: object }).__pitwall, label, gerak, TATA, kru, mini: MINI, toko: baca, ubah, isikan, lompat, trek: trekSekarang, buka, daftar: Object.keys(DAFTAR), lihat: (p: Peran) => setT({ ...KOSONG, peran: p }) } }); }, [kru, buka]);
  const mutu = useMemo<Mutu>(() => ({ pantulan: !S.hemat && !hp && !T.penuh, bayangan: !S.hemat, ringan: hp || S.hemat }), [S.hemat, hp, T.penuh]);
  const langkah = useCallback((dt: number) => { kru.current?.langkah(dt); }, [kru]);
  const acara = useCallback((store: Parameters<typeof ev>[0]) => ({ ...ev(store), compute: (e: { clientX: number; clientY: number }, s: { pointer: THREE.Vector2; raycaster: THREE.Raycaster; camera: THREE.Camera }) => { const L = TATA.luas; s.pointer.set(((e.clientX - L.x) / L.w) * 2 - 1, -((e.clientY - L.y) / L.h) * 2 + 1); s.raycaster.setFromCamera(s.pointer, s.camera); } }), []);
  const geser = (e: React.PointerEvent) => {
    e.currentTarget.setPointerCapture(e.pointerId);
    const el = e.currentTarget as HTMLElement, f = (m: PointerEvent) => { const v = Math.round(Math.min(50, Math.max(30, (m.clientX / innerWidth) * 100))); vPorsi.current = v / 100; setPorsi(v / 100); ubah({ porsi: v }); };
    const selesai = () => { el.removeEventListener("pointermove", f); el.removeEventListener("pointerup", selesai); };
    el.addEventListener("pointermove", f); el.addEventListener("pointerup", selesai);
  };
  const muat3 = !hp && w >= 1100;

  return (
    <div className="muka" data-siap={siap || undefined} data-hp={hp || undefined} data-panel={adaPanel || undefined} style={{ "--gw": `${gw}px`, "--geser": `${!hp && !santai && T.penuh ? Math.max(0, Math.round((w * S.porsi) / 100) - gw) : 0}px`, "--gh": `${gh}px`, "--hl": `${hl + bilah}px`, "--jl": `${jl}px`, "--bilah": `${bilah}px`, "--ht": `${hl}px`, "--rel": `${rel}px`, "--kk": `${kk}px`, "--fn": `${fn}px`, "--gj": `${gj}px` } as CSSProperties}>
      <PemuatPro />
      <div className="kanvas">
        <Pagar>
          {data && dom && (
            <Canvas frameloop="never" shadows={{ type: THREE.PCFShadowMap }} dpr={[1, S.hemat ? 1 : 1.75]} gl={{ antialias: true, alpha: true, powerPreference: "high-performance", stencil: false }} camera={{ fov: 24, position: [14, 12, 20] }} eventSource={dom} events={acara as never}>
              <Suspense fallback={null}><Garasi data={data.d} ukuran={data.u} gerak={gerak} kursi={kursi} bidik={bidik} mutu={mutu} dom={dom} kendali={kendali} kamLintas={kamLintas} label={label} langkah={langkah} terang={S.kecerahan} putar={S.putar} siap={() => setSiap(true)} tidur={false} fps={S.hemat ? 30 : T.penuh ? 30 : S.fps} buka={buka} nama={(t) => DAFTAR[SAMA[t] ?? t]?.judul ?? ""} panggung={!santai && !hpPanel} papan={!hp && !T.penuh} /></Suspense>
            </Canvas>
          )}
        </Pagar>
      </div>
      <div ref={setDom} className="lapis-garasi" aria-hidden="true" onPointerEnter={() => setDiGarasi(true)} onPointerLeave={() => setDiGarasi(false)} />
      {!siap && <div className="tunggu" role="status"><p>{galat ? tx("akar.gagal", { galat }) : tx("akar.menyala")}</p>{galat && <button type="button" onClick={() => location.reload()}>{tx("umum.muat_ulang")}</button>}</div>}
      <Balon kru={kru} titik={label} tampil={siap && !T.penuh} cerewet={S.cerewet} />
      <Label tampil={siap && !T.penuh} titik={label} pilih={lihatPeran} aktif={T.peran} bicara={(S.cerewet === "diam" ? bicara : berlabel) ?? penjaga} />
      {!santai && <Balapan buka={buka} kamLintas={kamLintas} sembunyi={adaPanel} />}
      <Rel buka={bukaAksi} lihat={lihatPeran} semua={() => setCari(true)} terbuka={T.panel.map((p) => p.id)} bicara={bicara} />
      {susunan === "balapan" && !hp && !adaPanel && <div className="batas" role="separator" aria-label={tx("akar.batas")} aria-orientation="vertical" aria-valuenow={S.porsi} tabIndex={0} onPointerDown={geser} onKeyDown={(e) => { const d = e.key === "ArrowLeft" ? -1 : e.key === "ArrowRight" ? 1 : 0; if (d) ubah({ porsi: Math.min(50, Math.max(30, setelan().porsi + d)) }); }} />}
      {(adaPanel || sisa.length > 0) && <div className="panel-rak" data-n={T.panel.length || 1}>{[...sisa.slice(-1), ...T.panel.slice(hp ? -1 : -3)].map((p) => (
        <Panel key={p.no} x={p} lama={sisa.includes(p)} penuh={T.penuh} bisaSemat={muat3} buka={buka} lihat={lihatPeran} tujuan={() => kotakBenda(DAFTAR[p.id].tempat)} tutup={() => tutup(p.id)}
          lebar={() => setT((t) => ({ ...t, penuh: !t.penuh, panel: t.penuh ? t.panel : t.panel.filter((q) => q.id === p.id) }))} semat={() => setT((t) => ({ ...t, panel: t.panel.map((q) => (q.id === p.id ? { ...q, sematan: !q.sematan } : q)) }))} />))}</div>}
      <div className="pojok">
        {dalam && <button type="button" className="kembali" aria-label={tx("umum.kembali")} onClick={kembali}><svg viewBox="0 0 20 20" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M8 4 3 10l5 6M3 10h14" /></svg><span>{tx("umum.kembali")}</span></button>}
        <button type="button" className="utama" onClick={() => beranda()} title={tx("aksi.beranda.nama")}><svg viewBox="0 0 20 20" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M3 9.2 10 3l7 6.2M5 8v9h10V8M8.4 17v-5h3.2v5" /></svg><span>{tx("umum.utama")}</span></button>
        <Kendali key={`kendali-${pulang}`} cari={() => setCari(true)} santai={cobaSantai} cobaSantai={setCobaSantai} tweaks={() => setTweaks(true)} />
      </div>
      <TandaKeadaan tulis={BISA.tulis} />
      <JawabanTombol />
      {rapat && membaca && !santai && <button type="button" className="tawaran" onClick={() => { riwayat.current = []; setT(KOSONG); }}>{tx("akar.rapat", { judul: "" })}<b>{tp(rapat.judul)}</b><span>{tx("umum.lihat")}</span></button>}
      {santai && <Pita buka={buka} santai={cobaSantai} cobaSantai={setCobaSantai} />}
      {!santai && S.panel.radio && !T.penuh && !hpPanel && <UcapanRadio lihat={lihatPeran} titik={label} />}
      <BilahReplay />
      {cari && <SemuaFitur buka={buka} tunjuk={tunjuk} tutup={() => setCari(false)} tur={() => { setCari(false); setT(KOSONG); riwayat.current = []; setPerkenalan(true); }} />}
      {tur && <Perkenalan arahkan={setArah} selesai={() => { setPerkenalan(false); setArah(null); ubah({ kenal: true }); }} />}
      {tweaks && <Suspense fallback={null}><Tweaks tutup={() => setTweaks(false)} /></Suspense>}
    </div>
  );
}
