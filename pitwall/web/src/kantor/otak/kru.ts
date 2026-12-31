/** Otak kru: siapa berada di mana, sedang apa, dan bagaimana mereka berjalan tanpa bertabrakan.
 *
 * Murni TypeScript tanpa three.js. `langkah(dt)` memajukan semuanya; komponen 3D hanya membaca `gerak` dan `kursiGerak`.
 * Aturan pokok: satu tempat untuk satu orang (dipesan sebelum berjalan), dan tidak ada langkah yang membuat dua orang
 * lebih dekat dari JARAK_MIN.
 */
import type { DataGarasi, Peran, V3 } from "../../tipe";
import type { Gerak, GerakKursi, SemuaGerak, Ukuran } from "./gerak.ts";
import type { Teks } from "../../bahasa";
import { KHAS, SENDIRI, TELEPON, UMUM } from "./obrolan.ts";
import { Peta, type Cakram, type Titik } from "./peta.ts";

export type Suasana = "santai" | "siaga" | "kerja";
export interface Naskah { id: string; judul: Teks; baris: { agent: Peran; ucapan: Teks }[]; radio: Teks }
export interface Balon { peran: Peran; teks: Teks; jenis: "santai" | "rapat" | "radio"; sejak: number }
type Aksi =
  | { t: "pergi"; pos: string }
  | { t: "klip"; klip: string; lama: number; benda?: Gerak["benda"]; pandang?: V3 | null; ucap?: Teks }
  | { t: "benda"; benda: Gerak["benda"] };
interface Obrol { a: Orang; b: Orang; baris: Teks[]; i: number; sisa: number }

export const URUT: Peran[] = ["engineer", "strategi", "ban", "cuaca", "performa"];
const JARAK_MIN = 0.5, KERJA: Record<Peran, string> = { engineer: "kerja_engineer", strategi: "kerja_strategi", ban: "kerja_ban", cuaca: "kerja_cuaca", performa: "kerja_performa" };
const RAPAT: Record<Peran, string> = { engineer: "kerja_engineer", strategi: "kerja_strategi", ban: "kerja_ban", cuaca: "rapat_cuaca", performa: "rapat_performa" };
const sudut = (a: number) => Math.atan2(Math.sin(a), Math.cos(a)), halus = (u: number) => u * u * (3 - 2 * u);

class Orang {
  g: Gerak;
  antre: Aksi[] = [];
  kini: Aksi | null = null;
  sisa = 0;
  pos = "";
  jalur: Titik[] = [];
  iJ = 0;
  v = 0;
  tunggu = 0;
  /** Berapa kali rencana jalan gagal berturut-turut, dan jeda sebelum boleh minta jalan lagi. */
  gagal = 0; jedaMinta = 0;
  /** Lama tertahan: detik sejak terakhir maju seperempat meter. */
  mandek = 0; jangkar: Titik = [0, 0];
  /** Yang sudah lama tertahan boleh lewat sedikit lebih rapat, seperti orang yang bilang permisi. */
  get rapat() { return this.mandek > 1.6 ? 0.45 : JARAK_MIN; }
  ulangRencana = 0;
  duduk = false;
  trans: { t: number; lama: number; jalan: (u: number) => void; usai: () => void }[] = [];
  obrol: Obrol | null = null;
  kegiatan = "";
  lalu = "";
  macet = 0;
  peran: Peran;
  tubuh: "f" | "m";
  constructor(peran: Peran, tubuh: "f" | "m", g: Gerak) { this.peran = peran; this.tubuh = tubuh; this.g = g; }
  get berjalan() { return this.jalur.length > 0 && this.v > 0.02; }
  get sibuk() { return this.trans.length > 0; }
}
interface Kursi { x0: number; z0: number; rot0: number; mundur: number; putar: number; s: number; rot: number; tS: number; tRot: number }

/** Jarak terdekat dari titik ke garis patah. */
function jarakJalur(x: number, z: number, j: Titik[]): number {
  let m = Infinity;
  for (let i = 1; i < j.length; i++) { const [ax, az] = j[i - 1], dx = j[i][0] - ax, dz = j[i][1] - az, u = Math.max(0, Math.min(1, ((x - ax) * dx + (z - az) * dz) / Math.max(1e-6, dx * dx + dz * dz))); m = Math.min(m, Math.hypot(ax + dx * u - x, az + dz * u - z)); }
  return m;
}

export class Kru {
  waktu = 0;
  suasana: Suasana = "santai";
  gerak: SemuaGerak;
  kursiGerak: Record<string, GerakKursi> = {};
  balon: Balon[] = [];
  pembicara: Peran | null = null;
  rapat: { n: Naskah; fase: "kumpul" | "bicara" | "radio" | "bubar"; i: number; sisa: number; mulai: number } | null = null;
  /** Dipanggil saat Race Engineer mulai bicara di radio sebagai hasil rapat. */
  saatRadio: ((n: Naskah) => void) | null = null;
  saatUsai: ((n: Naskah) => void) | null = null;
  readonly orang: Orang[];
  readonly peta: Peta;
  private kursi: Record<string, Kursi> = {};
  private milik = new Map<string, Peran>();
  private obrol: Obrol[] = [];
  private jedaObrol = 6;
  private jedaIstirahat = 25;
  private giliran = 0;
  private benih: number;
  private d: DataGarasi;
  private u: Ukuran;

  constructor(d: DataGarasi, u: Ukuran, benih = 5, suasana: Suasana = "santai") {
    this.d = d; this.u = u; this.benih = benih; this.suasana = suasana;
    const cakram: Cakram[] = [];
    for (const [n, k] of Object.entries(d.kursi)) {
      this.kursi[n] = { x0: k.p[0], z0: k.p[1], rot0: k.rot, mundur: k.mundur, putar: (k.putar * Math.PI) / 180, s: 0, rot: k.rot, tS: 0, tRot: k.rot };
      cakram.push({ x: k.p[0], z: k.p[1], r: 0.26 }, { x: k.p[0] - Math.sin(k.rot) * k.mundur, z: k.p[1] - Math.cos(k.rot) * k.mundur, r: 0.26 });
    }
    this.peta = new Peta(d.batas, d.rintangan, cakram);
    this.orang = URUT.map((p) => {
      const q = d.pos[KERJA[p]], o = new Orang(p, p === "strategi" || p === "cuaca" ? "f" : "m", { x: q.p[0], z: q.p[1], rot: q.rot, klip: q.klip ?? "Berdiri_Diam", tempo: 1, naik: 0, benda: "", pandang: null, bicara: false, status: "" });
      o.pos = KERJA[p]; o.duduk = q.jenis !== "berdiri"; o.kegiatan = "kerja";
      this.milik.set(o.pos, p);
      o.antre = [this.kerjaDiPos(o, 3 + this.acak() * 6)];
      return o;
    });
    this.gerak = Object.fromEntries(this.orang.map((o) => [o.peran, o.g])) as SemuaGerak;
    this.tulisKursi(0);
  }

  // ---------- pembantu ----------
  private acak() { this.benih = (this.benih * 48271) % 2147483647; return this.benih / 2147483647; }
  private antara(a: number, b: number) { return a + (b - a) * this.acak(); }
  private pilih<T>(a: readonly T[]): T { return a[Math.floor(this.acak() * a.length) % a.length]; }
  private cari(p: Peran) { return this.orang.find((o) => o.peran === p)!; }
  private durasi(o: Orang, klip: string) { return this.u[o.tubuh][klip]?.durasi ?? 1; }
  private pusat(k: Kursi): Titik { return [k.x0 - Math.sin(k.rot0) * k.mundur * halus(k.s), k.z0 - Math.cos(k.rot0) * k.mundur * halus(k.s)]; }
  private bebasPos(...n: string[]) { return n.filter((x) => this.d.pos[x] && !this.milik.has(x)); }

  // ---------- perintah dari luar ----------
  aturSuasana(s: Suasana) {
    if (s === this.suasana) return;
    const lama = this.suasana;
    this.suasana = s;
    if (lama === "santai" && s !== "santai") for (const o of this.orang) this.kePos(o);
    if (s === "santai") for (const o of this.orang) if (!this.rapat) { this.batalkan(o); }
  }
  /** Rapat: yang disebut di naskah bergegas ke meja lintasan, berdebat bergiliran, lalu engineer bicara di radio. */
  mulaiRapat(n: Naskah) {
    if (this.rapat || !n.baris.length) return false;
    this.rapat = { n, fase: "kumpul", i: 0, sisa: 14, mulai: this.waktu };
    const ikut = new Set(n.baris.map((b) => b.agent));
    ikut.add("engineer"); ikut.add("strategi");
    const awal = n.baris[0].agent;
    for (const o of this.orang) {
      this.akhiriObrol(o);
      if (!ikut.has(o.peran)) { this.kePos(o); continue; }
      const tujuan = RAPAT[o.peran];
      const pembuka: Aksi[] = o.peran === awal && awal === "cuaca" && this.jarak(o, "layar_cuaca") < 2.2 ? [{ t: "pergi", pos: "layar_cuaca" }, { t: "klip", klip: "Sentuh", lama: 1.3 }] : [];
      if (o.pos === tujuan && !o.jalur.length) { o.antre = []; if (o.kini?.t === "klip") o.sisa = 0; } else this.suruh(o, [...pembuka, { t: "pergi", pos: tujuan }], "rapat");
      o.kegiatan = "rapat";
    }
    return true;
  }
  private jarak(o: Orang, pos: string) { const p = this.d.pos[pos].p; return Math.hypot(o.g.x - p[0], o.g.z - p[1]); }
  /** Jawaban push-to-talk atau radio otomatis: engineer bicara dari tempatnya berada. */
  radio(teks: Teks) {
    if (this.rapat) return;
    this.ucap("engineer", teks, "radio");
    this.akhiriObrol(this.cari("engineer"));
  }
  /** Joget singkat setelah hasil bagus. */
  rayakan() {
    for (const o of this.orang) if (!o.duduk && !o.sibuk && !o.jalur.length && !this.rapat) { this.akhiriObrol(o); o.antre.unshift({ t: "klip", klip: "Joget", lama: 4 }); if (o.kini?.t === "klip") o.sisa = 0; }
  }

  private ucap(p: Peran, teks: Teks, jenis: Balon["jenis"]) {
    this.balon = this.balon.filter((b) => b.peran !== p && (jenis === "santai" || b.jenis === "santai"));
    this.balon.push({ peran: p, teks, jenis, sejak: this.waktu });
    if (jenis !== "santai") this.pembicara = p;
  }
  /** Cara membaca pesan; dipasang dari luar supaya berkas ini tetap bisa diuji tanpa peramban. */
  static tulis: (x: Teks) => string = (x) => (typeof x === "string" ? x : x.k);
  static lama(teks: Teks) { return 1.5 + Kru.tulis(teks).length * 0.055; }
  private diam(p: Peran) { this.balon = this.balon.filter((b) => b.peran !== p); if (this.pembicara === p) this.pembicara = null; }

  private suruh(o: Orang, a: Aksi[], kegiatan: string) {
    // tempat yang sudah dipesan dilepas kecuali yang sedang diduduki
    o.antre = a; o.kegiatan = kegiatan;
    if (o.jalur.length) { this.lepasTujuan(o); o.jalur = []; o.kini = null; }
    else if (o.kini?.t === "klip") o.sisa = 0;
  }
  private batalkan(o: Orang) { if (o.kini?.t === "klip" && !o.obrol) o.sisa = Math.min(o.sisa, this.antara(0.2, 5)); o.antre = []; o.kegiatan = ""; }
  private kePos(o: Orang) {
    this.akhiriObrol(o);
    if (o.pos === KERJA[o.peran] && !o.jalur.length) { if (o.kegiatan !== "kerja") { o.antre = []; o.sisa = 0; } o.kegiatan = "kerja"; return; }
    this.suruh(o, [{ t: "benda", benda: "" }, { t: "pergi", pos: KERJA[o.peran] }], "kerja");
  }
  private lepasTujuan(o: Orang) { for (const [n, p] of this.milik) if (p === o.peran && !(o.duduk && n === o.pos)) this.milik.delete(n); if (!o.duduk) o.pos = ""; }

  // ---------- kebiasaan ----------
  private kerjaDiPos(o: Orang, lama = this.antara(5, 11)): Aksi {
    const q = this.d.pos[KERJA[o.peran]], papan = this.d.benda.meja.p;
    const k: Record<Peran, [string, V3 | null][]> = {
      engineer: [["Mengetik", null], ["Mengetik", null], ["Duduk_Diam", null]],
      performa: [["Mengetik_Mouse", null], ["Mengetik", null]],
      strategi: [["Duduk_Diam", papan], ["Duduk_Bicara", papan]],
      ban: [["Berdiri_Lipat", papan], ["Berdiri_Diam", papan], ["Berdiri_Lipat", this.d.tempat.ban.p]],
      cuaca: [["Berdiri_Lipat", papan], ["Berdiri_Lipat", this.d.tempat.cuaca.p], ["Berdiri_Diam", null]],
    };
    const [klip, pandang] = this.pilih(k[o.peran]);
    return { t: "klip", klip: q ? klip : "Berdiri_Diam", lama, pandang };
  }
  private kopi(tujuan: string, teguk: number): Aksi[] {
    const a: Aksi[] = [{ t: "pergi", pos: "kopi" }, { t: "klip", klip: "Sentuh", lama: 4 }, { t: "klip", klip: "Ambil", lama: 0.85 }, { t: "benda", benda: "cangkir" }, { t: "pergi", pos: tujuan }];
    for (let i = 0; i < teguk; i++) a.push({ t: "klip", klip: "Berdiri_Diam", lama: this.antara(3, 6) }, { t: "klip", klip: "Minum", lama: 1.4 });
    return [...a, { t: "klip", klip: "Berdiri_Diam", lama: 1.6 }, { t: "benda", benda: "" }];
  }
  /** Pilih kegiatan santai menurut kebiasaan tiap orang; tempatnya harus kosong. */
  private kegiatanSantai(o: Orang, singkat = false): { nama: string; aksi: Aksi[] } | null {
    const p = o.peran, L = (a: number, b: number) => this.antara(a, b), tv = this.d.tempat.tv.p, B = this.bebasPos.bind(this);
    const bobot: Record<string, Partial<Record<Peran, number>> & { u: number }> = {
      kopi: { u: 3, engineer: 4 }, sofa: { u: 3, engineer: 3.5, performa: 1.5 }, sim: { u: 0.8, performa: 7 }, telepon: { u: 1, strategi: 2.5, engineer: 2 }, mobil: { u: 1.4, ban: 3, engineer: 2 },
      rak: { u: 0.4, ban: 4.5 }, pit: { u: 1.4, engineer: 2 }, jendela: { u: 0.7, cuaca: 6 }, regang: { u: 1 }, papan: { u: 0.3, strategi: 3 }, joget: { u: 0.22, cuaca: 0.4 }, kerja: { u: 0.8, strategi: 1.5, engineer: 1.4 }, tv: { u: 1 },
    };
    const bebas = B("bebas_1", "bebas_2", "bebas_3", "bebas_4", "bebas_5", "bebas_6"), minum = B("bar_1", "bar_2", "bar_3", "pit_1", "pit_2"), sofa = B("sofa_1", "sofa_2", "sofa_3", "sofa_4").filter(() => ["sofa_1", "sofa_2", "sofa_3", "sofa_4"].filter((m) => this.milik.has(m)).length < 2);   // lebih dari dua orang akan mengurung yang duduk di tengah
    const buat: Record<string, () => Aksi[] | null> = {
      kopi: () => (B("kopi").length && minum.length ? this.kopi(this.pilih(minum), singkat ? 1 : 2 + Math.floor(L(0, 2))) : null),
      sofa: () => (sofa.length ? [{ t: "pergi", pos: this.pilih(sofa) }, { t: "klip", klip: "Duduk_Diam", lama: L(8, 14), pandang: tv }, { t: "klip", klip: "Duduk_Diam", lama: L(8, 14) }] : null),
      sim: () => (B("sim").length ? [{ t: "pergi", pos: "sim" }, { t: "klip", klip: "Menyetir", lama: L(12, 18), ucap: this.pilih(SENDIRI[p]!) }, { t: "klip", klip: "Menyetir", lama: L(8, 16) }] : null),
      telepon: () => (bebas.length ? [{ t: "pergi", pos: this.pilih(bebas) }, { t: "benda", benda: "telepon" }, { t: "klip", klip: "Telepon", lama: L(5, 8), ucap: this.pilih(TELEPON) }, { t: "klip", klip: "Telepon", lama: L(3, 6) }, { t: "benda", benda: "" }] : null),
      mobil: () => { const q = B("mobil_samping", "mobil_roda", "mobil_depan"); if (!q.length) return null; const x = this.pilih(q); return [{ t: "pergi", pos: x }, x === "mobil_roda" ? { t: "klip", klip: "Jongkok", lama: 5.2 } : { t: "klip", klip: "Berdiri_Lipat", lama: L(5, 9), pandang: this.d.benda.mobil.p }]; },
      rak: () => (B("rak_ban").length ? [{ t: "pergi", pos: "rak_ban" }, { t: "klip", klip: "Sentuh", lama: 4, ucap: p === "ban" ? this.pilih(SENDIRI.ban!) : undefined }, { t: "klip", klip: "Berdiri_Lipat", lama: L(3, 6) }] : null),
      pit: () => { const q = B("pit_1", "pit_2"); return q.length ? [{ t: "pergi", pos: this.pilih(q) }, { t: "klip", klip: "Berdiri_Lipat", lama: L(7, 13) }] : null; },
      jendela: () => { const q = B("jendela_cuaca", "jendela_1"); return q.length ? [{ t: "pergi", pos: this.pilih(q) }, { t: "klip", klip: "Berdiri_Lipat", lama: L(8, 14), ucap: p === "cuaca" ? this.pilih(SENDIRI.cuaca!) : undefined }] : null; },
      regang: () => (bebas.length ? [{ t: "pergi", pos: this.pilih(bebas) }, { t: "klip", klip: "Peregangan", lama: 4 }, { t: "klip", klip: "Berdiri_Diam", lama: L(1, 2.5) }] : null),
      papan: () => (B("papan_strategi").length ? [{ t: "pergi", pos: "papan_strategi" }, { t: "klip", klip: "Sentuh", lama: 4, ucap: p === "strategi" ? this.pilih(SENDIRI.strategi!) : undefined }, { t: "klip", klip: "Berdiri_Lipat", lama: L(3, 6) }] : null),
      joget: () => (bebas.length ? [{ t: "pergi", pos: this.pilih(bebas) }, { t: "klip", klip: "Joget", lama: 4 }] : null),
      kerja: () => (B(KERJA[p]).length ? [{ t: "pergi", pos: KERJA[p] }, this.kerjaDiPos(o), this.kerjaDiPos(o)] : null),
      tv: () => (B("tv_berdiri").length ? [{ t: "pergi", pos: "tv_berdiri" }, { t: "klip", klip: "Berdiri_Lipat", lama: L(6, 11), pandang: tv }] : null),
    };
    const boleh = Object.keys(buat).filter((n) => n !== o.lalu && (!singkat || ["kopi", "mobil", "rak", "pit", "regang", "jendela"].includes(n)));
    for (let k = 0; k < 8; k++) {
      const total = boleh.reduce((s, n) => s + (bobot[n][p] ?? bobot[n].u), 0);
      let x = this.acak() * total;
      const n = boleh.find((m) => (x -= bobot[m][p] ?? bobot[m].u) <= 0) ?? boleh[0], a = buat[n]();
      if (a) return { nama: n, aksi: a };
    }
    return null;
  }

  // ---------- langkah ----------
  langkah(dt: number) {
    this.waktu += dt;
    this.kursiLangkah(dt);
    for (const o of this.orang) this.orangLangkah(o, dt);
    this.obrolLangkah(dt);
    this.rapatLangkah(dt);
    if (this.suasana !== "santai" && !this.rapat) {
      // siaga: satu orang bergantian istirahat singkat; engineer tetap di pos
      this.jedaIstirahat -= dt;
      if (this.jedaIstirahat < 0) {
        this.jedaIstirahat = this.antara(28, 50);
        const o = this.cari((["cuaca", "ban", "performa", "strategi"] as Peran[])[this.giliran++ % 4]), k = this.orang.every((x) => x.kegiatan === "kerja") && !o.sibuk ? this.kegiatanSantai(o, true) : null;
        if (k) this.suruh(o, k.aksi, "istirahat");
      }
    }
    // balon santai dan radio tunggal hilang sendiri
    for (const b of [...this.balon]) if (this.waktu - b.sejak > Kru.lama(b.teks) + 0.6 && (b.jenis === "santai" || !this.rapat)) this.diam(b.peran);
    for (const o of this.orang) { const b = this.balon.find((x) => x.peran === o.peran); o.g.bicara = !!b && this.waktu - b.sejak < Kru.lama(b.teks); o.g.status = o.kegiatan; }
    this.tulisKursi(dt);
  }

  private kursiLangkah(dt: number) {
    for (const k of Object.values(this.kursi)) {
      k.s += Math.max(-dt * 1.5, Math.min(dt * 1.5, k.tS - k.s));
      // berputar setelah cukup mundur dari meja, dan lurus sebelum maju lagi
      const beda = sudut(k.tRot - k.rot);
      k.rot += Math.max(-dt * 2.9, Math.min(dt * 2.9, beda));
    }
  }
  private tulisKursi(_dt: number) {
    for (const [n, k] of Object.entries(this.kursi)) { const [x, z] = this.pusat(k); this.kursiGerak[n] = { x, z, rot: k.rot }; }
    for (const o of this.orang) {
      const n = o.duduk && !o.sibuk ? this.d.pos[o.pos]?.kursi : undefined;
      if (n) { const c = this.kursiGerak[n]; o.g.rot = c.rot; o.g.x = c.x + Math.sin(c.rot) * 0.29; o.g.z = c.z + Math.cos(c.rot) * 0.29; }
    }
  }

  private orangLangkah(o: Orang, dt: number) {
    const g = o.g;
    if (o.duduk || o.sibuk || o.obrol || (o.pos && !o.jalur.length) || Math.hypot(g.x - o.jangkar[0], g.z - o.jangkar[1]) > 0.25) { o.mandek = 0; o.jangkar = [g.x, g.z]; } else o.mandek += dt;
    if (o.trans.length) {
      const t = o.trans[0];
      t.t += dt;
      t.jalan(Math.min(1, t.t / t.lama));
      if (t.t >= t.lama) { o.trans.shift(); t.usai(); }
      return;
    }
    if (o.obrol) return;
    if (o.jalur.length) return this.jalan(o, dt);
    if (o.kini?.t === "klip") {
      o.sisa -= dt;
      if (o.sisa > 0) { this.poseBicara(o); return; }
      o.kini = null;
    }
    const a = o.antre.shift();
    if (!a) return this.menganggur(o);
    if (a.t === "benda") { g.benda = a.benda; return; }
    if (a.t === "klip") {
      o.kini = a; o.sisa = a.lama; g.klip = a.klip; g.tempo = 1; g.pandang = a.pandang ?? null;
      if (a.benda !== undefined) g.benda = a.benda;
      if (a.ucap && this.suasana === "santai") this.ucap(o.peran, a.ucap, "santai");
      return;
    }
    // pergi: pesan tempat lebih dulu, lalu berdiri bila sedang duduk
    if (this.milik.get(a.pos) !== o.peran) {
      if (this.milik.has(a.pos)) { if (o.kegiatan === "kerja" || o.kegiatan === "rapat") { this.usir(a.pos, o); o.antre.unshift(a); this.sementara(o, 0.5); } else { o.antre = []; } return; }
      this.milik.set(a.pos, o.peran);
    }
    if (o.pos === a.pos && !o.jalur.length) return;
    o.kini = a;
    if (o.duduk) {
      // ruang di depan kursi harus kosong dulu supaya tidak bangun menabrak orang
      const t = this.masuk(o, o.pos).titik, q = this.orang.find((x) => x !== o && !x.duduk && Math.hypot(x.g.x - t[0], x.g.z - t[1]) < 0.62);
      if (q) { if (!q.berjalan && !q.sibuk && q.jedaMinta < this.waktu) { q.jedaMinta = this.waktu + 2.2; this.geser(q, [[o.g.x, o.g.z], t]); } o.antre.unshift(a); this.sementara(o, 0.35); return; }
      this.bangun(o); o.antre.unshift(a); o.kini = null; return; }
    if (o.pos && o.pos !== a.pos) this.milik.delete(o.pos);
    o.pos = "";
    o.tunggu = 0;
    if (this.rencana(o, a.pos)) return;
    // jalan tertutup orang: minta yang menghalangi bergeser, lalu coba lagi beberapa kali
    this.milik.delete(a.pos);
    if (++o.gagal >= 2) this.mintaJalan(o, a.pos);
    if (o.kegiatan === "kerja" || o.kegiatan === "rapat" || (o.gagal < 3 && a.pos[0] !== "@")) o.antre.unshift(a); else { o.antre = []; o.gagal = 0; }
    this.sementara(o, 0.7);
  }
  private sementara(o: Orang, lama: number) { o.kini = { t: "klip", klip: "Berdiri_Diam", lama }; o.sisa = lama; if (!o.duduk) o.g.klip = "Berdiri_Diam"; o.g.tempo = 1; }
  /** Pemilik pos kerja berhak meminta posnya dikosongkan. */
  private usir(pos: string, oleh: Orang) { const p = this.milik.get(pos); if (!p || p === oleh.peran) return; const o = this.cari(p); if (o.kegiatan !== "rapat") { o.antre = []; o.sisa = 0; if (o.jalur.length) { this.lepasTujuan(o); o.jalur = []; o.kini = null; } o.kegiatan = this.suasana === "santai" ? "" : "kerja"; } }

  /** Orang yang mengurus kalimat utama di layar ikut menyampaikannya beberapa detik. */
  lapor(p: Peran, lama: number) { this.pelapor = { p, sampai: this.waktu + lama }; }
  private pelapor: { p: Peran; sampai: number } | null = null;
  private poseBicara(o: Orang) {
    if (this.pelapor && this.waktu > this.pelapor.sampai) { const x = this.cari(this.pelapor.p); this.pelapor = null; if (x.kini?.t === "klip" && !this.pembicara) x.g.klip = x.kini.klip; }
    if (this.pelapor?.p === o.peran && !this.rapat && !this.pembicara && o.kegiatan === "kerja" && this.d.pos[o.pos]?.jenis !== "sim") { o.g.klip = o.duduk ? "Duduk_Bicara" : "Berdiri_Bicara"; return; }
    // radio tunggal: engineer bergerak seperti orang bicara
    if (this.pembicara !== o.peran || this.rapat) return;
    const b = this.balon.find((x) => x.peran === o.peran);
    if (!b) return;
    const bicara = this.waktu - b.sejak < Kru.lama(b.teks);
    if (o.duduk) o.g.klip = this.d.pos[o.pos]?.jenis === "sim" ? "Menyetir" : bicara ? "Duduk_Bicara" : (o.kini as { klip: string }).klip;
    else o.g.klip = bicara ? "Berdiri_Bicara" : (o.kini as { klip: string }).klip;
  }
  private menganggur(o: Orang) {
    if (this.rapat && o.kegiatan === "rapat") {
      if (o.pos !== RAPAT[o.peran]) { o.antre.push({ t: "pergi", pos: RAPAT[o.peran] }); if (o.pos[0] !== "@") return; }
      return this.sementara(o, 0.4);
    }
    if (this.suasana !== "santai") {
      if (o.pos === KERJA[o.peran]) { o.kegiatan = "kerja"; o.g.benda = ""; o.antre.push(this.kerjaDiPos(o)); } else this.kePos(o);
      return;
    }
    // pilih kegiatan yang jalannya sedang terbuka
    let k = this.kegiatanSantai(o);
    for (let i = 0; i < 4 && k && !o.duduk; i++) { const a = k.aksi.find((x) => x.t === "pergi"), t = a?.t === "pergi" ? this.masuk(o, a.pos).titik : null; if (!t || this.peta.cari([o.g.x, o.g.z], t, this.penghalang(o, t))) break; k = i < 3 ? this.kegiatanSantai(o) : null; }
    if (!k) return this.sementara(o, this.antara(0.5, 1.2));
    o.lalu = k.nama; o.kegiatan = k.nama; o.antre = k.aksi;
  }

  // ---------- berjalan ----------
  private masuk(o: Orang, pos: string): { titik: Titik; rot: number } {
    if (pos[0] === "@") { const [x, z] = pos.slice(1).split(",").map(Number); return { titik: [x, z], rot: o.g.rot }; }
    const q = this.d.pos[pos];
    if (q.kursi) {
      const k = this.kursi[q.kursi], r = k.rot0 + k.putar, c: Titik = [k.x0 - Math.sin(k.rot0) * k.mundur, k.z0 - Math.cos(k.rot0) * k.mundur];
      return { titik: [c[0] + Math.sin(r) * 0.47, c[1] + Math.cos(r) * 0.47], rot: r };
    }
    if (q.sofa) return { titik: [q.p[0] + Math.sin(q.rot) * 0.18, q.p[1] + Math.cos(q.rot) * 0.18], rot: q.rot };
    if (q.jenis === "sim") return { titik: [q.p[0] + 0.05, q.p[1] - 0.86], rot: q.rot };
    void o;
    return { titik: q.p, rot: q.rot };
  }
  private penghalang(o: Orang, tujuan?: Titik): Cakram[] {
    const c: Cakram[] = [];
    for (const q of this.orang) if (q !== o && q.sibuk && this.pakaiKursi(q.pos)) { const [x, z] = this.masuk(q, q.pos).titik, s = Math.hypot(x - o.g.x, z - o.g.z); if (s > 0.3) c.push({ x, z, r: Math.min(0.5, s - 0.03) }); }
    for (const q of this.orang) if (q !== o && !q.berjalan) {
      const d = tujuan ? Math.hypot(q.g.x - tujuan[0], q.g.z - tujuan[1]) : 9, s = Math.hypot(q.g.x - o.g.x, q.g.z - o.g.z);
      c.push({ x: q.g.x, z: q.g.z, r: Math.max(0.3, Math.min(o.rapat + 0.06, d - 0.04, s - 0.03)) });
    }
    return c;
  }
  private rencana(o: Orang, pos: string, tambahan: Cakram[] = []): boolean {
    const t = this.masuk(o, pos).titik, j = this.peta.cari([o.g.x, o.g.z], t, [...this.penghalang(o, t), ...tambahan]);
    if (!j) return false;
    o.jalur = j; o.iJ = 1; o.gagal = 0; o.ulangRencana = 0.6; o.kini = { t: "pergi", pos };
    return true;
  }
  /** Titik di jalur sejauh s meter dari posisi sekarang. */
  private didepan(o: Orang, s: number): Titik {
    let x = o.g.x, z = o.g.z;
    for (let i = o.iJ; i < o.jalur.length; i++) { const [a, b] = o.jalur[i], d = Math.hypot(a - x, b - z); if (d >= s) return [x + ((a - x) * s) / d, z + ((b - z) * s) / d]; s -= d; x = a; z = b; }
    return [x, z];
  }
  private sisaJalur(o: Orang) { let s = 0, x = o.g.x, z = o.g.z; for (let i = o.iJ; i < o.jalur.length; i++) { s += Math.hypot(o.jalur[i][0] - x, o.jalur[i][1] - z); [x, z] = o.jalur[i]; } return s; }
  private peringkat(o: Orang) { return (o.kegiatan === "rapat" ? 0 : o.kegiatan === "kerja" ? 10 : 20) + URUT.indexOf(o.peran); }

  /** Lorong sempit bisa tertutup orang yang sedang berdiri. Orang itu diminta bergeser sebentar ke titik lega di luar jalur, lalu kembali. */
  private mintaJalan(o: Orang, pos: string) {
    if (o.jedaMinta > this.waktu) return;
    const lurus = this.peta.cari([o.g.x, o.g.z], this.masuk(o, pos).titik, []);
    if (!lurus) return;
    o.jedaMinta = this.waktu + 2.2;
    const halangi = this.orang.filter((q) => q !== o && !q.duduk && !q.sibuk && !q.berjalan && jarakJalur(q.g.x, q.g.z, lurus) < 0.62).sort((a, b) => Math.hypot(a.g.x - o.g.x, a.g.z - o.g.z) - Math.hypot(b.g.x - o.g.x, b.g.z - o.g.z));
    let n = 0;
    for (const q of halangi) if (n < 2 && q.pos[0] !== "@" && this.geser(q, lurus)) n++;
    if (n) return;
    // yang menghalangi terjepit juga: orang ini yang mengalah
    for (const q of halangi) if (q.jalur.length && this.geser(o, [[q.g.x, q.g.z], ...q.jalur.slice(q.iJ)])) return;
  }
  private pakaiKursi(n: string) { const q = this.d.pos[n]; return !!q && (!!q.kursi || q.jenis === "sim"); }
  /** Ruang untuk bangun dari kursi dan memundurkannya. */
  private diDekatKursi(p: Orang, t: Titik) { const n = p.kini?.t === "pergi" && p.jalur.length ? p.kini.pos : p.pos; if (!this.pakaiKursi(n)) return false; const k = this.masuk(p, n).titik; return Math.hypot(k[0] - t[0], k[1] - t[1]) < 0.85; }
  private geser(q: Orang, jalur: Titik[]): boolean {
    const calon: { t: Titik; n: number }[] = [];
    for (let r = 0.5; r <= 2.7; r += 0.22) for (let a = 0; a < 16; a++) {
      const t: Titik = [q.g.x + Math.cos((a * Math.PI) / 8) * r, q.g.z + Math.sin((a * Math.PI) / 8) * r];
      if (this.peta.jarak(t[0], t[1]) < 0.3 || jarakJalur(t[0], t[1], jalur) < 0.64 || this.orang.some((p) => p !== q && (Math.hypot(p.g.x - t[0], p.g.z - t[1]) < 0.66 || this.diDekatKursi(p, t)))) continue;
      calon.push({ t, n: r });
    }
    for (const { t } of calon.slice(0, 10)) {
      if (!this.peta.cari([q.g.x, q.g.z], t, this.penghalang(q, t))) continue;
      const kerja = q.kegiatan === "kerja" || q.kegiatan === "rapat", kembali = q.kini?.t === "pergi" ? q.kini.pos : q.pos, sisa = q.antre;
      this.akhiriObrol(q);
      if (q.jalur.length) { this.lepasTujuan(q); q.jalur = []; }
      q.kini = null; q.sisa = 0; q.g.pandang = null;
      q.antre = [{ t: "pergi", pos: `@${t[0].toFixed(2)},${t[1].toFixed(2)}` }, { t: "klip", klip: "Berdiri_Diam", lama: this.antara(1.6, 2.6) }, ...(kerja && kembali && kembali[0] !== "@" ? [{ t: "pergi", pos: kembali } as Aksi, ...sisa] : [])];
      this.buntu++;
      return true;
    }
    return false;
  }

  private jalan(o: Orang, dt: number) {
    const g = o.g, cepat = o.kegiatan === "rapat" || (o.kegiatan === "kerja" && this.suasana !== "santai"), maks = cepat ? 1.62 : o.peran === "engineer" ? 0.92 : 1.02;
    const sisa = this.sisaJalur(o);
    o.ulangRencana -= dt;
    if (sisa < 0.05) return this.tiba(o);
    let v = Math.min(maks, Math.sqrt(2 * 1.5 * sisa) + 0.12), minggir = false;
    for (const q of this.orang) {
      if (q === o) continue;
      const d0 = Math.hypot(q.g.x - g.x, q.g.z - g.z);
      if (d0 > 4) continue;
      if (q.berjalan) {
        // ramalkan 1,6 detik ke depan; yang peringkatnya lebih rendah mengalah
        let dekat = 9;
        for (let t = 0.2; t <= 1.6; t += 0.2) { const a = this.didepan(o, Math.max(0.5, o.v) * t), b = this.didepan(q, q.v * t); dekat = Math.min(dekat, Math.hypot(a[0] - b[0], a[1] - b[1])); }
        if (dekat < (o.mandek > 1.6 ? 0.47 : 0.64) && this.peringkat(o) > this.peringkat(q)) minggir = true;
      } else {
        for (let s = 0; s <= Math.min(1.4, sisa); s += 0.15) {
          const a = this.didepan(o, s);
          const n = Math.hypot(a[0] - q.g.x, a[1] - q.g.z);
          const kt = q.sibuk && this.pakaiKursi(q.pos) ? this.masuk(q, q.pos).titik : null, dk = kt ? Math.hypot(kt[0] - g.x, kt[1] - g.z) : 9, nk = kt ? Math.hypot(kt[0] - a[0], kt[1] - a[1]) : 9;
          if ((n >= o.rapat || n >= d0 - 0.005) && (nk >= o.rapat || nk >= dk - 0.005)) continue;   // menjauh dari orang yang sudah terlalu dekat selalu boleh
          if (o.ulangRencana <= 0) { const pos = (o.kini as { pos: string }).pos; if (!this.rencana(o, pos)) { minggir = true; o.ulangRencana = 0.8; } } else minggir = true;
          break;
        }
      }
    }
    if (minggir) {
      v = 0; o.tunggu += dt;
      if (o.tunggu > 1.1 && o.ulangRencana <= 0) {
        // jalan memutar dengan menganggap jalur orang lain sebagai penghalang
        const lain = this.orang.filter((q) => q !== o && q.berjalan).flatMap((q) => [0, 0.5, 1].map((s) => { const [x, z] = this.didepan(q, s); return { x, z, r: Math.max(0.2, Math.min(0.5, Math.hypot(x - g.x, z - g.z) - 0.03)) }; }));
        if (!this.rencana(o, (o.kini as { pos: string }).pos, lain)) o.ulangRencana = 0.7;
      }
    } else o.tunggu = 0;
    o.v += Math.max(-dt * 4.5, Math.min(dt * 2.4, v - o.v));
    const [tx, tz] = this.didepan(o, 0.28), arah = Math.atan2(tx - g.x, tz - g.z), beda = sudut(arah - g.rot);
    g.rot = sudut(g.rot + Math.max(-dt * 6.5, Math.min(dt * 6.5, beda)));
    const s = Math.max(0, o.v * dt * (Math.abs(beda) > 1.1 ? 0.15 : 1)), [x, z] = this.didepan(o, s);
    // pagar terakhir: tidak pernah melangkah mendekat ke orang lain di bawah jarak aman
    const aman = this.orang.every((q) => { if (q === o) return true; const n = Math.hypot(q.g.x - x, q.g.z - z); return n >= o.rapat || n >= Math.hypot(q.g.x - g.x, q.g.z - g.z); });
    if (aman) {
      let lewat = s;
      while (o.iJ < o.jalur.length) { const d = Math.hypot(o.jalur[o.iJ][0] - g.x, o.jalur[o.iJ][1] - g.z); if (d > lewat) break; lewat -= d; [g.x, g.z] = o.jalur[o.iJ]; o.iJ++; }
      g.x = x; g.z = z;
      o.macet = o.v > 0.05 ? 0 : o.macet + dt;
    } else { o.v = 0; o.macet += dt; o.tunggu += dt; }
    if (o.mandek > 2 && o.kini?.t === "pergi") this.mintaJalan(o, o.kini.pos);
    if (!o.jalur.length) return;
    if (o.macet > 5 || o.mandek > 5.5) this.lepaskan(o);
    const klip = o.peran === "engineer" || o.peran === "strategi" ? "Jalan_Santai" : "Jalan", laju = this.u[o.tubuh][klip].laju ?? 1;
    if (o.v > 0.06) { g.klip = klip; g.tempo = Math.max(0.35, o.v / laju); g.pandang = null; } else { g.klip = "Berdiri_Diam"; g.tempo = 1; }
  }
  /** Jalan keluar bila buntu: tujuan dibatalkan, mundur ke tempat bebas terdekat. */
  private lepaskan(o: Orang) {
    o.macet = 0; o.mandek = 0;
    const kerja = o.kegiatan === "kerja" || o.kegiatan === "rapat", tujuan = (o.kini as { pos: string } | null)?.pos, b = this.bebasPos("bebas_1", "bebas_2", "bebas_3", "bebas_4", "bebas_5", "bebas_6").sort((x, y) => this.jarak(o, x) - this.jarak(o, y));
    this.lepasTujuan(o); o.jalur = []; o.kini = null;
    o.antre = [...(b[0] ? [{ t: "pergi", pos: b[Math.min(b.length - 1, this.acak() > 0.5 ? 1 : 0)] } as Aksi] : []), ...(kerja && tujuan ? [{ t: "pergi", pos: tujuan } as Aksi] : [])];
    this.buntu++;
  }
  buntu = 0;

  private tambah(o: Orang, lama: number, jalan: (u: number) => void, usai: () => void = () => {}) { o.trans.push({ t: 0, lama: Math.max(0.01, lama), jalan, usai }); }
  private putar(o: Orang, rot: number) { let r0 = 0, b = 0, mulai = false; const lama = Math.min(0.7, Math.abs(sudut(rot - o.g.rot)) / 5 + 0.05); this.tambah(o, lama, (u) => { if (!mulai) { mulai = true; r0 = o.g.rot; b = sudut(rot - r0); if (Math.abs(b) > 0.5) { o.g.klip = "Jalan"; o.g.tempo = 0.7; } else o.g.klip = "Berdiri_Diam"; } o.g.rot = r0 + b * halus(u); }, () => { o.g.rot = sudut(rot); o.g.klip = "Berdiri_Diam"; o.g.tempo = 1; }); }

  private tiba(o: Orang) {
    const pos = (o.kini as { pos: string }).pos, q = this.d.pos[pos], m = this.masuk(o, pos), g = o.g;
    o.jalur = []; o.v = 0; o.kini = null; o.pos = pos; o.macet = 0;
    g.klip = "Berdiri_Diam"; g.tempo = 1;
    if (pos[0] === "@") return;
    this.putar(o, m.rot);
    if (q.jenis === "berdiri") return;
    g.benda = "";
    if (q.jenis === "sim") {
      const x0 = g.x, z0 = g.z;
      this.tambah(o, this.durasi(o, "Duduk_Masuk"), (u) => { g.klip = "Duduk_Masuk"; const e = halus(Math.min(1, u * 1.25)); g.x = x0 + (q.p[0] - x0) * e; g.z = z0 + (q.p[1] - z0) * e; }, () => { o.duduk = true; g.klip = "Menyetir"; g.x = q.p[0]; g.z = q.p[1]; });
      return;
    }
    // mundur selangkah sampai betis menyentuh kursi, lalu duduk
    const x1 = m.titik[0] - Math.sin(m.rot) * 0.18, z1 = m.titik[1] - Math.cos(m.rot) * 0.18, x0 = g.x, z0 = g.z;
    this.tambah(o, 0.42, (u) => { g.klip = "Jalan"; g.tempo = -0.55; g.x = x0 + (x1 - x0) * u; g.z = z0 + (z1 - z0) * u; }, () => { g.tempo = 1; });
    this.tambah(o, this.durasi(o, "Duduk_Masuk"), () => { g.klip = "Duduk_Masuk"; g.tempo = 1; }, () => {
      o.duduk = true; g.klip = "Duduk_Diam";
      if (q.kursi) this.arahKursi(q.kursi, 0, null);
    });
    if (q.kursi) this.tambah(o, 1.05, () => { g.klip = "Duduk_Diam"; this.ikutKursi(o, q.kursi!); });
  }
  private arahKursi(n: string, s: number, hadap: number | null) { const k = this.kursi[n]; k.tS = s; k.tRot = hadap ?? (s ? k.rot0 + k.putar : k.rot0); }
  private ikutKursi(o: Orang, n: string) { const k = this.kursi[n], [x, z] = this.pusat(k); o.g.rot = k.rot; o.g.x = x + Math.sin(k.rot) * 0.29; o.g.z = z + Math.cos(k.rot) * 0.29; }
  private bangun(o: Orang) {
    const q = this.d.pos[o.pos], g = o.g;
    g.pandang = null; g.benda = "";
    if (q.kursi) { this.tambah(o, 1.05, () => { g.klip = "Duduk_Diam"; this.arahKursi(q.kursi!, 1, null); this.ikutKursi(o, q.kursi!); }); }
    const sim = q.jenis === "sim", keluar = sim ? this.masuk(o, o.pos).titik : null;
    this.tambah(o, this.durasi(o, "Duduk_Keluar"), (u) => { g.klip = "Duduk_Keluar"; g.tempo = 1; if (keluar) { const e = halus(Math.max(0, u * 1.2 - 0.2)); g.x = q.p[0] + (keluar[0] - q.p[0]) * e; g.z = q.p[1] + (keluar[1] - q.p[1]) * e; } }, () => { o.duduk = false; g.klip = "Berdiri_Diam"; });
  }

  // ---------- obrolan ----------
  private akhiriObrol(o: Orang) {
    const b = o.obrol;
    if (!b) return;
    for (const x of [b.a, b.b]) { x.obrol = null; x.g.pandang = null; if (x.g.bicara || this.balon.some((q) => q.peran === x.peran && q.jenis === "santai")) this.diam(x.peran); x.g.klip = x.duduk ? "Duduk_Diam" : "Berdiri_Diam"; if (x.jalur.length && x.kini?.t === "pergi") { const pos = x.kini.pos; if (!this.rencana(x, pos)) x.ulangRencana = 0; } }
    this.obrol = this.obrol.filter((x) => x !== b);
    this.jedaObrol = this.antara(4, 11);
  }
  private obrolLangkah(dt: number) {
    for (const b of [...this.obrol]) {
      b.sisa -= dt;
      const [p, l] = b.i % 2 ? [b.b, b.a] : [b.a, b.b];
      for (const [x, y] of [[p, l], [l, p]] as const) {
        x.g.pandang = [y.g.x, y.duduk ? 1.2 : 1.6, y.g.z];
        if (!x.duduk) { const r = sudut(Math.atan2(y.g.x - x.g.x, y.g.z - x.g.z) - x.g.rot); x.g.rot += Math.max(-dt * 3, Math.min(dt * 3, r)) * (Math.abs(r) > 0.25 ? 1 : 0.2); }
        x.g.tempo = 1;
      }
      const sim = (x: Orang) => this.d.pos[x.pos]?.jenis === "sim";
      p.g.klip = sim(p) ? "Menyetir" : p.duduk ? "Duduk_Bicara" : p.g.benda === "telepon" ? "Telepon" : "Berdiri_Bicara";
      l.g.klip = sim(l) ? "Menyetir" : l.duduk ? "Duduk_Diam" : "Berdiri_Diam";
      if (b.sisa > 0) continue;
      this.diam(p.peran);
      if (++b.i >= b.baris.length) { this.akhiriObrol(b.a); continue; }
      const q = b.i % 2 ? b.b : b.a;
      this.ucap(q.peran, b.baris[b.i], "santai"); b.sisa = Kru.lama(b.baris[b.i]) + 0.25;
    }
    this.jedaObrol -= dt;
    if (this.jedaObrol > 0 || this.obrol.length || this.suasana !== "santai" || this.rapat) return;
    const boleh = (o: Orang) => !o.sibuk && !o.obrol && o.kegiatan !== "rapat" && !["Telepon", "Jongkok", "Joget", "Peregangan", "Sentuh", "Ambil", "Minum"].includes(o.g.klip) && !this.balon.some((b) => b.peran === o.peran);
    for (const a of this.orang) for (const b of this.orang) {
      if (a.peran >= b.peran || !boleh(a) || !boleh(b)) continue;
      const d = Math.hypot(a.g.x - b.g.x, a.g.z - b.g.z), dua = a.berjalan && b.berjalan, satu = a.berjalan !== b.berjalan;
      if (satu || d > (dua ? 1.75 : 2.2) || d < 0.85) continue;
      if (!dua && (a.jalur.length || b.jalur.length)) continue;
      // berpapasan: hanya bila saling mendekat, dan tidak di ambang pintu
      if (dua && (Math.cos(a.g.rot - b.g.rot) > -0.2 || this.peta.jarak(a.g.x, a.g.z) < 0.4 || this.peta.jarak(b.g.x, b.g.z) < 0.4)) continue;
      const c = dua ? 0.35 : 0.75;
      if (this.acak() > c) { this.jedaObrol = 1.5; return; }
      const khas = KHAS[a.peran] && this.acak() < 0.4 ? KHAS[a.peran]! : null, baris = this.pilih(khas ?? UMUM), balik = !khas && this.acak() < 0.5, o: Obrol = { a: balik ? b : a, b: balik ? a : b, baris, i: 0, sisa: Kru.lama(baris[0]) + 0.25 };
      a.obrol = b.obrol = o; a.v = b.v = 0;
      this.obrol.push(o);
      this.ucap(o.a.peran, baris[0], "santai");
      return;
    }
  }

  // ---------- rapat ----------
  private rapatLangkah(dt: number) {
    const r = this.rapat;
    if (!r) return;
    const ikut = this.orang.filter((o) => o.kegiatan === "rapat"), E = this.cari("engineer"), meja = this.d.benda.meja.p;
    // engineer yang sudah duduk memutar kursinya ke arah meja supaya wajahnya terlihat
    const kE = this.kursi.engineer;
    if (E.pos === KERJA.engineer && E.duduk && !E.sibuk && r.fase !== "bubar") { kE.tS = 1; const c = this.pusat(kE); kE.tRot = Math.atan2(meja[0] - c[0], meja[2] - c[1]); }
    r.sisa -= dt;
    if (r.fase === "kumpul") {
      const perlu = r.n.baris[0].agent, siap = ikut.filter((o) => o.pos === RAPAT[o.peran] && !o.sibuk && !o.jalur.length);
      if (siap.length === ikut.length || (r.sisa < 6 && siap.some((o) => o.peran === perlu)) || r.sisa < 0) { r.fase = "bicara"; r.i = -1; r.sisa = 0; }
    }
    if (r.fase === "bicara" && r.sisa <= 0) {
      if (r.i >= 0) this.diam(r.n.baris[r.i].agent);
      if (++r.i < r.n.baris.length) { const b = r.n.baris[r.i]; this.ucap(b.agent, b.ucapan, "rapat"); r.sisa = Kru.lama(b.ucapan) + 0.45; }
      else { r.fase = "radio"; this.ucap("engineer", r.n.radio, "radio"); r.sisa = Kru.lama(r.n.radio) + 1.2; this.saatRadio?.(r.n); }
    }
    if (r.fase === "radio" && r.sisa <= 0) { this.diam("engineer"); r.fase = "bubar"; r.sisa = 0.8; kE.tS = E.pos === KERJA.engineer && E.duduk ? 0 : kE.tS; if (kE.tS === 0) kE.tRot = kE.rot0; }
    if (r.fase === "bubar" && r.sisa <= 0) { this.rapat = null; this.pembicara = null; for (const o of ikut) { o.g.pandang = null; o.kegiatan = this.suasana === "santai" ? "" : "kerja"; o.antre = []; o.sisa = 0; } this.saatUsai?.(r.n); return; }
    // yang bicara bergerak, yang lain menyimak
    for (const o of ikut) {
      if (o.sibuk || o.jalur.length || o.pos !== RAPAT[o.peran]) continue;
      const b = this.pembicara === o.peran, p = this.pembicara && this.pembicara !== o.peran ? this.cari(this.pembicara) : null;
      o.g.klip = o.duduk ? (b ? "Duduk_Bicara" : "Duduk_Diam") : b ? "Berdiri_Bicara" : r.fase === "radio" && o.peran === "ban" ? "Setuju" : o.peran === "cuaca" ? "Berdiri_Lipat" : "Berdiri_Diam";
      o.g.tempo = 1;
      o.g.pandang = p ? [p.g.x, p.duduk ? 1.2 : 1.6, p.g.z] : [meja[0], 0.85, meja[2]];
    }
  }
}
