/** Papan nama di garasi: tulisan sungguhan yang menempel pada bendanya dan ikut perspektif. Bisa diklik lewat bendanya (Titik.tsx). */
import { adaKunci, tx, useBahasa, type Kunci } from "../bahasa";
import { useFrame } from "@react-three/fiber";
import { useEffect, useMemo, useRef } from "react";
import * as THREE from "three";
import { SAMA } from "../panel/daftar";
import { keadaanFitur } from "../panggung/arti";
import { namaRel } from "../panggung/Rel";
import { baca } from "../sumber/toko";
import type { DataGarasi } from "../tipe";

export const DISOROT = { nama: null as string | null, semua: false };
const LAIN: Record<string, Kunci> = { rakban: "papan_nama.rakban", sim: "papan_nama.sim", tv: "papan_nama.tv", lintasan2d: "papan_nama.lintasan2d", cuaca_kecil: "papan_nama.cuaca_kecil" };
const TINGGI = 0.15, PX = 128;
function tulisan(t: string) {
  const el = document.createElement("canvas"), c = el.getContext("2d")!, f = `600 ${PX * 0.82}px "Barlow Condensed"`; c.font = f;
  el.width = Math.ceil(c.measureText(t).width) + 24; el.height = PX; c.font = f; c.textBaseline = "middle"; c.fillStyle = "#fff"; c.fillText(t, 12, PX * 0.53);
  const x = new THREE.CanvasTexture(el); x.colorSpace = THREE.SRGBColorSpace; x.anisotropy = 8; x.generateMipmaps = true;
  return { x, rasio: el.width / PX };
}
const PUTIH = new THREE.Color("#ffffff"), AWAS = new THREE.Color("#ffd27a"), BURUK = new THREE.Color("#ff9a86");
/** Di dinding dan meja yang terang catnya gelap, di benda gelap catnya terang. */
const CAT = { terang: [PUTIH, AWAS, BURUK], gelap: ["#262d34", "#9a5200", "#bd2c15"].map((x) => new THREE.Color(x)) };
export function PapanNama({ data, tampil }: { data: DataGarasi; tampil: boolean }) {
  // papan dibuat ulang saat bahasanya berganti; terang redupnya diteruskan supaya tidak berkedip
  const { layar: bhs } = useBahasa(), redup = useRef<Record<string, number>>({});
  const D = useMemo(() => Object.entries(data.tempat).map(([n, t]) => {
    const { x, rasio } = tulisan(LAIN[n] ? tx(LAIN[n]) : adaKunci("fitur", n, "rel") ? namaRel(n) : n), rebah = Object.entries(data.tempat).some(([q, o]) => q !== n && o.p[1] > t.p[1] + 0.2 && Math.abs(o.n[0] - t.n[0]) + Math.abs(o.n[2] - t.n[2]) < 0.2 && Math.hypot(o.p[0] - t.p[0], o.p[2] - t.p[2]) < t.w * 0.7), datar = n === "lintasan", mobil = n === "mobil", yaw = Math.atan2(t.n[0], t.n[2]), sisi = n === "strategi" ? -1 : 1, tinggi = Math.min(TINGGI, (t.w * 0.98) / rasio) * (mobil ? 2.1 : datar ? 1.15 : n === "strategi" || n === "tv" || n === "rakban" ? 1.35 : 1), m = new THREE.MeshBasicMaterial({ map: x, transparent: true, opacity: redup.current[n] ?? 0, depthWrite: false, toneMapped: false, side: THREE.FrontSide });
    // monitor: di bibir atas layarnya, atau tercat di meja di depannya bila ada layar lain di atas. meja: di sisi depannya. mobil: tercat di lantai bay
    const p = rebah ? [t.p[0] + t.n[0] * 0.17, 0.79, t.p[2] + t.n[2] * 0.17] : mobil ? [t.p[0] - 0.4, 0.012, t.p[2] + 1.28] : datar ? [t.p[0] + 0.02, t.p[1] - 0.12, t.p[2] + t.h / 2 + 0.03] : [t.p[0] + t.n[0] * 0.035 - Math.cos(yaw) * (t.w / 2 - (tinggi * rasio) / 2) * sisi, t.p[1] + t.h / 2 + 0.015, t.p[2] + t.n[2] * 0.035 + Math.sin(yaw) * (t.w / 2 - (tinggi * rasio) / 2) * sisi];
    return { n, m, rasio, tinggi, cat: mobil || datar || n === "rakban" || n === "tv" || n === "sim" ? CAT.terang : CAT.gelap, besar: mobil || datar || n === "rakban" || n === "sim" || n === "tv" || n === "strategi" ? 2.2 : Math.max(1, Math.min(1.5, (t.w * 1.04) / (tinggi * rasio))), p: p as [number, number, number], rot: (rebah ? [-Math.PI / 2, yaw, 0] : mobil ? [-Math.PI / 2, 0, 0] : [0, datar ? 0 : yaw, 0]) as [number, number, number] };
  }), [data, bhs]); // eslint-disable-line
  useEffect(() => () => { for (const d of D) { d.m.map?.dispose(); d.m.dispose(); } }, [D]);
  const isi = useRef<Record<string, THREE.Mesh | null>>({}), lalu = useRef(0), T = useRef<Record<string, number>>({});
  useFrame(({ camera }, dt) => {
    const t = performance.now(); if (t - lalu.current > 400) { lalu.current = t; const k = baca(); for (const d of D) T.current[d.n] = keadaanFitur(SAMA[d.n] ?? d.n, k, null).tingkat ?? 0; }
    const c = 1 - Math.exp(-Math.min(dt, 0.05) * 7);
    for (const d of D) { const x = T.current[d.n] ?? 0, utama = !SAMA[d.n], a = !tampil ? 0 : DISOROT.nama === d.n ? 1 : DISOROT.semua ? 0.86 : x && utama ? 1 : 0; d.m.opacity += (a - d.m.opacity) * c; redup.current[d.n] = d.m.opacity; d.m.visible = d.m.opacity > 0.02; const g = isi.current[d.n]; if (g) g.scale.setScalar(Math.max(1, Math.min(d.besar, camera.position.distanceTo(g.position) / 7.5))); if (g && d.rot[0] === 0) g.rotation.y = d.rot[1] + (Math.sin(d.rot[1]) * (camera.position.x - d.p[0]) + Math.cos(d.rot[1]) * (camera.position.z - d.p[2]) < 0 ? Math.PI : 0); d.m.color.lerp(d.cat[utama ? x : 0], c); }
  });
  return <>{D.map((d) => <mesh key={d.n + bhs} name={`papan-${d.n}`} ref={(e) => { isi.current[d.n] = e; }} position={d.p} rotation={[...d.rot, "YXZ"]} material={d.m} renderOrder={4}><planeGeometry args={[d.tinggi * d.rasio, d.tinggi]} onUpdate={(g) => { if (d.rot[0] === 0 && !g.userData.naik) { g.translate(0, d.tinggi / 2, 0); g.userData.naik = true; } }} /></mesh>)}</>;
}
