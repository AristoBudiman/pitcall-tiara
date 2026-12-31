/** Bentuk mobil di layar panggung sebagai kisi kasar, supaya garis penunjuk tahu di mana badan dan keempat bannya berada. */
import * as THREE from "three";
import { kisi, type Kisi } from "./garis";

/** Titik terluar tiap potongan badan dan tiap ban, dalam ruang adegan. bit 1 badan, bit 2 << i roda ke-i. */
export interface Potongan { bit: number; titik: THREE.Vector3[] }
const ARAH = [-1, 0, 1].flatMap((x) => [-1, 0, 1].flatMap((y) => [-1, 0, 1].map((z) => new THREE.Vector3(x, y, z)))).filter((a) => a.lengthSq()), IRIS = 0.2;
export function potongan(akar: THREE.Object3D, roda: string[]): Potongan[] {
  const P = new Map<string, { bit: number; nilai: number[]; titik: THREE.Vector3[] }>(), v = new THREE.Vector3(); akar.updateMatrixWorld(true);
  akar.traverse((o) => {
    if (!(o instanceof THREE.Mesh)) return;
    const n = roda.findIndex((r) => o.name.startsWith(r) || o.parent?.name === r), a = o.geometry.getAttribute("position");
    for (let i = 0; i < a.count; i++) {
      v.fromBufferAttribute(a, i).applyMatrix4(o.matrixWorld); const k = n >= 0 ? `r${n}` : `b${Math.floor(v.x / IRIS)}`; let q = P.get(k); if (!q) P.set(k, (q = { bit: n >= 0 ? 2 << n : 1, nilai: ARAH.map(() => -Infinity), titik: ARAH.map(() => new THREE.Vector3()) }));
      for (let j = 0; j < ARAH.length; j++) { const d = v.dot(ARAH[j]); if (d > q.nilai[j]) { q.nilai[j] = d; q.titik[j].copy(v); } }
    }
  });
  return [...P.values()].map(({ bit, titik }) => ({ bit, titik }));
}
const u = new THREE.Vector3();
export function keLayar(p: THREE.Vector3, kamera: THREE.Camera, w: number, h: number): [number, number] { u.copy(p).project(kamera); return [((u.x + 1) / 2) * w, ((1 - u.y) / 2) * h]; }
export const siluet = (P: Potongan[], kamera: THREE.Camera, w: number, h: number): Kisi => kisi(w, h, P.map((x) => ({ bit: x.bit, titik: x.titik.map((t) => keLayar(t, kamera, w, h)) })));
