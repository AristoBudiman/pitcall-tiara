/** Menyalakan aplikasi telemetri dan server pit wall dengan logika yang sama seperti mulai.ps1, lewat penjaga.py. */
"use strict";
const { spawn } = require("node:child_process");
const { EventEmitter } = require("node:events");
const fs = require("node:fs");
const http = require("node:http");
const net = require("node:net");
const path = require("node:path");
const { StringDecoder } = require("node:string_decoder");
const { P, T } = require("./bahasa.cjs");
const { perbaruiModel } = require("./setelan.cjs");

const tidur = (ms) => new Promise((r) => setTimeout(r, ms));
const adalahRepo = (d) => !!d && ["pitwall/server/__main__.py", "pitwall/web/index.html", "backend/app/main.py"].every((x) => fs.existsSync(path.join(d, x)));

/** Isi JSON bila alamatnya menjawab, null bila tidak. */
function ambil(alamat, batas = 900) {
  return new Promise((selesai) => {
    const r = http.get(alamat, { timeout: batas }, (x) => {
      let isi = ""; x.setEncoding("utf8"); x.on("data", (d) => { isi += d; }); x.on("error", () => selesai(null));
      x.on("end", () => { if (x.statusCode >= 400) return selesai(null); try { selesai(JSON.parse(isi)); } catch { selesai({}); } });
    });
    r.on("timeout", () => r.destroy()); r.on("error", () => selesai(null));
  });
}
const portTerpakai = (port) => new Promise((selesai) => { const s = net.createServer(); s.once("error", () => selesai(true)); s.listen(port, "127.0.0.1", () => s.close(() => selesai(false))); });

function terbaru(folder) {
  let t = 0;
  for (const e of fs.existsSync(folder) ? fs.readdirSync(folder, { withFileTypes: true }) : []) { const p = path.join(folder, e.name); t = Math.max(t, e.isDirectory() ? terbaru(p) : fs.statSync(p).mtimeMs); }
  return t;
}
/** Baris galat terakhir di log, untuk menjelaskan sebab gagal. */
function sebab(berkas) {
  try {
    const isi = fs.readFileSync(berkas, "utf8").split(/\n--- .* dinyalakan ---\n/).pop().trim().split("\n");
    const b = [...isi].reverse().find((x) => /error|errno|gagal|exception/i.test(x)) ?? isi.at(-1) ?? "";
    return b.replace(/^[\d:, -]+\[?\w*\]?\s*/, "").trim().slice(0, 220);
  } catch { return ""; }
}

/** `pesan` berisi kunci dan nilai; `message` kalimat Indonesianya, untuk log. */
class Galat extends Error { constructor(langkah, pesan, log) { super(T(pesan, "id")); this.pesan = pesan; this.langkah = langkah; this.log = log; } }

/** Kode keluar Windows yang tidak meninggalkan pesan di log. */
const JATUH = { 0xc0000005: P("jatuh_memori"), 0xc0000409: P("jatuh_tumpukan"), 0xc000013a: P("jatuh_luar") };
class Layanan extends EventEmitter {
  /** paket: { python, data, brankas, versi } bila dipasang lewat installer. Tanpa itu semuanya dibaca dari folder proyek. */
  constructor({ repo, folderLog, paket = null, port = 8100, hulu = paket ? "127.0.0.1:8010" : "127.0.0.1:8000", peluncur = "", suara = true, batasTelemetri = 40 }) {
    super();
    Object.assign(this, { repo, folderLog, paket, portAwal: port, port, hulu, peluncur, suara, batasTelemetri, mode: "live", jaringan: false });
    this.milikku = new Set(); this.mati = []; this.proses = null; this.menutup = false; this.batal = 0;
    fs.mkdirSync(folderLog, { recursive: true });
  }
  get pitwall() { return path.join(this.repo, "pitwall"); }
  get python() { return this.paket ? this.paket.python : path.join(this.pitwall, "server", ".venv", "Scripts", "python.exe"); }
  get alamat() { return `http://127.0.0.1:${this.port}`; }
  log(nama) {
    const f = path.join(this.folderLog, `${nama}.log`);
    try { if (fs.statSync(f).size > 2e6) fs.renameSync(f, `${f}.lama`); } catch { /* belum ada */ }
    return f;
  }
  catat(teks) { try { fs.appendFileSync(path.join(this.folderLog, "desktop.log"), `${new Date().toLocaleString("sv")} ${teks}\n`); } catch { /* log tidak boleh menghentikan aplikasi */ } }
  langkah(id, keadaan, teks) { this.catat(`${id} ${keadaan}: ${T(teks, "id")}`); this.emit("langkah", { id, keadaan, teks }); }

  jalankan(exe, argumen, folder, log) {
    return new Promise((selesai) => {
      const f = fs.openSync(log, "a"), p = spawn(exe, argumen, { cwd: folder, windowsHide: true, stdio: ["ignore", f, f] });
      this.sementara = p;
      p.on("error", (e) => { fs.writeSync(f, `${e.message}\n`); fs.closeSync(f); selesai(-1); }); p.on("exit", (k) => { this.sementara = null; try { fs.closeSync(f); } catch { /* sudah tertutup */ } selesai(k ?? -1); });
    });
  }

  /** Letak data pemakai saat dipasang lewat installer: semua yang ditulis ada di sini, tidak ada yang di folder pemasangan. */
  get lingkunganPaket() {
    if (!this.paket) return {}; const d = this.paket.data;
    return { PITWALL_DATA: path.join(d, "garasi"), PITWALL_REPLAY: path.join(d, "replay"), PITWALL_CONFIG_LAMA: path.join(d, "config.toml"), PITWALL_MODEL: path.join(d, "model"), PITWALL_CACHE_SUARA: path.join(d, "suara"), PITWALL_BRANKAS: this.paket.brankas, PITWALL_PEMASANGAN: "terpasang", PITWALL_VERSI: this.paket.versi, PITWALL_HULU: this.hulu, GEMINI_API_KEY: "" };
  }

  /** Ditulis ke berkas sementara lalu diganti nama, jadi setelan pemakai tidak pernah tertinggal separuh. Gagal menulis tidak menghalangi aplikasinya terbuka. */
  perbaruiSetelan(c) {
    try { const lama = fs.readFileSync(c, "utf8"), baru = perbaruiModel(lama); if (baru === lama) return; fs.writeFileSync(`${c}.baru`, baru); fs.renameSync(`${c}.baru`, c); this.catat("setelan: urutan model Gemini diperbarui"); } catch (e) { this.catat(`setelan tidak diperbarui: ${e.message}`); }
  }

  async siapkan() {
    this.langkah("siap", "jalan", P("periksa"));
    if (this.paket) {
      if (![this.python, path.join(this.pitwall, "web/dist/index.html"), path.join(this.pitwall, "server/__main__.py"), path.join(this.repo, "backend/app/main.py")].every((f) => fs.existsSync(f))) throw new Galat("siap", P("paket_rusak"));
      const c = path.join(this.paket.data, "config.toml"); fs.mkdirSync(this.paket.data, { recursive: true });
      if (!fs.existsSync(c)) fs.copyFileSync(path.join(this.pitwall, "pemasangan/config.awal.toml"), c);
      else this.perbaruiSetelan(c);
      return this.langkah("siap", "ok", P("berkas_siap"));
    }
    const log = this.log("persiapan");
    if (!fs.existsSync(this.python)) {
      this.langkah("siap", "jalan", P("python"));
      const dasar = path.join(this.repo, ".venv", "Scripts", "python.exe"), s = path.join(this.pitwall, "server");
      if (await this.jalankan(fs.existsSync(dasar) ? dasar : "python", ["-m", "venv", path.join(s, ".venv")], this.pitwall, log) || await this.jalankan(this.python, ["-m", "pip", "install", "-q", "-r", path.join(s, "requirements.txt")], this.pitwall, log)) throw new Galat("siap", P("paket_gagal"), log);
    }
    const web = path.join(this.pitwall, "web"), hasil = path.join(web, "dist", "index.html"), ada = fs.existsSync(hasil);
    const sumber = Math.max(terbaru(path.join(web, "src")), terbaru(path.join(this.pitwall, "aksi")), terbaru(path.join(web, "public")), fs.statSync(path.join(web, "index.html")).mtimeMs, terbaru(path.join(this.repo, "frontend", "src")));
    if (!ada || fs.statSync(hasil).mtimeMs < sumber) {
      this.langkah("siap", "jalan", P("bangun"));
      const npm = (...a) => this.jalankan("cmd.exe", ["/d", "/s", "/c", "npm.cmd", ...a], web, log);
      const kode = (fs.existsSync(path.join(web, "node_modules")) ? 0 : await npm("ci", "--no-audit", "--no-fund")) || (await npm("run", "build", "--silent"));
      if (kode && !fs.existsSync(hasil)) throw new Galat("siap", P("bangun_gagal"), log);
      if (kode) return this.langkah("siap", "awas", P("bangun_lama"));
    }
    this.langkah("siap", "ok", P("berkas_siap"));
  }

  async penjaga() {
    if (this.proses) return;
    await new Promise((ya, tidak) => {
      const p = spawn(this.python, [path.join(__dirname, "penjaga.py"), this.folderLog], { cwd: this.pitwall, windowsHide: true, stdio: ["pipe", "pipe", "pipe"] }), d = new StringDecoder("utf8"); let sisa = "", siap = false;
      p.stdin.on("error", () => {}); p.stderr.on("data", (x) => this.catat(`penjaga: ${x}`));
      p.on("error", (e) => tidak(new Galat("siap", P("python_gagal", { sebab: e.message }))));
      p.on("exit", (k) => { p.stdin.end(); this.proses = null; this.milikku.clear(); this.emit("penjaga-berhenti", k); if (!siap) tidak(new Galat("siap", P("penjaga_gagal"))); });
      p.stdout.on("data", (x) => { sisa += d.write(x); const b = sisa.split("\n"); sisa = b.pop(); for (const s of b) { let k; try { k = JSON.parse(s); } catch { continue; } if (k.kejadian === "siap") { siap = true; ya(); } else this.terima(k); } });
      this.proses = p;
    });
  }
  perintah(isi) { this.proses?.stdin.write(`${JSON.stringify(isi)}\n`); }
  terima(k) {
    this.catat(`penjaga ${JSON.stringify(k)}`); this.emit("kejadian", k);
    if (k.kejadian === "nyala") this.milikku.add(k.nama);
    if (k.kejadian === "berhenti") { this.milikku.delete(k.nama); if (!k.diminta && !this.menutup && this.siap) void this.pulihkan(k.nama, k.kode); }
  }
  nyala(nama, argumen, folder, lingkungan) { this.perintah({ perintah: "nyala", nama, argumen, folder, lingkungan, log: this.log(nama) }); }

  /** Menunggu alamat menjawab. false bila waktunya habis, atau prosesnya berhenti lebih dulu. */
  async tunggu(nama, alamat, detik) {
    let berhenti = null; const f = (k) => { if (k.nama === nama && (k.kejadian === "berhenti" || k.kejadian === "gagal")) berhenti = k; };
    this.on("kejadian", f);
    try { for (const t = Date.now(); Date.now() - t < detik * 1000 && !this.menutup;) { if (await ambil(alamat)) return { siap: true }; if (berhenti) return { siap: false, berhenti }; await tidur(200); } return { siap: false }; } finally { this.off("kejadian", f); }
  }

  async telemetri() {
    this.langkah("telemetri", "jalan", P("t_cari"));
    // punya sendiri dan terpisah dari aplikasi lain di komputer ini: port yang terpakai dilewati, bukan dipinjam
    if (this.paket && !this.milikku.has("telemetri") && !this.siap) { const [h, p] = this.hulu.split(":"); let n = +p; while (n < +p + 9 && await portTerpakai(n)) n++; this.hulu = `${h}:${n}`; }
    const kesehatan = `http://${this.hulu}/api/health`;
    if (!this.paket && !this.milikku.has("telemetri") && await ambil(kesehatan)) return this.langkah("telemetri", "ok", P("t_dipakai"));
    this.langkah("telemetri", "jalan", P("t_nyala"));
    const lama = path.join(this.repo, ".venv", "Scripts", "python.exe");
    if (this.paket) this.nyala("telemetri", [this.python, this.peluncur || path.join(this.pitwall, "pemasangan/telemetri.py")], this.paket.data, { ...this.lingkunganPaket, PITWALL_UCAP: "1" });
    // PYTHONPATH: paket yang terpasang di .venv menyimpan alamat penuh, yang basi setelah folder proyek diganti nama
    else this.nyala("telemetri", [fs.existsSync(lama) ? lama : "python", ...(this.peluncur ? [this.peluncur] : ["-m", "app.main"])], this.repo, { PITWALL_UCAP: "1", PYTHONPATH: path.join(this.repo, "backend") });
    const r = await this.tunggu("telemetri", kesehatan, this.batasTelemetri);
    if (r.siap) return this.langkah("telemetri", "ok", P("t_siap"));
    const log = this.log("telemetri");
    if (r.berhenti) { const s = r.berhenti.pesan ?? sebab(log); throw new Galat("telemetri", P("t_berhenti", { sebab: s || P("kode", { kode: r.berhenti.kode }) }), log); }
    this.langkah("telemetri", "awas", P("t_lambat"));
  }

  async server() {
    this.langkah("server", "jalan", P("s_nyala"));
    for (this.port = this.portAwal; ; this.port++) {
      const s = await ambil(`${this.alamat}/pitwall/status`);
      if (s?.mode && !this.paket && s.pemasangan !== "terpasang") { this.dipinjam = true; return this.langkah("server", "ok", P("s_dipakai", { port: this.port })); }
      if (!(await portTerpakai(this.port))) break;
      this.catat(`port ${this.port} dipakai program lain`);
      if (this.port - this.portAwal >= 9) throw new Galat("server", P("s_port_habis", { awal: this.portAwal, akhir: this.port }));
    }
    this.dipinjam = false; await this.nyalakanServer();
    this.langkah("server", "ok", this.port === this.portAwal ? P("s_siap") : P("s_port_lain", { awal: this.portAwal, port: this.port }));
  }
  async nyalakanServer() {
    this.nyala("server", [this.python, "-m", "server", "--port", String(this.port), "--mode", this.mode], this.pitwall, { ...this.lingkunganPaket, PITWALL_UCAP: this.suara ? "1" : "0", PITWALL_HULU: this.hulu });
    const r = await this.tunggu("server", `${this.alamat}/pitwall/status`, 25), log = this.log("server");
    if (!r.siap) throw new Galat("server", r.berhenti ? P("s_berhenti", { sebab: r.berhenti.pesan ?? (sebab(log) || P("kode", { kode: r.berhenti.kode })) }) : P("s_diam"), log);
  }

  async mulai({ tanpaTelemetri = false } = {}) {
    this.siap = false; this.mati = [];
    await this.siapkan(); await this.penjaga();
    if (tanpaTelemetri) this.langkah("telemetri", "awas", P("t_lewati")); else await this.telemetri();
    await this.server(); this.siap = true;
    if (tanpaTelemetri) void this.kabar("gagal", P("t_tanpa"));
  }

  /** Proses milik kita mati di tengah jalan: nyalakan lagi, paling banyak tiga kali dalam semenit. */
  async pulihkan(nama, kode) {
    const t = Date.now(); this.mati = [...this.mati.filter((x) => t - x.t < 60000 || x.nama !== nama), { nama, t }];
    const n = this.mati.filter((x) => x.nama === nama).length; this.catat(`${nama} mati di tengah (kode ${kode}), percobaan ${n}`);
    const alasan = JATUH[kode >>> 0] ?? (sebab(this.log(nama)) || P("kode", { kode }));
    if (nama === "telemetri") void this.kabar(n > 3 ? "gagal" : "menyala", n > 3 ? P("t_menyerah", { n, sebab: alasan }) : P("t_lagi", { sebab: alasan }));
    if (n > 3) return this.emit("menyerah", nama, alasan);
    this.emit("pulih", { nama, selesai: false }); await tidur(n * 400); if (this.menutup) return;
    try {
      if (nama === "server") { await this.nyalakanServer(); if (this.jaringan) await this.kirimSetelan({ jaringan: true }); } else await this.telemetri();
      this.emit("pulih", { nama, selesai: true });
    } catch (e) { this.catat(`gagal pulih: ${e.message}`); /* percobaan berikutnya sudah berjalan bila ia mati lagi selagi ditunggu */ if (nama === "telemetri" && this.mati.filter((x) => x.nama === nama).at(-1)?.t === t) void this.kabar("gagal", e.pesan ?? e.message); if (!this.milikku.has(nama) && nama === "server" && this.mati.filter((x) => x.nama === nama).length > 3) this.emit("menyerah", nama, e.pesan ?? e.message); }
  }
  /** Server hanya tahu tersambung atau tidak; sebabnya diketahui di sini. */
  kabar(keadaan, alasan = null) { return this.kirimSetelan({ keadaan, sebab: alasan }, "telemetri"); }
  /** Menekan aksi lewat jalan yang sama dengan stream deck. */
  aksi(id) { return new Promise((ya) => { const r = http.request(`${this.alamat}/pitwall/aksi/${encodeURIComponent(id)}`, { method: "POST", timeout: 2000 }, (x) => { x.resume(); x.on("end", () => ya(x.statusCode === 200)); }); r.on("error", () => ya(false)); r.on("timeout", () => r.destroy()); r.end(); }); }
  kirimSetelan(isi, jalur = "setelan") { return new Promise((ya) => { const d = JSON.stringify(isi), r = http.request(`${this.alamat}/pitwall/${jalur}`, { method: "POST", timeout: 5000, headers: { "content-type": "application/json", "content-length": Buffer.byteLength(d) } }, (x) => { x.resume(); x.on("end", () => ya(true)); }); r.on("error", () => ya(false)); r.on("timeout", () => r.destroy()); r.end(d); }); }
  /** Halaman mengubah mode, suara, atau akses HP langsung ke server; ini mencatatnya supaya bertahan bila server dinyalakan ulang. */
  async segarkan() { const s = await ambil(`${this.alamat}/pitwall/status`); if (!s?.mode) return null; this.mode = s.mode; if (typeof s.suara === "boolean") this.suara = s.suara; this.jaringan = !!s.jaringan?.nyala; return s; }

  /** Menghentikan yang kita nyalakan saja. Penjaga memberi waktu menutup rekaman, lalu memaksa. */
  async tutup() {
    this.menutup = true; this.siap = false;
    if (this.sementara?.pid) spawn("taskkill", ["/PID", String(this.sementara.pid), "/T", "/F"], { windowsHide: true });
    const p = this.proses; if (!p) return;
    await new Promise((ya) => { const batas = setTimeout(() => { p.kill(); ya(); }, 24000); p.once("exit", () => { clearTimeout(batas); ya(); }); this.perintah({ perintah: "selesai" }); p.stdin.end(); });
  }
}
module.exports = { Layanan, Galat, adalahRepo, ambil };
