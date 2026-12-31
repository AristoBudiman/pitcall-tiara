/** Kaca spion: pandangan ke belakang dari mobilku, dengan mobil lain di jarak nyatanya. Hanya bekerja saat spionnya tampak. */
import { useGLTF } from "@react-three/drei";
import { useFrame } from "@react-three/fiber";
import { useEffect, useMemo, useRef, useState } from "react";
import * as THREE from "three";
import { siapkan } from "../kantor/Mobil";
import { TATA } from "../kantor/tata";
import { posisiMobil, trekSekarang, type Trek } from "../lintasan/bentuk";
import { baca, dengar } from "../sumber/toko";
import { sekitar } from "../susunan/lintas";
import { warnaKompon } from "../susunan/alat/umum";
import { bahanJalan, buatJalan, diJalan, proyeksi, type Jalan } from "./jalan";
import { buatHujan, buatLangit, dekatHujan } from "./langit";

const A = import.meta.env.BASE_URL, BANYAK = 4;
const v = new THREE.Vector3(), w = new THREE.Vector3(), q = new THREE.Vector3(), a = new THREE.Vector3();
export function AdeganSpion({ kamera }: { kamera: THREE.PerspectiveCamera }) {
  const { scene } = useGLTF(`${A}model/mobil-jauh.glb`), [trek, setTrek] = useState<Trek | null>(trekSekarang());
  useEffect(() => dengar(() => setTrek(trekSekarang())), []);
  const jalan = useMemo<Jalan | null>(() => (trek && trek.titik.length > 30 ? buatJalan(trek) : null), [trek]);
  useEffect(() => () => jalan?.geo.dispose(), [jalan]);
  const B = useMemo(bahanJalan, []), langit = useMemo(buatLangit, []), hujan = useMemo(() => buatHujan(260), []);
  const armada = useMemo(() => Array.from({ length: BANYAK }, () => { const cat = { value: new THREE.Color("#888888") }, m = siapkan(scene, false, cat), g = new THREE.Group(); g.add(m.s); return { ...m, cat, g }; }), [scene]);
  const dunia = useRef<THREE.Group>(null), st = useRef({ i: -1, arah: new THREE.Vector3(1, 0, 0), siap: false, t: 0 });
  useFrame((_, dt0) => {
    const R = TATA.spion, G = dunia.current, S = st.current, k = baca(), s = k.langsung;
    if (!R || !G) { S.siap = false; return; }
    const t = performance.now(), dt = Math.min(dt0, 0.05), saya = s?.connected ? s.cars.find((c) => c.is_player) : undefined, pm = saya ? posisiMobil(saya.car_index, t) : null;
    G.visible = !!jalan && !!pm; S.t += dt; langit.u.waktu.value = hujan.u.waktu.value = S.t;
    if (!jalan || !pm || !s || !saya) return;
    const L = jalan.panjang, pr = proyeksi(jalan, pm.x, pm.z, S.i); S.i = pr.i; diJalan(jalan, pr.s, q, a); v.set(pm.x, q.y, pm.z);
    G.position.set(-v.x, -v.y, -v.z);   // mobilku di titik nol supaya angkanya tetap teliti
    const lain = s.cars.map((c) => { const p = c === saya ? null : posisiMobil(c.car_index, t); if (!p) return null; const r = proyeksi(jalan, p.x, p.z), d = ((((r.s - pr.s) % L) + L * 1.5) % L) - L / 2; return { c, p, d, r }; }).filter((x) => x !== null && x.d < 0).sort((x, y) => y!.d - x!.d) as { c: (typeof s.cars)[number]; p: { x: number; z: number; hx: number; hz: number }; d: number; r: { s: number } }[];
    armada.forEach((m, n) => {
      const x = lain[n]; m.g.visible = !!x; if (!x) return;
      diJalan(jalan, x.r.s, w, q); m.g.position.set(x.p.x, w.y + 0.05, x.p.z);
      const maju = x.p.hx * q.x + x.p.hz * q.z > 0; m.g.rotation.y = Math.atan2(-(maju ? x.p.hz : q.z), maju ? x.p.hx : q.x);
      m.cat.value.set(x.c.team_color ?? "#94a3b8"); for (const b of m.pita) b.color.set(warnaKompon(x.c.tyre_compound_name)); for (const r of m.roda) r.rotation.z += (Math.max(12, s.player.speed / 3.6) * dt) / 0.36;
    });
    const nh = dekatHujan(k.hitungan?.hujan); langit.u.awan.value = nh; B.u.basah.value = nh === 1 ? 1 : 0; hujan.mesh.visible = nh === 1;
    diJalan(jalan, pr.s + 6, w, q); S.arah.lerp(q, S.siap ? 1 - Math.exp(-dt * 5) : 1).setY(0).normalize(); S.siap = true;
    const incar = sekitar(k, "belakang")?.c.car_index, blk = lain.find((x) => x.c.car_index === incar), jarak = blk ? Math.max(12, -blk.d) : 60;
    kamera.position.copy(S.arah).multiplyScalar(-2.6).setY(1.9);
    if (blk) w.set(blk.p.x, 0, blk.p.z).sub(v).setY(0.7); else diJalan(jalan, pr.s - 60, w).sub(v);
    kamera.fov = Math.max(9, Math.min(38, 500 / jarak)); kamera.near = 0.3; kamera.far = 1600; kamera.aspect = R.w / R.h; kamera.lookAt(w); kamera.updateProjectionMatrix(); kamera.updateMatrixWorld();
    langit.mesh.position.copy(kamera.position); hujan.mesh.position.copy(kamera.position).addScaledVector(S.arah, -14);
  });
  return (
    <>
      <hemisphereLight args={["#8fa0b8", "#4a3a34", 1.25]} />
      <directionalLight position={[-60, 45, 30]} color="#ffb98a" intensity={2.1} />
      <primitive object={langit.mesh} /><primitive object={hujan.mesh} />
      <group ref={dunia}>{jalan && <mesh geometry={jalan.geo} material={B.m} frustumCulled={false} />}{armada.map((m, i) => <primitive key={i} object={m.g} />)}</group>
    </>
  );
}
