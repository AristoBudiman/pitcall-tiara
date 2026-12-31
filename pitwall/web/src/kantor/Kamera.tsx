/** Kamera garasi: membingkai sekumpulan titik di kotaknya, mengikuti orang atau benda, dan bisa diambil alih pengguna. */
import { OrbitControls } from "@react-three/drei";
import { useFrame, useThree } from "@react-three/fiber";
import { useEffect, useRef, type ComponentRef, type RefObject } from "react";
import * as THREE from "three";
import type { DataGarasi, Peran, V3 } from "../tipe";
import type { SemuaGerak } from "./otak/gerak";
import { TATA } from "./tata";

export type Bidik =
  | { jenis: "semua" } | { jenis: "konsol"; aktif: Peran | null } | { jenis: "rapat"; aktif: Peran | null }
  | { jenis: "peran"; peran: Peran } | { jenis: "tempat"; nama: string };
export interface KendaliKamera { pengguna: boolean; simpan(): void; pulih(): void; ulang(): void }

const KERJA: Peran[] = ["engineer", "strategi", "ban", "cuaca", "performa"];
const rad = THREE.MathUtils.degToRad, A = new THREE.Vector3(), B = new THREE.Vector3();

/** Cari jarak dan sasaran supaya semua titik pas di kotak (dikurangi pinggiran aman). */
export function bingkai(titik: V3[], az: number, el: number, fov: number, w: number, h: number, aman: number[], awal: THREE.Vector3) {
  const arah = new THREE.Vector3(Math.sin(az) * Math.cos(el), Math.sin(el), Math.cos(az) * Math.cos(el));
  const kanan = new THREE.Vector3(Math.cos(az), 0, -Math.sin(az)), atas = new THREE.Vector3().crossVectors(arah, kanan);
  const ty = Math.tan(rad(fov) / 2), tx = ty * (w / h);
  const x0 = -1 + (2 * aman[3]) / w, x1 = 1 - (2 * aman[1]) / w, y0 = -1 + (2 * aman[2]) / h, y1 = 1 - (2 * aman[0]) / h;
  const t = awal.clone();
  let d = 20;
  for (let i = 0; i < 22; i++) {
    let ax = Infinity, bx = -Infinity, ay = Infinity, by = -Infinity;
    for (const p of titik) { A.set(p[0], p[1], p[2]).sub(t); const z = Math.max(0.5, d - A.dot(arah)), x = A.dot(kanan) / (z * tx), y = A.dot(atas) / (z * ty); ax = Math.min(ax, x); bx = Math.max(bx, x); ay = Math.min(ay, y); by = Math.max(by, y); }
    d *= 1 + (Math.max((bx - ax) / (x1 - x0), (by - ay) / (y1 - y0)) - 1) * 0.85;
    t.addScaledVector(kanan, (((ax + bx) - (x0 + x1)) / 2) * d * tx * 0.85).addScaledVector(atas, (((ay + by) - (y0 + y1)) / 2) * d * ty * 0.85);
  }
  return { posisi: t.clone().addScaledVector(arah, d), target: t, jarak: d };
}

export function Kamera({ data, bidik, gerak, dom, kendali, putar = 0 }: { data: DataGarasi; bidik: Bidik; gerak: RefObject<SemuaGerak>; dom: HTMLElement; kendali: RefObject<KendaliKamera | null>; putar?: number }) {
  const cam = useThree((s) => s.camera) as THREE.PerspectiveCamera;
  const orbit = useRef<ComponentRef<typeof OrbitControls>>(null);
  const st = useRef({ pengguna: false, mulai: true, tahan: 0, laju: 2.6, fov: 24, simpanan: [] as { p: THREE.Vector3; t: THREE.Vector3; pengguna: boolean }[], pulihkan: null as null | { p: THREE.Vector3; t: THREE.Vector3; pengguna: boolean } });

  useEffect(() => { const s = st.current; s.laju = 2.6; s.tahan = 0; if (!s.pulihkan) s.pengguna = false; }, [bidik]);
  useEffect(() => {
    const s = st.current;
    kendali.current = {
      get pengguna() { return s.pengguna; },
      simpan() { if (orbit.current) s.simpanan.push({ p: cam.position.clone(), t: orbit.current.target.clone(), pengguna: s.pengguna }); },
      pulih() { const x = s.simpanan.pop(); if (x) s.pulihkan = x; },
      ulang() { s.pengguna = false; s.pulihkan = null; },
    };
  }, [cam, kendali]);

  const cari = () => {
    const { w, h } = TATA.garasi, aman = TATA.aman, tegak = w / h < 0.95, g = gerak.current;
    const orang = (p: Peran, pinggir = 0.32): V3[] => { const k = g[p], t = /Duduk|Mengetik|Menyetir/.test(k.klip) ? 1.42 : 1.86; return [[k.x - pinggir, 0, k.z], [k.x + pinggir, 0, k.z], [k.x, t, k.z]]; };
    if (bidik.jenis === "semua") {
      const [x0, z0, , z1] = data.batas, X1 = data.pit[1], H = data.tinggi;
      const T: V3[] = tegak ? [[data.sekat, 0, z1 - 1], [data.sekat, H, z0], [data.batas[2], 0, z1 - 2.4], [data.batas[2], H, z0]] : [[x0, 0, z1], [x0, H, z0], [x0, H, z1], [X1, 0, z0], [X1, -0.2, z1], [data.batas[2], H, z0]];
      return { ...bingkai(T, rad((tegak ? 24 : 29) + putar), rad(tegak ? 34 : 29), 24, w, h, aman, A.set(0, 0.8, 0).clone()), fov: 24 };
    }
    if (bidik.jenis === "konsol") {
      // semua pos kerja masuk bingkai; saat ada yang bicara, kamera mendekat ke orang itu
      const T = bidik.aktif ? orang(bidik.aktif, tegak ? 1.25 : 1.9) : KERJA.filter((p) => { const q = data.pos[`kerja_${p}`].p; return Math.hypot(g[p].x - q[0], g[p].z - q[1]) < 1.6 || p === "engineer"; }).flatMap((p) => orang(p));
      if (!bidik.aktif) { const m = data.benda.meja.p; T.push([m[0], 0.2, m[2] + 0.6], [data.pos.kerja_engineer.p[0], 1.8, data.pos.kerja_engineer.p[1]]); }
      return { ...bingkai(T, rad(41 + putar), rad(26), 24, w, h, aman, B.set(1, 0.8, 0).clone()), fov: 24 };
    }
    if (bidik.jenis === "rapat") {
      const m = data.benda.meja.p, dekat = KERJA.filter((p) => Math.hypot(g[p].x - m[0], g[p].z - m[2]) < 2.3);
      const T = bidik.aktif && dekat.includes(bidik.aktif) ? [...orang(bidik.aktif, 0.9), [m[0], 0.7, m[2]] as V3, ...dekat.filter((p) => p !== bidik.aktif).map((p) => orang(p)[2])]   // kepala lawan bicaranya jangan terpotong
        : [...(dekat.length ? dekat : KERJA).flatMap((p) => orang(p)), [m[0] - 0.9, 0.3, m[2] + 0.5] as V3, [m[0] + 0.9, 0.3, m[2] + 0.5] as V3];
      return { ...bingkai(T, rad(34 + putar), rad(24), 24, w, h, aman, B.set(m[0], 1, m[2]).clone()), fov: 24 };
    }
    if (bidik.jenis === "peran") {
      const k = g[bidik.peran];
      // sisi kamera dipilih yang memperlihatkan wajah
      const muka = Math.atan2(Math.sin(k.rot - rad(35)), Math.cos(k.rot - rad(35))), az = rad(35) + Math.max(rad(-52), Math.min(rad(40), muka * 0.6));
      return { ...bingkai(orang(bidik.peran, 0.85), az, rad(17), 24, w, h, aman, B.set(k.x, 1, k.z).clone()), fov: 24 };
    }
    const t = data.tempat[bidik.nama];
    if (!t) return null;
    const az = Math.atan2(t.n[0], t.n[2]), datar = bidik.nama === "lintasan", mobil = bidik.nama === "mobil", rak = bidik.nama === "rakban";
    const s = datar || mobil || rak ? 0.62 : 0.72, kx = Math.cos(az), kz = -Math.sin(az), W = t.w * s, H2 = t.h * s;
    const T: V3[] = datar ? [[t.p[0] - t.w / 2, t.p[1], t.p[2] - t.h / 2], [t.p[0] + t.w / 2, t.p[1], t.p[2] - t.h / 2], [t.p[0] - t.w / 2, t.p[1], t.p[2] + t.h / 2], [t.p[0] + t.w / 2, t.p[1], t.p[2] + t.h / 2]]
      : [[t.p[0] - kx * W, t.p[1] - H2, t.p[2] - kz * W], [t.p[0] + kx * W, t.p[1] + H2, t.p[2] + kz * W]];
    return { ...bingkai(T, az + (datar ? 0 : rad(mobil ? 8 : 12)), rad(datar ? 38 : mobil ? 22 : bidik.nama === "gap" ? 31 : 10), 24, w, h, aman, B.set(...t.p).clone()), fov: 24 };
  };

  useFrame((_, dt0) => {
    const s = st.current, o = orbit.current, dt = Math.min(dt0, 0.05);
    if (!o) return;
    if (s.pulihkan) {
      const k = 1 - Math.exp(-dt * 6), r = s.pulihkan;
      cam.position.lerp(r.p, k); o.target.lerp(r.t, k);
      if (cam.position.distanceTo(r.p) < 0.02) { cam.position.copy(r.p); o.target.copy(r.t); s.pengguna = r.pengguna; s.pulihkan = null; s.tahan = performance.now() + 9000; }
    } else if (!s.pengguna && performance.now() > s.tahan) {
      const c = cari();
      if (c) {
        s.laju += (6 - s.laju) * dt * 2.5;
        const k = s.mulai ? 1 : 1 - Math.exp(-dt * s.laju);
        cam.position.lerp(c.posisi, k); o.target.lerp(c.target, k);
        o.maxDistance = Math.max(60, c.jarak * 1.4);
        if (cam.fov !== c.fov) cam.fov = c.fov;
        s.mulai = false;
      }
    }
    // kamera tidak menembus lantai atau dinding belakang
    cam.position.y = Math.max(0.35, cam.position.y);
    cam.lookAt(o.target);
  });
  return (
    <OrbitControls ref={orbit} domElement={dom} enableDamping={false} enablePan={false} rotateSpeed={0.55} zoomSpeed={0.7} minDistance={2.2} maxDistance={60} minAzimuthAngle={bidik.jenis === "tempat" ? -Infinity : -0.5} maxAzimuthAngle={bidik.jenis === "tempat" ? Infinity : 1.5} minPolarAngle={0.45} maxPolarAngle={1.45}
      onStart={() => { st.current.pengguna = true; st.current.pulihkan = null; }} />
  );
}
