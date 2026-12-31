/** Bahasa layar pembuka, dialog, dan galat. Katalognya sama dengan web dan server (pitwall/bahasa), kunci "desktop.*";
 *  salinannya ikut di dalam aplikasi supaya tetap ada saat folder proyeknya belum ditemukan. Polanya di sini hanya {x}. */
"use strict";
const fs = require("node:fs");
const path = require("node:path");
let KATALOG = {}, kode = "id";
const muat = (folder) => { const out = {}; for (const b of ["id", "en"]) out[b] = JSON.parse(fs.readFileSync(path.join(folder, `${b}.json`), "utf8")).desktop; return out; };
/** Katalog terbaru dari repo bila terbaca; kalau tidak, salinan di dalam aplikasi. */
function pakaiFolder(pitwall) { for (const d of [pitwall && path.join(pitwall, "bahasa"), path.join(__dirname, "bahasa"), path.join(__dirname, "../../bahasa")]) { try { if (d) { KATALOG = muat(d); return true; } } catch { /* coba berikutnya */ } } return false; }
pakaiFolder();
const P = (k, n) => (n ? { k: `desktop.${k}`, n } : { k: `desktop.${k}` });
/** Pesan menjadi kalimat; teks jadi (baris log, pesan sistem) dibiarkan. */
function T(x, bahasa = kode) {
  if (!x || typeof x !== "object") return x === null || x === undefined ? "" : String(x);
  const k = x.k.replace(/^desktop\./, ""), pola = KATALOG[bahasa]?.[k] ?? KATALOG.id?.[k] ?? `[${k}]`;
  return pola.replace(/\{(\w+)\}/g, (_, n) => T(x.n?.[n], bahasa));
}
module.exports = { P, T, pakaiFolder, bahasa: () => kode, pakaiBahasa: (b) => { if (KATALOG[b]) kode = b; return kode; } };
