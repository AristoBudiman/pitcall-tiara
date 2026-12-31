/** Lima mobil terdekat berurutan di satu jalur, dilihat dari atas. Jarak antarmobil mengikuti gap sebenarnya, jadi rombongan yang rapat tampak rapat. */
import { tx } from "../bahasa";
import { useSesi, type Buka } from "../susunan/alat/umum";
import { pakai } from "../sumber/toko";
import { bedaLap, useSekitar } from "../susunan/lintas";
import { jarak, tulisSelisih } from "../susunan/serempak";
import { MobilAtas } from "../gambar/Mobil2D";
import { catTim, mampat, teksTim, useKotak } from "./alat";

export function Jalur({ buka }: { buka: Buka }) {
  const [ref, w, h] = useKotak<SVGSVGElement>(), { cars } = useSesi(), J = pakai(jarak), beda = pakai(bedaLap), sd = useSekitar("depan"), sb = useSekitar("belakang"), i = cars.findIndex((c) => c.is_player), n = cars.length, saya = cars[i];
  // lima mobil menurut klasemen; yang akan disusul atau menyusul satu lap disisipkan di tempatnya di lintasan, menggantikan yang paling jauh
  const sisip = [sd?.lap ? sd : null, sb?.lap ? sb : null], muat = 5 - sisip.filter(Boolean).length, m = Math.max(0, Math.min(n - muat, i - (sisip[0] ? 1 : 2))), dasar = i < 0 ? [] : cars.slice(m, m + muat).filter((c) => !sisip.some((x) => x?.c.car_index === c.car_index)), q = dasar.findIndex((c) => c.is_player), isi = q < 0 ? dasar : [...dasar.slice(0, q), ...(sisip[0] ? [sisip[0].c] : []), dasar[q], ...(sisip[1] ? [sisip[1].c] : []), ...dasar.slice(q + 1)];
  const keAku = (c: (typeof cars)[number]) => (c.is_player ? 0 : c.car_index === sd?.c.car_index && sd.lap ? -(sd.ms ?? 0) : c.car_index === sb?.c.car_index && sb.lap ? sb.ms ?? 0 : J.get(c.car_index)?.aku ?? 0);
  const pj = Math.min(58, h * 0.118), sk = pj / 540, celah = isi.slice(1).map((c, j) => mampat(Math.max(0.05, (keAku(c) - keAku(isi[j])) / 1000))), total = celah.reduce((a, b) => a + b, 0) || 1, bebas = Math.max(0, h - 30 - pj * isi.length), k = Math.min(34, bebas / total), jx = w - 30;
  let y = 15 + pj / 2 + Math.max(0, (bebas - total * k) / 2);
  const Y = isi.map((_, j) => { if (j) y += pj + celah[j - 1] * k; return y; });
  return (
    <button type="button" className="b-jalur" onClick={(e) => buka("klasemen", e.currentTarget)} aria-label={tx("jalur_posisi.aria", { p: saya?.position, isi: isi.map((c) => `${c.position} ${c.driver_short}`).join(", ") })}>
      <svg ref={ref} width="100%" height="100%" aria-hidden="true">
        <defs><linearGradient id="jalur" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#2a323a" stopOpacity="0" /><stop offset=".16" stopColor="#2a323a" stopOpacity=".92" /><stop offset=".84" stopColor="#2a323a" stopOpacity=".92" /><stop offset="1" stopColor="#2a323a" stopOpacity="0" /></linearGradient></defs>
        {h > 0 && <><rect x={jx - 21} width="42" height={h} fill="url(#jalur)" />
          {isi.map((c, j) => { const aku = c.is_player, lap = beda.get(c.car_index) ?? 0; return (
            <g key={c.car_index} style={{ transform: `translateY(${Y[j].toFixed(1)}px)` }} className="u-mobil" data-lap={lap || undefined} opacity={c.pit_status ? 0.5 : 1}>
              {!!lap && <rect x={jx - 17} y={-pj / 2 - 4} width="34" height={pj + 8} rx="5" className="u-lap" />}
              <g transform={`translate(${jx} 0) rotate(-90) scale(${sk.toFixed(4)}) translate(-15 0)`}><MobilAtas warna={aku ? "var(--tim)" : catTim(c.team_color)} redup={!aku} /></g>
              {aku ? <text x={jx - 32} y={pj * 0.28} textAnchor="end" className="u-aku" data-ukur="utama">P{c.position}</text>
                : <text x={jx - 32} y="6" textAnchor="end" className="u-teks"><tspan className="u-no">{c.position}</tspan>{"  "}<tspan fill={teksTim(c.team_color)}>{c.driver_short}</tspan>{"  "}{!!lap && <tspan className="u-tanda">{tx("umum.beda_lap", { n: lap })}{"  "}</tspan>}<tspan className="u-beda">{c.pit_status ? tx("keadaan.di_pit") : tulisSelisih(keAku(c))}</tspan></text>}
            </g>); })}</>}
      </svg>
    </button>
  );
}
