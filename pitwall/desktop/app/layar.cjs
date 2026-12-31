/** Aturan layar untuk uji otomatis (PITWALL_DESKTOP_UJI=1): jendela hanya di monitor yang bukan utama, tidak pernah aktif,
 *  dan tidak tampil sama sekali bila monitornya cuma satu. Tanpa variabel itu tidak ada yang berubah. */
"use strict";
const sentuh = (b, a) => b.x < a.x + a.width && b.x + b.width > a.x && b.y < a.y + a.height && b.y + b.height > a.y;
/** Monitor untuk uji: bukan yang utama dan tidak mencerminkan yang utama. */
const layarUji = (semua, utama) => semua.find((d) => d.id !== utama.id && !sentuh(d.bounds, utama.bounds)) ?? null;
/** Mengecilkan dan menggeser b supaya seluruhnya berada di a. */
function muat(b, a) {
  const width = Math.min(b.width, a.width), height = Math.min(b.height, a.height), jepit = (v, dari, sampai) => Math.min(Math.max(v ?? dari, dari), sampai);
  return { x: jepit(b.x, a.x, a.x + a.width - width), y: jepit(b.y, a.y, a.y + a.height - height), width, height };
}
module.exports = { sentuh, layarUji, muat };
