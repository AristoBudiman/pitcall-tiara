/** Sisa balapan sebagai jalan menuju garis finis: jejak karet menipis, hujan turun di lap yang terkena, dan pintu pit di lapnya. */
import { Kaya } from "../bahasa/Tulisan";
import { tx } from "../bahasa";
import { dangkal, pakai } from "../sumber/toko";
import { useSesi, warnaKompon, type Buka } from "../susunan/alat/umum";
import { MobilAtas } from "../gambar/Mobil2D";
import { useKotak } from "./alat";

export function Finis({ buka }: { buka: Buka }) {
  const [ref, w, h] = useKotak<SVGSVGElement>(), { session: s, player: p } = useSesi();
  const H = pakai((k) => (k.hitungan ? { ban: k.hitungan.ban?.sisa?.v ?? null, bbm: k.hitungan.bbm?.lebih?.v ?? null, tipis: k.hitungan.bbm?.status !== "aman", hujan: k.hitungan.pit?.lap_hujan?.v ?? null, basah: k.hitungan.hujan?.tingkat === "hujan", aksi: k.hitungan.pit?.aksi ?? null, lap: k.hitungan.pit?.lap?.v ?? null, pakai: k.hitungan.pit?.ban ?? "" } : null), (a, b) => a === b || (!!a && !!b && dangkal(a, b)));
  const n = s?.total_laps ?? 0, buka_ = (e: React.MouseEvent<HTMLButtonElement>) => buka("strategi", e.currentTarget);
  if (!s || !p || !n) return <button type="button" className="b-finis b-finis-waktu" onClick={buka_}>{s && s.session_time_left > 0 ? <Kaya x={tx("finis.sisa", { jam: `${Math.floor(s.session_time_left / 60)}:${String(s.session_time_left % 60).padStart(2, "0")}`, lap: p?.lap_num ?? 1 })} el={{ b: (x) => <b data-ukur="penting">{x}</b> }} /> : tx("finis.tanpa_batas", { lap: p?.lap_num ?? 1 })}</button>;
  const kini = p.lap_num - 1 + (s.track_length ? Math.max(0, p.lap_distance) / s.track_length : 0), kiri = 8, kanan = w - 30, mulai = Math.min(kini, n - 1.2), X = (l: number) => kiri + 40 + Math.max(0, (l - mulai) / (n - mulai)) * (kanan - kiri - 40), YT = (x: number) => h * 0.66 - (x / Math.max(1, w)) * h * 0.24, T = (x: number) => 17 - (x / Math.max(1, w)) * 12;   // jalan menanjak ke cakrawala dan setengah lebarnya mengecil
  const ban = H?.ban != null ? kini + H.ban : null, bbm = H?.bbm != null ? n + H.bbm : null, hujan = H?.basah ? kini : H?.hujan ? Math.max(kini, H.hujan - 1) : null;
  const box = H?.lap && H.aksi !== "lanjut" ? Math.min(n - 0.05, Math.max(kini + 0.12, H.aksi === "box" ? Math.ceil(kini) : H.lap - (H.aksi === "tahan" ? 1 : 0))) : null;
  const slick = H?.basah && !/Inter|Wet/.test(p.tyre_compound_name), habis = ban === null ? null : slick ? kini + 0.4 : Math.min(ban, n), xk = X(kini), kurang = habis !== null && habis < n - 0.05 && (box === null || habis < box - 0.3), lompat = Math.max(1, Math.ceil((n - mulai) / Math.max(4, w / 74)));
  const karet = (sisi: number) => { if (habis === null) return ""; const a = xk + 20, b = X(habis), y = (x: number) => YT(x) + sisi * T(x) * 0.5, m = (x: number) => 3.4 * (1 - ((x - a) / Math.max(1, b - a)) * (ban !== null && ban > n ? (n - kini) / (ban - kini) : 1)); return `M${a} ${y(a) - 3.4}L${b} ${y(b) - m(b)}L${b} ${y(b) + m(b)}L${a} ${y(a) + 3.4}Z`; };
  const banKata = slick ? tx("finis.slick") : ban === null ? tx("finis.belum") : ban >= n ? tx("finis.cukup") : tx("finis.habis", { lap: Math.floor(ban) + 1 });
  // lebar tulisan di kiri, supaya nomor lap dan pintu pit tidak menimpanya
  const hf = Math.max(24.5, h * 0.33), jepitKata = banKata.length * Math.max(15, h * 0.2) * 0.44 + 10, jepitLap = tx("finis.lap", { lap: p.lap_num, n }).length * Math.min(30, hf) * 0.43 + 16;
  return (
    <button type="button" className="b-finis" onClick={buka_} aria-label={tx("finis.aria", { lap: p.lap_num, n, ban: banKata })} data-sorot="pit">
      <svg ref={ref} width="100%" height="100%" aria-hidden="true">
        {w > 0 && <>
          <defs><linearGradient id="f-jalan" x1="0" x2="1"><stop offset="0" stopColor="#3d4851" stopOpacity="0" /><stop offset=".05" stopColor="#3d4851" /></linearGradient>{hujan !== null && <clipPath id="f-hujan"><path d={`M${X(hujan)} -8H${w}V${YT(w) + T(w)}L${X(hujan)} ${YT(X(hujan)) + T(X(hujan))}Z`} /></clipPath>}</defs>
          <path d={`M0 ${YT(0) - T(0)}L${kanan} ${YT(kanan) - T(kanan)}V${YT(kanan) + T(kanan)}L0 ${YT(0) + T(0)}Z`} fill="url(#f-jalan)" />
          {hujan !== null && hujan < n && <><path d={`M${X(hujan)} ${YT(X(hujan)) - T(X(hujan))}L${kanan} ${YT(kanan) - T(kanan)}V${YT(kanan) + T(kanan)}L${X(hujan)} ${YT(X(hujan)) + T(X(hujan))}Z`} className="f-basah" /><g clipPath="url(#f-hujan)"><g className="f-tetes">{Array.from({ length: Math.ceil((w - X(hujan)) / 13) + 3 }, (_, i) => <path key={i} d={`M${X(hujan) + i * 13 + 14} ${-22 + ((i * 17) % 23)}l-5 13m-3 14l-5 13m-3 14l-5 13`} />)}</g></g></>}
          <path d={karet(-1)} className="f-karet" data-kurang={kurang || undefined} /><path d={karet(1)} className="f-karet" data-kurang={kurang || undefined} />
          {H?.tipis && bbm !== null && bbm < n + 0.4 && <g className="f-bbm"><path d={`M${X(Math.min(n, bbm))} ${YT(X(Math.min(n, bbm))) - 15}v30`} /><text x={X(Math.min(n, bbm)) - 6} y={YT(X(Math.min(n, bbm))) + 5} textAnchor="end">{bbm < n ? tx("finis.bbm_habis") : tx("finis.bbm_tipis")}</text></g>}
          {box !== null && (() => { const x = X(box), y = YT(x) - T(x); return <g className="f-pit" data-aksi={H?.aksi}><path d={`M${x - 15} ${y - 1}V${y - 19}H${x + 15}V${y - 1}`} className="f-pintu" /><path d={`M${x - 11} ${y}V${y - 15}H${x + 11}V${y}L${x + 20} ${YT(x) + T(x)}H${x - 20}Z`} className="f-cahaya" /><text x={x > w * 0.72 ? x - 22 : Math.max(x + 22, jepitLap)} y={y - 6} textAnchor={x > w * 0.72 ? "end" : "start"}>{tx("finis.pintu", { box: H?.aksi === "box", pakai: H?.aksi !== "pantau" ? H?.pakai ?? null : null })}</text></g>; })()}
          {Array.from({ length: 10 }, (_, i) => <rect key={i} x={kanan + (i % 2) * 5} y={YT(kanan) - T(kanan) - 5 + Math.floor(i / 2) * ((T(kanan) * 2 + 10) / 5)} width="5" height={(T(kanan) * 2 + 10) / 5} fill={(i + Math.floor(i / 2)) % 2 ? "#0c0f12" : "#f2f4f5"} />)}
          <g transform={`translate(${xk} ${YT(xk)}) rotate(-1.6) scale(.092)`}><MobilAtas warna="var(--tim)" /></g>
          {Array.from({ length: n + 1 }, (_, l) => l).filter((l) => l > kini + 0.25 && l < n && l % lompat === 0 && X(l) < kanan - 34 && X(l) > jepitKata).map((l) => <text key={l} x={X(l)} y={YT(X(l)) + T(X(l)) + 17} textAnchor="middle" className="f-lap">{l + 1}</text>)}
          <text x={w - 4} y={YT(w) + T(w) + 19} textAnchor="end" className="f-lap">{tx("finis.finis")}</text>
          <text x="0" y="19" className="f-kini" data-ukur="penting"><Kaya x={tx("finis.lap_b", { lap: p.lap_num, n })} el={{ k: (x) => <tspan className="f-dari">{x}</tspan> }} /></text>
          <text x="0" y={h - 5} className="f-ban" data-kurang={kurang || slick || undefined} fill={warnaKompon(p.tyre_compound_name)}>{banKata}</text>
        </>}
      </svg>
    </button>
  );
}
