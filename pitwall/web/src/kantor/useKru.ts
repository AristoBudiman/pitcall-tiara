/** Menyambungkan otak kru ke data: suasana, rapat, radio, dan perayaan. */
import { tp } from "../bahasa";
import { useEffect, useRef, type RefObject } from "react";
import { radioMulai } from "../sumber/mulai";
import { baca, dengar, isikan, type Radio, type Rapat } from "../sumber/toko";
import type { DataGarasi } from "../tipe";
import type { Ukuran } from "./otak/gerak";
import { Kru, type Suasana } from "./otak/kru";

export function useKru(data: { d: DataGarasi; u: Ukuran } | null, paksaSantai: boolean): RefObject<Kru | null> {
  const kru = useRef<Kru | null>(null);
  Kru.tulis = tp;
  if (data && !kru.current) kru.current = new Kru(data.d, data.u, 1 + Math.floor(Math.random() * 99991), baca().langsung?.connected ? "siaga" : "santai");
  const paksa = useRef(paksaSantai);
  paksa.current = paksaSantai;
  useEffect(() => {
    if (!data) return;
    const k = kru.current!;
    let rapat = "", tiba = 0, radio = baca().radio[0]?.id ?? "", posisi = 0;
    const mulai = (r: Rapat) => k.mulaiRapat({ id: r.id, judul: r.judul, baris: r.baris, radio: r.radio });
    const lihat = () => {
      const s = baca(), hidup = !!s.langsung?.connected && s.langsung.session.session_uid !== "0", selesai = (s.langsung?.final_classification?.length ?? 0) > 0;
      const suasana: Suasana = paksa.current || !hidup || selesai ? "santai" : s.hitungan?.suasana === "kerja" || s.rapat ? "kerja" : "siaga";
      k.aturSuasana(suasana);
      if (s.rapat && s.rapat.id !== rapat) { rapat = s.rapat.id; tiba = performance.now(); mulai(s.rapat); }
      const x: Radio | undefined = s.radio[0];
      if (x && x.id !== radio) { radio = x.id; if (x.asal !== "rapat") k.radio(x.teks); }
      const p = s.langsung?.player.position ?? 0;
      if (selesai && posisi && posisi <= 5) { k.rayakan(); posisi = 0; } else if (hidup && !selesai) posisi = p;
    };
    k.saatRadio = radioMulai;
    k.saatUsai = (n) => {
      // rapat yang datang saat rapat lain berjalan dimulai sekarang, kecuali sudah basi
      const r = baca().rapat;
      if (r && r.id !== n.id && performance.now() - tiba < 20000 && mulai(r)) return;
      isikan({ rapat: null });
    };
    lihat();
    return dengar(lihat);
  }, [data, paksaSantai]);
  return kru;
}
