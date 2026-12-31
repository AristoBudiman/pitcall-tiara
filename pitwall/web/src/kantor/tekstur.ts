import { useTexture } from "@react-three/drei";
import { useMemo } from "react";
import type * as THREE from "three";

/** Seperti useTexture berbentuk objek, tetapi hasilnya tetap sama selama teksturnya sama.
 *  Tanpa ini setiap gambar ulang membuat ulang seluruh karakter dan ruangan. */
export function useTeks<K extends string>(peta: Record<K, string>): Record<K, THREE.Texture> {
  const k = Object.keys(peta) as K[], t = useTexture(k.map((x) => peta[x]));
  // eslint-disable-next-line react-hooks/exhaustive-deps
  return useMemo(() => Object.fromEntries(k.map((x, i) => [x, t[i]])) as Record<K, THREE.Texture>, t);
}
