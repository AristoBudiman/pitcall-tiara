/** Ruangan statis dari Blender: lightmap netral + aksen tim, monitor berisi data, LED, dan langit senja. */
import { dengarBahasa } from "../bahasa";
import { useGLTF } from "@react-three/drei";
import { useFrame, useThree } from "@react-three/fiber";
import { memo, useEffect, useMemo } from "react";
import * as THREE from "three";
import { baca } from "../sumber/toko";
import { jarak } from "../susunan/serempak";
import type { DataGarasi } from "../tipe";
import { bahanRuang, langkahWarna, pudarTepi, TIM } from "./bahan";
import { teksturLangit } from "./langit";
import { langkahSuasana, useSuasana } from "./suasana";
import { useTeks } from "./tekstur";
import { lukis, UKURAN_LAYAR } from "./layar";

const A = import.meta.env.BASE_URL;
type Bagian = "Garasi" | "Istirahat" | "Luar";
interface Kanvas { konten: string; c: CanvasRenderingContext2D; tex: THREE.CanvasTexture; w: number; h: number; lalu: number; zaman?: unknown }

export const Ruang = memo(function Ruang({ data, ringan }: { data: DataGarasi; ringan: boolean }) {
  const { scene } = useGLTF(`${A}ruang/garasi.glb`);
  const hp = ringan ? "-hp" : "";
  const tex = useTeks({
    Garasi: `${A}ruang/garasi-garasi${hp}.webp`, Istirahat: `${A}ruang/garasi-istirahat${hp}.webp`, Luar: `${A}ruang/garasi-luar.webp`,
    GarasiA: `${A}ruang/garasi-garasi-aksen.webp`, IstirahatA: `${A}ruang/garasi-istirahat-aksen.webp`, LuarA: `${A}ruang/garasi-luar-aksen.webp`,
  });
  const maks = useThree((s) => s.gl.capabilities.getMaxAnisotropy());

  const { akar, kanvas } = useMemo(() => {
    for (const t of Object.values(tex)) { t.flipY = false; t.channel = 1; t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 4; t.needsUpdate = true; }
    const akar = scene.clone(true), kanvas: Kanvas[] = [], jadi = new Map<string, THREE.Material>();
    akar.traverse((o) => {
      if (!(o instanceof THREE.Mesh)) return;
      const nama = [o.name, o.parent?.name ?? ""].join(" ");
      const layar = /Layar_([a-z0-9_]+?)_\d+/.exec(nama);
      if (layar) {
        const [w, h] = UKURAN_LAYAR[layar[1]] ?? [512, 280];
        const el = document.createElement("canvas");
        el.width = w; el.height = h;
        const t = new THREE.CanvasTexture(el);
        t.colorSpace = THREE.SRGBColorSpace; t.flipY = false; t.anisotropy = maks;
        o.material = new THREE.MeshBasicMaterial({ map: t, toneMapped: false });
        kanvas.push({ konten: layar[1], c: el.getContext("2d")!, tex: t, w, h, lalu: -99 });
        return;
      }
      if (/^Kursi/.test(o.name) || /Kursi/.test(o.parent?.name ?? "")) { o.visible = false; return; }
      if (/LED/.test(nama)) {
        const m = new THREE.MeshBasicMaterial({ toneMapped: false });
        m.onBeforeCompile = (s) => { s.uniforms.warnaLed = TIM.led; s.fragmentShader = "uniform vec3 warnaLed;\n" + s.fragmentShader.replace("#include <map_fragment>", "diffuseColor.rgb = mix( warnaLed, vec3( 1.0 ), 0.1 );"); };
        o.material = pudarTepi(m);
        return;
      }
      if (/Lampu_/.test(nama)) { o.material = new THREE.MeshBasicMaterial({ color: (o.material as THREE.MeshStandardMaterial).name.startsWith("Opal") ? "#ffe2b4" : "#fff4e2", toneMapped: false }); return; }
      if (/Kaca_/.test(nama)) { o.material = new THREE.MeshStandardMaterial({ color: "#ffffff", roughness: 0.05, transparent: true, opacity: 0.06, envMapIntensity: 1.2, depthWrite: false }); return; }
      const bagian: Bagian = /Istirahat/.test(nama) ? "Istirahat" : /Luar/.test(nama) ? "Luar" : "Garasi";
      const asal = o.material as THREE.MeshStandardMaterial, kunci = bagian + asal.name;
      if (!jadi.has(kunci)) { const m = bahanRuang(asal, tex[bagian], tex[`${bagian}A`], data.lightmap[bagian], data.aksen[bagian], bagian === "Istirahat" ? 0.35 : 0.5); jadi.set(kunci, bagian === "Luar" ? pudarTepi(m) : m); }
      o.material = jadi.get(kunci)!;
      o.receiveShadow = false;
    });
    return { akar, kanvas };
  }, [scene, tex, data, maks]);
  useEffect(() => () => kanvas.forEach((k) => k.tex.dispose()), [kanvas]);
  useEffect(() => { const w = window as unknown as { __pitwall?: object }; w.__pitwall = Object.assign(w.__pitwall ?? {}, { monitor: kanvas }); }, [kanvas]);

  useEffect(() => dengarBahasa(() => { for (const v of kanvas) v.lalu = -99; }), [kanvas]);
  const giliran = useMemo(() => ({ i: 0 }), []);
  useFrame(({ clock }, dt) => {
    langkahWarna(dt); langkahSuasana(dt);
    // paling banyak dua monitor digambar ulang per bingkai supaya bebannya rata
    const t = clock.elapsedTime, k = baca(), zaman = jarak(k);
    let lukisan = 0;
    const gambar = (v: Kanvas) => { lukis(v.konten, v.c, v.w, v.h, k, t); v.tex.needsUpdate = true; v.lalu = t; v.zaman = zaman; lukisan++; };
    // angka yang juga tertulis di layar balapan didahulukan begitu berganti, supaya monitornya tidak tertinggal
    for (const v of kanvas) if (lukisan < 2 && v.lalu >= 0 && v.zaman !== zaman && /^(gap|klasemen|ban|energi|strategi|cuaca2)$/.test(v.konten)) gambar(v);
    for (let n = 0; n < kanvas.length; n++) {
      const v = kanvas[giliran.i = (giliran.i + 1) % kanvas.length];
      // yang belum pernah digambar atau sudah lama tertunda tidak ikut antre
      if (lukisan >= 2 && v.lalu >= 0 && t - v.lalu < 1.5) continue;
      if (t - v.lalu < (/^(kecepatan|sim)/.test(v.konten) ? 0.09 : 0.45)) continue;
      gambar(v);
    }
  });
  const l = data.benda.langit, suasana = useSuasana();
  return (
    <>
      <primitive object={akar} />
      <mesh position={l.p} rotation-x={0}><planeGeometry args={[l.w, l.h]} /><meshBasicMaterial map={teksturLangit(suasana)} toneMapped={false} /></mesh>
    </>
  );
});
