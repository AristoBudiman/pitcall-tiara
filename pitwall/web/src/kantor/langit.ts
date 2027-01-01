/** Langit senja di luar jendela: gradasi, awan tipis, siluet tribun, pohon, dan lampu trek. */
import * as THREE from "three";
import type { Suasana } from "./suasana";

const simpan = new Map<string, THREE.CanvasTexture>(), LETAK = [0, 0.32, 0.55, 0.7, 0.78, 1];
const SENJA = ["#2c3f6b", "#6a6f97", "#c98a78", "#f2aa6b", "#ffd08a", "#8a5a4c"], SILUET = ["#4d4761", "#2f2f45", "#282a3c"];
export function teksturLangit(suasana: Suasana | null = null) {
  const kunci = suasana?.id ?? "", ada = simpan.get(kunci); if (ada) return ada;
  const warna = suasana?.langit ?? SENJA, [bukit, tribun, pohon] = suasana?.siluet ?? SILUET;
  const el = document.createElement("canvas");
  el.width = 1024; el.height = 512;
  const c = el.getContext("2d")!;
  const g = c.createLinearGradient(0, 0, 0, 512);
  LETAK.forEach((p, i) => g.addColorStop(p, warna[i]));
  c.fillStyle = g; c.fillRect(0, 0, 1024, 512);
  let b = 11;
  const acak = () => ((b = (b * 16807) % 2147483647) / 2147483647);
  c.filter = "blur(9px)";
  for (let i = 0; i < 16; i++) { c.fillStyle = `rgba(255,${190 + acak() * 40},${160 + acak() * 40},${0.08 + acak() * 0.14})`; c.beginPath(); c.ellipse(acak() * 1024, 60 + acak() * 260, 90 + acak() * 180, 5 + acak() * 9, -0.04, 0, 7); c.fill(); }
  c.filter = "none";
  c.fillStyle = bukit; c.beginPath(); c.moveTo(0, 400); for (let x = 0; x <= 1024; x += 16) c.lineTo(x, 372 + Math.sin(x * 0.009) * 16 + Math.sin(x * 0.031 + 1) * 5); c.lineTo(1024, 512); c.lineTo(0, 512); c.fill();
  c.fillStyle = tribun; c.beginPath(); c.moveTo(560, 408); c.lineTo(590, 330); c.lineTo(960, 318); c.lineTo(985, 408); c.fill(); // tribun
  c.fillStyle = "#ffcf8f"; for (let i = 0; i < 46; i++) if (acak() > 0.35) c.fillRect(606 + i * 7.6, 366 + (i % 3) * 9, 3, 2.4);
  c.fillStyle = pohon;
  for (let i = 0; i < 34; i++) { const x = acak() * 1024, h = 24 + acak() * 44; if (x > 540 && x < 1000) continue; c.beginPath(); c.ellipse(x, 414 - h * 0.45, 9 + acak() * 9, h * 0.6, 0, 0, 7); c.fill(); }
  for (const x of [70, 300, 520, 1002]) { c.fillRect(x, 270, 3, 150); c.fillRect(x - 12, 264, 27, 8); c.save(); c.shadowColor = "#fff0cf"; c.shadowBlur = 26; c.fillStyle = "#fff3d8"; c.fillRect(x - 10, 266, 23, 4); c.restore(); }
  c.fillStyle = "#33333f"; c.fillRect(0, 408, 1024, 104);
  c.fillStyle = "#e9dccb"; c.fillRect(0, 414, 1024, 3);
  const t = new THREE.CanvasTexture(el);
  t.colorSpace = THREE.SRGBColorSpace; simpan.set(kunci, t);
  return t;
}
