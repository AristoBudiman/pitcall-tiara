/** Bidang tak terlihat di depan monitor, meja, dan mobil supaya bisa diklik langsung di adegan. */
import type { ThreeEvent } from "@react-three/fiber";
import { useFrame } from "@react-three/fiber";
import { useMemo, useRef, useState } from "react";
import * as THREE from "three";
import type { DataGarasi } from "../tipe";
import { TIM } from "./bahan";
import { DISOROT } from "./Nama";

export function Titik({ data, buka, nama }: { data: DataGarasi; buka: (t: string) => void; nama: (t: string) => string }) {
  const [di, setDi] = useState<string | null>(null), bingkai = useRef<THREE.LineSegments>(null);
  const kotak = useMemo(() => new THREE.EdgesGeometry(new THREE.BoxGeometry(1, 1, 1)), []);
  useFrame(() => {
    const b = bingkai.current, n = DISOROT.nama, t = n ? data.tempat[n] : null;
    if (!b) return;
    b.visible = !!t;
    if (!t || !n) return;
    const mobil = n === "mobil", datar = n === "lintasan";
    b.position.set(t.p[0] + (mobil ? 0 : t.n[0] * 0.04), mobil ? 0.55 : t.p[1], t.p[2] + (mobil ? 0 : t.n[2] * 0.04));
    b.rotation.y = mobil || datar ? 0 : Math.atan2(t.n[0], t.n[2]);
    b.scale.set(mobil ? 5.5 : t.w + 0.05, mobil ? 1.15 : datar ? 0.16 : t.h + 0.05, mobil ? 2.05 : datar ? 1.02 : n === "rakban" ? 0.8 : 0.02);
    (b.material as THREE.LineBasicMaterial).color.copy(TIM.led.value).lerp(new THREE.Color("#ffffff"), 0.45);
  });
  const atas = (n: string | null) => { setDi(n); DISOROT.nama = n; const e = document.querySelector<HTMLElement>(".lapis-garasi"); if (e) { e.style.cursor = n ? "pointer" : ""; e.title = n ? nama(n) : ""; } };
  return <><lineSegments ref={bingkai} geometry={kotak} visible={false} renderOrder={5}><lineBasicMaterial toneMapped={false} depthTest={false} transparent opacity={0.95} /></lineSegments>{Object.entries(data.tempat).map(([n, t]) => {
    const datar = n === "lintasan", mobil = n === "mobil", rak = n === "rakban", W = mobil ? 5.4 : t.w, H = mobil ? 1 : t.h, D = mobil ? 1.9 : datar ? 0.95 : rak ? 0.8 : 0.05;
    return (
      <mesh key={n} position={mobil ? [t.p[0], 0.5, t.p[2]] : [t.p[0] + t.n[0] * 0.03, t.p[1], t.p[2] + t.n[2] * 0.03]} rotation-y={mobil || datar ? 0 : Math.atan2(t.n[0], t.n[2])}
        onClick={(e: ThreeEvent<MouseEvent>) => { if (e.delta > 5) return; e.stopPropagation(); buka(n); }} onPointerOver={(e) => { e.stopPropagation(); atas(n); }} onPointerOut={() => atas(null)}>
        <boxGeometry args={[W, datar ? 0.2 : H, D]} /><meshBasicMaterial transparent opacity={di === n && !mobil && !datar ? 0.1 : 0} depthWrite={false} side={THREE.DoubleSide} toneMapped={false} />
      </mesh>);
  })}</>;
}
