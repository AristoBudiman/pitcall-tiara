/** Pantulan halus lantai epoksi: adegan dirender terbalik ke tekstur kecil ber-mipmap, lalu dicampur di shader lantai. */
import { useEffect, useMemo } from "react";
import * as THREE from "three";
import { PANTUL } from "./bahan";

const bidang = new THREE.Plane(new THREE.Vector3(0, 1, 0), -0.004);
const kamera = new THREE.PerspectiveCamera();
const balik = new THREE.Matrix4().makeScale(1, -1, 1);
const geser = new THREE.Matrix4().set(0.5, 0, 0, 0.5, 0, 0.5, 0, 0.5, 0, 0, 0.5, 0.5, 0, 0, 0, 1);

export interface Pantul { gambar(gl: THREE.WebGLRenderer, adegan: THREE.Scene, utama: THREE.PerspectiveCamera, sembunyi: THREE.Object3D[]): void }

export function usePantulan(aktif: boolean, ukuran = 640): Pantul {
  const rt = useMemo(() => new THREE.WebGLRenderTarget(ukuran, ukuran, { type: THREE.HalfFloatType, generateMipmaps: true, minFilter: THREE.LinearMipmapLinearFilter }), [ukuran]);
  useEffect(() => {
    PANTUL.peta.value = rt.texture;
    PANTUL.kuat.value = aktif ? 0.42 : 0;
    return () => { PANTUL.kuat.value = 0; };
  }, [rt, aktif]);
  useEffect(() => () => rt.dispose(), [rt]);
  return useMemo(() => ({
    gambar(gl, adegan, utama, sembunyi) {
      if (!aktif) return;
      // kamera cermin terhadap lantai y = 0; sumbu y layar dibalik supaya arah muka segitiga tetap benar
      kamera.matrixAutoUpdate = false;
      kamera.matrixWorldAutoUpdate = false;
      kamera.matrixWorld.multiplyMatrices(balik, utama.matrixWorld).multiply(balik);
      kamera.matrixWorldInverse.copy(kamera.matrixWorld).invert();
      kamera.projectionMatrix.copy(utama.projectionMatrix);
      const p = kamera.projectionMatrix.elements;
      p[9] = -p[9]; // offset view vertikal ikut terbalik
      // potong semua yang ada di bawah lantai
      const b = bidang.clone().applyMatrix4(kamera.matrixWorldInverse), c = new THREE.Vector4(b.normal.x, b.normal.y, b.normal.z, b.constant);
      const q = new THREE.Vector4((Math.sign(c.x) + p[8]) / p[0], (Math.sign(c.y) + p[9]) / p[5], -1, (1 + p[10]) / p[14]);
      c.multiplyScalar(2 / c.dot(q));
      p[2] = c.x; p[6] = c.y; p[10] = c.z + 1; p[14] = c.w;
      kamera.projectionMatrixInverse.copy(kamera.projectionMatrix).invert();
      PANTUL.matriks.value.copy(geser).multiply(kamera.projectionMatrix).multiply(kamera.matrixWorldInverse);
      const lihat = sembunyi.map((o) => o.visible);
      sembunyi.forEach((o) => { o.visible = false; });
      const nada = gl.toneMapping, bayang = gl.shadowMap.autoUpdate, sc = gl.getScissorTest(), kuat = PANTUL.kuat.value;
      gl.toneMapping = THREE.NoToneMapping;
      gl.shadowMap.autoUpdate = false;
      PANTUL.kuat.value = 0;
      PANTUL.peta.value = null; // tekstur tidak boleh dibaca saat sedang ditulis
      gl.setRenderTarget(rt);
      gl.setScissorTest(false);
      gl.clear();
      gl.render(adegan, kamera);
      gl.setRenderTarget(null);
      gl.setScissorTest(sc);
      gl.toneMapping = nada;
      gl.shadowMap.autoUpdate = bayang;
      PANTUL.kuat.value = kuat;
      PANTUL.peta.value = rt.texture;
      sembunyi.forEach((o, i) => { o.visible = lihat[i]; });
    },
  }), [rt, aktif]);
}
