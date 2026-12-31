/** Delta sebagai dua mobil utuh yang berpacu: bayangan lap terbaikku diam di jalur atas, mobilku di jalur bawah. Selisih kedua hidungnya adalah deltanya. */
import { tx } from "../bahasa";
import { lapBasah } from "../panggung/arti";
import { pakai } from "../sumber/toko";
import { useSesi, type Buka } from "../susunan/alat/umum";
import { tulisDelta } from "../susunan/serempak";
import { HantuAtas, MobilAtas, PANJANG } from "../gambar/Mobil2D";
import { useKotak } from "./alat";

/** Bagian dari jarak terjauh: peka di sekitar nol, dan melandai supaya mobilnya tidak pernah keluar kotak. */
export const geserDelta = (d: number) => Math.sign(d) * (1 - Math.exp(-Math.abs(d) / 0.45));
export function Delta({ buka }: { buka: Buka }) {
  const [ref, w, h] = useKotak<SVGSVGElement>(), { player: p, session: s } = useSesi(), basah = pakai(lapBasah), sc = (s?.safety_car_status ?? 0) % 3 > 0, d = basah ? null : p?.live_delta_s ?? null;
  if (d === null) return <button type="button" className="b-delta b-delta-kosong" onClick={(e) => buka("analisis", e.currentTarget)} data-sorot="delta">{p?.current_lap_invalid ? tx("delta.batal_ini") : basah ? tx("delta.basah") : tx("delta.belum")}</button>;
  // mobil utuh ditambah ruang geser ke dua arah harus muat di lebar kotaknya
  const f = Math.max(innerWidth >= 1100 && innerHeight >= 800 ? 49 : 41, Math.min(h * 0.36, w * 0.235, 58)), kecil = Math.max(14.5, Math.min(18, h * 0.115)), angka = tulisDelta(d), la = f * Math.max(2.3, angka.length * 0.46), sebaris = w > la + kecil * 7.4, kepala = f * 0.8 + (sebaris ? 0 : kecil * 1.25);   // keterangannya di samping angka, atau di bawahnya bila kotaknya sempit
  const total = PANJANG.depan + PANJANG.belakang, sisa = h - kepala - 14, pj = Math.min(w * 0.46, ((sisa - 6) / 2 / 200) * total), sk = pj / total, maks = Math.min(pj * 0.95, (w - pj) / 2 - 3), garis = w / 2 + pj / 2, x = garis - geserDelta(d) * maks, lebar = 200 * sk, atas = kepala + 10 + lebar / 2, bawah = atas + lebar + 6, baik = d <= 0, arah = sc ? undefined : baik ? "baik" : "buruk", mobil = (y: number) => `translate(${-PANJANG.depan * sk} ${y}) scale(${sk})`, tepi = (y: number) => [y - lebar / 2 - 2, y + lebar / 2 + 2];
  return (
    <button type="button" className="b-delta" onClick={(e) => buka("analisis", e.currentTarget)} data-sorot="delta" aria-label={tx("delta.aria", { s: Math.abs(d), cepat: baik })}>
      <svg ref={ref} width="100%" height="100%" aria-hidden="true">
        {w > 0 && <>
          {/* pita di antara dua hidung: panjangnya deltanya, warnanya artinya */}
          <g className="d-pita" data-arah={arah}><rect x={Math.min(x, garis)} width={Math.max(1, Math.abs(garis - x))} y={tepi(baik ? atas : bawah)[0]} height={lebar + 4} /></g>
          <path d={`M${garis} ${tepi(atas)[0]}V${tepi(bawah)[1]}`} className="d-garis" />
          <g data-pacu="terbaik" transform={`translate(${garis} 0)`}><g transform={mobil(atas)}><HantuAtas warna="#6d7a84" /></g></g>
          <g data-pacu="aku" className="d-aku" style={{ transform: `translateX(${x.toFixed(1)}px)` }}><path d={`M0 ${tepi(bawah)[0]}V${tepi(bawah)[1]}`} className="d-hidung" data-arah={arah} /><g transform={mobil(bawah)}><MobilAtas warna="var(--tim)" /></g></g>
          <text x="0" y={f * 0.8} fontSize={f} className="d-angka" data-ukur="utama" data-arah={arah}>{angka}</text>
          <text x={sebaris ? la : 1} y={sebaris ? f * 0.8 : kepala} fontSize={kecil} className="d-kata" data-batal={p?.current_lap_invalid || undefined}>{p?.current_lap_invalid ? tx("delta.batal") : tx("delta.dari")}</text>
        </>}
      </svg>
    </button>
  );
}
