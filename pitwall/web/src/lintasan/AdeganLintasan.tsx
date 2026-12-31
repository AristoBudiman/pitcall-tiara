/** Adegan panel lintasan: trek besar dengan kamera sendiri dan label DOM di atas tiap mobil. */
import { useFrame } from "@react-three/fiber";
import { useCallback, useEffect, useMemo, useRef, type RefObject } from "react";
import * as THREE from "three";
import { baca } from "../sumber/toko";
import { CAHAYA, DEKAT, NYATA, PENANDA, REDUP, TERGAMBAR, Trek3D, type LabelMobil, type PetaKoordinat } from "./Trek3D";
import { trekSekarang } from "./bentuk";
import { Sutradara } from "../panggung/sutradara";

export type ModeKamera = "semua" | "ikuti" | "duel" | "atas" | "siaran";
/** Cerita panggung: lawan yang benar-benar dekat, kegentingan kalimat utama, dan seberapa dekat hujan. */
export const CERITA = { depan: null as number | null, belakang: null as number | null, boleh: false, tegang: 0 as number, hujan: 0 };
const sutradara = new Sutradara();
export interface KameraLintasan { mode: ModeKamera; putar: number; miring: number; jauh: number; label: Map<number, HTMLElement>; posisi: LabelMobil[]; lebar: number; tinggi: number; segar?: number; tepi?: [number, number, number, number] }
export const kameraLintasanAwal = (): KameraLintasan => ({ mode: "semua", putar: 0.35, miring: 0.86, jauh: 1, label: new Map(), posisi: [], lebar: 1, tinggi: 1 });

const v = new THREE.Vector3(), tuju = new THREE.Vector3(), pos = new THREE.Vector3();
const W = 10, D = 10, DASAR = -0.34, NAIK = 1.6, PITA = 0.2;

/** Jarak dan titik bidik supaya seluruh trek, dinding bawahnya, dan label tetap di dalam kotak panel.
 *  Dihitung persis dengan perspektif: untuk satu jarak, titik bidik yang sah berupa rentang; jarak terpendek yang rentangnya masih ada dicari dengan membelah dua. */
const simpan = { kunci: "", jarak: 12, t: new THREE.Vector3() };
function pasTrek(kamera: THREE.PerspectiveCamera, k: KameraLintasan, az: number, el: number, keluar: THREE.Vector3): number {
  const T = trekSekarang(), kunci = `${T?.titik.length}|${T?.batas.join()}|${az.toFixed(3)}|${el.toFixed(3)}|${Math.round(k.lebar)}|${Math.round(k.tinggi)}|${kamera.fov}|${k.tepi?.map((x) => Math.round(x / 6)).join() ?? ""}`;
  if (kunci !== simpan.kunci) {
    simpan.kunci = kunci;
    const s = T ? Math.min(W / (T.batas[2] - T.batas[0]), D / (T.batas[3] - T.batas[1])) : 1, cx = T ? (T.batas[0] + T.batas[2]) / 2 : 0, cz = T ? (T.batas[1] + T.batas[3]) / 2 : 0;
    const ca = Math.cos(az), sa = Math.sin(az), ce = Math.cos(el), se = Math.sin(el), Q: [number, number, number][] = [];
    for (const q of T?.titik ?? [[-1, 0, -1], [1, 0, 1]]) for (const y of [q[1] * s * NAIK, DASAR]) { const x = (q[0] - cx) * s, z = (q[2] - cz) * s; Q.push([x * ca - z * sa, -x * sa * se + y * ce - z * ca * se, x * sa * ce + y * se + z * ca * ce]); }
    const ty = Math.tan((kamera.fov * Math.PI) / 360), tx = ty * kamera.aspect, w = Math.max(1, k.lebar), h = Math.max(1, k.tinggi);
    // tepi dalam piksel: atas untuk tombol kamera dan label di atas mobil, samping untuk setengah label
    const [ta, tk, tb, ti] = k.tepi ?? [(h > 260 ? 74 : 48), 34, 14, 34], kiri = -1 + (2 * ti) / w, kanan = 1 - (2 * tk) / w, atas = 1 - (2 * ta) / h, bawah = -1 + (2 * tb) / h;
    const rentang = (j: number) => {
      let a = -Infinity, b = Infinity, c = -Infinity, d = Infinity;
      for (const [x, y, z] of Q) { const m = j - z; if (m < 0.5) return null; a = Math.max(a, x - (kanan * tx * m - PITA)); b = Math.min(b, x - (kiri * tx * m + PITA)); c = Math.max(c, y - (atas * ty * m - PITA * se)); d = Math.min(d, y - (bawah * ty * m + PITA * se)); }
      return a <= b && c <= d ? [(a + b) / 2, (c + d) / 2] : null;
    };
    let lo = 1, hi = 90;
    for (let i = 0; i < 22; i++) { const m = (lo + hi) / 2; if (rentang(m)) hi = m; else lo = m; }
    const [ox, oy] = rentang(hi) ?? [0, 0];
    simpan.jarak = hi; simpan.t.set(ox * ca - oy * sa * se, oy * ce, -ox * sa - oy * ca * se);
  }
  keluar.copy(simpan.t);
  return simpan.jarak;
}

/** Untuk uji: kotak trek di dalam panel, dalam piksel. */
function kotakTrek(kamera: THREE.PerspectiveCamera, k: KameraLintasan) {
  const T = trekSekarang(), o = { kiri: 1e9, kanan: -1e9, atas: 1e9, bawah: -1e9, w: Math.round(k.lebar), h: Math.round(k.tinggi) };
  if (!T) return o;
  const s = Math.min(W / (T.batas[2] - T.batas[0]), D / (T.batas[3] - T.batas[1])), cx = (T.batas[0] + T.batas[2]) / 2, cz = (T.batas[1] + T.batas[3]) / 2, q = new THREE.Vector3();
  for (const t of T.titik) for (const y of [t[1] * s * NAIK, DASAR]) { q.set((t[0] - cx) * s, y, (t[2] - cz) * s).project(kamera); const x = Math.round(((q.x + 1) / 2) * o.w), z = Math.round(((1 - q.y) / 2) * o.h); o.kiri = Math.min(o.kiri, x); o.kanan = Math.max(o.kanan, x); o.atas = Math.min(o.atas, z); o.bawah = Math.max(o.bawah, z); }
  return o;
}

export function AdeganLintasan({ kamera, kendali }: { kamera: THREE.PerspectiveCamera; kendali: RefObject<KameraLintasan> }) {
  const catat = useCallback((l: LabelMobil[], _k: PetaKoordinat | null) => { kendali.current.posisi = l; }, [kendali]);
  useEffect(() => { const w = window as unknown as { __pitwall?: object }; w.__pitwall = Object.assign(w.__pitwall ?? {}, { pasLintasan: () => kotakTrek(kamera, kendali.current), tergambar: TERGAMBAR }); }, [kamera, kendali]);
  useFrame((_, dt0) => {
    const k = kendali.current, cars = baca().langsung?.cars ?? [], P = k.posisi, dt = Math.min(dt0, 0.05);
    const saya = P.find((x) => cars.find((c) => c.car_index === x.id)?.is_player);
    // duel: pasangan mobil dengan jarak terkecil di sekitar pemain, atau di seluruh trek bila pemain sendirian
    let fokus: LabelMobil[] = [];
    if (k.mode === "ikuti" && saya) fokus = [saya];
    if (k.mode === "duel") {
      const i = cars.findIndex((c) => c.is_player), dekat = cars.map((c, j) => ({ j, g: j ? c.gap_front_ms : Infinity })).filter((x) => x.g > 0 && (i < 0 || Math.abs(x.j - i) <= 3)).sort((a, b) => a.g - b.g)[0];
      // yang akan disusul atau menyusul satu lap ikut dihitung sebagai duel bila lebih dekat daripada lawan posisi
      const x = baca().hitungan?.lintas, y = x?.jenis === "balap" ? [x.beriring ? x.depan : null, x.belakang].filter((q) => !!q && q.beda >= 1 && q.detik < 4).sort((a, b) => a!.detik - b!.detik)[0] : null;
      if (y && saya && (!dekat || cars[dekat.j].is_player === false && !cars[dekat.j - 1].is_player || y.detik * 1000 < dekat.g)) fokus = [saya, P.find((q) => q.id === y.car_index)].filter(Boolean) as LabelMobil[];
      else if (dekat) fokus = [cars[dekat.j - 1], cars[dekat.j]].map((c) => P.find((x) => x.id === c.car_index)).filter(Boolean) as LabelMobil[];
      if (!fokus.length && saya) fokus = [saya];
    }
    if (k.mode === "siaran" && baca().langsung?.session.session_type === 18) fokus = saya ? [saya] : [];   // time trial: tidak ada lawan, jadi yang ditonton mobilku
    else if (k.mode === "siaran") {
      const id = saya?.id ?? null, ada = (x: number | null) => (x !== null && P.some((q) => q.id === x) ? x : null);
      fokus = sutradara.pilih({ t: performance.now(), saya: id, depan: ada(CERITA.depan), belakang: ada(CERITA.belakang), boleh: CERITA.boleh }).map((x) => P.find((q) => q.id === x)).filter(Boolean) as LabelMobil[];
    }
    // yang dibingkai dekat memakai model rapat; sisanya cukup model kecil dan sedikit meredup saat genting
    DEKAT.mobil = k.mode === "atas" ? [] : fokus.map((f) => f.id).slice(0, 3);
    CAHAYA.nilai = k.mode === "siaran" ? CERITA.tegang : 0;
    REDUP.nilai += ((k.mode === "siaran" && CERITA.tegang === 2 && fokus.length ? 0.62 : 1) - REDUP.nilai) * (1 - Math.exp(-dt * 2));
    // dua tempat melihat: seluruh trek sebagai maket, atau dekat dengan ukuran sebenarnya. Perpindahannya satu gerakan mendekat, jaraknya berubah menurut perbandingan
    const T = trekSekarang(), skala = T ? W / Math.max(1, T.batas[2] - T.batas[0], T.batas[3] - T.batas[1]) : 0.006, dekat = fokus.length > 0 && k.mode !== "atas";
    const K = (kamera.userData.k ??= { siap: false, nyata: 0, log: 0, el: 0, az: 0, geser: new THREE.Vector3(), tuju: new THREE.Vector3(), kunci: "" }) as { siap: boolean; nyata: number; log: number; el: number; az: number; geser: THREE.Vector3; tuju: THREE.Vector3; kunci: string };
    const el = k.mode === "atas" ? 1.568 : dekat ? Math.min(k.miring, 0.56) : k.miring, az = k.mode === "atas" ? 0 : k.putar;
    let jarak: number;
    if (dekat) {
      tuju.set(0, 0, 0); fokus.forEach((f) => tuju.add(v.set(f.x, f.y, f.z))); tuju.divideScalar(fokus.length);
      // sejauh yang perlu supaya semua yang dibingkai muat di ruang yang bebas dari teks; dihitung dalam meter di layar
      const E = k.tepi ?? [74, 40, 24, 40], ca = Math.cos(az), sa = Math.sin(az), se = Math.sin(el), luas = (f: (q: LabelMobil) => number) => (Math.max(...fokus.map(f)) - Math.min(...fokus.map(f))) / skala;
      const mx = luas((f) => f.x * ca - f.z * sa) + 16, my = luas((f) => (f.x * sa + f.z * ca) * se) + 13, ws = Math.max(140, k.lebar - E[1] - E[3]), hs = Math.max(110, k.tinggi - E[0] - E[2]);
      jarak = Math.max(30, (Math.max(mx / ws, my / hs) * k.tinggi) / (2 * Math.tan((kamera.fov * Math.PI) / 360))) * skala * k.jauh;
    } else jarak = pasTrek(kamera, k, az, el, tuju) * k.jauh;
    const langsung = !K.siap || (k.segar ?? 0) > performance.now(), kunci = dekat ? fokus.map((f) => f.id).join() : k.mode === "atas" ? "atas" : "semua";
    // sasaran dibidik tanpa tertinggal; hanya sisa jarak dari sasaran sebelumnya yang memudar, jadi mobil 300 km/jam tidak keluar dari bingkai
    if (kunci !== K.kunci) { K.kunci = kunci; if (!langsung) K.geser.copy(K.tuju).sub(tuju); }
    const c = 1 - Math.exp(-dt * 3.2);
    if (langsung) { K.geser.set(0, 0, 0); K.nyata = dekat ? 1 : 0; K.log = Math.log(jarak); K.el = el; K.az = az; K.siap = kamera.userData.siap = true; }
    K.nyata += ((dekat ? 1 : 0) - K.nyata) * c; if (Math.abs((dekat ? 1 : 0) - K.nyata) < 0.002) K.nyata = dekat ? 1 : 0;
    K.log += (Math.log(jarak) - K.log) * c; K.el += (el - K.el) * c; K.az += (az - K.az) * Math.min(1, c * 2.5); K.geser.multiplyScalar(Math.exp(-dt * (dekat ? 4.4 : 3.2))); K.tuju.copy(tuju).add(K.geser);
    NYATA.nilai = K.nyata; const u = K.tuju, r0 = Math.exp(K.log);
    // mobil yang tinggal beberapa piksel mendapat penanda berukuran tetap; mobilnya sendiri tidak dibesarkan melewati jalan
    PENANDA.piksel = k.tinggi / (2 * Math.tan((kamera.fov * Math.PI) / 360) * r0);
    kamera.near = 0.1 * Math.pow(0.05, K.nyata); kamera.far = 100 - 60 * K.nyata;
    pos.set(Math.sin(K.az) * Math.cos(K.el), Math.sin(K.el), Math.cos(K.az) * Math.cos(K.el)).multiplyScalar(r0).add(u); kamera.position.copy(pos);
    // lurus dari atas, arah "atas" layar adalah utara peta; berpindah halus bersama kemiringannya
    kamera.up.set(-Math.sin(K.az) * Math.sin(K.el), Math.cos(K.el), -Math.cos(K.az) * Math.sin(K.el));
    // yang dibingkai dekat digeser ke tengah ruang yang bebas dari teks
    const E = k.tepi, gx = E && fokus.length ? (E[1] - E[3]) / 2 : 0, gy = E && fokus.length ? (E[2] - E[0]) / 2 : 0, o = (kamera.userData.o ??= [0, 0]) as number[]; o[0] += (gx - o[0]) * c; o[1] += (gy - o[1]) * c;
    if (Math.abs(o[0]) + Math.abs(o[1]) > 0.5) kamera.setViewOffset(k.lebar, k.tinggi, o[0], o[1], k.lebar, k.tinggi); else { if (kamera.view?.enabled) kamera.clearViewOffset(); else kamera.updateProjectionMatrix(); }
    kamera.lookAt(u);
    kamera.updateMatrixWorld();
    // label: tolak tumpang tindih, pemain dan teammate didahulukan
    const ps = cars.find((c) => c.is_player)?.position ?? -9, r = (x: LabelMobil) => { const m = cars.find((q) => q.car_index === x.id), p = m?.position ?? 99; return m?.is_player ? 0 : p === ps - 1 ? 1 : p === ps + 1 ? 2 : p === 1 ? 3 : m?.is_teammate ? 4 : 5 + p; };
    const urut = [...P].sort((a, b) => r(a) - r(b));
    // nama mobil tidak menimpa jawaban pendukung di bawahnya; kotaknya cukup dibaca empat kali sedetik
    const kini = performance.now(), D = kamera.userData as { tKotak?: number; kotak?: number[][] };
    if (kini - (D.tKotak ?? -1e9) > 250) { D.tKotak = kini; const o = k.label.values().next().value?.parentElement?.getBoundingClientRect(); D.kotak = o ? [...document.querySelectorAll(".b-dukung button > *")].map((q) => { const b = q.getBoundingClientRect(); return [b.left - o.left, b.top - o.top, b.right - o.left, b.bottom - o.top]; }) : []; }
    const pakai: [number, number, number][] = [], ada = new Set<number>();
    for (const p of urut) {
      const e = k.label.get(p.id);
      if (!e) continue;
      ada.add(p.id);
      v.set(p.x, p.y, p.z).project(kamera);
      const x = ((v.x + 1) / 2) * k.lebar, y = ((1 - v.y) / 2) * k.tinggi, di = v.z < 1 && x > (k.tepi ? Math.max(26, k.tepi[3] - 6) : 26) && x < k.lebar - (k.tepi ? k.tepi[1] * 1.5 : 26) && y > (k.tepi ? k.tepi[0] - 8 : 74) && y < k.tinggi - (k.tepi ? 20 : 6);
      const l = e.offsetWidth || 50, tabrak = pakai.some(([a, b, c]) => Math.abs(a - x) < (c + l) / 2 + 3 && Math.abs(b - y) < 27) || !!D.kotak?.some(([a, b, c, d]) => x + l / 2 > a - 4 && x - l / 2 < c + 4 && y > b - 2 && y - 27 < d);
      e.style.opacity = di && !tabrak ? "1" : "0";
      e.style.transform = `translate(${x.toFixed(1)}px, ${y.toFixed(1)}px) translate(-50%, -100%)`;
      if (di && !tabrak) pakai.push([x, y, l]);
    }
    for (const [id, e] of k.label) if (!ada.has(id)) e.style.opacity = "0";
  });
  // cahaya panggung: makin genting makin hangat dan rendah, sehingga suasananya terasa sebelum kalimatnya terbaca
  const lampu = useRef<THREE.DirectionalLight>(null), langit = useRef<THREE.HemisphereLight>(null), hangat = useMemo(() => [new THREE.Color("#ffffff"), new THREE.Color("#ffe2c0"), new THREE.Color("#ff9d78")], []);
  useFrame((_, dt) => { const l = lampu.current, h = langit.current; if (!l || !h) return; const t = kendali.current.mode === "siaran" ? CERITA.tegang : 0, c = 1 - Math.exp(-Math.min(dt, 0.05) * 1.8); l.color.lerp(hangat[t], c); l.intensity += ([2.4, 2.7, 3.3][t] - l.intensity) * c; h.intensity += ([2.1, 1.9, 1.5][t] - h.intensity) * c; });
  const awan = useRef<THREE.Mesh>(null), bahanAwan = useMemo(() => new THREE.ShaderMaterial({ transparent: true, depthWrite: false, uniforms: { t: { value: 0 }, maju: { value: 0 }, nyala: { value: 0 } },
    vertexShader: "varying vec2 p; void main() { p = position.xy; gl_Position = projectionMatrix * modelViewMatrix * vec4( position, 1.0 ); }",
    fragmentShader: `varying vec2 p; uniform float t, maju, nyala; float h( vec2 q ) { return fract( sin( dot( q, vec2( 127.1, 311.7 ) ) ) * 43758.5453 ); } float n( vec2 q ) { vec2 i = floor( q ), f = fract( q ); f = f * f * ( 3.0 - 2.0 * f ); return mix( mix( h( i ), h( i + vec2( 1, 0 ) ), f.x ), mix( h( i + vec2( 0, 1 ) ), h( i + vec2( 1, 1 ) ), f.x ), f.y ); }
      void main() { float g = n( p * 0.9 + t * 0.05 ) * 0.6 + n( p * 2.4 - t * 0.04 ) * 0.4, tepi = mix( 7.5, -1.5, min( maju, 0.9 ) / 0.9 ) - 9.0 * smoothstep( 0.9, 1.0, maju ) + ( g - 0.5 ) * 2.6, a = smoothstep( tepi, tepi + 1.6, p.x ) * ( 1.0 - smoothstep( 8.0, 11.5, length( p ) ) ); gl_FragColor = vec4( mix( vec3( 0.20, 0.30, 0.40 ), vec3( 0.42, 0.56, 0.68 ), g ), a * nyala * ( 0.14 + 0.14 * smoothstep( 0.9, 1.0, maju ) + 0.14 * g ) ); }` }), []);
  useFrame((_, dt) => { const u = bahanAwan.uniforms, s = kendali.current.mode === "siaran"; u.t.value += Math.min(dt, 0.05); u.maju.value += (CERITA.hujan - u.maju.value) * (1 - Math.exp(-dt * 1.2)); u.nyala.value = s && CERITA.hujan > 0.05 ? 1 : 0; if (awan.current) awan.current.visible = u.nyala.value > 0; });
  return (
    <>
      <mesh ref={awan} rotation-x={-Math.PI / 2} position-y={1.05} material={bahanAwan} renderOrder={6}><planeGeometry args={[24, 24]} /></mesh>
      <hemisphereLight ref={langit} args={["#ffffff", "#5b6470", 2.1]} />
      <directionalLight ref={lampu} position={[4, 8, 3]} intensity={2.4} />
      <Trek3D lebar={W} dalam={D} besarMobil={0.085} lebarPita={PITA} dasar={DASAR} naik={NAIK} label={catat} rinci />
    </>
  );
}
