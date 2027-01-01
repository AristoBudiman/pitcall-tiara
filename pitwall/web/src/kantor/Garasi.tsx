/** Rakitan adegan dan perender: satu kanvas, dua adegan (garasi dan panel lintasan) lewat scissor. */
import { useLoader, useThree, useFrame, createPortal } from "@react-three/fiber";
import { Suspense, useEffect, useMemo, useRef, type RefObject } from "react";
import * as THREE from "three";
import { HDRLoader } from "three/addons/loaders/HDRLoader.js";
import { AdeganLintasan, type KameraLintasan } from "../lintasan/AdeganLintasan";
import { Trek3D } from "../lintasan/Trek3D";
import { URUT_PERAN, type DataGarasi, type Peran } from "../tipe";
import { Kamera, type Bidik, type KendaliKamera } from "./Kamera";
import { Karakter } from "./Karakter";
import { SemuaKursi } from "./Kursi";
import { AdeganMobil } from "../panggung/AdeganMobil";
import { AdeganSpion } from "../panggung/AdeganSpion";
import { MobilBay, MobilLewat } from "./Mobil";
import { usePantulan } from "./Pantulan";
import { Ruang } from "./Ruang";
import { LogoDinding } from "./LogoDinding";
import { PapanNama } from "./Nama";
import { Titik } from "./Titik";
import type { GerakKursi, SemuaGerak, Ukuran } from "./otak/gerak";
import { CAHAYA, useSuasana } from "./suasana";
import { TATA } from "./tata";

const A = import.meta.env.BASE_URL, LATAR = new THREE.Color("#12161c");
export interface Mutu { pantulan: boolean; bayangan: boolean; ringan: boolean }
export interface TitikLabel { x: number; y: number; tampil: boolean; skala: number; tinggi: number }

const halo = (() => {
  let t: THREE.Texture | null = null;
  return () => {
    if (t) return t;
    const el = document.createElement("canvas"); el.width = el.height = 128;
    const c = el.getContext("2d")!, g = c.createRadialGradient(64, 64, 0, 64, 64, 64);
    g.addColorStop(0, "rgba(255,255,255,1)"); g.addColorStop(0.2, "rgba(255,255,255,.38)"); g.addColorStop(0.5, "rgba(255,255,255,.09)"); g.addColorStop(1, "rgba(255,255,255,0)");
    c.fillStyle = g; c.fillRect(0, 0, 128, 128);
    return (t = new THREE.CanvasTexture(el));
  };
})();

function BayanganAlas({ data }: { data: DataGarasi }) {
  const [x0, z0, , z1] = data.batas, X1 = data.pit[1];
  const tex = useMemo(() => {
    const el = document.createElement("canvas"); el.width = 512; el.height = 512;
    const c = el.getContext("2d")!; c.filter = "blur(30px)"; c.fillStyle = "#000"; c.fillRect(82, 96, 348, 320);
    return new THREE.CanvasTexture(el);
  }, []);
  return <mesh rotation-x={-Math.PI / 2} position={[(x0 + X1) / 2, -0.5, (z0 + z1) / 2]}><planeGeometry args={[(X1 - x0) * 1.45, (z1 - z0) * 1.55]} /><meshBasicMaterial map={tex} transparent opacity={0.6} depthWrite={false} toneMapped={false} /></mesh>;
}

export function Garasi(p: { data: DataGarasi; ukuran: Ukuran; gerak: RefObject<SemuaGerak>; kursi: RefObject<Record<string, GerakKursi>>; bidik: Bidik; mutu: Mutu; dom: HTMLElement; kendali: RefObject<KendaliKamera | null>; kamLintas: RefObject<KameraLintasan>; label: RefObject<Partial<Record<Peran, TitikLabel>>>; langkah: (dt: number) => void; terang: number; putar: number; siap: () => void; tidur: boolean; fps: number; buka: (t: string) => void; nama: (t: string) => string; panggung: boolean; papan: boolean }) {
  const { data, gerak, mutu } = p;
  const { gl, scene, camera, size } = useThree();
  const panggung = useMemo(() => new THREE.Scene(), []), belakang = useMemo(() => new THREE.Scene(), []), lintas = useMemo(() => new THREE.Scene(), []), camPanggung = useMemo(() => new THREE.PerspectiveCamera(40, 1, 0.5, 1600), []), camSpion = useMemo(() => new THREE.PerspectiveCamera(30, 1, 0.3, 1600), []);
  const hdr = useLoader(HDRLoader, `${A}ruang/garasi-pano.hdr`);
  useEffect(() => {
    const g = new THREE.PMREMGenerator(gl);
    hdr.mapping = THREE.EquirectangularReflectionMapping;
    const t = g.fromEquirectangular(hdr).texture;
    g.dispose();
    for (const x of [scene, panggung, belakang, lintas]) x.environment = t;
    lintas.environmentIntensity = 0.55;
    return () => t.dispose();
  }, [gl, hdr, scene, panggung, belakang, lintas]);
  useEffect(() => { gl.toneMapping = THREE.NeutralToneMapping; gl.toneMappingExposure = 0.94 * p.terang; gl.autoClear = false; }, [gl, p.terang]);
  // sekali bayangan pernah dipakai, shadernya dibiarkan dan hanya kekuatannya yang dinolkan: menyusun ulang semua bahan membekukan layar satu sampai tiga detik
  const pernah = useRef(false), matahari = useRef<THREE.DirectionalLight>(null); if (mutu.bayangan) pernah.current = true;
  useEffect(() => { gl.shadowMap.enabled = pernah.current; const s = matahari.current?.shadow; if (s) { s.intensity = mutu.bayangan ? 1 : 0; s.autoUpdate = mutu.bayangan; s.needsUpdate = mutu.bayangan; } }, [gl, mutu.bayangan]);
  const camLintas = useMemo(() => new THREE.PerspectiveCamera(28, 1, 0.1, 100), []);
  const pantul = usePantulan(mutu.pantulan);
  useEffect(() => { const w = window as unknown as { __pitwall?: object }; w.__pitwall = Object.assign(w.__pitwall ?? {}, { scene, camera, gl }); }, [scene, camera, gl]);
  const tirai = useMemo(() => {
    const bahan = new THREE.ShaderMaterial({
      transparent: true, depthTest: false, depthWrite: false, uniforms: { garis: { value: new THREE.Vector3() }, tegak: { value: new THREE.Vector2() }, layar: { value: new THREE.Vector2() }, warna: { value: LATAR } },
      vertexShader: "varying vec2 v; void main() { v = position.xy * 0.5 + 0.5; gl_Position = vec4( position.xy, 0.0, 1.0 ); }",
      fragmentShader: `varying vec2 v; uniform vec3 garis; uniform vec2 tegak; uniform vec2 layar; uniform vec3 warna;
        void main() { float x = v.x * layar.x, y = ( 1.0 - v.y ) * layar.y, k = clamp( y / max( 1.0, tegak.y ), 0.0, 1.0 );
          float a = max( smoothstep( garis.x, mix( garis.y, garis.z, k * k * ( 3.0 - 2.0 * k ) ), x ), smoothstep( tegak.x, tegak.y, y ) );
          gl_FragColor = vec4( warna, a );
          #include <colorspace_fragment>
        }`,
    });
    const adegan = new THREE.Scene(); adegan.add(new THREE.Mesh(new THREE.PlaneGeometry(2, 2), bahan));
    return { bahan, adegan, kam: new THREE.Camera() };
  }, []);
  const kunci = useMemo(() => new THREE.Object3D(), []);
  const n = useRef(0), v = useMemo(() => new THREE.Vector3(), []);
  const lewat = useRef<THREE.Group>(null);

  // denyut sendiri: batas fps, dan berhenti total saat tab tidak terlihat supaya tidak mengganggu game
  const maju = useThree((s) => s.advance), fps = useRef(p.fps);
  fps.current = p.fps;
  useEffect(() => {
    let id = 0, lalu = -1, t = 0;
    const f = (n: number) => {
      id = requestAnimationFrame(f);
      if (lalu < 0) lalu = n;
      const d = n - lalu;
      if (fps.current && d < 1000 / fps.current - 3) return;
      lalu = n;
      t += Math.min(0.1, d / 1000);
      maju(t);
    };
    const lihat = () => { cancelAnimationFrame(id); lalu = -1; if (!document.hidden) id = requestAnimationFrame(f); };
    lihat();
    document.addEventListener("visibilitychange", lihat);
    return () => { cancelAnimationFrame(id); document.removeEventListener("visibilitychange", lihat); };
  }, [maju]);
  useFrame((_, dt) => { p.langkah(Math.min(dt, 0.1)); }, -2);
  // mengambil alih perenderan: garasi dulu, lalu panel lintasan di kotaknya
  useFrame(() => {
    const cam = camera as THREE.PerspectiveCamera, { garasi: G, luas: L, lintasan: T } = TATA, H = size.height;
    gl.setScissorTest(true);
    gl.setScissor(0, 0, size.width, H); gl.setViewport(0, 0, size.width, H);
    gl.setClearColor(0x000000, 0);
    gl.clear();
    if (!p.tidur && G.w > 4 && G.h > 4) {
      cam.aspect = G.w / G.h; cam.near = 0.3; cam.far = 90;
      cam.setViewOffset(G.w, G.h, L.x - G.x, L.y - G.y, L.w, L.h);
      cam.updateMatrixWorld();
      const pajan = gl.toneMappingExposure; gl.toneMappingExposure = pajan * CAHAYA.pajan.value;   // hanya garasinya; layar balapan tetap sama
      pantul.gambar(gl, scene, cam, lewat.current ? [lewat.current] : []);
      gl.setViewport(L.x, H - L.y - L.h, L.w, L.h); gl.setScissor(L.x, H - L.y - L.h, L.w, L.h);
      gl.render(scene, cam); gl.toneMappingExposure = pajan;
      for (const q of URUT_PERAN) {
        const g = gerak.current[q], duduk = /Duduk|Mengetik|Menyetir/.test(g.klip);
        v.set(g.x, (duduk ? 1.42 : /Jongkok/.test(g.klip) ? 1.25 : 1.9) + g.naik, g.z).addScaledVector({ x: Math.sin(g.rot), y: 0, z: Math.cos(g.rot) } as THREE.Vector3, duduk ? -0.28 : 0);
        const d = v.distanceTo(cam.position);
        v.project(cam);
        const l = (p.label.current[q] ??= { x: 0, y: 0, tampil: false, skala: 1, tinggi: 0 });
        l.x = L.x + ((v.x + 1) / 2) * L.w; l.y = L.y + ((1 - v.y) / 2) * L.h; l.skala = d;
        // tinggi karakter di layar, dibaca skrip ukur
        l.tinggi = Math.abs(l.y - (L.y + ((1 - v.set(g.x, 0, g.z).project(cam).y) / 2) * L.h));
        l.tampil = d > 0.4 && l.x > G.x - 10 && l.x < G.x + G.w + 10 && l.y > G.y - 10 && l.y < G.y + G.h;
      }
    }
    // latar kolom data digambar di kanvas, supaya panel lintasan bisa menyatu tanpa lubang di DOM
    if (TATA.data) {
      const D = TATA.data;
      gl.setScissor(D.x, H - D.y - D.h, D.w, D.h); gl.setClearColor(LATAR, 1); gl.clear(); gl.setClearColor(0x000000, 0);
    }
    if (TATA.tirai) {
      const q = TATA.tirai, u = tirai.bahan.uniforms;
      u.garis.value.set(q.x0, q.atas, q.bawah); u.tegak.value.set(q.y0, q.y1); u.layar.value.set(size.width, H);
      gl.setScissor(0, 0, size.width, H); gl.setViewport(0, 0, size.width, H);
      gl.render(tirai.adegan, tirai.kam);
    }
    const J = TATA.jendela;
    // viewport tetap utuh supaya gambarnya tidak gepeng, hanya scissor yang dipotong
    const kotak = (q: { x: number; y: number; w: number; h: number }) => {
      const y0 = Math.max(q.y, J ? J.y : -1e5), y1 = Math.min(q.y + q.h, J ? J.y + J.h : 1e5);
      if (y1 - y0 < 2) return false;
      gl.setViewport(q.x, H - q.y - q.h, q.w, q.h); gl.setScissor(q.x, H - y1, q.w, y1 - y0); return true;
    };
    const S = p.panggung ? TATA.panggung : null, R = p.panggung ? TATA.spion : null;
    if (S && S.w > 8 && S.h > 8 && kotak(S)) { gl.clearDepth(); gl.render(panggung, camPanggung); }
    if (T && T.w > 8 && T.h > 8) {
      camLintas.aspect = T.w / T.h;
      camLintas.updateProjectionMatrix();
      if (kotak(T)) { gl.clearDepth(); gl.render(lintas, camLintas); }
    }
    if (R && kotak(R)) { gl.clearDepth(); gl.render(belakang, camSpion); }   // spion paling akhir: ia menempel di atas lintasan
    gl.setScissorTest(false);
    if (++n.current === 10) p.siap();
  }, 1);

  const m = data.benda.meja, suasana = useSuasana(), redup = suasana?.kuat ?? 1;
  return (
    <>
      <Kamera data={data} bidik={p.bidik} gerak={gerak} dom={p.dom} kendali={p.kendali} putar={p.putar} />
      <directionalLight ref={matahari} position={[5.5, 9, 6.5]} color={suasana?.kunci ?? "#ffe6cc"} intensity={0.95 * p.terang * redup} castShadow={pernah.current} target={kunci} shadow-mapSize={[2048, 2048]} shadow-bias={-0.0004} shadow-normalBias={0.03}>
        <orthographicCamera attach="shadow-camera" args={[-8.5, 8.5, 6, -6, 0.5, 30]} />
      </directionalLight>
      <primitive object={kunci} />
      <hemisphereLight args={["#dfe6f2", "#6b5a4a", 0.35]} />
      {data.lampu.map((l, i) => <pointLight key={i} position={l.pos} color={l.warna} intensity={l.kuat * p.terang * redup} distance={l.jarak * 1.6} decay={2} />)}
      {data.halo.map((h, i) => <sprite key={i} position={h.pos} scale={h.r * 2}><spriteMaterial map={halo()} color={h.warna} opacity={h.kuat} transparent blending={THREE.AdditiveBlending} depthWrite={false} toneMapped={false} /></sprite>)}
      <BayanganAlas data={data} />
      <Ruang data={data} ringan={mutu.ringan} />
      <LogoDinding />
      <SemuaKursi kursi={p.kursi} />
      <MobilBay data={data} ringan={mutu.ringan} />
      <group ref={lewat}><MobilLewat data={data} /></group>
      {URUT_PERAN.map((q) => <Karakter key={q} peran={q} gerak={gerak} ukuran={p.ukuran} />)}
      <group position={[m.p[0], m.p[1] + 0.085, m.p[2]]}><Trek3D lebar={m.w * 0.9} dalam={m.h * 0.86} besarMobil={0.0135} lebarPita={0.034} dasar={-0.075} /></group>
      <Titik data={data} buka={p.buka} nama={p.nama} />
      <PapanNama data={data} tampil={p.papan} />
      {p.panggung && createPortal(<Suspense fallback={null}><AdeganMobil kamera={camPanggung} ringan={mutu.ringan} /></Suspense>, panggung)}
      {p.panggung && createPortal(<Suspense fallback={null}><AdeganSpion kamera={camSpion} /></Suspense>, belakang)}
      {createPortal(<AdeganLintasan kamera={camLintas} kendali={p.kamLintas} />, lintas)}
    </>
  );
}
