/** Sutradara kamera lintasan. Hanya dua pandangan: seluruh balapan, dan pertarungan pemain. Tidak pernah berputar, tidak pernah berganti di tengah duel. */
export interface Babak { t: number; saya: number | null; depan: number | null; belakang: number | null; boleh: boolean }
const MASUK = 1200, LEPAS = 4000, TAHAN = 8000, KEDIP = 1000;   // milidetik; data yang hilang lebih singkat dari KEDIP tidak dianggap duelnya selesai
export class Sutradara {
  mode: "semua" | "duel" = "semua";
  private sejak = -1e9; private mulai: number | null = null; private akhir = -1e9;
  /** Mobil yang dibingkai; kosong berarti seluruh trek. Pemain selalu yang pertama. */
  pilih({ t, saya, depan, belakang, boleh }: Babak): number[] {
    if (t < this.sejak || t < this.akhir) { this.sejak = this.akhir = -1e9; this.mulai = null; }   // jam mundur setelah replay digeser
    const duel = boleh && saya !== null && (depan !== null || belakang !== null);
    if (duel) { this.mulai ??= t; this.akhir = t; } else if (t - this.akhir > KEDIP) this.mulai = null;
    if (this.mode === "semua" ? duel && t - this.mulai! >= MASUK && t - this.sejak >= TAHAN : t - this.akhir >= LEPAS && t - this.sejak >= TAHAN) { this.mode = this.mode === "semua" ? "duel" : "semua"; this.sejak = t; }
    return this.mode === "duel" && saya !== null ? [saya, ...[depan, belakang].filter((x): x is number => x !== null)] : [];
  }
}
