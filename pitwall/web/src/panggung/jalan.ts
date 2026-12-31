/** Geometri jalan dalam meter dari bentuk trek yang sama dengan peta, ditambah tempat menyerang yang dihitung dari kelengkungannya. */
import * as THREE from "three";
import { sampel, type Trek } from "../lintasan/bentuk";
import { JALAN } from "../lintasan/skala";

export interface Serang { mulai: number; rem: number; lurus: number }
export interface Garis { s: Float32Array; titik: THREE.Vector3[]; arah: THREE.Vector3[]; panjang: number; tertutup: boolean; versi: number }
export interface Jalan extends Garis { geo: THREE.BufferGeometry; serang: Serang[] }
export const SETENGAH = JALAN / 2;
const RAPAT = 5;   // meter antartitik; dilihat dari dekat, titik peta yang 12 meter tampak bersudut

const ingat = new WeakMap<Trek, Garis>();
/** Garis tengah jalan: titik rapat berjarak sama, arah, dan jarak tempuhnya. Dihitung sekali untuk tiap bentuk trek. */
export function buatGaris(t: Trek): Garis {
  const ada = ingat.get(t); if (ada) return ada;
  const A = t.titik, m = A.length; let l = 0; for (let i = 1; i < m; i++) l += Math.hypot(A[i][0] - A[i - 1][0], A[i][2] - A[i - 1][2]);
  const xz = m > 3 ? sampel(A.map(([x, , z]) => [x, z]), Math.max(m, Math.min(1600, Math.round(l / RAPAT))), t.tertutup) : A.map(([x, , z]) => [x, z] as [number, number]);
  // ketinggian dari titik asalnya, disambung lurus menurut bagian treknya
  const n = xz.length, titik = xz.map(([x, z], i) => { const f = (i / (t.tertutup ? n : Math.max(1, n - 1))) * (t.tertutup ? m : m - 1), a = Math.floor(f), b = t.tertutup ? (a + 1) % m : Math.min(m - 1, a + 1); return new THREE.Vector3(x, A[a % m][1] + (A[b][1] - A[a % m][1]) * (f - a), z); }), at = (i: number) => titik[t.tertutup ? ((i % n) + n) % n : Math.max(0, Math.min(n - 1, i))];
  // ketinggian dihaluskan supaya jalannya tidak bergelombang
  const h = Math.max(3, Math.round(38 / Math.max(1, l / n))), y = titik.map((_, i) => { let q = 0; for (let k = -h; k <= h; k++) q += at(i + k).y; return q / (2 * h + 1); }); titik.forEach((p, i) => { p.y = y[i]; });
  const s = new Float32Array(n + 1); for (let i = 1; i <= n; i++) s[i] = s[i - 1] + (i === n && !t.tertutup ? 0 : at(i).distanceTo(at(i - 1)));
  const arah = titik.map((_, i) => at(i + 1).clone().sub(at(i - 1)).normalize());
  const g = { s, titik, arah, panjang: s[n], tertutup: t.tertutup, versi: t.versi }; ingat.set(t, g); return g;
}

export function buatJalan(t: Trek): Jalan {
  const G = buatGaris(t), { s, titik, arah } = G, n = titik.length, at = (i: number) => titik[t.tertutup ? ((i % n) + n) % n : Math.max(0, Math.min(n - 1, i))];
  const belok = arah.map((_, i) => { const a = arah[((i - 1) % n + n) % n], b = arah[(i + 1) % n], c = a.x * b.z - a.z * b.x; return Math.atan2(c, a.x * b.x + a.z * b.z) / Math.max(1, at(i + 1).distanceTo(at(i - 1))); });
  // profil: tanah, bahu, kerb, aspal. [jarak dari tengah, turun]
  const P: [number, number][] = [[-90, -3.4], [-30, -0.7], [-11, -0.12], [-8.2, 0.02], [-SETENGAH, 0.03], [SETENGAH, 0.03], [8.2, 0.02], [11, -0.12], [30, -0.7], [90, -3.4]];
  const pos: number[] = [], jl: number[] = [], idx: number[] = [], m = t.tertutup ? n + 1 : n;
  for (let i = 0; i < m; i++) {
    const p = at(i), d = arah[i % n], nx = -d.z, nz = d.x, l = Math.hypot(nx, nz) || 1, k = belok[i % n];
    // sisi dalam tikungan tajam dipendekkan supaya tanahnya tidak saling menembus
    const r = Math.abs(k) > 1e-4 ? 1 / Math.abs(k) : 1e9;
    for (const [u, turun] of P) { const dalam = Math.sign(u) === Math.sign(k), w = dalam ? Math.sign(u) * Math.min(Math.abs(u), Math.max(9, r * 0.85)) : u; pos.push(p.x + (nx / l) * w, p.y + turun, p.z + (nz / l) * w); jl.push(s[i], u, Math.abs(k) > 0.004 ? Math.sign(k) : 0); }
    if (i) for (let c = 0; c < P.length - 1; c++) { const o = (i - 1) * P.length + c, q = o + P.length; idx.push(o, o + 1, q, o + 1, q + 1, q); }
  }
  const geo = new THREE.BufferGeometry();
  geo.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3)); geo.setAttribute("jalan", new THREE.Float32BufferAttribute(jl, 3)); geo.setIndex(idx); geo.computeVertexNormals();
  // tempat menyerang: ujung lurusan yang panjangnya paling sedikit 260 m
  const serang: Serang[] = [], lurus = (i: number) => Math.abs(belok[((i % n) + n) % n]) < 0.0032;
  if (t.tertutup) { let a = 0; while (a < n && lurus(a)) a++; for (let i = a; i < a + n;) { if (!lurus(i)) { i++; continue; } let j = i; while (j < i + n && lurus(j)) j++; const l = (s[n] + s[j % n] - s[i % n]) % s[n]; if (l > 260) serang.push({ mulai: s[i % n], rem: s[j % n], lurus: l }); i = j; } }
  return { ...G, geo, serang };
}
/** Jarak tempuh di sepanjang jalan untuk satu titik; `dekat` mempersempit pencarian ke sekitar petak sebelumnya. */
export function proyeksi(j: Garis, x: number, z: number, dekat = -1): { s: number; i: number; samping: number } {
  const n = j.titik.length; let m = Infinity, k = 0;
  const cek = (i: number) => { const q = ((i % n) + n) % n, p = j.titik[q], d = (p.x - x) ** 2 + (p.z - z) ** 2; if (d < m) { m = d; k = q; } };
  if (dekat >= 0) for (let i = dekat - 16; i <= dekat + 30; i++) cek(i);
  if (dekat < 0 || m > 900) for (let i = 0; i < n; i++) cek(i);
  const p = j.titik[k], d = j.arah[k], dx = x - p.x, dz = z - p.z;
  return { s: (((j.s[k] + dx * d.x + dz * d.z) % j.panjang) + j.panjang) % j.panjang, i: k, samping: dx * -d.z + dz * d.x };
}
/** Titik di jalan pada jarak s. */
export function diJalan(j: Garis, s: number, keluar: THREE.Vector3, arah?: THREE.Vector3): THREE.Vector3 {
  const L = j.panjang, q = ((s % L) + L) % L, n = j.titik.length; let a = 0, b = n;
  while (b - a > 1) { const c = (a + b) >> 1; if (j.s[c] <= q) a = c; else b = c; }
  const u = (q - j.s[a]) / Math.max(1e-6, j.s[a + 1] - j.s[a]), c = (a + 1) % n;
  if (arah) arah.copy(j.arah[a]).lerp(j.arah[c], u).normalize();
  return keluar.copy(j.titik[a]).lerp(j.titik[c], u);
}

/** Aspal, garis tepi, kerb, bahu, dan tanah dalam meter. Dipakai spion dan lintasan dari dekat. */
export function bahanJalan() {
  const u = { basah: { value: 0 }, tampak: { value: 1 } }, m = new THREE.MeshStandardMaterial({ roughness: 0.92, metalness: 0, envMapIntensity: 0.55 });
  m.onBeforeCompile = (s) => {
    Object.assign(s.uniforms, u);
    s.vertexShader = "attribute vec3 jalan; varying vec3 vJ;\n" + s.vertexShader.replace("#include <begin_vertex>", "#include <begin_vertex>\n vJ = jalan;");
    s.fragmentShader = "varying vec3 vJ; uniform float basah, tampak; float garis( float a, float b, float x ) { float w = fwidth( x ) + 1e-4; return smoothstep( a - w, a + w, x ) - smoothstep( b - w, b + w, x ); }\n" + s.fragmentShader.replace("#include <map_fragment>", `
      float au = abs( vJ.y ); vec3 c = vec3( 0.072, 0.080, 0.066 );                                      // tanah
      c = mix( c, vec3( 0.150, 0.150, 0.155 ), 1.0 - step( 11.0, au ) );                                 // bahu
      c = mix( c, vec3( 0.094, 0.097, 0.105 ), 1.0 - step( ${SETENGAH.toFixed(1)}, au ) );                // aspal
      c = mix( c, fract( vJ.x / 5.0 ) > 0.5 ? vec3( 0.62 ) : vec3( 0.34, 0.075, 0.06 ), garis( ${SETENGAH.toFixed(1)}, 8.2, au ) * step( 0.5, abs( vJ.z ) ) );   // kerb
      c = mix( c, vec3( 0.66 ), garis( 6.55, 6.80, au ) ); diffuseColor.rgb = c * ( 1.0 - 0.45 * basah ); diffuseColor.a *= tampak * ( tampak < 0.999 || opacity < 1.0 ? 1.0 - smoothstep( 40.0, 86.0, au ) : 1.0 );`)
      .replace("#include <roughnessmap_fragment>", "float roughnessFactor = mix( roughness, 0.3, basah * ( 1.0 - step( 8.2, abs( vJ.y ) ) ) );");
  };
  return { m, u };
}
