/** Membuat rilis/PitCall-Setup-<versi>.exe: satu klik, tanpa admin, semua yang dibutuhkan ada di dalamnya.
 *  Pakai: npm run installer [-- --tanpa-web] [-- --tanpa-rakit] [-- --uji-versi=0.0.1]
 *  --cepat: tidak dimampatkan, untuk uji.
 *  --uji-versi: installer bernama "PitCall Uji" di hasil/uji-<versi>, identitasnya bagi Windows berbeda, jadi PitCall yang dipakai tidak tersentuh. */
import { execFileSync } from "node:child_process";
import { cpSync, existsSync, mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { build, Platform } from "electron-builder";

const SINI = dirname(fileURLToPath(import.meta.url)), PITWALL = resolve(SINI, ".."), REPO = resolve(PITWALL, ".."), info = JSON.parse(readFileSync(join(SINI, "package.json"), "utf8")), punya = (x) => process.argv.includes(x);
const uji = process.argv.find((x) => x.startsWith("--uji-versi="))?.slice(12), versi = uji ?? info.version, NAMA = uji ? "PitCall Uji" : info.productName, kunci = uji ? "pitcall-uji" : "pitcall", appId = uji ? "id.tiara.pitcall.uji" : "id.tiara.pitcall";
const APP = join(SINI, "hasil", uji ? `app-uji-${versi}` : "app-installer"), KELUAR = uji ? join(SINI, "hasil", `uji-${versi}`) : join(PITWALL, "rilis"), ISI = join(PITWALL, "pemasangan/hasil/isi"), NSH = `${APP}.nsh`;
const jalan = (exe, arg, cwd, env = {}) => execFileSync(exe, arg, { cwd, env: { ...process.env, ...env }, stdio: "inherit", windowsHide: true });

if (!punya("--tanpa-web")) jalan("cmd.exe", ["/d", "/s", "/c", "npm.cmd run build --silent"], join(PITWALL, "web"), { PITWALL_TANPA_REKAMAN: "1", PITWALL_KELUAR: join(PITWALL, "pemasangan/hasil/web") });   // dist milik versi folder tidak disentuh
if (!punya("--tanpa-rakit")) { const py = join(REPO, ".venv/Scripts/python.exe"); jalan(existsSync(py) ? py : "python", [join(PITWALL, "pemasangan/rakit.py")], REPO); }

rmSync(APP, { recursive: true, force: true }); mkdirSync(APP, { recursive: true });
cpSync(join(SINI, "app"), join(APP, "app"), { recursive: true, filter: (f) => !/__pycache__|repo\.json$/.test(f) });
mkdirSync(join(APP, "app/bahasa"), { recursive: true }); for (const b of ["id", "en"]) cpSync(join(PITWALL, `bahasa/${b}.json`), join(APP, `app/bahasa/${b}.json`));
writeFileSync(join(APP, "package.json"), JSON.stringify({ name: kunci, productName: NAMA, version: versi, main: info.main, description: info.description, author: info.author, appId }));
writeFileSync(NSH, `!define LETAK_DATA "${NAMA}"\n!define KUNCI_REG "Software\\Tiara\\${NAMA}"\n!define BRANKAS "${NAMA} Terpasang/Gemini"\n${readFileSync(join(PITWALL, "pemasangan/installer.nsh"), "utf8")}`);

await build({
  targets: Platform.WINDOWS.createTarget("nsis"),
  config: {
    appId, productName: NAMA, copyright: "Tiara", directories: { app: APP, output: KELUAR, buildResources: SINI }, electronVersion: JSON.parse(readFileSync(join(SINI, "node_modules/electron/package.json"), "utf8")).version,
    // tanpa asar: penjaga.py dijalankan Python langsung dari foldernya
    files: ["**/*"], asar: false, npmRebuild: false, publish: null, electronLanguages: ["id", "en-US"], compression: punya("--cepat") ? "store" : "normal",
    extraResources: ["isi", "python", "lisensi"].map((x) => ({ from: join(ISI, x), to: x, filter: ["**/*"] })),
    win: { icon: join(SINI, "app/ikon.ico"), artifactName: "PitCall-Setup-${version}.${ext}" },
    nsis: { include: NSH, oneClick: true, perMachine: false, allowElevation: false, createDesktopShortcut: false, createStartMenuShortcut: true, shortcutName: NAMA, runAfterFinish: true, deleteAppDataOnUninstall: false, installerLanguages: ["en_US", "id_ID"], differentialPackage: false },
  },
});
