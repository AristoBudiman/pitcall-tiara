/** Mobilku berukuran besar. Ban menipis dan berubah warna, sayap patah, dan bensin serta baterai terlihat lewat potongan badannya. */
import { type Teks } from "../bahasa";
import { useGLTF } from "@react-three/drei";
import { useFrame } from "@react-three/fiber";
import { useEffect, useMemo, useRef } from "react";
import * as THREE from "three";
import { siapkan } from "../kantor/Mobil";
import { TATA } from "../kantor/tata";
import { baca, type KunciArti } from "../sumber/toko";
import { warnaKompon } from "../susunan/alat/umum";
import { buatHujan, dekatHujan } from "./langit";
import type { Kisi } from "./garis";
import { keLayar, potongan, siluet } from "./siluet";

const A = import.meta.env.BASE_URL;
/** Tempat di layar panggung yang boleh ditunjuk tiap pertanyaan, dan kisi bentuk mobilnya; dibaca lapisan keterangan. Ban punya banyak titik di sisi yang terlihat. */
export const SASARAN: { kunci: Partial<Record<KunciArti, { titik: [number, number][]; tuju: number }>>; kisi: Kisi | null; roda: number[] } = { kunci: {}, kisi: null, roda: [] };
// ruang mobil: x ke depan, y ke atas, z ke kanan pengemudi. Roda: belakang kiri, belakang kanan, depan kiri, depan kanan
const RODA: [string, number, number][] = [["Roda_bkr", -1.83, -0.748], ["Roda_bkn", -1.83, 0.748], ["Roda_dkr", 1.6, -0.788], ["Roda_dkn", 1.6, 0.788]];
/** Setengah lebar tiap ban. */
const TEBAL = [0.19, 0.19, 0.155, 0.155];
const BAGIAN: Record<string, [number, number, number]> = { front_left_wing: [2.35, 0.25, -0.6], front_right_wing: [2.35, 0.25, 0.6], rear_wing: [-2.35, 0.95, 0], floor: [-0.2, 0.08, -0.72], diffuser: [-2.2, 0.2, 0], sidepod: [-0.1, 0.45, -0.6] };
const dunia = (x: number, y: number, z: number, o: THREE.Vector3) => o.set(x, y, z);

function bahanBan() {
  const u = { aus: { value: 0 }, panas: { value: 0 }, dingin: { value: 0 }, waktu: { value: 0 } };
  const m = new THREE.MeshStandardMaterial({ color: "#202225", roughness: 0.9 });
  m.onBeforeCompile = (s) => {
    Object.assign(s.uniforms, u);
    s.vertexShader = "uniform float aus; varying vec3 vB;\n" + s.vertexShader.replace("#include <begin_vertex>", "#include <begin_vertex>\n vB = position; { float r = length( position.xy ); transformed.xy *= 1.0 - aus * 0.17 * smoothstep( 0.20, 0.33, r ); }");
    s.fragmentShader = `uniform float aus, panas, dingin, waktu; varying vec3 vB; float hb( vec2 p ) { return fract( sin( dot( p, vec2( 12.98, 78.23 ) ) ) * 43758.5 ); }\n` + s.fragmentShader.replace("#include <map_fragment>", `
      float r = length( vB.xy ), sudut = atan( vB.y, vB.x ), telapak = smoothstep( 0.27, 0.32, r );
      float serat = hb( vec2( floor( vB.z * 90.0 ), floor( sudut * 5.0 ) ) ), bintik = hb( floor( vec2( sudut * 26.0, vB.z * 46.0 ) ) );
      // ban aus: alur kasar yang makin terang dan kusam
      diffuseColor.rgb = mix( diffuseColor.rgb, vec3( 0.36, 0.35, 0.34 ) * ( 0.55 + 0.7 * serat ), telapak * smoothstep( 0.12, 0.75, aus ) * mix( 0.75, 1.0, bintik ) );`)
      .replace("#include <emissivemap_fragment>", "totalEmissiveRadiance += telapak * ( vec3( 1.0, 0.27, 0.05 ) * panas * ( 0.55 + 0.12 * sin( waktu * 3.0 ) ) + vec3( 0.08, 0.26, 0.55 ) * dingin * 0.5 );");
  };
  return { m, u };
}
/** Sisi mobil yang menghadap kamera: 1 kanan, -1 kiri. Potongan badan dan isi tangkinya ikut pindah. */
const SISI = { value: 1 };
/** Ban yang dibahas jawabannya; -1 bila jawabannya tentang keempatnya. */
export const rodaDisebut = (x: Teks | undefined) => (typeof x === "object" ? ["RL", "RR", "FL", "FR"].indexOf(String(x.n?.roda ?? "")) : -1);
/** Potongan badan di sisi kamera supaya tangki dan baterai terlihat. */
function potongBadan(m: THREE.MeshStandardMaterial) {
  const lama = m.onBeforeCompile, kunci = m.customProgramCacheKey();
  m.onBeforeCompile = (s, r) => { lama.call(m, s, r); s.uniforms.sisi = SISI; s.fragmentShader = "uniform float sisi;\n" + s.fragmentShader.replace("#include <clipping_planes_fragment>", "#include <clipping_planes_fragment>\n { vec2 p = abs( vMobil.xy - vec2( -0.62, 0.42 ) ) - vec2( 0.52, 0.28 ); if ( vMobil.z * sisi > 0.04 && length( max( p, 0.0 ) ) + min( max( p.x, p.y ), 0.0 ) < 0.06 ) discard; }"); };
  m.customProgramCacheKey = () => `${kunci}-potong`; m.needsUpdate = true;
}

const v = new THREE.Vector3();
export function AdeganMobil({ kamera, ringan }: { kamera: THREE.PerspectiveCamera; ringan: boolean }) {
  const { scene } = useGLTF(`${A}model/${ringan ? "mobil-jauh" : "mobil-diam"}.glb`);
  const M = useMemo(() => {
    const x = siapkan(scene, true), ban = RODA.map(() => bahanBan());
    x.s.traverse((o) => {
      if (!(o instanceof THREE.Mesh)) return;
      const n = RODA.findIndex(([r]) => o.name === r || o.parent?.name === r || o.name.startsWith(r)), b = o.material as THREE.MeshStandardMaterial;
      if (n >= 0 && b.color.getHexString() === "1b1c1e") o.material = ban[n].m;
      if (n < 0) potongBadan(b);
    });
    return { ...x, ban, iris: potongan(x.s, RODA.map((r) => r[0])) };
  }, [scene]);
  useEffect(() => { const w = window as unknown as { __pitwall?: object }; w.__pitwall = Object.assign(w.__pitwall ?? {}, { mobilku: { kamera, M, THREE, SASARAN, RODA } }); }, [M, kamera]);
  const hujan = useMemo(() => buatHujan(ringan ? 250 : 650, 16), [ringan]), lantai = useMemo(() => new THREE.MeshStandardMaterial({ color: "#23272d", roughness: 0.55, metalness: 0.05, envMapIntensity: 0.5 }), []);
  const cairan = useRef<THREE.Mesh>(null), sel = useRef<THREE.InstancedMesh>(null), hantu = useRef<(THREE.Mesh | null)[]>([]), denyut = useRef<THREE.Mesh>(null), st = useRef({ az: 0.72, siap: false, t: 0, basah: 0, sisi: 1, mau: 1, sejak: 0, kisi: -1 }), isi3 = useRef<THREE.Group>(null);
  useEffect(() => { const i = sel.current; if (!i) return; const m = new THREE.Matrix4(); for (let n = 0; n < 10; n++) i.setMatrixAt(n, m.makeTranslation(-1.06 + n * 0.098, 0.2, 0.26)); i.instanceMatrix.needsUpdate = true; }, []);
  useFrame((_, dt0) => {
    const k = baca(), s = k.langsung, p = s?.connected ? s.player : null, h = k.hitungan, S = st.current, T = TATA.panggung, dt = Math.min(dt0, 0.05);
    if (!T) { S.siap = false; SASARAN.kisi = null; return; }
    S.t += dt; hujan.u.waktu.value = S.t;
    const batas = k.ambang.tyre_temp_high_c, halus = S.siap ? 1 - Math.exp(-dt * 3) : 1;
    RODA.forEach(([, x, z], i) => {
      const w = p?.wheels.wear[i] ?? 0, t = p?.wheels.inner_temp[i] ?? 0, u = M.ban[i].u;
      u.aus.value += (w / 100 - u.aus.value) * halus; u.panas.value += (THREE.MathUtils.clamp((t - (batas - 9)) / 16, 0, 1) - u.panas.value) * halus; u.dingin.value += ((t > 0 ? THREE.MathUtils.clamp((78 - t) / 22, 0, 1) : 0) - u.dingin.value) * halus; u.waktu.value = S.t;
      const g = hantu.current[i]; if (g) { g.visible = u.aus.value > 0.06; dunia(x, 0.359, z + Math.sign(z) * TEBAL[i], g.position); }
    });
    for (const b of M.pita) b.color.set(warnaKompon(p?.tyre_compound_name ?? "Medium"));
    // bensin: garis tangki menandai kebutuhan sampai finis, jadi cairan di atas garis berarti cukup
    const sisa = s && p && s.session.total_laps ? Math.max(0.5, s.session.total_laps - p.lap_num + 1) : 0, isi = !p ? 0 : sisa ? THREE.MathUtils.clamp(0.62 * (1 + p.fuel_remaining_laps / sisa), 0.03, 1) : p.fuel_in_tank / Math.max(1, p.fuel_capacity);
    if (cairan.current) { const c = cairan.current; c.scale.y += (isi - c.scale.y) * halus; c.position.y = 0.32 + (c.scale.y * 0.36) / 2; (c.material as THREE.MeshStandardMaterial).color.set(h?.bbm?.status === "kurang" ? "#ff6a55" : h?.bbm?.status === "tipis" ? "#f4c04e" : "#cfd8de"); }
    const nyala = Math.round((p?.ers_pct ?? 0) / 10), i = sel.current; if (i) { const c = new THREE.Color(), hidup = (p?.ers_pct ?? 0) < 15 ? "#f4c04e" : "#8fd0ff"; for (let n = 0; n < 10; n++) i.setColorAt(n, c.set(n < nyala ? hidup : "#20262d")); if (i.instanceColor) i.instanceColor.needsUpdate = true; }
    const nh = dekatHujan(h?.hujan); S.basah += ((nh === 1 ? 1 : 0) - S.basah) * halus; hujan.mesh.visible = S.basah > 0.05; lantai.roughness = 0.6 - 0.12 * S.basah; lantai.color.set("#23272d").multiplyScalar(1 - 0.4 * S.basah);
    // ---- titik keterangan ----
    // bila yang dibahas ada di kiri, kamera berpindah ke sisi kiri; di sisi seberang ban itu tertutup badan mobil
    const rusak = h?.rusak[0], utama = h?.arti?.utama, bagian = h?.panggung?.bagian ?? [], roda = rodaDisebut(h?.arti?.jawab.find((x) => x.kunci === "ban")?.jawab), mau = bagian.includes("ban") && roda >= 0 ? (roda % 2 ? 1 : -1) : bagian.includes("mobil") && rusak && /left|right/.test(rusak.bagian) ? (/left/.test(rusak.bagian) ? -1 : 1) : S.sisi;
    if (mau !== S.mau) { S.mau = mau; S.sejak = S.t; }
    if (S.mau !== S.sisi && (!S.siap || S.t - S.sejak > 3)) S.sisi = S.mau;
    const z = S.sisi, W: Record<KunciArti, [number, number, number]> = { keadaan: [2.55, 0.3, 0], ancaman: [-2.45, 0.9, 0], ban: [RODA[roda < 0 ? 1 : roda][1], 0.36, Math.abs(RODA[roda < 0 ? 1 : roda][2]) * z], pit: [0.75, 0.05, 0.95 * z], waktu: [0.45, 0.78, 0], energi: [-0.62, 0.45, 0.36 * z], mobil: rusak ? (([a, b, c]) => [a, b, /floor|sidepod/.test(rusak.bagian) ? Math.abs(c) * z : c] as [number, number, number])(BAGIAN[rusak.bagian] ?? [0, 0.6, 0]) : [-0.3, 0.98, 0] };
    // kamera tiga perempat depan, bergeser sedikit ke bagian yang sedang dibicarakan
    const f = utama ? W[utama] : W.keadaan, az = (z < 0 ? -Math.PI : 0) + 0.62 + THREE.MathUtils.clamp(f[0] * 0.07 * z, -0.18, 0.16) + 0.02 * Math.sin(S.t * 0.25); S.az += (az - S.az) * (S.siap ? 1 - Math.exp(-dt * 1.6) : 1);
    const lebar = T.w / T.h, d = Math.max(10.6, 18.4 / Math.max(0.6, lebar));
    // sisi kanan mobil menghadap kamera, tempat potongan badannya; hidungnya ke kanan layar
    kamera.position.set(Math.sin(S.az) * d, d * 0.4, Math.cos(S.az) * d); kamera.fov = 27; kamera.near = 0.2; kamera.far = 90; kamera.aspect = lebar; kamera.setViewOffset(T.w, T.h, -(T.kanan ?? 0), -T.geser, T.w, T.h); kamera.lookAt(0.05, 0.3, 0); kamera.updateMatrixWorld();
    // potongan badan pindah di tengah putaran, saat kamera tepat di belakang mobil
    SISI.value = Math.cos(S.az) >= 0 ? 1 : -1; isi3.current?.scale.setZ(SISI.value);
    for (const n of Object.keys(W) as KunciArti[]) if (n !== "ban") SASARAN.kunci[n] = { titik: [keLayar(dunia(...W[n], v), kamera, T.w, T.h)], tuju: 0 };
    { const R = roda >= 0 ? [roda] : z > 0 ? [1, 3] : [0, 2], titik: [number, number][] = []; SASARAN.roda = R; for (const i of R) for (let q = 0; q < 16; q++) { const a = (q / 16) * Math.PI * 2; titik.push(keLayar(dunia(RODA[i][1] + Math.cos(a) * 0.27, 0.359 + Math.sin(a) * 0.27, RODA[i][2] + Math.sign(RODA[i][2]) * TEBAL[i], v), kamera, T.w, T.h)); } SASARAN.kunci.ban = { titik, tuju: R.reduce((b, i) => b | (2 << i), 0) }; }
    if (S.t - S.kisi > 0.2 || !SASARAN.kisi) { S.kisi = S.t; SASARAN.kisi = siluet(M.iris, kamera, T.w, T.h); }
    if (denyut.current && utama) { const x = denyut.current; dunia(...f, x.position); x.quaternion.copy(kamera.quaternion); const q = (S.t * 0.7) % 1; x.scale.setScalar(0.1 + 0.34 * q); (x.material as THREE.MeshBasicMaterial).opacity = (h?.arti?.jawab.find((y) => y.kunci === utama)?.tingkat ?? 0) > 0 ? 0.9 * (1 - q) : 0; }
    S.siap = true;
  });
  return (
    <>
      <fog attach="fog" args={["#12161c", 13, 30]} />
      <hemisphereLight args={["#dfe7f2", "#3a322e", 1.1]} />
      <directionalLight position={[3, 6, 5]} color="#ffe2c4" intensity={2.4} /><directionalLight position={[-4, 3, -5]} color="#9db8e6" intensity={0.5} />
      <group rotation-y={0}><primitive object={M.s} /></group>
      <mesh rotation-x={-Math.PI / 2} position-y={-0.004} material={lantai}><planeGeometry args={[70, 70]} /></mesh>
      {/* garis bay di lantai, sama dengan bay garasi */}
      {[1.35, -1.35].map((z) => <mesh key={z} rotation-x={-Math.PI / 2} position={[0, 0.002, z]}><planeGeometry args={[7, 0.055]} /><meshBasicMaterial color="#8c949b" toneMapped={false} /></mesh>)}
      <group ref={isi3}>
      {/* tangki: dinding, garis kebutuhan, dan isinya */}
      <mesh position={[-0.62, 0.5, 0.1]}><boxGeometry args={[1.02, 0.54, 0.02]} /><meshStandardMaterial color="#0f1317" roughness={0.9} /></mesh>
      <mesh ref={cairan} position={[-0.62, 0.4, 0.27]}><boxGeometry args={[0.9, 0.36, 0.16]} /><meshStandardMaterial color="#cfd8de" roughness={0.25} /></mesh>
      <mesh position={[-0.62, 0.32 + 0.36 * 0.62, 0.355]}><boxGeometry args={[0.96, 0.012, 0.012]} /><meshBasicMaterial color="#ffffff" toneMapped={false} /></mesh>
      <lineSegments position={[-0.62, 0.5, 0.27]}><edgesGeometry args={[new THREE.BoxGeometry(0.92, 0.36, 0.17)]} /><lineBasicMaterial color="#8d98a1" /></lineSegments>
      <instancedMesh ref={sel} args={[undefined, undefined, 10]}><boxGeometry args={[0.078, 0.13, 0.2]} /><meshBasicMaterial toneMapped={false} /></instancedMesh>
      </group>
      {/* ukuran ban baru, supaya bagian yang sudah habis terlihat sebagai celah */}
      {RODA.map((_, i) => <mesh key={i} ref={(e) => { hantu.current[i] = e; }}><ringGeometry args={[0.352, 0.36, 64]} /><meshBasicMaterial color="#e8edf0" side={THREE.DoubleSide} transparent opacity={0.8} toneMapped={false} /></mesh>)}
      <mesh ref={denyut} renderOrder={9}><ringGeometry args={[0.86, 1, 48]} /><meshBasicMaterial color="#ffffff" transparent depthTest={false} toneMapped={false} /></mesh>
      <primitive object={hujan.mesh} />
    </>
  );
}
