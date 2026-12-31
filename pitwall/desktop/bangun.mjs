/** Merakit "hasil/PitCall/PitCall.exe" dan pintasannya di Desktop. Tanpa installer, tanpa admin.
 *  Pakai: npm run bangun [-- --tanpa-pintasan] [-- --hapus-lama]
 *  --hapus-lama membuang hasil rakitan dari sebelum ganti nama. Aplikasi lama yang masih terbuka tidak dimatikan; foldernya dibiarkan.
 *  Isinya hanya jendela dan penjaga proses; halaman web dan server selalu dibaca dari repo, jadi jarang perlu dirakit ulang. */
import { execFileSync } from "node:child_process";
import { closeSync, cpSync, existsSync, mkdirSync, openSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { Data, NtExecutable, NtExecutableResource, Resource } from "resedit";

const SINI = dirname(fileURLToPath(import.meta.url)), REPO = resolve(SINI, "../.."), DIST = join(SINI, "node_modules/electron/dist"), info = JSON.parse(readFileSync(join(SINI, "package.json"), "utf8")), NAMA = info.productName, TUJUAN = join(SINI, "hasil", NAMA), EXE = join(TUJUAN, `${NAMA}.exe`);
const LAMA = join(SINI, "hasil", "Pit Wall 3D"), EXE_LAMA = join(LAMA, "Pit Wall 3D.exe");
/** Exe yang sedang berjalan dikunci Windows. */
const terbuka = (f) => { if (!existsSync(f)) return false; try { closeSync(openSync(f, "r+")); return false; } catch { return true; } };
if (!existsSync(join(DIST, "electron.exe"))) { console.log("Mengunduh Electron, sekali saja"); execFileSync(process.execPath, [join(SINI, "node_modules/electron/install.js")], { stdio: "inherit" }); }
mkdirSync(TUJUAN, { recursive: true });
if (terbuka(EXE)) { console.error(`${NAMA} masih terbuka. Tutup dulu, lalu ulangi.`); process.exit(1); }
cpSync(DIST, TUJUAN, { recursive: true, force: true, filter: (f) => !/default_app\.asar$|electron\.exe$/.test(f) });

const nt = NtExecutable.from(readFileSync(join(DIST, "electron.exe"))), sumber = NtExecutableResource.from(nt), ikon = Data.IconFile.from(readFileSync(join(SINI, "app/ikon.ico")));
Resource.IconGroupEntry.replaceIconsForResource(sumber.entries, Resource.IconGroupEntry.fromEntries(sumber.entries)[0].id, 1033, ikon.icons.map((x) => x.data));
const v = Resource.VersionInfo.fromEntries(sumber.entries)[0], b = v.getAllLanguagesForStringValues()[0], angka = info.version.split(".").map(Number);
v.setFileVersion(...angka, 0); v.setProductVersion(...angka, 0);
v.setStringValues(b, { ProductName: NAMA, FileDescription: NAMA, CompanyName: "Tiara", LegalCopyright: "", InternalName: NAMA, OriginalFilename: `${NAMA}.exe` });
v.outputToResourceEntries(sumber.entries); sumber.outputResource(nt); writeFileSync(EXE, Buffer.from(nt.generate()));

const app = join(TUJUAN, "resources/app"); mkdirSync(app, { recursive: true }); cpSync(join(SINI, "app"), join(app, "app"), { recursive: true, filter: (f) => !/__pycache__/.test(f) });
writeFileSync(join(app, "package.json"), JSON.stringify({ name: info.name, productName: info.productName, version: info.version, main: info.main }));
mkdirSync(join(app, "app/bahasa"), { recursive: true }); for (const b of ["id", "en"]) cpSync(join(SINI, `../bahasa/${b}.json`), join(app, `app/bahasa/${b}.json`));   // cadangan saat folder proyek belum ditemukan
writeFileSync(join(app, "app/repo.json"), JSON.stringify({ repo: REPO }));
console.log(`Jadi: ${EXE}`);

if (!process.argv.includes("--tanpa-pintasan")) {
  const q = (s) => `'${s.replaceAll("'", "''")}'`;
  const naskah = `$d=[Environment]::GetFolderPath('Desktop'); $w=New-Object -ComObject WScript.Shell; $f=Join-Path $d ${q(`${NAMA}.lnk`)}; $s=$w.CreateShortcut($f); $s.TargetPath=${q(EXE)}; $s.WorkingDirectory=${q(TUJUAN)}; $s.IconLocation=${q(`${EXE},0`)}; $s.Description='Garasi F1 dengan telemetri F1 25'; $s.Save(); $f; $l=Join-Path $d 'Pit Wall 3D.lnk'; if ((Test-Path -LiteralPath $l) -and $w.CreateShortcut($l).TargetPath -eq ${q(EXE_LAMA)}) { Remove-Item -LiteralPath $l; 'Pintasan lama dihapus: ' + $l }`;   // hanya yang menunjuk ke exe buatan proyek ini
  console.log(`Pintasan: ${execFileSync("powershell.exe", ["-NoProfile", "-NonInteractive", "-Command", naskah], { encoding: "utf8" }).trim()}`);
}
if (process.argv.includes("--hapus-lama") && existsSync(LAMA)) {
  if (terbuka(EXE_LAMA)) console.log("Pit Wall 3D yang lama masih terbuka, jadi foldernya dibiarkan. Tutup dulu, lalu ulangi.");
  else { rmSync(LAMA, { recursive: true, force: true }); console.log(`Folder lama dihapus: ${LAMA}`); }
}
