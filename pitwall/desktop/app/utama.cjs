/** PitCall untuk Windows: satu jendela, satu salinan, dan semua proses yang dinyalakannya ikut berhenti. */
"use strict";
const { app, BrowserWindow, Menu, dialog, globalShortcut, ipcMain, screen, session, shell } = require("electron");
const fs = require("node:fs");
const path = require("node:path");
const { pathToFileURL } = require("node:url");
const { Layanan, adalahRepo, ambil } = require("./layanan.cjs");
const { sentuh, layarUji, muat } = require("./layar.cjs");
const { folderSetelan } = require("./setelan.cjs");
const { P, T, bahasa, pakaiFolder, pakaiBahasa } = require("./bahasa.cjs");

// hanya dipakai uji otomatis: folder data, port, dan peluncur pengganti
const UJI = { data: process.env.PITWALL_DESKTOP_DATA, port: +process.env.PITWALL_DESKTOP_PORT || undefined, hulu: process.env.PITWALL_DESKTOP_HULU || undefined, peluncur: process.env.PITWALL_DESKTOP_PELUNCUR || undefined, batasTelemetri: +process.env.PITWALL_DESKTOP_BATAS || undefined, bahasa: process.env.PITWALL_DESKTOP_BAHASA || undefined };
const DIAM = process.env.PITWALL_DESKTOP_UJI === "1";   // uji otomatis tidak boleh menyentuh layar utama, fokus, atau membuka program lain
// dipasang lewat installer: semua yang dibutuhkan ada di resources, dan datanya di folder sendiri, terpisah dari versi folder
const SUMBER = process.resourcesPath, PAKET = app.isPackaged && fs.existsSync(path.join(SUMBER, "isi")) ? { isi: path.join(SUMBER, "isi"), lisensi: path.join(SUMBER, "lisensi") } : null;
const APPDATA = process.env.PITWALL_DESKTOP_APPDATA ?? app.getPath("appData");
app.setPath("userData", UJI.data ?? (PAKET ? path.join(APPDATA, app.getName()) : folderSetelan(APPDATA)));   // sebelum kunci satu salinan diminta
app.setAppUserModelId(PAKET ? require("../package.json").appId : "PitCall");

const PEMBUKA = path.join(__dirname, "pembuka.html"), URL_PEMBUKA = pathToFileURL(PEMBUKA).href, IKON = path.join(__dirname, "ikon.ico");
const berkasSetelan = path.join(app.getPath("userData"), "setelan.json"), folderLog = path.join(app.getPath("userData"), "log");
let S = {}, jendela = null, layanan = null, menutup = false, bersih = false, bukaLagi = false, sedangMulai = false, tenang = false, keadaan = { langkah: {}, galat: null };
try { S = JSON.parse(fs.readFileSync(berkasSetelan, "utf8")); } catch { /* pertama kali */ }
// bahasa terakhir dari server; sebelum pernah tersambung: pemakai lama tetap Indonesia, pemasangan baru mengikuti Windows
pakaiBahasa(UJI.bahasa ?? S.bahasa ?? (S.repo || app.getPreferredSystemLanguages().some((b, i) => !i && b.startsWith("id")) ? "id" : "en"));
function simpan(isi) { S = { ...S, ...isi }; try { fs.mkdirSync(path.dirname(berkasSetelan), { recursive: true }); fs.writeFileSync(`${berkasSetelan}.baru`, JSON.stringify(S, null, 2)); fs.renameSync(`${berkasSetelan}.baru`, berkasSetelan); } catch (e) { console.error("Setelan tidak tersimpan", e.message); } }

const paketLayanan = () => PAKET && { python: path.join(SUMBER, "python", "python.exe"), data: path.join(app.getPath("userData"), "data"), brankas: process.env.PITWALL_BRANKAS ?? `${app.getName()} Terpasang/Gemini`, versi: app.getVersion() };
function cariRepo() {
  if (PAKET) return PAKET.isi;
  let bawaan = null; try { bawaan = JSON.parse(fs.readFileSync(path.join(__dirname, "repo.json"), "utf8")).repo; } catch { /* dijalankan langsung dari repo */ }
  if (process.env.PITWALL_DESKTOP_REPO) return [S.repo, process.env.PITWALL_DESKTOP_REPO].find(adalahRepo) ?? null;   // uji: folder tidak ketemu
  const naik = (d) => { for (let i = 0; i < 8; i++) { if (adalahRepo(d)) return d; const a = path.dirname(d); if (a === d) return null; d = a; } return null; };
  return [S.repo, bawaan].find(adalahRepo) ?? naik(path.dirname(app.getPath("exe"))) ?? naik(__dirname);
}

// ---------- jendela ----------
const tempatUji = () => layarUji(screen.getAllDisplays(), screen.getPrimaryDisplay());
/** Satu-satunya pintu untuk menampilkan jendela. Dalam uji: monitor kedua, tanpa fokus, atau tidak tampil sama sekali. */
function tampil(aktif = false) {
  if (DIAM ? tempatUji() : !aktif) jendela.showInactive();
  if (DIAM) return;
  if (aktif) { if (jendela.isMinimized()) jendela.restore(); jendela.show(); jendela.focus(); }
}
const penuhkan = (v) => { if (!DIAM || tempatUji()) jendela.setFullScreen(v); };
/** Monitor kedua dicabut saat uji: Windows memindahkan jendela ke layar utama, jadi disembunyikan atau digeser saat itu juga. */
function jagaLayar() {
  if (!jendela || jendela.isDestroyed()) return; const d = tempatUji();
  if (!d) jendela.hide(); else if (sentuh(jendela.getBounds(), screen.getPrimaryDisplay().bounds)) jendela.setBounds(muat(jendela.getBounds(), d.workArea));
}
/** Letak terakhir dipakai lagi hanya bila judul jendelanya masih terlihat di salah satu monitor yang terpasang. */
function letak() {
  if (DIAM) { const d = tempatUji(); return d ? muat(S.jendela ?? { width: 1440, height: 900 }, d.workArea) : { width: 1440, height: 900 }; }
  const k = S.jendela; if (!k) return { width: 1440, height: 900, center: true };
  const terlihat = screen.getAllDisplays().some(({ workArea: a }) => Math.min(k.x + k.width, a.x + a.width) - Math.max(k.x, a.x) > 160 && k.y >= a.y - 12 && k.y < a.y + a.height - 60);
  return terlihat ? { x: k.x, y: k.y, width: k.width, height: k.height } : { width: k.width, height: k.height, center: true };
}
const lokal = (u) => { try { return layanan && new URL(u).origin === layanan.alamat; } catch { return false; } };
const keLuar = (u) => { if (/^https?:\/\//i.test(u) && !lokal(u)) void shell.openExternal(u); };
/** Layar pembuka menerima kalimat jadi dalam bahasa yang terakhir dipilih, beserta tulisan tombolnya. */
const KATA = ["judul", "berkas", "telemetri", "server", "garasi", "belum_bisa", "tombol_folder", "tombol_ulang", "tombol_lewati", "tombol_log"];
const tulisKeadaan = () => ({ bahasa: bahasa(), kata: Object.fromEntries(KATA.map((k) => [k, T(P(k))])), langkah: Object.fromEntries(Object.entries(keadaan.langkah).map(([k, x]) => [k, { ...x, teks: T(x.teks) }])), galat: keadaan.galat && { ...keadaan.galat, pesan: T(keadaan.galat.pesan) } });
const kabarPembuka = () => kirim("pembuka", tulisKeadaan());
const ikutBahasa = (s) => { const b = s?.bahasa?.layar; if (b && b !== S.bahasa && !UJI.bahasa) simpan({ bahasa: pakaiBahasa(b) }); };
const kirim = (kanal, isi) => { if (jendela && !jendela.isDestroyed()) jendela.webContents.send(kanal, isi); };

function buatJendela() {
  const l = letak();
  jendela = new BrowserWindow({ ...l, minWidth: 900, minHeight: 600, show: false, ...(DIAM ? { focusable: false, skipTaskbar: true } : {}), backgroundColor: "#12161c", title: "PitCall", icon: IKON, autoHideMenuBar: true, webPreferences: { preload: path.join(__dirname, "pramuat.cjs"), contextIsolation: true, nodeIntegration: false, sandbox: true, webSecurity: true, spellcheck: false } });
  let tunda; const catat = () => { clearTimeout(tunda); tunda = setTimeout(simpanLetak, 400); };
  jendela.once("ready-to-show", async () => {
    tampil(true);
    // di monitor berskala lain Windows menambah beberapa piksel; selisihnya dikurangkan supaya jendela tidak membesar tiap kali dibuka
    const minta = { ...l };
    for (let i = 0; i < 6 && l.x !== undefined && !jendela.isDestroyed(); i++) { const b = jendela.getBounds(); let pas = true; for (const q of ["x", "y", "width", "height"]) if (b[q] !== l[q]) { minta[q] += l[q] - b[q]; pas = false; } if (pas) break; jendela.setBounds(minta); await new Promise((r) => setTimeout(r, 60)); }
    if (jendela.isDestroyed()) return;
    if (S.maksimal && (!DIAM || tempatUji())) jendela.maximize();
    if (S.penuh) penuhkan(true);
    // baru dicatat setelah letaknya tenang, supaya ukuran sementara tidak ikut tersimpan
    for (const e of ["move", "resize", "maximize", "unmaximize", "enter-full-screen", "leave-full-screen"]) jendela.on(e, catat);
    tenang = true;
  });
  for (const e of ["enter-full-screen", "leave-full-screen"]) jendela.on(e, () => kabarJendela());
  jendela.on("close", (e) => { simpanLetak(); if (!bersih) { e.preventDefault(); void keluar(); } });
  const w = jendela.webContents;
  w.setWindowOpenHandler(({ url }) => { keLuar(url); return { action: "deny" }; });
  w.on("will-navigate", (e, u) => { if (!lokal(u) && u !== URL_PEMBUKA) { e.preventDefault(); keLuar(u); } });
  w.on("will-attach-webview", (e) => e.preventDefault());
  w.on("before-input-event", (e, i) => {
    if (i.type !== "keyDown") return;
    if (i.key === "F11") { e.preventDefault(); penuhkan(!jendela.isFullScreen()); } else if (i.control && !i.shift && !i.alt && i.key.toLowerCase() === "r" && lokal(w.getURL())) { e.preventDefault(); w.reload(); }
  });
  let runtuh = 0; w.on("render-process-gone", (_, d) => { layanan?.catat(`halaman berhenti: ${d.reason}`); if (menutup || d.reason === "clean-exit") return; if (++runtuh > 3) return void gagal({ langkah: "server", pesan: P("halaman"), log: path.join(folderLog, "desktop.log") }); setTimeout(() => { if (!jendela.isDestroyed()) w.reload(); }, 600); });
  w.on("did-fail-load", (_, kode, teks, url, utama) => { if (utama && kode !== -3 && lokal(url) && !menutup) setTimeout(() => { if (!jendela.isDestroyed() && layanan?.siap) void w.loadURL(alamatHalaman()); }, 900); });
}
function simpanLetak() {
  if (!tenang || !jendela || jendela.isDestroyed() || jendela.isMinimized()) return;
  const b = jendela.getNormalBounds(); simpan({ jendela: { x: b.x, y: b.y, width: b.width, height: b.height }, maksimal: jendela.isMaximized(), penuh: jendela.isFullScreen() });
}
const alamatHalaman = () => `${layanan.alamat}/`;

// ---------- pintasan global untuk stream deck ----------
let gagalPintas = [], daftarAksi = [];
const PINTAS = /^(Ctrl\+)?(Shift\+)?F(1[3-9]|2[0-4])$/;   // hanya F13 sampai F24: tidak ada di papan ketik biasa dan tidak dipakai game
const pintasKini = (a) => (S.pintasan?.ubah && a.id in S.pintasan.ubah ? S.pintasan.ubah[a.id] : a.pintasan);
function pasangPintasan() {
  globalShortcut.unregisterAll(); gagalPintas = [];
  try { daftarAksi = JSON.parse(fs.readFileSync(path.join(layanan.pitwall, "aksi", "daftar.json"), "utf8")); } catch (e) { layanan?.catat(`daftar aksi tidak terbaca: ${e.message}`); daftarAksi = []; }
  if (S.pintasan?.aktif === false) return;
  for (const a of daftarAksi) { const p = pintasKini(a); if (!p) continue; let ok = false; try { ok = PINTAS.test(p) && globalShortcut.register(p.replace("Ctrl", "Control"), () => { void layanan?.aksi(a.id); }); } catch { /* bentuknya tidak dikenal */ } if (!ok) gagalPintas.push(a.id); }
  if (gagalPintas.length) layanan.catat(`pintasan dipakai aplikasi lain: ${gagalPintas.join(", ")}`);
}
const ringkasPintasan = () => ({ aktif: S.pintasan?.aktif !== false, isi: daftarAksi.map((a) => ({ id: a.id, pintasan: pintasKini(a), gagal: gagalPintas.includes(a.id) })) });
let diDepan = false, tadinyaKecil = false;
/** Tampil di atas jendela lain tanpa mengambil fokus dari game; dipanggil lagi untuk melepasnya. */
function tampilkan() {
  if (!jendela || jendela.isDestroyed()) return;
  diDepan = !diDepan;
  if (diDepan) { tadinyaKecil = jendela.isMinimized(); if (!jendela.isVisible() || tadinyaKecil) tampil(); jendela.setAlwaysOnTop(true, "screen-saver"); jendela.moveTop(); } else { jendela.setAlwaysOnTop(false); if (tadinyaKecil) jendela.minimize(); }
  kabarJendela();
}
const kabarJendela = () => kirim("jendela", { penuh: !!jendela?.isFullScreen(), depan: diDepan });

// ---------- menyala dan mati ----------
async function mulai(pilihan) {
  if (sedangMulai || menutup) return; sedangMulai = true;
  keadaan = { langkah: {}, galat: null };
  try {
    if (!jendela.webContents.getURL().startsWith(URL_PEMBUKA)) await jendela.loadFile(PEMBUKA);
    kabarPembuka();
    const repo = cariRepo();
    if (!repo) { keadaan.galat = { langkah: "siap", pesan: P("folder_tidak_ada"), repo: true }; return kabarPembuka(); }
    if (!PAKET) simpan({ repo }); pakaiFolder(path.join(repo, "pitwall"));
    if (layanan && layanan.repo !== repo) { await layanan.tutup(); layanan = null; }
    if (!layanan) {
      layanan = new Layanan({ repo, folderLog, paket: paketLayanan(), suara: S.suara ?? true, ...Object.fromEntries(Object.entries({ port: UJI.port, hulu: UJI.hulu, peluncur: UJI.peluncur, batasTelemetri: UJI.batasTelemetri }).filter(([, v]) => v)) });
      layanan.on("langkah", (x) => { keadaan.langkah[x.id] = x; kabarPembuka(); });
      layanan.on("pulih", (x) => kirim("layanan", x));
      layanan.on("menyerah", (nama, s) => { if (nama === "server") void gagal({ langkah: "server", pesan: P("s_menyerah", { sebab: s || P("jatuh_luar") }), log: path.join(folderLog, "server.log") }); else kirim("layanan", { nama, menyerah: true }); });
      layanan.on("penjaga-berhenti", () => { if (!menutup && layanan?.siap) void gagal({ langkah: "siap", pesan: P("penjaga_berhenti"), log: path.join(folderLog, "desktop.log") }); });
    }
    await layanan.mulai(pilihan);
    if (menutup) return; ikutBahasa(await layanan.segarkan());
    keadaan.langkah.garasi = { id: "garasi", keadaan: "jalan", teks: P("garasi") }; kabarPembuka();
    await jendela.loadURL(alamatHalaman()).catch(() => {}); pasangPintasan(); kabarJendela();
  } catch (e) { sedangMulai = false; await gagal(e); } finally { sedangMulai = false; }
}
async function gagal(e) {
  if (menutup) return;
  layanan?.catat(`gagal: ${T(e.pesan ?? e.message, "id")}`); keadaan.galat = { langkah: e.langkah ?? "siap", pesan: e.pesan ?? e.message, log: !!e.log, lewati: e.langkah === "telemetri" }; keadaan.log = e.log;
  if (!jendela.webContents.getURL().startsWith(URL_PEMBUKA)) await jendela.loadFile(PEMBUKA).catch(() => {});
  kabarPembuka();
}
async function keluar() {
  if (menutup) return; menutup = true; globalShortcut.unregisterAll();
  if (jendela && !jendela.isDestroyed()) jendela.hide();
  try { await layanan?.tutup(); } catch (e) { console.error(e); }
  bersih = true; if (bukaLagi) app.relaunch(); app.quit();
}

// ---------- percakapan dengan halaman ----------
const dariPembuka = (e) => e.senderFrame?.url === URL_PEMBUKA, dariGarasi = (e) => lokal(e.senderFrame?.url ?? "");
const tangani = (kanal, boleh, f) => ipcMain.handle(kanal, (e, ...a) => { if (!boleh(e)) throw new Error("Tidak diizinkan"); return f(...a); });
const keduanya = (e) => dariPembuka(e) || dariGarasi(e);
tangani("keadaan", dariPembuka, tulisKeadaan);
tangani("coba-lagi", dariPembuka, () => { void mulai(); });
tangani("lewati", dariPembuka, () => { void mulai({ tanpaTelemetri: true }); });
tangani("pilih-folder", dariPembuka, async () => {
  const r = await dialog.showOpenDialog(jendela, { title: T(P("dialog_folder")), properties: ["openDirectory"] }); if (r.canceled) return;
  const d = [r.filePaths[0], path.dirname(r.filePaths[0])].find(adalahRepo);
  if (!d) { keadaan.galat = { ...keadaan.galat, pesan: P("folder_salah") }; return kabarPembuka(); }
  simpan({ repo: d }); void mulai();
});
tangani("buka-log", keduanya, async () => { fs.mkdirSync(folderLog, { recursive: true }); const f = keadaan.log; if (f && fs.existsSync(f)) shell.showItemInFolder(f); else await shell.openPath(folderLog); });
tangani("buka-lisensi", dariGarasi, async () => { if (PAKET) await shell.openPath(PAKET.lisensi); });
tangani("layar-penuh", dariGarasi, () => { penuhkan(!jendela.isFullScreen()); });
tangani("tampilkan", dariGarasi, tampilkan);
tangani("pintasan", dariGarasi, (isi) => {
  if (isi && typeof isi === "object") {
    const ubah = { ...(S.pintasan?.ubah ?? {}) }; if (typeof isi.id === "string" && daftarAksi.some((a) => a.id === isi.id) && (isi.pintasan === null || PINTAS.test(isi.pintasan))) ubah[isi.id] = isi.pintasan;
    simpan({ pintasan: { aktif: typeof isi.aktif === "boolean" ? isi.aktif : S.pintasan?.aktif !== false, ubah: isi.ulang ? {} : ubah } }); pasangPintasan();
  }
  return ringkasPintasan();
});
tangani("telemetri", dariGarasi, async () => ({ hidup: !!(await ambil(`http://${layanan.hulu}/api/health`)), milikku: layanan.milikku.has("telemetri") }));
tangani("nyalakan-telemetri", dariGarasi, async () => { try { void layanan.kabar("menyala"); await layanan.penjaga(); await layanan.telemetri(); return null; } catch (e) { const s = e.pesan ?? e.message; void layanan.kabar("gagal", s); return s; } });

// ---------- satu salinan ----------
if (!app.requestSingleInstanceLock()) app.quit();
else {
  app.on("second-instance", () => { if (menutup) { bukaLagi = true; return; } if (jendela) tampil(true); });
  app.on("before-quit", (e) => { if (!bersih) { e.preventDefault(); void keluar(); } });
  app.on("window-all-closed", () => { if (!bersih) void keluar(); });
  process.on("uncaughtException", (e) => { layanan?.catat(`galat tak tertangani: ${e.stack}`); console.error(e); void keluar(); });
  app.whenReady().then(() => {
    Menu.setApplicationMenu(null);
    if (DIAM) {
      dialog.showOpenDialog = async () => ({ canceled: true, filePaths: [] }); shell.openExternal = async () => {}; shell.openPath = async () => ""; shell.showItemInFolder = () => {};
      for (const e of ["display-removed", "display-added", "display-metrics-changed"]) screen.on(e, jagaLayar);
    }
    const s = session.defaultSession, folder = pathToFileURL(__dirname).href;
    s.setPermissionRequestHandler((_, __, jawab) => jawab(false)); s.setPermissionCheckHandler(() => false);
    // hanya halaman pembuka dan server garasi; permintaan lain diputus
    s.webRequest.onBeforeRequest((d, jawab) => { const u = d.url; jawab({ cancel: !(u.startsWith(folder) || /^(data|blob|devtools):/.test(u) || lokal(u.replace(/^ws:/, "http:"))) }); });
    s.webRequest.onCompleted({ urls: ["http://127.0.0.1/*"] }, (d) => { if (d.method === "POST" && /\/pitwall\/(setelan|mode)$/.test(d.url)) void layanan?.segarkan().then((x) => { if (x) { simpan({ suara: layanan.suara }); ikutBahasa(x); } }); });
    buatJendela(); void mulai();
  });
}
