/** Rel fitur: lima kru dengan wajahnya, dan semua fitur mereka sebagai kata. Yang tenang ditulis ringan; yang perlu perhatian membesar dan menggeser yang lain. */
import { td, tx, useBahasa } from "../bahasa";
import { memo, useEffect, useRef, type RefObject } from "react";
import { DAFTAR } from "../panel/daftar";
import { pakai } from "../sumber/toko";
import { css, type Buka } from "../susunan/alat/umum";
import { PERAN, type Peran } from "../tipe";
import { Gambar } from "./gambar";
import { keadaanFitur, samaFitur, useJumlahLap } from "./arti";

/** Nama pendek supaya terbaca di rel; judul lengkapnya ada di panel. */
export const namaRel = (id: string) => td("fitur", id, "rel");
export const KELOMPOK: [Peran, string[]][] = [["engineer", ["gap", "mengemudi", "kejadian", "radio", "pengaturan"]], ["strategi", ["strategi", "klasemen", "lintasan"]], ["ban", ["ban", "mobil"]], ["cuaca", ["cuaca"]], ["performa", ["energi", "pelatih", "analisis"]]];

/** Bagian lebar rel tiap kru, menurut panjang tulisannya. */
const BERAT: Record<Peran, number> = { engineer: 5.2, strategi: 2.9, ban: 2.5, cuaca: 1.5, performa: 2.9 };
const Kata = memo(function Kata({ id, aktif, lap, buka }: { id: string; aktif: boolean; lap: number | null; buka: Buka }) {
  useBahasa(); const k = pakai((x) => keadaanFitur(id, x, lap), samaFitur);
  return <button type="button" className="kata" data-id={id} data-t={k.tingkat ?? "x"} aria-pressed={aktif} aria-label={tx("rel.aria", { judul: DAFTAR[id].judul, teks: k.teks, t: k.tingkat })} title={DAFTAR[id].tombol ? tx("rel.tombol", { n: DAFTAR[id].tombol }) : undefined} onClick={(e) => buka(id, e.currentTarget)}>{!!k.tingkat && <Gambar id={id} />}<b>{namaRel(id)}</b> <span>{k.teks}</span></button>;
});
/** Saat banyak yang perlu perhatian, tulisannya dirapatkan bertahap sampai semuanya muat. Dihitung sebelum layar digambar, jadi tidak berkedip. */
function useMuat(ref: RefObject<HTMLElement | null>) {
  useEffect(() => {
    let id = 0, lalu = "", waktu = -1e9;
    const f = (t: number) => {
      id = requestAnimationFrame(f); const e = ref.current; if (!e || t - waktu < 200) return; waktu = t;
      const kunci = `${e.clientWidth}|${e.clientHeight}|${e.textContent}|${getComputedStyle(e).fontSize}`; if (kunci === lalu) return; lalu = kunci;
      const P = [...e.querySelectorAll("p")], geser = innerWidth < 760;
      for (let n = 0; n < 5; n++) { e.dataset.rapat = String(n); if (P.every((p) => p.offsetHeight <= e.clientHeight - 4) && (geser || e.scrollWidth <= e.clientWidth + 1)) break; }
    };
    id = requestAnimationFrame(f); return () => cancelAnimationFrame(id);
  }, [ref]);
}
export function Rel({ buka, lihat, semua, terbuka, bicara }: { buka: Buka; lihat: (p: Peran) => void; semua: () => void; terbuka: string[]; bicara: Peran | null }) {
  const lap = useJumlahLap(), akar = useRef<HTMLElement>(null); useMuat(akar);
  return (
    <nav className="rel" ref={akar} aria-label={tx("rel.nama")}>
      {KELOMPOK.map(([p, isi]) => (
        <section key={p} style={css({ "--peran": PERAN[p].warna, "--n": BERAT[p] })} data-bicara={bicara === p || undefined}>
          <button type="button" className="rel-wajah" onClick={() => lihat(p)} title={PERAN[p].nama} aria-label={tx("rel.lihat", { nama: PERAN[p].nama })}><img src={`${import.meta.env.BASE_URL}wajah/${p}.webp`} alt="" width="72" height="72" /></button>
          <p>{isi.map((id) => <Kata key={id} id={id} aktif={terbuka.includes(id)} lap={lap} buka={buka} />)}</p>
        </section>
      ))}
      <button type="button" className="rel-semua" onClick={semua}>{tx("semua.judul")}</button>
    </nav>
  );
}
