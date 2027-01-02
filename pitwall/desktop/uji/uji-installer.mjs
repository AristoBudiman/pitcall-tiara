/** Uji installer, semuanya senyap dan ke folder sementara yang namanya berspasi: pasang 0.0.1, buka, timpa dengan 0.0.2 selagi terbuka, jalankan uji menyeluruh, copot.
 *  Memakai identitas "PitCall Uji", jadi PitCall milik pemakai tidak tersentuh; itu juga diperiksa. Buat dulu keduanya:
 *    node bangun-installer.mjs --uji-versi=0.0.1   dan   node bangun-installer.mjs --uji-versi=0.0.2
 *  Pakai: node uji/uji-installer.mjs --kerja=<folder sementara> [bagian: pasang|utuh|copot, bawaannya ketiganya] */
import { createHash } from "node:crypto";
import { execFileSync, spawn, spawnSync } from "node:child_process";
import { existsSync, mkdirSync, readdirSync, readFileSync, rmSync, statSync, writeFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const SINI = dirname(fileURLToPath(import.meta.url)), KERJA = resolve(process.argv.find((x) => x.startsWith("--kerja=")).slice(8)), NAMA = "PitCall Uji", KE = join(KERJA, NAMA), EXE = join(KE, `${NAMA}.exe`), W = process.env, DATA = join(W.APPDATA, NAMA), TANDA = join(DATA, "data/uji-installer.txt"), HENTI = join(KERJA, "henti"), HASIL = resolve(SINI, "../hasil");
const setup = (v) => join(HASIL, `uji-${v}/PitCall-Setup-${v}.exe`), minta = process.argv.slice(2).filter((x) => !x.startsWith("--")), bagian = (x) => !minta.length || minta.includes(x);
let gagal = 0; const cek = (n, sah, x = "") => { console.log(sah ? "ok   " : "GAGAL", n, typeof x === "string" ? x : JSON.stringify(x)); if (!sah) gagal++; }, tidur = (n) => new Promise((r) => setTimeout(r, n));
const ps = (s) => execFileSync("powershell.exe", ["-NoProfile", "-Command", s], { windowsHide: true, encoding: "utf8" }).trim(), q = (x) => x.replaceAll("'", "''");
const keadaan = () => JSON.parse(ps(`$s = New-Object -ComObject WScript.Shell
$p = @(@([Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('Programs')) | % { Join-Path $_ '${NAMA}.lnk' } | ? { Test-Path $_ } | % { $s.CreateShortcut($_).TargetPath })
$t = @(Get-ItemProperty 'HKCU:\\Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\*' -ErrorAction SilentlyContinue | ? { $_.DisplayName -like '${NAMA}*' } | % { $_.DisplayName + '|' + $_.Publisher })
$v = ''; $c = ''; if (Test-Path '${q(EXE)}') { $i = (Get-Item '${q(EXE)}').VersionInfo; $v = $i.ProductVersion; $c = $i.CompanyName }
@{ proses = @(Get-Process | ? { $_.Path -and $_.Path.StartsWith('${q(KE)}', 'OrdinalIgnoreCase') }).Count; pintasan = $p; terdaftar = $t; versi = $v; pembuat = $c } | ConvertTo-Json -Compress`));
const jalan = (exe, arg) => new Promise((r) => spawn(exe, [arg], { windowsVerbatimArguments: true, windowsHide: true, stdio: "ignore" }).on("exit", r));
/** Pintasan uji di Desktop selain yang dibaca keadaan(): bernama biasa dan "(2)", beserta tujuan dan ikonnya. Ikon kosong Windows adalah ikon berkas yang tidak ada. */
const DESK = ps("[Environment]::GetFolderPath('Desktop')"), ASING = join(DESK, `${NAMA}.lnk`), DUA = join(DESK, `${NAMA} (2).lnk`), MULAI = join(ps("[Environment]::GetFolderPath('Programs')"), `${NAMA}.lnk`);
const tujuan = (f) => existsSync(f) ? ps(`(New-Object -ComObject WScript.Shell).CreateShortcut('${q(f)}').TargetPath`) : "";
const ikonSama = (f) => ps(`Add-Type -TypeDefinition 'using System; using System.Runtime.InteropServices; public static class S { [StructLayout(LayoutKind.Sequential,CharSet=CharSet.Unicode)] public struct I { public IntPtr h; public int i; public uint a; [MarshalAs(UnmanagedType.ByValTStr,SizeConst=260)] public string d; [MarshalAs(UnmanagedType.ByValTStr,SizeConst=80)] public string t; } [DllImport("shell32",CharSet=CharSet.Unicode)] static extern IntPtr SHGetFileInfo(string p,uint a,ref I i,int n,uint f); public static int N(string p){ var i=new I(); SHGetFileInfo(p,0,ref i,Marshal.SizeOf(i),0x4000); return i.i; } }'.Replace('\\"','"'); $a = [S]::N('${q(EXE)}'); ($a -eq [S]::N('${q(f)}')) -and ($a -gt 3)`) === "True";
/** PitCall milik pemakai: pintasannya, data dan setelannya, dan folder aplikasinya. */
const sidik = () => { const h = createHash("sha1"), desk = ps("[Environment]::GetFolderPath('Desktop')"); for (const f of readdirSync(desk).filter((x) => /pitcall|pit wall/i.test(x) && !x.startsWith(NAMA))) h.update(f).update(readFileSync(join(desk, f))); for (const d of [join(W.APPDATA, "Pit Wall 3D"), join(W.APPDATA, "PitCall"), join(HASIL, "PitCall")]) if (existsSync(d)) for (const f of readdirSync(d)) { const s = statSync(join(d, f)); h.update(`${d}/${f} ${s.isDirectory() ? "" : `${s.size} ${s.mtimeMs}`}`); } return h.digest("hex"); };

mkdirSync(KERJA, { recursive: true }); const mula = keadaan(), milik = sidik(), adaData = existsSync(DATA);
if (bagian("pasang") && (mula.proses || mula.terdaftar.length || mula.pintasan.length)) { console.error("Sisa uji sebelumnya masih terpasang atau berjalan."); process.exit(2); }
rmSync(HENTI, { force: true }); const saksi = spawn("powershell.exe", ["-NoProfile", "-ExecutionPolicy", "Bypass", "-File", join(SINI, "saksi.ps1"), "-Exe", EXE, "-Berhenti", HENTI, "-Nama", ["PitCall-Setup-0.0.1", "PitCall-Setup-0.0.2", `Uninstall ${NAMA}`, "Un_A"].join()], { windowsHide: true }); let kata = ""; saksi.stdout.on("data", (d) => { kata += d; }); const saksiSelesai = new Promise((r) => saksi.on("exit", r));
try {
  if (bagian("pasang")) {
    // pintasan lain yang kebetulan bernama sama: tidak ditimpa; yang kita buat memakai "(2)" dan kembali ke nama aslinya sesudah nama itu kosong
    ps(`$l = (New-Object -ComObject WScript.Shell).CreateShortcut('${q(ASING)}'); $l.TargetPath = "$env:SystemRoot\\System32\\notepad.exe"; $l.Save()`); const asing = readFileSync(ASING);
    cek("memasang saat nama pintasannya sudah dipakai", (await jalan(setup("0.0.1"), `/NCRC /S /D=${KE}`)) === 0 && tujuan(DUA).toLowerCase() === EXE.toLowerCase() && readFileSync(ASING).equals(asing), tujuan(DUA));
    const isi = join(KE, "resources/isi/pitwall/kunci/ai.py"), benar = readFileSync(isi), sisip = join(KE, "resources/isi/sisa-lama.txt"); writeFileSync(isi, "# isi lama"); writeFileSync(sisip, "x");
    cek("memasang ulang nomor versi yang sama mengganti isinya", (await jalan(setup("0.0.1"), `/NCRC /S /D=${KE}`)) === 0 && readFileSync(isi).equals(benar) && !existsSync(sisip)); cek("nama (2) bertahan selama nama aslinya dipakai yang lain", existsSync(DUA) && readFileSync(ASING).equals(asing));
    rmSync(ASING);
    let t = Date.now(); cek("memasang 0.0.1 senyap", (await jalan(setup("0.0.1"), `/NCRC /S /D=${KE}`)) === 0 && existsSync(EXE), `${((Date.now() - t) / 1000).toFixed(1)} dtk`); const a = keadaan();
    cek("nama (2) dilepas sesudah nama aslinya kosong", !existsSync(DUA) && tujuan(ASING).toLowerCase() === EXE.toLowerCase()); cek("ikon pintasan sama dengan ikon aplikasinya", ikonSama(ASING) && ikonSama(MULAI)); cek("versi dan nama pembuat di berkasnya", a.versi.startsWith("0.0.1") && a.pembuat === "Tiara", [a.versi, a.pembuat]); cek("pintasan di Desktop dan Start", a.pintasan.length === 2 && a.pintasan.every((x) => x.toLowerCase() === EXE.toLowerCase()), a.pintasan); cek("terdaftar untuk dicopot", a.terdaftar.length === 1, a.terdaftar); cek("tidak terbuka sendiri saat senyap", a.proses === 0);
    mkdirSync(dirname(TANDA), { recursive: true }); writeFileSync(TANDA, "data pemakai");
    // dibiarkan terbuka, dengan data dan port sendiri: installer yang harus menutupnya
    const env = Object.fromEntries(["SystemRoot", "windir", "TEMP", "TMP", "APPDATA", "LOCALAPPDATA", "USERPROFILE", "SystemDrive"].map((k) => [k, W[k]])), D = join(KERJA, "data terbuka"); mkdirSync(join(D, "data"), { recursive: true });
    writeFileSync(join(D, "data/config.toml"), readFileSync(join(KE, "resources/isi/pitwall/pemasangan/config.awal.toml"), "utf8").replace(/listen_port = \d+/, "listen_port = 20798"));
    const buka = spawn(EXE, [], { stdio: "ignore", env: { ...env, PATH: `${W.SystemRoot}\\System32`, PITWALL_DESKTOP_UJI: "1", PITWALL_DESKTOP_DATA: D, PITWALL_DESKTOP_PORT: "8230", PITWALL_DESKTOP_HULU: "127.0.0.1:8270", PITWALL_BRANKAS: "mati", PITWALL_ALAMAT_LAN: "127.0.0.2", UJI_ALAT: KERJA, UJI_ASLI: join(KE, "resources/isi/pitwall/pemasangan/telemetri.py"), PITWALL_DESKTOP_PELUNCUR: join(SINI, "perangkat_tiruan.py") } }); for (let i = 0; i < 60 && !(await fetch("http://127.0.0.1:8230/pitwall/status").then((r) => r.ok, () => false)); i++) await tidur(1000); cek("0.0.1 terbuka", buka.exitCode === null && keadaan().proses > 3, `${keadaan().proses} proses`);
    t = Date.now(); cek("memasang 0.0.2 di atasnya selagi terbuka", (await jalan(setup("0.0.2"), `/NCRC /S /D=${KE}`)) === 0 && existsSync(EXE), `${((Date.now() - t) / 1000).toFixed(1)} dtk`); await tidur(1000); const b = keadaan();
    cek("versi baru terpasang", b.versi.startsWith("0.0.2"), b.versi); cek("yang lama ditutup, yang baru tidak terbuka sendiri", b.proses === 0 && buka.exitCode !== null, `${b.proses} proses`); cek("data pemakai selamat saat diperbarui", existsSync(TANDA)); cek("pintasan tetap dua dan satu pendaftaran", b.pintasan.length === 2 && b.terdaftar.length === 1, b); cek("ikon pintasan tetap benar sesudah diperbarui", ikonSama(ASING) && ikonSama(MULAI));
  }
  if (bagian("utuh")) for (const x of [["--bahasa=id"], ["--bahasa=en"]]) { rmSync(join(KERJA, "utuh", `data pemakai ${x[0].slice(9)}`), { recursive: true, force: true }); const h = spawnSync(process.execPath, [join(SINI, "utuh.mjs"), `--exe=${EXE}`, `--kerja=${join(KERJA, "utuh")}`, ...x], { windowsHide: true, encoding: "utf8" }); console.log(`${h.stdout}${h.stderr.slice(0, 1500)}`.replace(/^/gm, "   | ")); cek(`uji menyeluruh aplikasi terpasang ${x.join(" ")}`, h.status === 0); }
  if (bagian("copot")) {
    const u = join(KE, `Uninstall ${NAMA}.exe`); await jalan(u, "/S"); for (let i = 0; i < 450 && existsSync(KE); i++) await tidur(200); await tidur(1500); const c = keadaan(), sisa = existsSync(KE) ? readdirSync(KE) : [];
    cek("tercopot tanpa sisa", !sisa.length, sisa); cek("pintasan dan pendaftaran hilang", !c.pintasan.length && !c.terdaftar.length, [c.pintasan, c.terdaftar]); cek("data pemakai tidak ikut dihapus", existsSync(TANDA)); cek("salinan installer tidak tertinggal", !existsSync(join(W.LOCALAPPDATA, "pitcall-uji-updater")));
    rmSync(TANDA, { force: true });
  }
  cek("PitCall milik pemakai tidak berubah", sidik() === milik);
} finally { writeFileSync(HENTI, ""); await saksiSelesai; rmSync(HENTI, { force: true }); if (bagian("copot") && !adaData && existsSync(DATA)) console.log("sisa data uji:", DATA, readdirSync(DATA).join(", ")); }
cek("tidak menyentuh layar utama dan tidak merebut fokus", /aktif 0 kali, menyentuh layar utama: *$/.test(kata.trim()), kata.trim()); console.log(gagal ? `${gagal} gagal` : "Semua lolos"); process.exit(gagal ? 1 : 0);
