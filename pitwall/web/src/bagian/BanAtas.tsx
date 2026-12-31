/** Keempat ban di tempatnya pada mobil. Telapaknya menipis dan alurnya terkikis menurut keausan; warnanya hanya berubah bila suhunya tidak wajar. */
import { tp, tx, type Pesan } from "../bahasa";
import { cari } from "../panggung/arti";
import { pakai } from "../sumber/toko";
import { hurufKompon, warnaKompon, type Buka } from "../susunan/alat/umum";
import { usePelan } from "../susunan/serempak";
import { MobilAtas, RODA_ATAS } from "../gambar/Mobil2D";
import { useKotak } from "./alat";

/** Urutan roda dari game; namanya di katalog "roda.*". */
export const RODA = ["RL", "RR", "FL", "FR"] as const;
export const warnaPanas = (t: number, batas: number) => (t >= batas ? "#ff5a3d" : t >= batas - 7 ? "#f4b63e" : t > 0 && t < 75 ? "#5aa9ea" : "#a9b3ba");
/** Satu ban dari atas, pusat di titik nol. aus 0 sampai 1. */
export function Telapak({ p, l, aus, warna, id, alur }: { p: number; l: number; aus: number; warna: string; id: string; alur?: boolean }) {
  const tebal = l * (1 - aus * 0.62), garis = alur ? Math.max(1, 5 - Math.round(aus * 5)) : 0;   // slick polos; hanya Inters dan Wet yang beralur
  return (
    <g>
      <rect x={-p / 2} y={-l / 2} width={p} height={l} rx={l * 0.24} fill="#07090b" stroke="#5d6973" strokeWidth="2.2" strokeDasharray={aus > 0.03 ? "6 5" : undefined} />
      <clipPath id={id}><rect x={-p / 2 + 3} y={-tebal / 2 + 2} width={p - 6} height={tebal - 4} rx={l * 0.2} /></clipPath>
      <g clipPath={`url(#${id})`}><rect x={-p / 2} y={-l / 2} width={p} height={l} fill={warna} />{Array.from({ length: garis }, (_, n) => <path key={n} d={`M${-p / 2} ${(-tebal / 2 + (tebal / (garis + 1)) * (n + 1)).toFixed(1)}h${p}`} stroke="#07090b" strokeWidth="1.8" opacity=".55" />)}{aus > 0.35 && Array.from({ length: 9 }, (_, n) => <path key={`k${n}`} d={`M${-p / 2 + (p / 9) * n + 3} ${-l / 2}l${(n % 3) * 3 - 3} ${l}`} stroke="#07090b" strokeWidth={1 + aus * 4} opacity={0.35 + aus * 0.4} />)}</g>
    </g>);
}
export function BanAtas({ buka }: { buka: Buka }) {
  const [ref, w, h] = useKotak<SVGSVGElement>(), skala = w ? Math.min(w / 640, h / 280) : 0.3;
  const p = usePelan(), batas = pakai((k) => k.ambang.tyre_temp_high_c), a = pakai((k) => cari(k.hitungan?.arti, "ban")), W = p?.wheels.wear ?? [0, 0, 0, 0], T = p?.wheels.inner_temp ?? [0, 0, 0, 0], ada = T.some((t) => t > 0), parah = W.indexOf(Math.max(...W)), kunci = a && typeof a.jawab !== "string" ? a.jawab.k : "", sampai = kunci === "arti.ban.aman" || kunci === "arti.ban.kurang" ? (a!.jawab as Pesan).n?.lap as number : kunci === "arti.ban.aman_finis" ? Infinity : null;
  // angkanya di luar mobil bila muat, di antara kedua gandar bila tidak
  const [rx, ry] = RODA_ATAS[parah], f = 22 / skala, luar = Math.abs(rx) + 62 + f * 1.7 < (rx > 0 ? 338 : 298), xt = luar ? rx + (rx > 0 ? 62 : -62) : rx - (rx > 0 ? 62 : -62);
  return (
    <button type="button" className="b-ban" onClick={(e) => buka("ban", e.currentTarget)} data-sorot="ban" aria-label={a ? tp(a.jawab) : tx("fitur.ban.rel")} data-t={a?.tingkat ?? "x"}>
      <svg ref={ref} viewBox="-300 -140 640 280" aria-hidden="true">
        <defs><radialGradient id="n-nyala"><stop offset="0" stopColor="currentColor" stopOpacity=".95" /><stop offset="1" stopColor="currentColor" stopOpacity="0" /></radialGradient></defs>{ada && RODA_ATAS.map(([x, y], i) => { const n = Math.max(0, Math.min(1, (T[i] - (batas - 9)) / 12)), d = T[i] > 0 && T[i] < 75 ? 0.5 : 0; return n + d > 0 && <ellipse key={i} cx={x} cy={y * 1.17} rx="104" ry="76" fill="url(#n-nyala)" style={{ color: warnaPanas(T[i], batas) }} opacity={0.35 + (n || d) * 0.55} />; })}<g opacity=".6"><MobilAtas warna="#59646d" tanpaBan redup /></g>
        {RODA_ATAS.map(([x, y, pj, l], i) => <g key={i} transform={`translate(${x} ${y * 1.17}) scale(1.36)`}><Telapak alur={/Inter|Wet/i.test(p?.tyre_compound_name ?? "")} id={`tl-${i}`} p={pj} l={l} aus={ada ? W[i] / 100 : 0} warna={ada ? warnaPanas(T[i], batas) : "#39424a"} /></g>)}
        {ada && <text x={xt} y={ry * 1.17 + f * 0.34} textAnchor={xt > rx ? "start" : "end"} className="n-angka" style={{ fontSize: f, strokeWidth: f * 0.26 }}>{Math.round(W[parah])}%</text>}
      </svg>
      <span className="n-teks"><b><i style={{ color: warnaKompon(p?.tyre_compound_name ?? "") }}>{hurufKompon((p?.tyre_compound_name ?? "").replace("-", "")) || "–"}</i> {p ? tx("ban.umur", { n: p.tyre_age_laps }) : tx("ban.umur_kosong")}</b><small>{!a || a.tingkat === null ? tx("umum.menunggu_data") : sampai ? (sampai < Infinity ? tx("ban.kuat_lap", { lap: sampai }) : tx("ban.kuat_finis")) : tp(a.jawab).split(",")[0]}</small></span>
    </button>
  );
}
