/** Aturan letak jendela uji. Pakai: node --test uji/layar.test.mjs */
import assert from "node:assert/strict";
import { createRequire } from "node:module";
import { readFileSync } from "node:fs";
import test from "node:test";
const { sentuh, layarUji, muat } = createRequire(import.meta.url)("../app/layar.cjs");
const L = (id, x, y, width, height) => ({ id, bounds: { x, y, width, height }, workArea: { x, y, width, height: height - 40 } });
const A = L(1, 0, 0, 1920, 1080), B = L(2, -1536, 0, 1536, 864);

test("folder setelan tetap yang lama, dan dipasang sebelum kunci satu salinan diminta", () => {
  const { folderSetelan } = createRequire(import.meta.url)("../app/setelan.cjs"), s = readFileSync(new URL("../app/utama.cjs", import.meta.url), "utf8"); assert.equal(folderSetelan("C:\\A\\Roaming"), "C:\\A\\Roaming\\Pit Wall 3D");
  assert.ok(s.indexOf('setPath("userData"') > 0 && s.indexOf('setPath("userData"') < s.indexOf("requestSingleInstanceLock")); assert.ok(s.indexOf('setPath("userData"') < s.indexOf('getPath("userData")'));
});
test("urutan model Gemini bawaan lama diganti, pilihan pemakai dan isi lainnya tidak disentuh", () => {
  const { perbaruiModel } = createRequire(import.meta.url)("../app/setelan.cjs"), baru = ['model = "gemini-3.5-flash-lite"', 'fallback_models = ["gemini-3.8-flash", "gemini-4-hydrogen"]'];
  const lama = '[engineer]\nmodel = "gemini-4-hydrogen"   # catatan\nfallback_models = ["gemini-3.5-flash-lite", "gemini-3.8-flash"]  # lain\nmax_words = 20\n[voice]\nstt_model = "base"\n';
  for (const t of [lama, lama.replaceAll("\n", "\r\n")]) { const h = perbaruiModel(t); for (const b of baru) assert.ok(h.includes(b)); assert.ok(h.includes("# catatan") && h.includes("# lain")); assert.equal(h.split("\n").length, t.split("\n").length); assert.equal(perbaruiModel(h), h); }
  for (const t of [lama.replace('model = "gemini-4-hydrogen"', 'model = "gemini-3.8-flash"'), lama.replace(', "gemini-3.8-flash"]', "]"), lama.replace('["gemini-3.5-flash-lite", "gemini-3.8-flash"]', '["gemini-3.8-flash", "gemini-3.5-flash-lite"]'), readFileSync(new URL("../../pemasangan/config.awal.toml", import.meta.url), "utf8")]) assert.equal(perbaruiModel(t), t);
});
test("memilih monitor yang bukan utama, di sisi mana pun", () => { assert.equal(layarUji([A, B], A), B); assert.equal(layarUji([B, A], A), B); assert.equal(layarUji([A, B], B), A); });
test("satu monitor atau monitor cermin: tidak ada tempat, jadi tidak ditampilkan", () => { assert.equal(layarUji([A], A), null); assert.equal(layarUji([A, L(3, 0, 0, 1920, 1080)], A), null); });
test("letak apa pun dijepit ke monitor uji dan tidak menyentuh layar utama", () => {
  for (const b of [{ width: 1440, height: 900 }, { x: 300, y: 200, width: 1100, height: 720 }, { x: -200, y: 700, width: 1100, height: 720 }, { x: 9000, y: 9000, width: 5000, height: 5000 }, { x: -9000, y: -9000, width: 900, height: 600 }]) {
    const h = muat(b, B.workArea); assert.ok(!sentuh(h, A.bounds), JSON.stringify(h)); assert.ok(h.x >= B.workArea.x && h.y >= B.workArea.y && h.x + h.width <= B.workArea.x + B.workArea.width && h.y + h.height <= B.workArea.y + B.workArea.height);
  }
});
test("semua cara tampil dan aktif di utama.cjs melewati satu pintu", () => {
  const s = readFileSync(new URL("../app/utama.cjs", import.meta.url), "utf8"), hitung = (r) => (s.match(r) ?? []).length;
  assert.equal(hitung(/jendela\.show\(\)/g), 1); assert.equal(hitung(/jendela\.focus\(\)/g), 1); assert.equal(hitung(/jendela\.showInactive\(\)/g), 1); assert.equal(hitung(/jendela\.restore\(\)/g), 1); assert.equal(hitung(/jendela\.setFullScreen\(/g), 1); assert.equal(hitung(/jendela\.maximize\(\)/g), 1); assert.equal(hitung(/new BrowserWindow\(/g), 1);
});
