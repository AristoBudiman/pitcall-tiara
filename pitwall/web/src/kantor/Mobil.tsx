/** Mobil di bay (model rapat) dan mobil yang melintas di pit lane (model ringan). Livery mengikuti warna tim. */
import { useGLTF } from "@react-three/drei";
import { useFrame } from "@react-three/fiber";
import { useEffect, useMemo, useRef } from "react";
import * as THREE from "three";
import { baca } from "../sumber/toko";
import type { DataGarasi, LiveSnapshot } from "../tipe";
import { pudarTepi, TEPI, TIM } from "./bahan";

const A = import.meta.env.BASE_URL;
export const KOMPON3 = (nama: string) => (/soft/i.test(nama) ? "#e0483c" : /med/i.test(nama) ? "#ecb92f" : /hard/i.test(nama) ? "#eceff0" : /inter/i.test(nama) ? "#4fae5a" : /wet/i.test(nama) ? "#4a8fd8" : "#8d949b");

/** Kerusakan per wilayah: x = sayap depan kiri, y = kanan, z = sayap belakang, w = lantai; lalu sidepod, diffuser, mesin. */
export const RUSAK = { a: { value: new THREE.Vector4() }, b: { value: new THREE.Vector4() }, waktu: { value: 0 } };
const wilayah = `
  uniform vec4 rusakA; uniform vec4 rusakB; uniform float waktu; varying vec3 vMobil;
  float nilaiRusak() {
    vec3 p = vMobil; float n = 0.0;
    if ( p.x > 1.9 && p.y < 0.48 ) n = max( n, p.z < 0.0 ? rusakA.x : rusakA.y );
    if ( p.x < -1.9 && p.y > 0.5 ) n = max( n, rusakA.z );
    if ( p.y < 0.2 && p.x < 1.2 && p.x > -1.7 ) n = max( n, rusakA.w );
    if ( abs( p.z ) > 0.28 && p.y >= 0.2 && p.x > -1.4 && p.x < 0.75 ) n = max( n, rusakB.x );
    if ( p.x < -1.7 && p.y < 0.45 ) n = max( n, rusakB.y );
    if ( abs( p.z ) <= 0.28 && p.x < -0.5 && p.x > -2.0 && p.y > 0.3 ) n = max( n, rusakB.z );
    return n;
  }
`;

function bahanMobil(nama: string, tandai: boolean, cat: { value: THREE.Color } = TIM.cat) {
  const W: Record<string, [string, number, number]> = { Cat: ["#ffffff", 0.3, 0.05], CatGelap: ["#1d2126", 0.42, 0.1], Karbon: ["#1a1c1f", 0.5, 0.1], Aksen: ["#eef0f1", 0.36, 0], Kokpit: ["#101214", 0.85, 0], Karet: ["#1b1c1e", 0.86, 0], Velg: ["#34383d", 0.38, 0.5], Pita: ["#ecb92f", 0.6, 0] };
  const [w, r, l] = W[nama] ?? ["#888888", 0.6, 0];
  const m = new THREE.MeshStandardMaterial({ color: w, roughness: r, metalness: l, vertexColors: true, envMapIntensity: nama === "Cat" ? 0.9 : 0.6 });
  m.onBeforeCompile = (s) => {
    Object.assign(s.uniforms, { warnaCat: cat, rusakA: RUSAK.a, rusakB: RUSAK.b, waktu: RUSAK.waktu });
    s.vertexShader = "varying vec3 vMobil;\n" + s.vertexShader.replace("#include <begin_vertex>", "#include <begin_vertex>\n vMobil = vec3( 1.55 - position.x, position.y + 0.031, -position.z );" + (tandai ? `
      // bagian yang rusak benar-benar melorot dan bengkok
      { float sayapDepan = step( 1.9, vMobil.x ) * step( vMobil.y, 0.48 ) * ( vMobil.z < 0.0 ? rusakA.x : rusakA.y ), l = abs( vMobil.z );
        transformed.y -= sayapDepan * l * 0.34; transformed.x += sayapDepan * l * 0.42; transformed.z += sin( vMobil.x * 23.0 ) * 0.03 * sayapDepan;
        float sayapBelakang = step( vMobil.x, -1.9 ) * step( 0.5, vMobil.y ) * rusakA.z; transformed.y -= sayapBelakang * ( 0.10 + vMobil.z * 0.24 ); transformed.x += sayapBelakang * 0.12; }` : ""));
    if (tandai) s.vertexShader = "uniform vec4 rusakA;\n" + s.vertexShader;
    s.fragmentShader = "uniform vec3 warnaCat;\n" + (tandai ? wilayah : "varying vec3 vMobil;\n") + s.fragmentShader;
    if (nama === "Cat") s.fragmentShader = s.fragmentShader.replace("#include <map_fragment>", "diffuseColor.rgb = warnaCat;");
    // rusak berat: ujung sayap depannya patah dan hilang
    if (tandai) s.fragmentShader = s.fragmentShader.replace("#include <clipping_planes_fragment>", "#include <clipping_planes_fragment>\n { float rs = vMobil.z < 0.0 ? rusakA.x : rusakA.y; if ( vMobil.x > 1.9 && vMobil.y < 0.6 && rs > 0.75 && abs( vMobil.z ) > 0.52 + 0.07 * sin( vMobil.x * 41.0 ) ) discard; }");
    // bagian rusak berdenyut: kuning ringan sampai merah berat
    if (tandai) s.fragmentShader = s.fragmentShader.replace("#include <emissivemap_fragment>", "float nr = nilaiRusak();\n if ( nr > 0.0 ) { vec3 wr = mix( vec3( 1.0, 0.72, 0.1 ), vec3( 1.0, 0.12, 0.06 ), smoothstep( 0.15, 0.6, nr ) ); float d = 0.55 + 0.45 * sin( waktu * 3.4 ); diffuseColor.rgb = mix( diffuseColor.rgb, wr, 0.62 ); totalEmissiveRadiance += wr * ( 0.16 + 0.26 * d ); }");
  };
  m.customProgramCacheKey = () => `mobil-${nama === "Cat"}-${tandai}`;
  return m;
}

export function siapkan(asal: THREE.Object3D, tandai: boolean, cat?: { value: THREE.Color }) {
  const s = asal.clone(true), roda: THREE.Object3D[] = [], pita: THREE.MeshStandardMaterial[] = [], B = new Map<string, THREE.MeshStandardMaterial>();
  s.traverse((o) => {
    if (/^Roda_/.test(o.name)) roda.push(o);
    if (!(o instanceof THREE.Mesh)) return;
    const n = (o.material as THREE.Material).name, bodi = !/^Roda_/.test(o.name) && !/^Roda_/.test(o.parent?.name ?? "");
    const k = n + bodi;
    if (!B.has(k)) { const m = bahanMobil(n, tandai && bodi, cat); if (n === "Pita") pita.push(m); B.set(k, m); }
    o.material = B.get(k)!;
    o.castShadow = o.receiveShadow = true;
  });
  return { s, roda, pita, bahan: [...B.values()] };
}

export function MobilBay({ data, ringan }: { data: DataGarasi; ringan: boolean }) {
  const { scene } = useGLTF(`${A}model/${ringan ? "mobil-jauh" : "mobil-diam"}.glb`);
  const { s, pita } = useMemo(() => siapkan(scene, true), [scene]);
  useFrame(({ clock }) => {
    const p = baca().langsung?.player;
    RUSAK.waktu.value = clock.elapsedTime;
    const d = p?.damage;
    const f = (x?: number) => ((x ?? 0) >= 1 ? (x ?? 0) / 100 : 0);
    RUSAK.a.value.set(f(d?.front_left_wing), f(d?.front_right_wing), f(d?.rear_wing), f(d?.floor));
    RUSAK.b.value.set(f(d?.sidepod), f(d?.diffuser), (d?.engine ?? 0) > 40 || d?.engine_blown || d?.engine_seized ? 1 : 0, 0);
    for (const m of pita) m.color.set(KOMPON3(p?.tyre_compound_name && p.tyre_compound_name !== "-" ? p.tyre_compound_name : "Medium"));
  });
  return <group position={data.benda.mobil.p}><primitive object={s} /></group>;
}

/** Dipakai uji: menahan mobil di satu titik jalan. */
const UJI_LEWAT = { z: null as number | null };
/** Setengah panjang mobil di depan dan di belakang titik pusatnya. */
export const PANJANG_MOBIL = { depan: 2.85, belakang: 2.6 };
/** Mobil di pit lane. Biasanya melintas sesekali; saat pemain masuk pit, mobilnya berhenti di kotak. Datang dan pergi lewat jalan yang memudar di luar maket. */
export function MobilLewat({ data }: { data: DataGarasi }) {
  const { scene } = useGLTF(`${A}model/mobil-jauh.glb`);
  const j = data.benda.lintasan_pit, ref = useRef<THREE.Group>(null);
  const { s, roda, pita } = useMemo(() => { const x = siapkan(scene, false); TEPI.batas.value.set(j.z0, j.z1, j.luar); 
    // memudar di atas jalan dan maket, bukan melubanginya: kedalamannya ditulis lebih dulu, jadi hanya permukaan terluar yang dicampur dan rongganya tidak tampak
    const dalam = new THREE.MeshBasicMaterial({ colorWrite: false, transparent: true }), jala: THREE.Mesh[] = []; for (const m of x.bahan) { m.transparent = true; pudarTepi(m, true); }
    x.s.traverse((o) => { if (o instanceof THREE.Mesh) jala.push(o); });
    for (const o of jala) {
      // beberapa titik lantai mobil versi ringan ini turun lima sentimeter ke dalam aspal
      if (!/^Roda_/.test(o.name) && !/^Roda_/.test(o.parent?.name ?? "")) { const g = (o.geometry = o.geometry.clone()), a = g.getAttribute("position"); for (let i = 0; i < a.count; i++) if (a.getY(i) < -0.02) a.setY(i, -0.02); }
      o.renderOrder = 6; const d = new THREE.Mesh(o.geometry, dalam); d.renderOrder = 5; o.add(d);
    }
    return x; }, [scene, j]);
  const gelap = useMemo(() => {
    const el = document.createElement("canvas"); el.width = 128; el.height = 256; const c = el.getContext("2d")!; c.filter = "blur(13px)"; c.fillStyle = "#000"; c.fillRect(30, 30, 68, 196);
    return pudarTepi(new THREE.MeshBasicMaterial({ map: new THREE.CanvasTexture(el), transparent: true, opacity: 0.62, depthWrite: false, toneMapped: false }), true);
  }, []);
  const st = useRef({ z: 99, v: 0, tunggu: 6, henti: false });
  useFrame((_, dt0) => {
    const g = ref.current, a = st.current, dt = Math.min(dt0, 0.05);
    if (!g) return;
    const snap: LiveSnapshot | null = baca().langsung, dipit = (snap?.player?.pit_status ?? 0) > 0 && !!snap?.connected;
    // dilepas dan diambil lagi saat seluruh badannya sudah di luar jalan yang terlihat
    const mulai = j.z1 + j.luar + PANJANG_MOBIL.depan, akhir = j.z0 - j.luar - PANJANG_MOBIL.belakang;
    if (UJI_LEWAT.z !== null) { g.visible = true; g.position.z = UJI_LEWAT.z; return; }
    if (a.z > 90) {
      a.tunggu -= dt;
      if (dipit || a.tunggu < 0) { a.z = mulai; a.v = 9; a.henti = dipit; a.tunggu = 11 + Math.random() * 14; for (const m of pita) m.color.set(KOMPON3(snap?.player?.tyre_compound_name ?? "Medium")); }
      g.visible = false;
      return;
    }
    if (dipit && !a.henti && a.z > j.henti + 2) a.henti = true;
    const sisa = a.z - j.henti;
    const tuju = a.henti && sisa > -0.05 ? (sisa < 0.06 ? 0 : Math.min(9, Math.sqrt(2 * 6.5 * Math.max(sisa, 0.02)))) : 9.5;
    a.v = tuju < a.v ? tuju : Math.min(tuju, a.v + dt * 6.5);
    if (a.henti && a.v < 0.1 && (!dipit || (snap?.player?.speed ?? 0) > 15)) a.henti = false;
    a.z -= a.v * dt;
    g.visible = true;
    g.position.z = a.z;
    for (const r of roda) r.rotation.z += (a.v * dt) / 0.36;
    if (a.z < akhir) { a.z = 99; a.henti = false; }
  });
  useEffect(() => { const w = window as unknown as { __pitwall?: object }; w.__pitwall = Object.assign(w.__pitwall ?? {}, { lewat: { ref, st, uji: UJI_LEWAT, pit: j, THREE } }); }, [j]);
  return <group ref={ref} name="mobil-lewat" visible={false} position={[j.x, j.lantai, 0]} rotation-y={Math.PI / 2}><primitive object={s} /><mesh name="bayangan-lewat" position={[0.12, 0.014, 0]} rotation={[-Math.PI / 2, 0, Math.PI / 2]} material={gelap}><planeGeometry args={[2.7, 6.4]} /></mesh></group>;
}
