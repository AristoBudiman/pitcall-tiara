/** Langit senja dan hujan untuk panggung. Awan datang dari cakrawala sesuai kedekatan hujan. */
import * as THREE from "three";

export function buatLangit() {
  const u = { awan: { value: 0 }, waktu: { value: 0 } };
  const m = new THREE.Mesh(new THREE.SphereGeometry(900, 32, 18), new THREE.ShaderMaterial({
    side: THREE.BackSide, depthWrite: false, toneMapped: false, uniforms: u,
    vertexShader: "varying vec3 a; void main() { a = normalize( position ); gl_Position = projectionMatrix * modelViewMatrix * vec4( position, 1.0 ); }",
    fragmentShader: `varying vec3 a; uniform float awan; uniform float waktu;
      float h( vec2 p ) { return fract( sin( dot( p, vec2( 127.1, 311.7 ) ) ) * 43758.5453 ); }
      float n( vec2 p ) { vec2 i = floor( p ), f = fract( p ); f = f * f * ( 3.0 - 2.0 * f ); return mix( mix( h( i ), h( i + vec2( 1, 0 ) ), f.x ), mix( h( i + vec2( 0, 1 ) ), h( i + vec2( 1, 1 ) ), f.x ), f.y ); }
      void main() {
        float y = clamp( a.y, 0.0, 1.0 );
        vec3 c = mix( vec3( 0.86, 0.50, 0.33 ), vec3( 0.36, 0.34, 0.44 ), smoothstep( 0.0, 0.16, y ) ); c = mix( c, vec3( 0.10, 0.14, 0.21 ), smoothstep( 0.10, 0.55, y ) );
        vec2 p = vec2( atan( a.z, a.x ) * 5.0, y * 9.0 - waktu * 0.02 ); float g = n( p ) * 0.6 + n( p * 2.3 ) * 0.4;
        float tinggi = awan * 0.75, isi = smoothstep( tinggi + 0.10, tinggi - 0.12, y + ( g - 0.5 ) * 0.22 ) * step( 0.02, awan );
        c = mix( c, mix( vec3( 0.13, 0.16, 0.20 ), vec3( 0.24, 0.28, 0.33 ), g ), isi * 0.94 );
        gl_FragColor = vec4( c * 0.62, 1.0 );
        #include <colorspace_fragment>
      }`,
  }));
  m.renderOrder = -10; m.frustumCulled = false;
  return { mesh: m, u };
}
/** Garis hujan di dalam kotak yang mengikuti kamera. */
export function buatHujan(n = 900, L = 46) {
  const p = new Float32Array(n * 6), g = new THREE.BufferGeometry();
  for (let i = 0; i < n; i++) { const x = (Math.random() - 0.5) * L, y = Math.random() * 22, z = (Math.random() - 0.5) * L; p.set([x, y, z, x + 0.05, y + 0.75, z], i * 6); }
  g.setAttribute("position", new THREE.BufferAttribute(p, 3));
  const u = { waktu: { value: 0 } }, b = new THREE.ShaderMaterial({ transparent: true, depthWrite: false, uniforms: u, vertexShader: "uniform float waktu; varying float v; void main() { vec3 q = position; float d = mod( waktu * 19.0 + q.x * 7.0, 22.0 ); q.y = mod( q.y - d, 22.0 ) - 4.0; v = 1.0; gl_Position = projectionMatrix * modelViewMatrix * vec4( q, 1.0 ); }", fragmentShader: "varying float v; void main() { gl_FragColor = vec4( 0.72, 0.82, 0.92, 0.34 * v ); }" });
  const m = new THREE.LineSegments(g, b); m.frustumCulled = false; m.visible = false;
  return { mesh: m, u };
}
/** 0 sampai 1: seberapa dekat hujan. 1 berarti sudah turun. */
export function dekatHujan(h: { tingkat: string; menit: { v: number } | null; persen: { v: number } | null } | null | undefined): number {
  if (!h) return 0;
  if (h.tingkat === "hujan") return 1;
  return h.menit ? Math.max(0.12, Math.min(0.85, 1 - h.menit.v / 18)) : (h.persen?.v ?? 0) >= 25 ? 0.1 : 0;
}
