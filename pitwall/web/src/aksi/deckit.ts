/** Tab siap pakai untuk DecKit. Isinya berkas yang sama dengan pitwall/aksi/deckit/, dibuat skrip/dokumen_aksi.py; hanya pintasan yang diubah pemakai yang disesuaikan. */
import { bahasa } from "../bahasa";
import balapan from "../../../aksi/deckit/pitwall-balapan.json";
import latihan from "../../../aksi/deckit/pitwall-latihan-analisis.json";
import lintasan from "../../../aksi/deckit/pitwall-lintasan-kamera.json";
import race from "../../../aksi/deckit/en/pitwall-race.json";
import practice from "../../../aksi/deckit/en/pitwall-practice-analysis.json";
import track from "../../../aksi/deckit/en/pitwall-track-camera.json";
import daftar from "../../../aksi/daftar.json";
import type { Pintasan } from "./aksi";

/** Tombolnya hanya pintasan biasa, sama di semua bahasa, jadi tab yang sudah terpasang tetap bekerja setelah bahasanya diganti. */
const TAB = {
  id: [{ berkas: "pitwall-balapan.json", isi: balapan }, { berkas: "pitwall-lintasan-kamera.json", isi: lintasan }, { berkas: "pitwall-latihan-analisis.json", isi: latihan }],
  en: [{ berkas: "pitwall-race.json", isi: race }, { berkas: "pitwall-track-camera.json", isi: track }, { berkas: "pitwall-practice-analysis.json", isi: practice }],
};
export const tabDeckit = () => TAB[bahasa() as keyof typeof TAB] ?? TAB.id;

/** Aksi tanpa pintasan tetap memakai yang bawaan, karena DecKit mewajibkan `keys`; tanpa pendaftarnya tombol itu tidak berbuat apa-apa. */
export function simpanTabDeckit({ berkas, isi }: ReturnType<typeof tabDeckit>[number], p: Pintasan | null) {
  const id = new Map(daftar.map((x) => [x.pintasan.toLowerCase(), x.id])), dari = new Map(p?.isi.map((x) => [x.id, x.pintasan]));
  const buttons = isi.page.buttons.map((b) => ({ ...b, action: { ...b.action, keys: dari.get(id.get(b.action.keys)!)?.toLowerCase() ?? b.action.keys } }));
  const a = document.createElement("a"), url = URL.createObjectURL(new Blob([JSON.stringify({ ...isi, page: { ...isi.page, buttons } }, null, 1)], { type: "application/json" }));
  a.href = url; a.download = berkas; a.click(); setTimeout(() => URL.revokeObjectURL(url), 60000);   // dialog simpan bisa lama terbuka
}
