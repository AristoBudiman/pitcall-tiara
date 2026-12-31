/** Maket trek 3D dengan semua mobil. Dipakai dua kali: melayang di atas meja garasi dan di panel besar. */
import { useGLTF } from "@react-three/drei";
import { useFrame } from "@react-three/fiber";
import { useEffect, useMemo, useRef, useState } from "react";
import * as THREE from "three";
import { TIM } from "../kantor/bahan";
import { KOMPON3, siapkan } from "../kantor/Mobil";
import { baca, dengar } from "../sumber/toko";
import { buatArmada, MAKS } from "./armada";
import { bahanJalan, buatGaris, buatJalan, diJalan, proyeksi, type Garis } from "../panggung/jalan";
import { posisiMobil, trekSekarang, type Trek } from "./bentuk";
import { diDalam, MOBIL, skalaDi } from "./skala";

const A = import.meta.env.BASE_URL;
export interface PetaKoordinat { dunia(x: number, y: number, z: number, out: THREE.Vector3): THREE.Vector3; skala: number }
/** Sorotan dari agent: mobil yang dibahas dan perkiraan posisi keluar pit. */
export interface Sorot { mobil: number[]; keluar: number | null }
export const SOROT: { nilai: Sorot } = { nilai: { mobil: [], keluar: null } };
export type StatusMini = { dari: number; sampai: number; status: "faster" | "slower" | "neutral" }[];
/** Mobil yang sedang dilihat dari dekat di panel lintasan: digambar dengan model rapat dan rodanya berputar. */
/** Kegentingan panggung, 0 sampai 2; menyalakan aspal di sekitar pertarungan. */
export const CAHAYA = { nilai: 0 };
export const REDUP = { nilai: 1 };
export const DEKAT = { mobil: [] as number[] };
/** 0 maket, 1 ukuran sebenarnya. Digerakkan kamera panel lintasan; maket di meja garasi selalu 0. */
export const NYATA = { nilai: 0 };
/** Untuk uji: letak tiap mobil terhadap jalan yang benar-benar tergambar pada bingkai terakhir. */
export const TERGAMBAR: { nilai: { id: number; samping: number; pit: boolean; dalam: boolean; lebar: number }[]; u: number } = { nilai: [], u: 0 };
/** piksel layar per satuan adegan, dari kamera; menentukan kapan mobil terlalu kecil untuk dilihat. */
export const PENANDA = { piksel: 100 };
const TENGAH = 1.28;   // model rapat berpusat di depan poros belakang, model kecil di tengah badannya
export const MINI: { nilai: StatusMini; versi: number } = { nilai: [], versi: 0 };

function koordinat(t: Trek, lebar: number, dalam: number, naik: number): PetaKoordinat {
  const [x0, z0, x1, z1] = t.batas, s = Math.min(lebar / Math.max(1, x1 - x0), dalam / Math.max(1, z1 - z0)), cx = (x0 + x1) / 2, cz = (z0 + z1) / 2;
  return { skala: s, dunia: (x, y, z, o) => o.set((x - cx) * s, y * s * naik, (z - cz) * s) };
}

/** Pita trek: aspal, garis tepi, dan dinding tipis ke bawah supaya terasa sebagai maket. */
function buatPita(t: Pick<Garis, "titik" | "tertutup">, k: PetaKoordinat, lebarPita: number, dasar: number) {
  const T = t.titik.map((q) => [q.x, q.y, q.z]), n = T.length, m = t.tertutup ? n + 1 : n, v = new THREE.Vector3(), a = new THREE.Vector3(), b = new THREE.Vector3();
  const pos: number[] = [], warna: number[] = [], idx: number[] = [], sisi: number[] = [];
  // profil melintang: kaki luar, tepi luar, garis, aspal, garis, tepi dalam, kaki dalam
  const P: [number, number, number][] = [[-0.62, 1, 0.10], [-0.62, 0, 0.42], [-0.5, 0, 0.95], [-0.42, 0, 0.95], [-0.42, 0, 0.24], [0.42, 0, 0.24], [0.42, 0, 0.95], [0.5, 0, 0.95], [0.62, 0, 0.42], [0.62, 1, 0.10]];
  for (let i = 0; i < m; i++) {
    const at = (j: number) => T[t.tertutup ? ((j % n) + n) % n : Math.max(0, Math.min(n - 1, j))];
    const [p, q, r] = [at(i - 1), at(i), at(i + 1)];
    k.dunia(p[0], p[1], p[2], a); k.dunia(r[0], r[1], r[2], b); k.dunia(q[0], q[1], q[2], v);
    const dx = b.x - a.x, dz = b.z - a.z, l = Math.hypot(dx, dz) || 1, nx = -dz / l, nz = dx / l;
    for (const [g, bawah, w] of P) { pos.push(v.x + nx * g * lebarPita, bawah ? dasar : v.y, v.z + nz * g * lebarPita); warna.push(w, w, w); sisi.push(nx * g * lebarPita, nz * g * lebarPita); }
    if (i) for (let c = 0; c < P.length - 1; c++) { const o = (i - 1) * P.length + c, u = o + P.length; idx.push(o, o + 1, u, o + 1, u + 1, u); }
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
  g.setAttribute("color", new THREE.Float32BufferAttribute(warna, 3));
  g.setAttribute("sisi", new THREE.Float32BufferAttribute(sisi, 2));
  g.setIndex(idx);
  g.computeVertexNormals();
  return g;
}


export interface LabelMobil { id: number; x: number; y: number; z: number }
export function Trek3D({ lebar, dalam, besarMobil, lebarPita, dasar, naik = 1.6, label, rinci }: { lebar: number; dalam: number; besarMobil: number; lebarPita: number; dasar: number; naik?: number; label?: (l: LabelMobil[], k: PetaKoordinat | null) => void; rinci?: boolean }) {
  const [trek, setTrek] = useState<Trek | null>(trekSekarang());
  useEffect(() => dengar(() => setTrek(trekSekarang())), []);
  const [mini, setMini] = useState(0);
  const k = useMemo(() => (trek ? koordinat(trek, lebar, dalam, naik) : null), [trek, lebar, dalam, naik]), garis = useMemo(() => (trek && trek.titik.length > 3 ? buatGaris(trek) : null), [trek]);
  const pita = useMemo(() => (garis && k ? buatPita(garis, k, lebarPita, dasar) : null), [garis, k, lebarPita, dasar]);
  useEffect(() => () => pita?.dispose(), [pita]);
  // jalan dalam ukuran sebenarnya, hanya untuk panel yang kameranya bisa mendekat
  const nyata = useMemo(() => (rinci && trek && trek.titik.length > 30 ? buatJalan(trek) : null), [rinci, trek]), bahanNyata = useMemo(() => { const b = bahanJalan(); b.m.transparent = true; b.m.opacity = 0.999; b.m.polygonOffset = true; b.m.polygonOffsetFactor = 1; b.m.polygonOffsetUnits = 1; return b; }, []);
  useEffect(() => () => nyata?.geo.dispose(), [nyata]);
  const titik = useMemo(() => {
    const g = new THREE.BufferGeometry(), at = (n: number) => new THREE.BufferAttribute(new Float32Array(MAKS * n), n); g.setAttribute("position", at(3)); g.setAttribute("warna", at(3)); g.setAttribute("ukuran", at(1)); g.setDrawRange(0, 0);
    const m = new THREE.ShaderMaterial({ transparent: true, depthTest: false, depthWrite: false, uniforms: { tampak: { value: 0 }, rapat: { value: 1 } },
      vertexShader: "attribute vec3 warna; attribute float ukuran; uniform float rapat; varying vec3 w; varying float r; void main() { w = warna; r = ukuran * rapat; gl_Position = projectionMatrix * modelViewMatrix * vec4( position, 1.0 ); gl_PointSize = r; }",
      fragmentShader: "varying vec3 w; varying float r; uniform float tampak; void main() { float d = length( gl_PointCoord - 0.5 ) * r, t = r * 0.5; if ( d > t ) discard; float tepi = smoothstep( t - 3.2, t - 2.2, d ); gl_FragColor = vec4( mix( w, vec3( 0.03, 0.04, 0.05 ), tepi ), tampak * ( 1.0 - smoothstep( t - 1.0, t, d ) ) );\n #include <colorspace_fragment>\n }" });
    const p = new THREE.Points(g, m); p.frustumCulled = false; p.renderOrder = 4; return p;
  }, []);
  useEffect(() => () => { titik.geometry.dispose(); (titik.material as THREE.Material).dispose(); }, [titik]);
  const jalan3 = useRef<THREE.Mesh>(null), maket = useRef<THREE.Group>(null), finis = useRef<THREE.Mesh>(null), petak = useRef(new Map<number, number>());
  useEffect(() => { petak.current.clear(); }, [garis]);
  const { scene: kecil } = useGLTF(`${A}model/mobil-kecil.glb`), { scene: jauh } = useGLTF(`${A}model/mobil-jauh.glb`);
  const armada = useMemo(() => buatArmada(kecil), [kecil]);
  useEffect(() => () => armada.buang(), [armada]);
  const rapat = useMemo(() => (rinci ? Array.from({ length: 3 }, () => { const cat = { value: new THREE.Color("#888888") }, m = siapkan(jauh, false, cat), g = new THREE.Group(); m.s.traverse((o) => { o.castShadow = o.receiveShadow = false; }); g.add(m.s); g.visible = false; return { ...m, cat, g }; }) : []), [jauh, rinci]);
  const cincin = useRef<THREE.Mesh>(null), cincin2 = useRef<THREE.Mesh>(null), tiang = useRef<(THREE.Mesh | null)[]>([]), keluar = useRef<THREE.Mesh>(null);
  const bahanPita = useMemo(() => {
    const m = new THREE.MeshBasicMaterial({ vertexColors: true, side: THREE.DoubleSide }), u = { sorotDi: { value: new THREE.Vector3(0, -99, 0) }, sorotWarna: { value: new THREE.Color("#000") }, sorotJauh: { value: 1 }, susut: { value: 0 } }; m.userData.u = u;
    m.onBeforeCompile = (s) => { Object.assign(s.uniforms, u); s.vertexShader = "attribute vec2 sisi; uniform float susut; varying vec3 vP;\n" + s.vertexShader.replace("#include <begin_vertex>", "#include <begin_vertex>\n vP = position; transformed.xz -= sisi * susut;"); s.fragmentShader = "varying vec3 vP; uniform vec3 sorotDi, sorotWarna; uniform float sorotJauh;\n" + s.fragmentShader.replace("#include <color_fragment>", "#include <color_fragment>\n { float d = distance( vP.xz, sorotDi.xz ) / sorotJauh; diffuseColor.rgb += sorotWarna * exp( - d * d ) * 1.15; }"); };
    return m;
  }, []);
  const awal = useMemo(() => {
    if (!garis || !k || !garis.tertutup) return null;
    const [a, b] = [garis.titik[0], garis.titik[4]], p = k.dunia(a.x, a.y, a.z, new THREE.Vector3()), q = k.dunia(b.x, b.y, b.z, new THREE.Vector3());
    return { p, r: Math.atan2(-(q.z - p.z), q.x - p.x) };
  }, [garis, k]);
  // warna mini-sektor lebih cepat atau lambat di atas aspal
  const sektor = useMemo(() => {
    if (!garis?.tertutup || !k || !MINI.nilai.length) return [];
    const n = garis.titik.length, L = MINI.nilai[MINI.nilai.length - 1].sampai;
    return MINI.nilai.filter((m) => m.status !== "neutral").map((m) => {
      const i0 = Math.floor((m.dari / L) * n), i1 = Math.ceil((m.sampai / L) * n), t = { tertutup: false, titik: garis.titik.slice(i0, i1 + 1) };
      return t.titik.length > 1 ? { g: buatPita(t, k, lebarPita * 0.62, dasar), w: m.status === "faster" ? "#4fc878" : "#ff5f4a" } : null;
    }).filter(Boolean) as { g: THREE.BufferGeometry; w: string }[];
  }, [garis, k, lebarPita, dasar, mini]);

  const tmp = useMemo(() => ({ m: new THREE.Matrix4(), q: new THREE.Quaternion(), p: new THREE.Vector3(), s: new THREE.Vector3(), c: new THREE.Color(), x: new THREE.Vector3(), y: new THREE.Vector3(), z: new THREE.Vector3(), b: new THREE.Matrix4(), a: new THREE.Vector3(), d: new THREE.Vector3() }), []);
  useFrame(({ clock, gl }, dt) => {
    if (MINI.versi !== mini) setMini(MINI.versi);
    // tepi trek menguning selama Safety Car atau VSC
    bahanPita.color.lerp(tmp.c.set((baca().langsung?.session.safety_car_status ?? 0) % 3 ? "#ffcf4a" : "#ffffff"), 0.08);
    const s = baca().langsung, B = armada.mesh, Y = armada.bayang;
    for (const x of rapat) x.g.visible = false;
    const t = performance.now(), L: LabelMobil[] = [];
    let n = 0, pemain = false, kawan = false;
    const u0 = rinci ? NYATA.nilai : 0, Z = k ? skalaDi(k.skala, lebarPita, u0) : null, tegak = naik + (1 - naik) * u0, gambar: typeof TERGAMBAR.nilai = [];
    // maket menyusut ke lebar sebenarnya sambil jalan nyatanya muncul, jadi keduanya selalu bertumpuk pas
    if (Z && maket.current) { maket.current.scale.y = tegak / naik; maket.current.visible = u0 < 0.97; bahanPita.userData.u.susut.value = 1 - Z.jalan / lebarPita; }
    if (Z && k && jalan3.current && trek) { const b = trek.batas; jalan3.current.visible = u0 > 0.04; jalan3.current.scale.set(k.skala, k.skala * tegak, k.skala); jalan3.current.position.set((-(b[0] + b[2]) / 2) * k.skala, 0, (-(b[1] + b[3]) / 2) * k.skala); const x = Math.min(1, Math.max(0, (u0 - 0.04) / 0.5)); bahanNyata.u.tampak.value = x * x * (3 - 2 * x); bahanNyata.u.basah.value = (s?.session.weather ?? 0) >= 3 ? 1 : 0; }
    if (Z && finis.current && awal) { const w = Z.jalan / lebarPita; finis.current.scale.setScalar(w); finis.current.position.set(awal.p.x, (awal.p.y / naik) * tegak + lebarPita * 0.04 * w, awal.p.z); }
    const sorot = SOROT.nilai;
    if (cincin.current) cincin.current.visible = false;
    if (cincin2.current) cincin2.current.visible = false;
    tiang.current.forEach((x) => { if (x) x.visible = false; });
    for (const c of k && s?.connected ? s.cars : []) {
      const m = posisiMobil(c.car_index, t);
      if (!m || n >= MAKS) continue;
      // letak di sepanjang jalan dan jaraknya ke tengah jalan; jarak itu ikut skala jalannya, jadi yang di jalan tetap di jalan dan yang keluar jalur tetap keluar
      if (!garis || !Z) continue;
      const pr = proyeksi(garis, m.x, m.z, petak.current.get(c.car_index) ?? -1); petak.current.set(c.car_index, pr.i);
      diJalan(garis, pr.s, tmp.a, tmp.d);
      const nl = Math.hypot(tmp.d.x, tmp.d.z) || 1, nx = -tmp.d.z / nl, nz = tmp.d.x / nl, searah = tmp.d.x * m.hx + tmp.d.z * m.hz >= 0 ? 1 : -1, geser = pr.samping * Z.samping;
      k!.dunia(tmp.a.x, tmp.a.y, tmp.a.z, tmp.p); tmp.p.y = (tmp.p.y / naik) * tegak + 0.04 * k!.skala; tmp.p.x += nx * geser; tmp.p.z += nz * geser;
      const naikTrek = (tmp.d.y / nl) * tegak * searah, penuh = c.is_player ? Z.aku : c.is_teammate ? Z.kawan : Z.lain, besar = penuh * Math.min(1, (t - m.muncul) / 350 + 0.05);
      if (rinci) gambar.push({ id: c.car_index, samping: pr.samping, pit: !!c.pit_status, dalam: diDalam(Z, penuh, pr.samping), lebar: (penuh * MOBIL) / Z.jalan });
      tmp.x.set(m.hx, naikTrek, m.hz).normalize(); tmp.z.set(-m.hz, 0, m.hx).normalize(); tmp.y.crossVectors(tmp.z, tmp.x).normalize();
      tmp.q.setFromRotationMatrix(tmp.b.makeBasis(tmp.x, tmp.y, tmp.z));
      const h = rinci ? DEKAT.mobil.indexOf(c.car_index) : -1, R = h >= 0 ? rapat[h] : undefined;
      tmp.m.compose(tmp.p, tmp.q, tmp.s.setScalar(besar)); Y.setMatrixAt(n, tmp.m);
      if (R) {   // dilihat dari dekat: model rapat, dan slot instancing-nya dikosongkan
        R.g.visible = true; R.g.position.copy(tmp.p).addScaledVector(tmp.x, -TENGAH * besar); R.g.quaternion.copy(tmp.q); R.g.scale.setScalar(besar); R.cat.value.set(c.team_color ?? "#94a3b8");
        for (const x of R.pita) x.color.set(KOMPON3(c.tyre_compound_name));
        for (const x of R.roda) x.rotation.z += Math.min(dt, 0.05) * Math.min(38, (c.is_player ? s!.player.speed : c.pit_status ? 60 : 200) / 1.3);
        tmp.m.makeScale(0, 0, 0);
      }
      B.setMatrixAt(n, tmp.m); B.setColorAt(n, tmp.c.set(c.team_color ?? "#94a3b8"));
      tmp.c.set(KOMPON3(c.tyre_compound_name)); armada.kompon.setXYZ(n, tmp.c.r, tmp.c.g, tmp.c.b); armada.redup.setX(n, c.pit_status ? 0.45 : rinci && !DEKAT.mobil.includes(c.car_index) ? REDUP.nilai : 1);
      L.push({ id: c.car_index, x: tmp.p.x, y: tmp.p.y + besar * (1.1 + 1.5 * u0), z: tmp.p.z });
      if (rinci) { const G = titik.geometry.attributes; G.position.setXYZ(n, tmp.p.x, tmp.p.y, tmp.p.z); tmp.c.set(c.team_color ?? "#94a3b8"); G.warna.setXYZ(n, tmp.c.r, tmp.c.g, tmp.c.b); G.ukuran.setX(n, c.pit_status ? 7 : c.is_player ? 15 : 10.5); }
      const pasang = (x: THREE.Mesh | null, r: number) => { if (x && h < 0) { x.visible = true; x.position.set(tmp.p.x, tmp.p.y + besar * 0.1, tmp.p.z); x.scale.setScalar(besar * r); } };
      if (c.is_player && !pemain) { pemain = true; const u = bahanPita.userData.u; u.sorotDi.value.copy(tmp.p); u.sorotJauh.value = lebar * 0.11; u.sorotWarna.value.lerp(rinci && CAHAYA.nilai ? tmp.c.copy(TIM.led.value).multiplyScalar(0.3 + 0.35 * CAHAYA.nilai) : tmp.c.set("#000"), 0.06); pasang(cincin.current, 3.1 + 0.18 * Math.sin(clock.elapsedTime * 4)); }
      if (c.is_teammate && !kawan) { kawan = true; pasang(cincin2.current, 3.0); }
      const i = sorot.mobil.indexOf(c.car_index);
      if (i >= 0 && !rinci && tiang.current[i]) { const x = tiang.current[i]!; x.visible = true; x.position.set(tmp.p.x, tmp.p.y + besar * 5, tmp.p.z); }
      n++;
    }
    B.count = Y.count = n; if (rinci) { const G = titik.geometry, M = titik.material as THREE.ShaderMaterial, kecil = Z ? Z.lain * 5.4 * PENANDA.piksel : 99; G.setDrawRange(0, n); for (const x of ["position", "warna", "ukuran"]) G.attributes[x].needsUpdate = true; M.uniforms.rapat.value = gl.getPixelRatio(); M.uniforms.tampak.value = Math.min(1, Math.max(0, (24 - kecil) / 8)); titik.visible = M.uniforms.tampak.value > 0; TERGAMBAR.nilai = gambar; TERGAMBAR.u = u0; }
    B.instanceMatrix.needsUpdate = Y.instanceMatrix.needsUpdate = armada.kompon.needsUpdate = armada.redup.needsUpdate = true;
    if (B.instanceColor) B.instanceColor.needsUpdate = true;
    if (keluar.current) {
      keluar.current.visible = sorot.keluar !== null && !!trek?.tertutup;
      if (keluar.current.visible && k) { const f = (((sorot.keluar! % 1) + 1) % 1) * trek!.titik.length, q = trek!.titik[Math.floor(f) % trek!.titik.length], w = Z ? Z.aku / skalaDi(k.skala, lebarPita, 0).aku : 1; k.dunia(q[0], q[1], q[2], keluar.current.position); keluar.current.position.y = (keluar.current.position.y / naik) * tegak; keluar.current.scale.setScalar(w); keluar.current.position.y += besarMobil * w * (3.4 + 0.5 * Math.sin(clock.elapsedTime * 3)); }
    }
    label?.(L, k);
  });

  return (
    <group>
      <group ref={maket}>
        {pita && <mesh geometry={pita} material={bahanPita} />}
        {sektor.map((x, i) => <mesh key={i} geometry={x.g} position-y={lebarPita * 0.05}><meshBasicMaterial color={x.w} side={THREE.DoubleSide} transparent opacity={0.85} polygonOffset polygonOffsetFactor={-2} polygonOffsetUnits={-2} /></mesh>)}
      </group>
      {nyata && <mesh ref={jalan3} geometry={nyata.geo} material={bahanNyata.m} visible={false} frustumCulled={false} />}
      {awal && <mesh ref={finis} position={[awal.p.x, awal.p.y + lebarPita * 0.04, awal.p.z]} rotation-y={awal.r}><boxGeometry args={[lebarPita * 0.32, lebarPita * 0.05, lebarPita * 1.02]} /><meshBasicMaterial color="#ffffff" /></mesh>}
      {rinci && <primitive object={titik} />}
      <primitive object={armada.bayang} /><primitive object={armada.mesh} />{rapat.map((x, i) => <primitive key={i} object={x.g} />)}
      <mesh ref={cincin} rotation-x={-Math.PI / 2} visible={false}><ringGeometry args={[0.94, 1.06, 40]} /><meshBasicMaterial color="#ffffff" side={THREE.DoubleSide} /></mesh>
      <mesh ref={cincin2} rotation-x={-Math.PI / 2} visible={false}><ringGeometry args={[0.92, 1.05, 14, 1]} /><meshBasicMaterial color="#facc15" side={THREE.DoubleSide} /></mesh>
      {[0, 1, 2].map((i) => <mesh key={i} ref={(x) => { tiang.current[i] = x; }} visible={false}><cylinderGeometry args={[besarMobil * 0.12, besarMobil * 0.12, besarMobil * 9, 8]} /><meshBasicMaterial color="#ffffff" transparent opacity={0.75} /></mesh>)}
      <mesh ref={keluar} visible={false} rotation-x={Math.PI}><coneGeometry args={[besarMobil * 1.3, besarMobil * 2.6, 4]} /><meshBasicMaterial color="#6fd08c" /></mesh>
    </group>
  );
}
export const warnaTimSekarang = () => TIM.led.value;
