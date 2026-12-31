/** Duel di jalan bertingkat: yang di depan lebih tinggi. Lerengnya selebar gap sebenarnya, dan angkanya duduk di lereng itu. */
import { tx } from "../bahasa";
import { baca, dangkal, pakai } from "../sumber/toko";
import { useSekitar } from "../susunan/lintas";
import { tulisGap } from "../susunan/serempak";
import { useSesi, warnaKompon, type Buka } from "../susunan/alat/umum";
import { MobilSamping, PANJANG } from "../gambar/Mobil2D";
import { catTim, mampat, teksTim, useKotak } from "./alat";
import { CincinBan, umurPakai } from "./CincinBan";

export function Jalan({ buka }: { buka: Buka }) {
  const [ref, w, h] = useKotak<SVGSVGElement>(), { player: p, session: s, cars } = useSesi(), g = pakai((k) => ({ td: k.hitungan?.gap.depan?.tren?.v ?? 0, tb: k.hitungan?.gap.belakang?.tren?.v ?? 0, sisa: k.hitungan?.ban?.sisa?.v ?? null }), dangkal), sd = useSekitar("depan"), sb = useSekitar("belakang"), ms = { d: sd?.ms ?? null, b: sb?.ms ?? null }, biru = pakai((k) => !!k.hitungan?.lintas?.biru);
  const i = cars.findIndex((c) => c.is_player), saya = cars[i], D = sd?.c, B = sb?.c, sc = (s?.safety_car_status ?? 0) % 3 > 0, drs = !sc && (s?.weather ?? 0) < 3 && (!s?.total_laps || (p?.lap_num ?? 0) > 1);
  const pj = Math.min(150, w * 0.18, h * 1.18), sk = pj / (PANJANG.depan + PANJANG.belakang), pr = PANJANG.belakang * sk, hd = PANJANG.depan * sk, kaki = 11, tk = Math.max(16, (h - pj * 0.22 - Math.max(21, Math.min(30, h * 0.215)) * 1.02 - 21) / 2), y0 = h - 12, yA = y0 - (B || !D ? tk : 0) - (B && !D ? tk * 0.5 : 0), yD = yA - tk, yB = y0;
  const huruf = Math.max(21, Math.min(30, h * 0.215)), kecil = Math.max(14.5, Math.min(18, h * 0.13)), r = Math.max(15.5, huruf * 0.68), x0 = D && B ? w * 0.5 : D ? w * 0.3 : w * 0.66;
  const det = Math.max(18, (w / 2 - pj * 1.5 - 12) / 2.4), muatD = w - x0 - hd - kaki * 2 - pj - 8, muatB = x0 - pr - kaki * 2 - pj - 8, lebar = (m: number, maks: number) => Math.min(Math.max(26, maks), Math.max(26, mampat(m / 1000) * det)), gd = ms.d && D ? lebar(ms.d, muatD) : 0, gb = ms.b && B ? lebar(ms.b, muatB) : 0;
  const xd = x0 + hd + kaki + gd + kaki + pr, xb = x0 - pr - kaki - gb - kaki - hd, lereng = (a: number, b: number, ya: number, yb: number) => `L${a.toFixed(1)} ${ya}C${(a + (b - a) * 0.3).toFixed(1)} ${ya} ${(b - (b - a) * 0.3).toFixed(1)} ${yb} ${b.toFixed(1)} ${yb}`;
  const jalan = `M0 ${B ? yB : yA}` + (B ? lereng(xb + hd + kaki, x0 - pr - kaki, yB, yA) : "") + (D ? lereng(x0 + hd + kaki, xd - pr - kaki, yA, yD) : "") + `L${w} ${D ? yD : yA}`;
  const besar = Math.max(27, Math.min(40, h * 0.3)), sebut = (t: number) => (Math.abs(t) < 0.05 ? tx("jalan.tetap") : tx("jalan.tren", { dekat: t < 0, s: Math.abs(t) }));
  const orang = (c: (typeof cars)[number], x: number, y: number, aku: boolean, lap = 0) => { const sisa = aku ? g.sisa : (() => { const u = umurPakai(baca().langsung, c.tyre_compound_name); return u === null ? null : Math.max(0, u - c.tyre_age_laps); })(), n = aku ? c.driver_short ?? tx("umum.kamu") : c.driver_short ?? "", ty = y - 118 * sk - 9; return (
    <g key={c.car_index} style={{ transform: `translate(${x.toFixed(1)}px, 0)` }} className="j-mobil" data-lap={lap || undefined}>
      <g transform={`translate(0 ${y}) scale(${sk.toFixed(4)})`}><MobilSamping warna={aku ? "var(--tim)" : catTim(c.team_color)} kompon={warnaKompon(c.tyre_compound_name)} /></g>
      <text x={-pr + r * 2 + 8} y={ty} className="j-nama" fontSize={huruf} fill={aku ? "var(--tim)" : teksTim(c.team_color)}>{n}</text><CincinBan x={-pr + r} y={ty - huruf * 0.34} r={r} kompon={c.tyre_compound_name} umur={c.tyre_age_laps} sisa={sisa} />
      {!!lap && <g transform={`translate(${(-pr + r * 2 + 16 + huruf * 0.56 * n.length).toFixed(1)} ${(ty - huruf * 0.8).toFixed(1)})`} className="tanda-lap"><rect width={huruf * 2.9} height={huruf * 0.94} rx="3" /><text x={huruf * 1.45} y={huruf * 0.72} textAnchor="middle" fontSize={huruf * 0.68}>{tx("umum.beda_lap", { n: lap })}</text></g>}
    </g>); };
  const angka = (m: number, a: number, b: number, ya: number, yb: number, t: number, id: string, lap: number, n = 1) => { const x = (a + b) / 2, y = (ya + yb) / 2, muat = b - a > besar * 1.75, dekat = !sc && !lap && m <= 1000; return (
    <g className="j-gap" data-dekat={dekat || undefined}>
      <text x={muat ? x + besar * 0.85 : b + besar * 0.95} y={Math.min(h - 3, muat ? Math.max(ya, yb) - 2 : y + besar * 0.75)} className="j-kecil" fontSize={kecil}>{dekat && drs ? <tspan className="j-drs">{tx("bukti.drs")} </tspan> : null}{lap < 0 ? tx("jalan.lap_depan", { n }) : lap > 0 ? tx("jalan.lap_belakang", { biru }) : sebut(t)}</text>
      <text x={muat ? x : b - 2} y={muat ? y + besar * 0.35 : Math.min(h - 4, Math.max(ya, yb) + besar * 0.42 + (id === "gap-depan" && B ? 4 : 0))} textAnchor="middle" className="j-detik" fontSize={besar} data-ukur="penting" data-sorot={id} data-gap={id}>{tulisGap(m)}</text>
    </g>); };
  return (
    <button type="button" className="b-jalan" onClick={(e) => buka("gap", e.currentTarget)} aria-label={tx("jalan.aria", { d: ms.d ? tulisGap(ms.d) : null, b: ms.b ? tulisGap(ms.b) : null })} data-sorot="gap">
      <svg ref={ref} width="100%" height="100%" aria-hidden="true">
        {w > 0 && saya && <>
          <defs><linearGradient id="j-tanah" gradientUnits="userSpaceOnUse" x1="0" y1={yD} x2="0" y2={h}><stop offset="0" stopColor="#39434c" /><stop offset="1" stopColor="#39434c" stopOpacity=".12" /></linearGradient></defs>
          <path d={`${jalan}V${h}H0Z`} fill="url(#j-tanah)" /><path d={jalan} className="j-garis" />
          {D && !sd?.lap && ms.d && ms.d > 1050 && drs && gd > det * 1.1 && <path d={`M${(x0 + hd + kaki + det).toFixed(1)} ${yA - tk * 0.9}v${tk * 1.1}`} className="j-batas" />}
          {ms.d && D ? angka(ms.d, x0 + hd + kaki, xd - pr - kaki, yA, yD, g.td, "gap-depan", sd?.lap ?? 0, sd?.beriring) : null}{ms.b && B ? angka(ms.b, xb + hd + kaki, x0 - pr - kaki, yB, yA, g.tb, "gap-belakang", sb?.lap ?? 0) : null}
          {B && orang(B, xb, yB, false, sb?.lap)}{D && orang(D, xd, yD, false, sd?.lap)}{orang(saya, x0, yA, true)}
          {!D && <text x={w - 4} y={yA + kecil * 1.7} textAnchor="end" className="j-kosong" fontSize={kecil * 1.1}>{(s?.session_type ?? 15) < 15 || s?.session_type === 18 ? tx(w < 560 ? "jalan.bebas_pendek" : "jalan.bebas") : w < 560 ? tx("jalan.memimpin_pendek") : tx("jalan.memimpin")}</text>}{!B && <text x={6} y={yA - 12} className="j-kosong" fontSize={kecil * 1.1}>{tx("jalan.terakhir")}</text>}
        </>}
      </svg>
    </button>
  );
}
