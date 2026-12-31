/** Logo tercat di dinding belakang, di atas deretan monitor. Satu bidang tipis dengan bahan sendiri, jadi ruangannya tidak perlu dipanggang ulang. */
import { useEffect, useMemo } from "react";
import * as THREE from "three";
import { JALUR_PIT, LINTASAN, TEPI } from "../gambar/Logo";
import { TIM } from "./bahan";

const T = 0.3, PX = 256, SELA = 0.34;
export function LogoDinding() {
  const { m, rasio } = useMemo(() => {
    const el = document.createElement("canvas"), c = el.getContext("2d")!, sk = PX / TEPI[3], f = `700 ${PX * 0.98}px "Barlow Condensed"`; c.font = f;
    const x0 = TEPI[2] * sk + PX * SELA * 0.5; el.width = Math.ceil(x0 + c.measureText("PitCall").width + 8); el.height = PX;
    // merah: bagian yang memakai warna tim. alfa: bentuknya
    c.fillStyle = "#000"; c.font = f; c.textBaseline = "alphabetic"; c.fillText("PitCall", x0, PX * 0.86);
    c.scale(sk, sk); c.translate(-TEPI[0], -TEPI[1]); c.lineWidth = 16; c.strokeStyle = "#000"; c.stroke(new Path2D(LINTASAN)); c.strokeStyle = "#f00"; c.stroke(new Path2D(JALUR_PIT));
    const x = new THREE.CanvasTexture(el); x.anisotropy = 8;
    const m = new THREE.MeshBasicMaterial({ map: x, transparent: true, depthWrite: false, toneMapped: false, polygonOffset: true, polygonOffsetFactor: -2 });
    m.onBeforeCompile = (s) => { s.uniforms.warnaTim = TIM.cat; s.uniforms.terang = TIM.terang; s.fragmentShader = "uniform vec3 warnaTim; uniform float terang;\n" + s.fragmentShader.replace("#include <map_fragment>", "vec4 t = texture2D( map, vMapUv ); diffuseColor = vec4( mix( vec3( 0.026, 0.031, 0.038 ), warnaTim * min( 0.82, 0.24 / dot( warnaTim, vec3( 0.2126, 0.7152, 0.0722 ) ) ) * terang, t.r ), t.a * 0.94 );"); };
    return { m, rasio: el.width / PX };
  }, []);
  useEffect(() => () => { m.map?.dispose(); m.dispose(); }, [m]);
  return <mesh name="logo-dinding" position={[0.98, 2.1, -2.985]} material={m}><planeGeometry args={[T * rasio, T]} /></mesh>;
}
