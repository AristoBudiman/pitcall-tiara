/** Teks halaman yang juga dipakai di dalam garasi pit wall.
 * Dashboard ini sendiri selalu memakai teks bawaannya; pit wall memasang penerjemahnya lewat pasangPenerjemah. */
interface Penerjemah {
  teks: (kunci: string, bawaan: string) => string;
  pesan: (pesan: unknown) => string;
}
let terjemah: Penerjemah | null = null;

export function pasangPenerjemah(p: Penerjemah | null): void {
  terjemah = p;
}

export function u(kunci: string, bawaan: string): string {
  return terjemah ? terjemah.teks(kunci, bawaan) : bawaan;
}

/** Kalimat radio dari backend; `pesan` hanya ada bila aplikasi dijalankan bersama pit wall. */
export function kalimat(x: { text: string }): string {
  const pesan = (x as { pesan?: unknown }).pesan;
  return terjemah && pesan ? terjemah.pesan(pesan) : x.text;
}
