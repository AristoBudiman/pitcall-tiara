/** Seragam tim: satu tekstur topeng per peran (R = warna tim, G = warna peran, B = tulisan putih); warnanya diisi shader. */
import { dengarBahasa } from "../bahasa";
import * as THREE from "three";
import { PERAN, type Peran } from "../tipe";
import { TIM } from "./bahan";

const PX = 640, y = (z: number) => 512 - (z - 0.82) * PX;

function lukisTopeng(c: CanvasRenderingContext2D, peran: Peran) {
  c.fillStyle = "#000"; c.fillRect(0, 0, 2048, 512);
  const isi = (w: string, cx: number, x0: number, x1: number, z0: number, z1: number) => { c.fillStyle = w; c.fillRect(cx + x0 * PX, y(z1), (x1 - x0) * PX, (z1 - z0) * PX); };
  const T = "#f00", P = "#0f0", H = "#00f";
  for (const cx of [512, 1536]) {
    const punggung = cx > 1000;
    // bahu dan lengan berwarna tim dengan potongan miring di dada, garis putih tipis di batasnya
    c.fillStyle = H; c.beginPath(); c.moveTo(cx - 0.8 * PX, y(1.7)); c.lineTo(cx + 0.8 * PX, y(1.7)); c.lineTo(cx + 0.8 * PX, y(1.1)); c.lineTo(cx + 0.27 * PX, y(1.312)); c.lineTo(cx, y(1.246)); c.lineTo(cx - 0.27 * PX, y(1.312)); c.lineTo(cx - 0.8 * PX, y(1.1)); c.fill();
    c.fillStyle = T; c.beginPath(); c.moveTo(cx - 0.8 * PX, y(1.7)); c.lineTo(cx + 0.8 * PX, y(1.7)); c.lineTo(cx + 0.8 * PX, y(1.12)); c.lineTo(cx + 0.27 * PX, y(1.324)); c.lineTo(cx, y(1.258)); c.lineTo(cx - 0.27 * PX, y(1.324)); c.lineTo(cx - 0.8 * PX, y(1.12)); c.fill();
    for (const q of [-1, 1]) isi(P, cx, q * 0.50 - 0.035, q * 0.50 + 0.035, 1.1, 1.7);
    if (!punggung) {
      isi("#000", cx, -0.006, 0.006, 0.8, 1.6);
      isi(P, cx, 0.055, 0.125, 1.176, 1.196);
    } else {
      c.fillStyle = H; c.textAlign = "center"; c.font = '700 60px "Barlow Condensed"';
      c.fillText(PERAN[peran].pendek.toUpperCase(), cx, y(1.135));
      isi(P, cx, -0.09, 0.09, 1.098, 1.112);
    }
  }
}
/** Tulisan punggungnya dilukis ulang di kanvas yang sama saat bahasanya berganti. */
const JADI = new Map<Peran, THREE.CanvasTexture>();
dengarBahasa(() => JADI.forEach((t, p) => { lukisTopeng((t.image as HTMLCanvasElement).getContext("2d")!, p); t.needsUpdate = true; }));
function topeng(peran: Peran) {
  const lama = JADI.get(peran); if (lama) return lama;
  const el = document.createElement("canvas"); el.width = 2048; el.height = 512; lukisTopeng(el.getContext("2d")!, peran);
  const t = new THREE.CanvasTexture(el); JADI.set(peran, t);
  t.flipY = false; t.anisotropy = 8;
  return t;
}

export function bahanSeragam(peran: Peran) {
  const m = new THREE.MeshStandardMaterial({ map: topeng(peran), roughness: 0.84, envMapIntensity: 0.9 });
  const uP = { value: new THREE.Color(PERAN[peran].warna) };
  m.onBeforeCompile = (s) => {
    Object.assign(s.uniforms, { warnaCat: TIM.cat, warnaPeran: uP });
    s.fragmentShader = "uniform vec3 warnaCat; uniform vec3 warnaPeran;\n" + s.fragmentShader.replace("#include <map_fragment>", `
      vec3 tp = texture2D( map, vMapUv ).rgb;
      diffuseColor.rgb = vec3( 0.028, 0.032, 0.039 ) * ( 1.0 - min( 1.0, tp.r + tp.g + tp.b ) ) + warnaCat * tp.r + warnaPeran * tp.g + vec3( 0.86 ) * tp.b;`);
  };
  m.customProgramCacheKey = () => "seragam";
  return m;
}
