/** Ukuran jalan dan mobil di lintasan 3D, tanpa three.js supaya bisa diuji di Node.
 *
 *  Dari jauh treknya sebuah maket: jalannya dilebarkan supaya terbaca, dan mobilnya paling lebar 60% dari jalan itu.
 *  Dari dekat semuanya ukuran sebenarnya: jalan 14 meter dengan kerb dan mobil 1,9 meter, sama dengan di spion.
 *  `u` 0 berarti maket, 1 berarti nyata; di antaranya berubah halus lewat perbandingan, jadi mobil tidak pernah lebih lebar dari jalannya. */
export const JALAN = 14, MOBIL = 1.9, BATAS = 0.6;
export interface Skala { /** satuan adegan per meter badan mobil */ aku: number; kawan: number; lain: number; /** lebar jalan dalam satuan adegan */ jalan: number; /** satuan adegan per meter jarak ke tengah jalan */ samping: number }
const campur = (a: number, b: number, u: number) => Math.exp(Math.log(a) + (Math.log(b) - Math.log(a)) * u);
/** skala: satuan adegan per meter trek. pita: lebar jalan maket. */
export function skalaDi(skala: number, pita: number, u: number): Skala {
  const maket = (BATAS * pita) / MOBIL, aku = campur(maket, skala, u), jalan = campur(pita, JALAN * skala, u);
  return { aku, kawan: campur(maket * 0.92, skala, u), lain: campur(maket * 0.84, skala, u), jalan, samping: (jalan / 2 - (aku * MOBIL) / 2) / (JALAN / 2 - MOBIL / 2) };
}
/** Badan mobil seluruhnya di dalam jalan yang tergambar? samping: meter dari tengah jalan. */
export const diDalam = (s: Skala, besar: number, samping: number, longgar = 1e-6) => Math.abs(samping) * s.samping + (besar * MOBIL) / 2 <= s.jalan / 2 + longgar;
