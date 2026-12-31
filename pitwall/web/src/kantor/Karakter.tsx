/** Satu karakter: badan, seragam, animasi dengan crossfade, benda di tangan, dan arah pandang. */
import { useGLTF } from "@react-three/drei";
import { useFrame } from "@react-three/fiber";
import { memo, useEffect, useMemo, useRef, type RefObject } from "react";
import * as THREE from "three";
import { clone as klonRangka } from "three/addons/utils/SkeletonUtils.js";
import { PERAN, type Peran } from "../tipe";
import { SEKALI, type SemuaGerak, type Ukuran } from "./otak/gerak";
import { bahanSeragam } from "./seragam";
import { useTeks } from "./tekstur";

const A = import.meta.env.BASE_URL;
interface Rupa { rambut: string[]; warnaRambut: string; kulit: [number, number, number]; terang: boolean; kacamata?: boolean; geser: number }
export const RUPA: Record<Peran, Rupa> = {
  engineer: { rambut: ["Hair_SimpleParted", "Hair_Beard"], warnaRambut: "#8d8780", kulit: [1.5, 1.42, 1.36], terang: true, geser: 0 },
  strategi: { rambut: ["Hair_Long"], warnaRambut: "#2a2020", kulit: [1.2, 1.1, 1.0], terang: true, geser: 0.9 },
  ban: { rambut: ["Hair_Buzzed", "Hair_Beard"], warnaRambut: "#1c1615", kulit: [0.62, 0.52, 0.47], terang: false, geser: 1.7 },
  cuaca: { rambut: ["Hair_Buns"], warnaRambut: "#a04e2a", kulit: [1.62, 1.55, 1.5], terang: true, geser: 0.4 },
  performa: { rambut: ["Hair_SimpleParted"], warnaRambut: "#33241c", kulit: [1.35, 1.24, 1.12], terang: true, kacamata: true, geser: 2.6 },
};
const std = (o: THREE.MeshStandardMaterialParameters) => new THREE.MeshStandardMaterial(o);
const MENOLEH = ["neck_01", "Head"];
const LENGAN = /^(upperarm|lowerarm|hand|index|middle|ring|pinky|thumb).*_r$/;

function buatBenda() {
  const g = new THREE.Group();
  const cangkir = new THREE.Group();
  const bodi = new THREE.Mesh(new THREE.LatheGeometry([[0, 0], [0.032, 0], [0.036, 0.006], [0.039, 0.088], [0.035, 0.088], [0.033, 0.07], [0, 0.07]].map(([a, b]) => new THREE.Vector2(a, b)), 20), std({ color: "#eef0f1", roughness: 0.5 }));
  const isi = new THREE.Mesh(new THREE.CircleGeometry(0.033, 18), std({ color: "#3a2416", roughness: 0.3 }));
  isi.rotation.x = -Math.PI / 2; isi.position.y = 0.074;
  const kuping = new THREE.Mesh(new THREE.TorusGeometry(0.022, 0.005, 8, 16), bodi.material);
  kuping.position.set(0.045, 0.045, 0);
  cangkir.add(bodi, isi, kuping);
  const telepon = new THREE.Mesh(new THREE.BoxGeometry(0.009, 0.148, 0.072), std({ color: "#15181c", roughness: 0.3, metalness: 0.4 }));
  const tablet = new THREE.Mesh(new THREE.BoxGeometry(0.19, 0.26, 0.009), std({ color: "#1b1f24", roughness: 0.4 }));
  // telapak menghadap -x tulang tangan, jari ke +y, jempol di sisi +z (diukur dari pose klip)
  telepon.position.set(-0.034, 0.1, 0.004); tablet.position.set(-0.03, 0.15, 0.02); tablet.rotation.y = Math.PI / 2;
  cangkir.name = "cangkir"; telepon.name = "telepon"; tablet.name = "tablet";
  g.add(cangkir, telepon, tablet);
  g.traverse((o) => { o.castShadow = true; });
  return g;
}

export const Karakter = memo(function Karakter({ peran, gerak, ukuran, tanam }: { peran: Peran; gerak: RefObject<SemuaGerak>; ukuran: Ukuran; tanam?: (g: THREE.Group | null) => void }) {
  const r = RUPA[peran], tubuh = PERAN[peran].tubuh;
  const { scene, animations } = useGLTF(`${A}model/karakter-${tubuh}.glb`);
  const tex = useTeks({ kulit: `${A}tekstur/kulit-${tubuh}-${r.terang ? "terang" : "gelap"}.webp`, mata: `${A}tekstur/mata.webp`, r1: `${A}tekstur/rambut-1.webp`, r2: `${A}tekstur/rambut-2.webp` });

  const { model, tulang, benda, pegang } = useMemo(() => {
    for (const t of Object.values(tex)) { t.flipY = false; t.colorSpace = THREE.SRGBColorSpace; t.wrapS = t.wrapT = THREE.RepeatWrapping; }
    const env = 0.9, aks = PERAN[peran].warna, rambut = new THREE.Color(r.warnaRambut).multiplyScalar(1.9);
    const M: Record<string, THREE.Material> = {
      Baju: bahanSeragam(peran), Kerah: std({ color: aks, roughness: 0.8, envMapIntensity: env }),
      Celana: std({ color: "#23272d", roughness: 0.9, envMapIntensity: env }), Sepatu: std({ color: "#17191c", roughness: 0.6, envMapIntensity: env }), Sol: std({ color: "#e9ebec", roughness: 0.6, envMapIntensity: env }),
      Headset: std({ color: "#1b1e22", roughness: 0.38, envMapIntensity: env }), Bantalan: std({ color: "#101112", roughness: 0.95, envMapIntensity: env }), HeadsetAksen: std({ color: aks, roughness: 0.45, envMapIntensity: env }),
      Kacamata: std({ color: "#17181a", roughness: 0.3, envMapIntensity: env }), kulit: std({ map: tex.kulit, color: new THREE.Color().setRGB(...r.kulit), roughness: 0.62, envMapIntensity: env }), mata: std({ map: tex.mata, roughness: 0.25, envMapIntensity: env }),
      r1: std({ map: tex.r1, color: rambut, roughness: 0.6, envMapIntensity: env, side: THREE.DoubleSide }), r2: std({ map: tex.r2, color: rambut, roughness: 0.6, envMapIntensity: env, side: THREE.DoubleSide }),
    };
    const m = klonRangka(scene) as THREE.Group, tulang: Record<string, THREE.Bone> = {};
    m.traverse((o) => {
      if (o instanceof THREE.Bone) tulang[o.name] = o;
      if (!(o instanceof THREE.Mesh)) return;
      const bm = (o.material as THREE.Material).name, nama = `${o.name} ${o.parent?.name ?? ""}`;
      o.castShadow = o.receiveShadow = true;
      o.frustumCulled = false;
      if (/Hair_/.test(nama)) { o.visible = r.rambut.some((h) => new RegExp(`${h}(?![A-Za-z])`).test(nama)); o.material = /_2/.test(bm) ? M.r2 : M.r1; }
      else if (/Alis/.test(nama)) o.material = /_2/.test(bm) ? M.r2 : M.r1;
      else if (/Mata/.test(nama)) o.material = M.mata;
      else if (/Kulit/.test(nama)) { o.material = M.kulit; if (/Lengan/.test(nama)) o.visible = false; }
      else if (/Kacamata/.test(nama)) { o.visible = !!r.kacamata; o.material = M.Kacamata; }
      else if (M[bm]) { o.material = M[bm]; if (/Baju_Pendek/.test(nama)) o.visible = false; }
    });
    const benda = buatBenda();
    benda.name = `benda-${peran}`;
    tulang.hand_r?.add(benda);
    // pose lengan kanan untuk memegang cangkir sambil berjalan atau berdiri
    const pegang: [THREE.Bone, THREE.Quaternion][] = [];
    for (const t of animations.find((a) => a.name === "Pegang_Cangkir")?.tracks ?? []) {
      const [n, sifat] = t.name.split(".");
      if (sifat === "quaternion" && LENGAN.test(n) && tulang[n]) pegang.push([tulang[n], new THREE.Quaternion().fromArray(t.values)]);
    }
    return { model: m, tulang, benda, pegang };
  }, [scene, tex, peran, r, animations]);

  const mixer = useMemo(() => new THREE.AnimationMixer(model), [model]);
  const dasar = useMemo(() => new Map<string, THREE.Quaternion>(), [model]);
  const main = useRef<{ nama: string; aksi: THREE.AnimationAction | null; sol: number; pegang: number; lihat: THREE.Vector2 }>({ nama: "", aksi: null, sol: 0, pegang: 0, lihat: new THREE.Vector2() });
  const grup = useRef<THREE.Group>(null);
  useEffect(() => () => { mixer.stopAllAction(); mixer.uncacheRoot(model); main.current = { nama: "", aksi: null, sol: 0, pegang: 0, lihat: new THREE.Vector2() }; }, [mixer, model]);
  useEffect(() => { tanam?.(grup.current); return () => tanam?.(null); }, [tanam]);
  const tmp = useMemo(() => ({ v: new THREE.Vector3(), q: new THREE.Quaternion(), e: new THREE.Euler() }), []);

  useFrame((_, dt0) => {
    const g = gerak.current[peran], a = main.current, dt = Math.min(dt0, 0.05), u = ukuran[tubuh];
    if (!grup.current) return;
    if (a.nama !== g.klip) {
      const klip = animations.find((k) => k.name === g.klip);
      if (klip) {
        const baru = mixer.clipAction(klip), lama = a.aksi, sekali = SEKALI.has(g.klip);
        baru.reset().setLoop(sekali ? THREE.LoopOnce : THREE.LoopRepeat, Infinity);
        baru.clampWhenFinished = sekali;
        baru.enabled = true;
        baru.play();
        if (!sekali && !g.klip.startsWith("Jalan")) baru.time = r.geser % klip.duration;
        // keluar-masuk duduk menyambung pose yang sama, jadi crossfade-nya pendek
        const lama_s = /^Duduk_(Masuk|Keluar)/.test(g.klip) || /^Duduk_(Masuk|Keluar)/.test(a.nama) ? 0.16 : 0.28;
        if (lama && lama !== baru) lama.crossFadeTo(baru, lama_s, false); else baru.setEffectiveWeight(1);
        a.aksi = baru;
      }
      a.nama = g.klip;
    }
    if (a.aksi) a.aksi.timeScale = g.tempo;
    // mixer tidak menulis ulang tulang yang nilainya tetap (mis. klip sekali jalan yang sudah selesai), jadi tolehan
    // bingkai lalu dilepas dulu; tanpa ini putaran menoleh menumpuk dan kepala berputar terus
    for (const n of MENOLEH) { const t = tulang[n], q = dasar.get(n); if (t && q) t.quaternion.copy(q); }
    mixer.update(dt);
    for (const n of MENOLEH) { const t = tulang[n]; if (t) dasar.set(n, (dasar.get(n) ?? new THREE.Quaternion()).copy(t.quaternion)); }
    const k = 1 - Math.exp(-dt * 12);
    a.sol += ((u[g.klip]?.sol ?? 0) - a.sol) * (a.sol === 0 ? 1 : k);
    grup.current.position.set(g.x, -a.sol + g.naik, g.z);
    grup.current.rotation.y = g.rot;

    // lengan kanan memegang cangkir kecuali klip minum sedang mengatur tangannya
    a.pegang += ((g.benda === "cangkir" && g.klip !== "Minum" ? 1 : 0) - a.pegang) * (1 - Math.exp(-dt * 7));
    if (a.pegang > 0.01) for (const [t, q] of pegang) t.quaternion.slerp(q, a.pegang);

    // kepala menoleh ke lawan bicara atau layar, dibatasi supaya wajar
    const kepala = tulang.Head;
    let yaw = 0, pitch = 0;
    if (g.pandang && kepala) {
      const dx = g.pandang[0] - g.x, dz = g.pandang[2] - g.z;
      yaw = Math.atan2(Math.sin(Math.atan2(dx, dz) - g.rot), Math.cos(Math.atan2(dx, dz) - g.rot));
      pitch = Math.atan2((/Duduk|Mengetik|Menyetir/.test(g.klip) ? 1.2 : 1.6) - g.pandang[1], Math.hypot(dx, dz));
      yaw = Math.abs(yaw) > 2.2 ? 0 : Math.max(-1.0, Math.min(1.0, yaw));
      pitch = Math.max(-0.35, Math.min(0.5, pitch));
    }
    a.lihat.x += (yaw - a.lihat.x) * (1 - Math.exp(-dt * 4.5));
    a.lihat.y += (pitch - a.lihat.y) * (1 - Math.exp(-dt * 4.5));
    if (Math.abs(a.lihat.x) + Math.abs(a.lihat.y) > 0.005) {
      model.updateMatrixWorld();
      for (const [nama, w] of [["neck_01", 0.4], ["Head", 0.6]] as const) {
        const t = tulang[nama];
        if (!t?.parent) continue;
        // putaran di ruang karakter diubah ke ruang induk tulang
        t.parent.getWorldQuaternion(tmp.q).premultiply(grup.current.quaternion.clone().invert());
        const putar = new THREE.Quaternion().setFromEuler(tmp.e.set(a.lihat.y * w, a.lihat.x * w, 0, "YXZ"));
        t.quaternion.premultiply(tmp.q.clone().invert().multiply(putar).multiply(tmp.q));
        t.updateMatrixWorld();
      }
    }
    for (const o of benda.children) o.visible = o.name === g.benda;
    if (g.benda === "cangkir" && benda.parent) {
      // cangkir selalu tegak di genggaman, dan miring ke mulut hanya saat tangan naik untuk minum
      benda.parent.updateWorldMatrix(true, false);
      benda.parent.matrixWorld.decompose(tmp.v, tmp.q, new THREE.Vector3());
      const miring = THREE.MathUtils.smoothstep(tmp.v.y, 1.3, 1.5) * 0.8, balik = tmp.q.invert(), c = benda.children[0];
      c.quaternion.copy(balik).multiply(new THREE.Quaternion().setFromEuler(new THREE.Euler(-miring, g.rot, 0, "YXZ")));
      c.position.set(-0.047, 0.078, 0.006).add(tmp.v.set(0, -0.045, 0).applyQuaternion(balik));
    }
  });
  return <group ref={grup} name={`orang-${peran}`}><primitive object={model} /></group>;
});
