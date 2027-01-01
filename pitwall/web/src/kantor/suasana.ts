/** Cahaya garasi yang bisa diganti: warna dan kuat lampu ruangan, garis lampu, cahaya pada kru, dan langit di luar jendela. Tanpa pilihan, garasinya persis seperti rancangan awal. */
import { useSyncExternalStore } from "react";
import * as THREE from "three";

export interface Suasana { id: string; nama: string; ruang: [number, number, number]; kuat: number; /** Pajanan kamera di garasi; monitor tidak ikut redup. */ pajan: number; lampu: number; kunci: string; langit: string[]; siluet: string[] }
export const CAHAYA = { ruang: { value: new THREE.Vector3(1, 1, 1) }, lampu: { value: 1 }, pajan: { value: 1 } };
const tuju = { ruang: new THREE.Vector3(1, 1, 1), lampu: 1, pajan: 1 };
let kini: Suasana | null = null, tersedia: Suasana[] = []; const L = new Set<() => void>(), kabari = () => L.forEach((f) => f());
const dengar = (f: () => void) => { L.add(f); return () => { L.delete(f); }; };
export const useSuasana = () => useSyncExternalStore(dengar, () => kini);
export const useSuasanaTersedia = () => useSyncExternalStore(dengar, () => tersedia);
export function sediakanSuasana(s: Suasana[], pilih: string) {
  tersedia = s; pakaiSuasana(pilih); CAHAYA.ruang.value.copy(tuju.ruang); CAHAYA.lampu.value = tuju.lampu; CAHAYA.pajan.value = tuju.pajan;   // saat dibuka, langsung jadi tanpa bergeser
}
export function pakaiSuasana(id: string) {
  kini = tersedia.find((x) => x.id === id) ?? null;
  tuju.ruang.fromArray(kini?.ruang ?? [1, 1, 1]).multiplyScalar(kini?.kuat ?? 1); tuju.lampu = kini?.lampu ?? 1; tuju.pajan = kini?.pajan ?? 1; kabari();
}
/** Bergeser halus sekitar satu detik, sama dengan pergantian warna tim. */
export function langkahSuasana(dt: number) { const k = 1 - Math.exp(-dt * 3.2); CAHAYA.ruang.value.lerp(tuju.ruang, k); CAHAYA.lampu.value += (tuju.lampu - CAHAYA.lampu.value) * k; CAHAYA.pajan.value += (tuju.pajan - CAHAYA.pajan.value) * k; }
