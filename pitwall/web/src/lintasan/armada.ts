/** Mobil di lintasan: model pemakai dalam satu geometri untuk instancing. Cat dan pita ban diwarnai per mobil, sisanya tetap gelap. */
import * as THREE from "three";
import { mergeGeometries } from "three/addons/utils/BufferGeometryUtils.js";

export const MAKS = 24;
// warna tetap, dan bagian mana yang ikut warna tim (x) atau warna kompon (y)
const BAHAN: Record<string, [string, number, number, number]> = { Cat: ["#ffffff", 1, 0, 0.34], CatGelap: ["#1d2126", 0, 0, 0.5], Karbon: ["#1c1f23", 0, 0, 0.55], Aksen: ["#eef0f1", 0, 0, 0.4], Kokpit: ["#0d0f11", 0, 0, 0.9], Karet: ["#17181a", 0, 0, 0.88], Velg: ["#3a3f45", 0, 0, 0.45], Pita: ["#ffffff", 0, 1, 0.6] };

export function satukan(asal: THREE.Object3D): THREE.BufferGeometry {
  const G: THREE.BufferGeometry[] = [], c = new THREE.Color();
  asal.updateMatrixWorld(true);
  const balik = asal.matrixWorld.clone().invert();
  asal.traverse((o) => {
    if (!(o instanceof THREE.Mesh)) return;
    const [w, cat, pita, kasar] = BAHAN[(o.material as THREE.Material).name] ?? BAHAN.Karbon, g = (o.geometry as THREE.BufferGeometry).clone().applyMatrix4(balik.clone().multiply(o.matrixWorld)), n = g.attributes.position.count, ao = g.attributes.color, W = new Float32Array(n * 3), S = new Float32Array(n * 3);
    c.set(w);
    for (let i = 0; i < n; i++) { const a = ao ? ao.getX(i) : 1; W.set([c.r * a, c.g * a, c.b * a], i * 3); S.set([cat, pita, kasar], i * 3); }
    const h = new THREE.BufferGeometry(); h.setIndex(g.index); h.setAttribute("position", g.attributes.position); h.setAttribute("normal", g.attributes.normal); h.setAttribute("dasar", new THREE.BufferAttribute(W, 3)); h.setAttribute("sifat", new THREE.BufferAttribute(S, 3));
    G.push(h.index ? h : h);
  });
  return mergeGeometries(G)!;
}

export function buatArmada(asal: THREE.Object3D) {
  const g = satukan(asal), kompon = new THREE.InstancedBufferAttribute(new Float32Array(MAKS * 3), 3), redup = new THREE.InstancedBufferAttribute(new Float32Array(MAKS).fill(1), 1);
  g.setAttribute("kompon", kompon); g.setAttribute("redup", redup);
  const m = new THREE.MeshStandardMaterial({ roughness: 0.5, metalness: 0.05, envMapIntensity: 0.9, side: THREE.DoubleSide });
  m.onBeforeCompile = (s) => {
    s.vertexShader = "attribute vec3 dasar, sifat, kompon; attribute float redup; varying vec3 vDasar, vSifat, vKompon; varying float vRedup;\n" + s.vertexShader.replace("#include <begin_vertex>", "#include <begin_vertex>\n vDasar = dasar; vSifat = sifat; vKompon = kompon; vRedup = redup;");
    s.fragmentShader = "varying vec3 vDasar, vSifat, vKompon; varying float vRedup;\n" + s.fragmentShader
      .replace("#include <color_fragment>", "diffuseColor.rgb = vDasar * mix( vec3( 1.0 ), vColor.rgb, step( 0.5, vSifat.x ) ) * mix( vec3( 1.0 ), vKompon, step( 0.5, vSifat.y ) ) * vRedup;")
      .replace("#include <roughnessmap_fragment>", "float roughnessFactor = vSifat.z;");
  };
  const mesh = new THREE.InstancedMesh(g, m, MAKS);
  mesh.instanceColor = new THREE.InstancedBufferAttribute(new Float32Array(MAKS * 3).fill(1), 3);
  mesh.frustumCulled = false; mesh.count = 0;
  // bayangan lembut di aspal: satu bidang per mobil, gelap di tengah dan memudar ke tepi
  const b = new THREE.ShaderMaterial({ transparent: true, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -3, polygonOffsetUnits: -3,
    vertexShader: "varying vec2 p; void main() { p = position.xz; gl_Position = projectionMatrix * modelViewMatrix * instanceMatrix * vec4( position, 1.0 ); }",
    fragmentShader: "varying vec2 p; void main() { vec2 q = max( abs( p ) - vec2( 2.1, 0.55 ), 0.0 ); float a = 1.0 - smoothstep( 0.0, 1.0, length( q ) ); gl_FragColor = vec4( 0.0, 0.0, 0.0, a * 0.62 ); }" });
  const bidang = new THREE.PlaneGeometry(6.6, 3.4); bidang.rotateX(-Math.PI / 2);
  const bayang = new THREE.InstancedMesh(bidang, b, MAKS); bayang.frustumCulled = false; bayang.count = 0; bayang.renderOrder = 1;
  return { mesh, bayang, kompon, redup, buang: () => { g.dispose(); m.dispose(); bidang.dispose(); b.dispose(); } };
}
