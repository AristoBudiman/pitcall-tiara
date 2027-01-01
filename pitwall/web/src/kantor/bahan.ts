/** Warna tim bersama dan shader ruangan: lightmap netral + lightmap aksen yang dikalikan warna tim. */
import * as THREE from "three";
import type { Palet } from "../warna/palet";
import { CAHAYA } from "./suasana";

/** Satu objek uniform untuk semua bahan, jadi pergantian tim cukup mengubah nilai di sini. */
export const TIM = { led: { value: new THREE.Color("#d9773f") }, cat: { value: new THREE.Color("#d9773f") }, gelap: { value: new THREE.Color("#5a3320") }, terang: { value: 1 }, denyut: { value: 0 } };
const tuju = { led: new THREE.Color("#d9773f"), cat: new THREE.Color("#d9773f"), gelap: new THREE.Color("#5a3320") };
let pertama = true;
export function arahkanWarna(p: Palet) {
  tuju.led.set(p.led); tuju.cat.set(p.cat); tuju.gelap.set(p.gelap);
  if (pertama) { TIM.led.value.copy(tuju.led); TIM.cat.value.copy(tuju.cat); TIM.gelap.value.copy(tuju.gelap); pertama = false; }
}
/** Dipanggil tiap bingkai: warna bergeser halus sekitar satu detik. */
export function langkahWarna(dt: number) {
  const k = 1 - Math.exp(-dt * 3.2);
  TIM.led.value.lerp(tuju.led, k); TIM.cat.value.lerp(tuju.cat, k); TIM.gelap.value.lerp(tuju.gelap, k);
}

/** Jalan pit berlanjut ke luar maket, lalu jalan dan mobil di atasnya memudar bersama ke latar. */
export const TEPI = { batas: { value: new THREE.Vector3(-3, 5.1, 2.7) } };
/** Memudar menurut letaknya di dunia. Untuk jalan dan dindingnya, piksel yang memudar menampakkan latar halaman, karena tidak ada apa-apa di baliknya. `campur` untuk benda di atas jalan: dicampur biasa dengan yang ada di belakangnya. */
export function pudarTepi(m: THREE.Material, campur = false) {
  const lama = m.onBeforeCompile, kunci = m.customProgramCacheKey();
  if (!campur) m.blending = THREE.NoBlending;
  m.onBeforeCompile = (s, r) => {
    lama.call(m, s, r); s.uniforms.batasTepi = TEPI.batas;
    s.vertexShader = "varying float vTepi;\n" + s.vertexShader.replace("#include <project_vertex>", "#include <project_vertex>\n vTepi = ( modelMatrix * vec4( transformed, 1.0 ) ).z;");
    s.fragmentShader = "uniform vec3 batasTepi; varying float vTepi;\n" + s.fragmentShader.replace("#include <dithering_fragment>", `#include <dithering_fragment>\n { float f = 1.0 - smoothstep( 0.15, batasTepi.z - 0.1, max( batasTepi.x - vTepi, vTepi - batasTepi.y ) ); ${campur ? "gl_FragColor.a *= f;" : "gl_FragColor = vec4( gl_FragColor.rgb * f, f );"} }`);
  };
  m.customProgramCacheKey = () => `${kunci}-tepi${campur}`;
  return m;
}

export const PANTUL = { peta: { value: null as THREE.Texture | null }, matriks: { value: new THREE.Matrix4() }, kuat: { value: 0 } };

const kepala = "uniform vec3 cahayaRuang;\nuniform float cahayaLampu;\nuniform sampler2D lmAksen;\nuniform float kuatAksen;\nuniform vec3 warnaLed;\nuniform float terang;\n";
const kepalaPantul = "uniform sampler2D petaPantul;\nuniform mat4 matriksPantul;\nuniform float kuatPantul;\nvarying vec3 vDunia;\n";

export function bahanRuang(asal: THREE.MeshStandardMaterial, netral: THREE.Texture, aksen: THREE.Texture, rNetral: number, rAksen: number, lingkungan: number) {
  const m = asal.clone();
  const cat = asal.name.startsWith("Aksen Cat"), lantai = /^G (Lantai|Bay)/.test(asal.name);
  m.lightMap = netral;
  m.lightMapIntensity = Math.PI * rNetral * 0.92; // dasar diredupkan supaya garis LED dan layar terasa
  m.envMapIntensity = lingkungan;
  if (m.map) m.map.anisotropy = 8;
  m.onBeforeCompile = (s) => {
    Object.assign(s.uniforms, { cahayaRuang: CAHAYA.ruang, cahayaLampu: CAHAYA.lampu, lmAksen: { value: aksen }, kuatAksen: { value: Math.PI * rAksen * 0.5 }, warnaLed: TIM.led, warnaCat: TIM.cat, terang: TIM.terang, petaPantul: PANTUL.peta, matriksPantul: PANTUL.matriks, kuatPantul: PANTUL.kuat });
    s.fragmentShader = kepala + (cat ? "uniform vec3 warnaCat;\n" : "") + (lantai ? kepalaPantul : "") + s.fragmentShader
      // cahaya realtime hanya untuk karakter; ruangan memakai lightmap
      .replace("#include <lights_fragment_maps>", "#include <lights_fragment_maps>\n#if defined( RE_IndirectDiffuse ) && defined( USE_LIGHTMAP )\n irradiance = ( lightMapIrradiance * cahayaRuang + texture2D( lmAksen, vLightMapUv ).r * kuatAksen * cahayaLampu * mix( vec3( dot( warnaLed, vec3( 0.2126, 0.7152, 0.0722 ) ) ), warnaLed, 0.8 ) ) * terang;\n#endif")
      .replace("#include <lights_fragment_end>", "#include <lights_fragment_end>\n reflectedLight.directDiffuse = vec3( 0.0 );\n reflectedLight.directSpecular *= 0.3;");
    if (cat) s.fragmentShader = s.fragmentShader.replace("#include <map_fragment>", "diffuseColor.rgb = warnaCat;");
    if (lantai) {
      s.vertexShader = "varying vec3 vDunia;\n" + s.vertexShader.replace("#include <worldpos_vertex>", "#include <worldpos_vertex>\n vDunia = ( modelMatrix * vec4( transformed, 1.0 ) ).xyz;");
      s.fragmentShader = s.fragmentShader.replace("#include <opaque_fragment>", `
        if ( kuatPantul > 0.0 && vNormal.y > -2.0 ) {
          vec4 pq = matriksPantul * vec4( vDunia, 1.0 );
          vec2 uvp = pq.xy / pq.w;
          vec3 pantul = textureLod( petaPantul, uvp, 1.2 ).rgb * 0.34 + textureLod( petaPantul, uvp, 2.6 ).rgb * 0.36 + textureLod( petaPantul, uvp, 4.2 ).rgb * 0.30;
          float sudut = 1.0 - clamp( dot( normalize( vViewPosition ), normal ), 0.0, 1.0 );
          outgoingLight += pantul * kuatPantul * ( 0.16 + 0.84 * pow( sudut, 2.2 ) );
        }
        #include <opaque_fragment>`);
    }
  };
  m.customProgramCacheKey = () => `ruang${cat ? "-cat" : ""}${lantai ? "-lantai" : ""}`;
  return m;
}
