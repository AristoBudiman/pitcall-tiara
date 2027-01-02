/** Uji menyeluruh satu PitCall yang sudah jadi: dari installer, dari folder yang dipindah, atau dari salinan bersih. Kira-kira semenit.
 *  Dijalankan seperti di komputer orang lain: PATH tanpa Python dan Node, data dan port sendiri, key Gemini tidak dibaca, tidak ada yang berbunyi.
 *  Pakai: node uji/utuh.mjs --exe=<PitCall.exe> --kerja=<folder sementara> [--jenis=terpasang|folder] [--bahasa=id|en] [--tts=windows|edge|piper] [--port=8210] [--udp=20797] [--model=<folder whisper-base>] [--internet: unduh pengenal ucapan dari sumber aslinya] */
import { execFileSync, spawn } from "node:child_process";
import { cpSync, existsSync, mkdirSync, readdirSync, readFileSync, rmSync, statSync, writeFileSync } from "node:fs";
import net from "node:net";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { _electron } from "playwright-core";

const A = Object.fromEntries(process.argv.slice(2).map((x) => { const [k, ...v] = x.replace(/^--/, "").split("="); return [k, v.join("=") || true]; }));
const SINI = dirname(fileURLToPath(import.meta.url)), PITWALL = resolve(SINI, "../.."), PY = join(PITWALL, "../.venv/Scripts/python.exe"), EXE = resolve(A.exe), jenis = A.jenis ?? "terpasang", bahasa = A.bahasa ?? "id", tts = A.tts ?? "windows", port = +(A.port ?? 8210), hulu = port + 40, udp = +(A.udp ?? 20797), paket = jenis === "terpasang";
const KERJA = resolve(A.kerja), DATA = join(KERJA, `data pemakai ${bahasa}`), ALAT = join(KERJA, `alat-${bahasa}`), BAHAN = join(KERJA, "bahan"), FOTO = join(KERJA, "foto"), MODEL = resolve(A.model ?? join(PITWALL, "pemasangan/bahan/whisper-base"));
const K = JSON.parse(readFileSync(join(PITWALL, `bahasa/${bahasa}.json`), "utf8")), hasil = [], cek = (n, v, x = "") => { hasil.push(!!v); console.log(v ? "ok   " : "GAGAL", n, x); }, tidur = (ms) => new Promise((r) => setTimeout(r, ms));
const kosong = (p) => new Promise((ya) => { const s = net.createServer(); s.once("error", () => ya(false)); s.listen(p, "127.0.0.1", () => s.close(() => ya(true))); });
const sampai = async (f, detik, jeda = 200) => { for (const t = Date.now(); Date.now() - t < detik * 1000; await tidur(jeda)) { const x = await f(); if (x) return x; } return null; };
rmSync(ALAT, { recursive: true, force: true }); for (const d of [ALAT, FOTO]) mkdirSync(d, { recursive: true });
if (!existsSync(join(BAHAN, "tanya-en.wav"))) execFileSync(PY, [join(SINI, "siapkan_utuh.py"), BAHAN], { windowsHide: true });
for (const b of ["id", "en"]) cpSync(join(BAHAN, `tanya-${b}.wav`), join(ALAT, `tanya-${b}.wav`));

// letak aplikasinya, dan isi foldernya sebelum dijalankan: yang dipasang tidak boleh pernah ditulisi
const SUMBER = join(dirname(EXE), "resources"), repo = paket ? join(SUMBER, "isi") : JSON.parse(readFileSync(join(SUMBER, "app/app/repo.json"), "utf8")).repo;
const isi = (d, out = new Map()) => { for (const e of readdirSync(d, { withFileTypes: true })) { const p = join(d, e.name); if (e.isDirectory()) isi(p, out); else { const s = statSync(p); out.set(p, `${s.size} ${s.mtimeMs}`); } } return out; };
const sebelum = paket ? isi(dirname(EXE)) : null;
const setelan = (f, asal) => { mkdirSync(dirname(f), { recursive: true }); writeFileSync(f, readFileSync(asal, "utf8").replace(/listen_port = \d+/, `listen_port = ${udp}`).replace(/tts_engine = "\w+"/, `tts_engine = "${tts}"`).replace('joystick_name_contains = ""', 'joystick_name_contains = "Setir Uji"').replace(/joystick_button = \d+/, "joystick_button = 4").replace(/^port = \d+/m, `port = ${hulu}`)); };
if (paket) setelan(join(DATA, "data/config.toml"), join(repo, "pitwall/pemasangan/config.awal.toml")); else setelan(join(repo, "config.toml"), join(repo, "config.toml"));

const W = process.env, env = Object.fromEntries(["SystemRoot", "windir", "SystemDrive", "TEMP", "TMP", "APPDATA", "LOCALAPPDATA", "USERPROFILE", "USERNAME", "HOMEDRIVE", "HOMEPATH", "ProgramData", "ProgramFiles", "COMPUTERNAME", "NUMBER_OF_PROCESSORS", "PROCESSOR_ARCHITECTURE"].map((k) => [k, W[k]]).filter(([, v]) => v));
Object.assign(env, { PATH: `${W.SystemRoot}\\System32;${W.SystemRoot}`, PITWALL_DESKTOP_UJI: "1", PITWALL_DESKTOP_DATA: DATA, PITWALL_DESKTOP_PORT: String(port), PITWALL_DESKTOP_HULU: `127.0.0.1:${hulu}`, PITWALL_DESKTOP_BAHASA: bahasa, PITWALL_BRANKAS: "mati", PITWALL_ALAMAT_LAN: "127.0.0.2", ...(A.internet ? {} : { PITWALL_BAHAN_ASAL: `${pathToFileURL(MODEL).href}/` }),
  ...(A.luring ? { PITWALL_BAHAN_ASAL: "http://127.0.0.1:9/", HTTP_PROXY: "http://127.0.0.1:9", HTTPS_PROXY: "http://127.0.0.1:9", NO_PROXY: "127.0.0.1,localhost" } : {}), PITWALL_DESKTOP_PELUNCUR: join(SINI, "perangkat_tiruan.py"), UJI_ALAT: ALAT, UJI_ASLI: paket ? join(repo, "pitwall/pemasangan/telemetri.py") : "" }, paket ? {} : { PITWALL_DATA: join(DATA, "garasi"), PITWALL_REPLAY: join(DATA, "replay") });
const t0 = Date.now(), a = await _electron.launch({ executablePath: EXE, env, timeout: 40000 }), p = await a.firstWindow(), galat = []; p.on("pageerror", (e) => galat.push(e.message));
const pid = await a.evaluate(() => process.pid), log = (n) => { try { return readFileSync(join(DATA, `log/${n}.log`), "utf8"); } catch { return ""; } }, foto = (n) => p.screenshot({ path: join(FOTO, `${bahasa}-${n}.png`) }).catch(() => {});
let kirim = null;
try {
  await p.waitForURL(/^http:\/\/127\.0\.0\.1:/, { timeout: 60000 }).catch(() => {}); await p.waitForSelector(".muka[data-siap]", { timeout: 60000 });
  cek("terbuka langsung ke garasi", p.url().startsWith(`http://127.0.0.1:${port}/`), `${((Date.now() - t0) / 1000).toFixed(1)} dtk`);
  const minta = (u, cara = "GET", isi2) => p.evaluate(async ([u, cara, i]) => { const r = await fetch(u, { method: cara, ...(i ? { headers: { "content-type": "application/json" }, body: JSON.stringify(i) } : {}) }); return r.json(); }, [u, cara, isi2]), toko = (f) => p.evaluate(f);
  const st = await minta("/pitwall/status"), kunci = await minta("/pitwall/kunci"), ps = await minta("/pitwall/pemasangan");
  cek("tidak ada key atau setelan orang lain", !kunci.terpasang && !(await minta("/pitwall/replay")).length, JSON.stringify(kunci)); cek("versi dan jenis pemasangan", st.pemasangan === (paket ? "terpasang" : "") && /^\d+\.\d+\.\d+$/.test(ps.versi), ps.versi);
  await minta("/pitwall/setelan", "POST", { bahasa }); await p.waitForFunction((b) => document.documentElement.lang === b, bahasa, { timeout: 5000 });

  // ---- perkenalan: bahasa, AI, telemetri ----
  await p.waitForSelector(".tur", { timeout: 20000 }); const langkah = [];
  for (let i = 0; i < 12 && (await p.$(".tur")); i++) { const b = await p.innerText(".tur p b"); langkah.push(b); if (i < 3) { if (paket && !i) { await tidur(5000); cek("pertama kali: menunggu bahasa dipilih", (await p.innerText(".tur p b")) === b); } await foto(`mulai-${i + 1}`); } await p.locator(".tur > div:last-child button").first().click(); await tidur(300); }
  cek("pertama kali: bahasa, lalu AI, lalu telemetri", !paket || langkah.slice(0, 3).join() === [K.tur.awal.judul, K.tur.ai.judul, K.tur.game.judul].join(), langkah.join(", "));

  // ---- unduh pengenal ucapan, tombol setir, Tentang ----
  await p.evaluate(() => fetch("/pitwall/aksi/pengaturan", { method: "POST" })); await p.waitForSelector(".tentang", { timeout: 15000 }); await p.waitForFunction((v) => document.querySelector(".tentang")?.innerText.includes(v), ps.versi, { timeout: 10000 }).catch(() => {}); const tentang = await p.innerText(".tentang");   // nomor versinya menyusul sesudah panel terbuka
  cek("Tentang: nama, versi, dan pembuat", tentang.includes("PitCall") && tentang.includes(ps.versi) && /Tiara/.test(tentang) && /Qvist_designs/.test(tentang));
  await p.locator(".tentang").scrollIntoViewIfNeeded(); await foto("tentang"); await p.locator(".tombol-setir").scrollIntoViewIfNeeded(); await foto("radio");
  if (paket) { await p.click(".pengenal button"); const x = await sampai(async () => { const y = (await minta("/pitwall/pemasangan")).pengenal; return y.keadaan !== "unduh" && y; }, A.internet ? 90 : 30); if (A.luring) { await tidur(600); const t = await p.innerText(".pengenal"); cek("tanpa internet: unduhan gagal dengan penjelasan, bisa dicoba lagi", x && x.keadaan !== "ada" && x.sebab && (await p.$(".pengenal button")), t.replace(/\s+/g, " ")); } else cek("pengenal ucapan terunduh dengan kemajuan", x?.keadaan === "ada", JSON.stringify(x)); }
  await p.keyboard.press("Escape");

  // ---- simulasi, replay contoh, lalu data game lewat UDP ----
  await minta("/pitwall/mode", "POST", { mode: "simulasi" }); cek("Simulasi berjalan", await p.waitForFunction(() => { const k = window.__pitwall.toko(); return k.mode === "simulasi" && k.langsung?.connected && k.langsung.cars.length >= 20; }, null, { timeout: 15000 }).then(() => true, () => false)); await foto("simulasi");
  await p.goto(`http://127.0.0.1:${port}/?replay=contoh`); await p.waitForSelector(".muka[data-siap]", { timeout: 40000 }); cek("Replay contoh berjalan", await p.waitForFunction(() => { const k = window.__pitwall.toko(); return k.mode === "replay" && k.langsung?.cars.length >= 20; }, null, { timeout: 20000 }).then(() => true, () => false)); await foto("replay");
  await minta("/pitwall/mode", "POST", { mode: "live" }); await p.goto(`http://127.0.0.1:${port}/`); await p.waitForSelector(".muka[data-siap]", { timeout: 40000 });
  kirim = spawn(PY, [join(SINI, "kirim_utuh.py"), join(BAHAN, "sesi.bin"), String(udp)], { windowsHide: true, stdio: "ignore" });
  cek("data game lewat UDP sampai ke layar", await p.waitForFunction(() => { const k = window.__pitwall.toko(); return k.mode === "live" && k.langsung?.connected && k.langsung.cars.length >= 20; }, null, { timeout: 25000 }).then(() => true, () => false), JSON.stringify(await toko(() => ({ mobil: window.__pitwall.toko().langsung?.cars.length, lap: window.__pitwall.toko().langsung?.player?.lap_num })))); await foto("live");

  // ---- radio: tahan tombol setir, bertanya, dengar jawabannya ----
  if (!A.luring) {
  await sampai(() => /Whisper|whisper|warm/i.test(log("telemetri")), 5); await tidur(3000);
  const suara = () => readdirSync(ALAT).filter((f) => /^suara-.*\.wav$/.test(f)), radio = () => toko(() => window.__pitwall.toko().radio.filter((r) => r.tanya).map((r) => ({ tanya: r.tanya, teks: r.teks })));
  const lama = suara().length, tanya0 = (await radio()).length; writeFileSync(join(ALAT, "tekan"), `tanya-${bahasa}.wav`); await tidur(1500); rmSync(join(ALAT, "tekan")); const t1 = Date.now();
  const jawab = await sampai(async () => { const r = await radio(); return r.length > tanya0 && r[0]; }, 20); cek("tombol radio: pertanyaan dikenali dan dijawab", jawab && /gap/i.test(jawab.tanya), JSON.stringify(jawab)); const besar = () => suara().slice(lama).some((f) => statSync(join(ALAT, f)).size > 40000), diam = tts === "windows" && bahasa === "id" && !/Suara Windows untuk bahasa id/.test(log("telemetri")), bunyi = await sampai(besar, diam ? 3 : 15);
  cek(diam ? "tanpa suara Indonesia di Windows: hanya tampil sebagai teks" : "jawabannya disuarakan (ke berkas)", diam ? !bunyi : bunyi, `${suara().length - lama} suara, ${((Date.now() - t1) / 1000).toFixed(1)} dtk sejak tombol dilepas`); await foto("radio-jawab");
  }
  const bersih = (x) => x.replace(/^.*Exception in callback _Proactor[\s\S]*?ConnectionResetError.*$/gm, ""), lt = bersih(log("telemetri")), ls = bersih(log("server")); cek("setir tiruan dipakai untuk radio", /PTT joystick aktif pada 'Setir Uji'/.test(lt)); if (tts === "piper" || (tts === "windows" && bahasa === "en" && !A.luring)) cek("suara dari Piper, program terpisah", /Piper .*dimuat/.test(lt)); else if (tts === "edge" && !A.luring) cek("suara dari Edge", /tts=edge/.test(lt), (/VOICE LATENCY.*/.exec(lt) ?? [""])[0]);
  cek("tidak ada galat di halaman", !galat.length, galat.join(" | ")); cek("tidak ada galat di log", !/Traceback|ModuleNotFoundError|ImportError/.test(lt + ls), (/(\w+Error: .*)/.exec(lt + ls) ?? [""])[0]);
} catch (e) { cek("uji selesai tanpa tersangkut", false, e.message.slice(0, 400)); await foto("gagal"); console.log(log("desktop").slice(-1500), log("telemetri").slice(-1500)); }
kirim?.kill();
const t2 = Date.now(), mati = new Promise((r) => a.process().once("exit", r)); await a.evaluate(({ BrowserWindow }) => { BrowserWindow.getAllWindows()[0].close(); }).catch(() => {}); await Promise.race([mati, tidur(30000)]); const detik = ((Date.now() - t2) / 1000).toFixed(1);
const daftar = () => execFileSync("powershell.exe", ["-NoProfile", "-Command", `Get-CimInstance Win32_Process | ? { $_.ProcessId -ne $PID -and (($_.ExecutablePath -and $_.ExecutablePath.StartsWith('${dirname(EXE).replaceAll("'", "''")}', 'OrdinalIgnoreCase')) -or ($_.CommandLine -like '*--port ${port}*' -and $_.Name -like 'python*') -or ($_.CommandLine -like '*perangkat_tiruan.py*' -and $_.Name -like 'python*')) } | % { "$($_.ProcessId) $($_.Name)" }`], { encoding: "utf8", windowsHide: true }).trim();
const sisa = await sampai(async () => { const x = daftar(); return x ? null : "bersih"; }, 6, 900); cek("ditutup tanpa proses tertinggal", sisa && (await kosong(port)) && (await kosong(hulu)), `${detik} dtk ${sisa ? "" : daftar()}`);
if (paket) { const kini = isi(dirname(EXE)), beda = [...kini].filter(([f, v]) => sebelum.get(f) !== v).map(([f]) => f), hilang = [...sebelum.keys()].filter((f) => !kini.has(f)); cek("folder pemasangan tidak ditulisi", !beda.length && !hilang.length, beda.slice(0, 5).join(", ")); console.log("     data pemakai:", readdirSync(join(DATA, "data")).join(", ")); }
console.log(hasil.every(Boolean) ? `Semua lolos (${hasil.length})` : `${hasil.filter((x) => !x).length} gagal dari ${hasil.length}`, `${((Date.now() - t0) / 1000).toFixed(0)} dtk`); process.exit(hasil.every(Boolean) ? 0 : 1);
