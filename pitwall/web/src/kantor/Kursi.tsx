/** Kursi putar yang bergerak bersama orangnya. Bahannya diterangi langsung seperti karakter. */
import { useGLTF } from "@react-three/drei";
import { useFrame } from "@react-three/fiber";
import { useMemo, useRef, type RefObject } from "react";
import * as THREE from "three";
import { TIM } from "./bahan";
import type { GerakKursi } from "./otak/gerak";

const A = import.meta.env.BASE_URL;
export function SemuaKursi({ kursi }: { kursi: RefObject<Record<string, GerakKursi>> }) {
  const { scene } = useGLTF(`${A}ruang/garasi.glb`);
  const nama = Object.keys(kursi.current);
  const bagian = useMemo(() => {
    const ms: { geo: THREE.BufferGeometry; bahan: THREE.Material }[] = [];
    const node = scene.getObjectByName("Kursi");
    node?.traverse((o) => {
      if (!(o instanceof THREE.Mesh)) return;
      const n = (o.material as THREE.MeshStandardMaterial).name;
      const W: Record<string, [string, number, number]> = { "G Hitam": ["#1d2024", 0.45, 0.1], "G Kain": ["#2b2f35", 0.95, 0], "G Metal": ["#9aa0a6", 0.34, 0.7] };
      const [w, r, l] = W[n] ?? ["#ffffff", 0.42, 0];
      const bahan = new THREE.MeshStandardMaterial({ color: w, roughness: r, metalness: l, envMapIntensity: 0.8 });
      if (n.startsWith("Aksen")) {
        bahan.onBeforeCompile = (s) => { s.uniforms.warnaCat = TIM.cat; s.fragmentShader = "uniform vec3 warnaCat;\n" + s.fragmentShader.replace("#include <map_fragment>", "diffuseColor.rgb = warnaCat;"); };
        bahan.customProgramCacheKey = () => "kursi-cat";
      }
      ms.push({ geo: o.geometry, bahan });
    });
    return ms;
  }, [scene]);
  const ref = useRef<(THREE.Group | null)[]>([]);
  useFrame(() => nama.forEach((n, i) => { const g = ref.current[i], k = kursi.current[n]; if (g && k) { g.position.set(k.x, 0, k.z); g.rotation.y = k.rot; } }));
  return <>{nama.map((n, i) => <group key={n} ref={(g) => { ref.current[i] = g; }}>{bagian.map((b, j) => <mesh key={j} geometry={b.geo} material={b.bahan} castShadow receiveShadow />)}</group>)}</>;
}
