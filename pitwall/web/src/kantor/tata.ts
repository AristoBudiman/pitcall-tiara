/** Kotak layar yang dipakai perender dan kamera. Ditulis oleh Susunan, dibaca tiap bingkai; bukan state React. */
export interface Kotak { x: number; y: number; w: number; h: number }
export const TATA = {
  /** Bagian garasi yang bebas dari data. */
  garasi: { x: 0, y: 0, w: 1, h: 1 } as Kotak,
  /** Garasi tetap digambar sejauh ini ke belakang data supaya tepinya menyatu. */
  luas: { x: 0, y: 0, w: 1, h: 1 } as Kotak,
  lintasan: null as Kotak | null,
  /** Panggung 3D rancangan (jalan atau mobil besar) dan kamera belakangnya. `geser`: titik tengah digeser ke bawah sekian piksel karena atasnya tertutup kalimat. */
  panggung: null as (Kotak & { geser: number; kanan?: number }) | null,
  spion: null as Kotak | null,
  /** Di HP panggung ikut tergulir; gambarnya dipotong pada jendela gulir ini. */
  jendela: null as Kotak | null,
  /** Kolom data; latarnya digambar kanvas. */
  data: null as Kotak | null,
  /** Tirai gelap tempat garasi memudar menjadi permukaan data: tepi kanan (atas dan bawah berbeda) dan tepi bawah, piksel. */
  tirai: null as { x0: number; atas: number; bawah: number; y0: number; y1: number } | null,
  /** Pinggiran garasi yang tertutup teks (piksel): atas, kanan, bawah, kiri. */
  aman: [0, 0, 0, 0] as [number, number, number, number],
};
