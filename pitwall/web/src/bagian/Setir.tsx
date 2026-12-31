/** Layar setir: gigi di pusat, putaran mesin menyusuri tepi atas setir, rem di gagang kiri dan gas di gagang kanan. */
import { tx } from "../bahasa";
import { formatGear } from "@lama/utils/format";
import { bedaLaju, lapBasah } from "../panggung/arti";
import { pakai } from "../sumber/toko";
import { useSesi, type Buka } from "../susunan/alat/umum";
import { css } from "../susunan/alat/umum";
import { usePelan } from "../susunan/serempak";
import { jepit, useKotak } from "./alat";

// bentuk setir F1: tepi atas mendatar, bahu miring, gagang tegak di kedua sisi
const TEPI = "M22 104 L22 52 Q22 22 52 18 L112 9 Q150 5 188 9 L248 18 Q278 22 278 52 L278 104";
const BADAN = "M22 104 L22 52 Q22 22 52 18 L112 9 Q150 5 188 9 L248 18 Q278 22 278 52 L278 104 Q277 118 266 118 L250 96 Q244 88 232 90 L206 118 Q202 123 194 123 L106 123 Q98 123 94 118 L68 90 Q56 88 50 96 L34 118 Q23 118 22 104Z";
const GAGANG = (x: number) => `M${x - 11} 46 q11 -9 22 0 l-2 66 q-9 9 -18 0Z`;
export function Setir({ buka }: { buka: Buka }) {
  const [ref, w, h] = useKotak<SVGSVGElement>(), skala = w ? Math.min(w / 292, h / 127) : 1;   // hurufnya dihitung balik supaya tidak pernah mengecil bersama gambarnya
  const { player: p, session: s } = useSesi(), pl = usePelan(), beda = pakai(bedaLaju), basah = pakai(lapBasah), sc = (s?.safety_car_status ?? 0) % 3 > 0;
  const rev = jepit((p?.rev_lights_percent ?? 0) / 100, 0, 1), putar = p ? jepit(p.rpm / Math.max(1, p.max_rpm || 13000), 0, 1) : 0, isi = rev > 0 ? 0.72 + rev * 0.28 : putar * 0.72;
  const catatan = p?.pit_status ? tx("setir.pit") : sc ? tx("setir.delta") : basah ? tx("setir.basah") : beda === null ? "" : Math.abs(beda) < 3 ? tx("setir.setara") : tx("keadaan.beda_laju", { n: Math.abs(beda), cepat: beda > 0 });
  return (
    <button type="button" className="b-setir" onClick={(e) => buka("mengemudi", e.currentTarget)} aria-label={tx("setir.aria", { ada: !!p, laju: p?.speed, gigi: p && formatGear(p.gear), gas: Math.round((p?.throttle ?? 0) * 100), rem: Math.round((p?.brake ?? 0) * 100) })}>
      <svg ref={ref} viewBox="4 0 292 127" aria-hidden="true" style={css({ "--k": skala })}>
        <defs><clipPath id="gagang-kiri"><path d={GAGANG(22)} /></clipPath><clipPath id="gagang-kanan"><path d={GAGANG(278)} /></clipPath></defs>
        <path d={BADAN} className="s-badan" /><path d={TEPI} className="s-dasar" pathLength="100" /><path d={TEPI} className="s-putar" data-ganti={rev > 0.86 || undefined} pathLength="100" strokeDasharray={`${(isi * 100).toFixed(1)} 200`} />
        <path d="M249 15.500l1.500 -9" className="s-tanda" />
        <g clipPath="url(#gagang-kiri)"><path d="M4 30h36v92H4Z" className="s-gagang" /><rect x="4" width="36" y={118 - 78 * (p?.brake ?? 0)} height="90" className="s-rem" /></g>
        <g clipPath="url(#gagang-kanan)"><path d="M260 30h36v92h-36Z" className="s-gagang" /><rect x="260" width="36" y={118 - 78 * (p?.throttle ?? 0)} height="90" className="s-gas" /></g>
        <text x="150" y="80" className="s-gigi" textAnchor="middle" data-ukur="utama">{p ? formatGear(p.gear) : "–"}</text>
        <text x="112" y="71" className="s-laju" textAnchor="end" data-ukur="utama">{p?.speed ?? "–"}</text><text x="150" y="112" className="s-kecil" textAnchor="middle">{catatan || tx("setir.satuan")}</text>
        {/* baterai dan DRS di sisi kanan gigi, seperti di setir sungguhan */}
        <text x="190" y={71 - Math.max(25 / skala, 24.2) * 0.72 - 5} className="s-kecil" data-buka={p?.drs ? "" : undefined}>{p?.drs ? tx("setir.drs") : tx("setir.baterai")}</text>
        <text x="190" y="71" className="s-ers" data-lemah={(pl?.ers_pct ?? 100) < 15 || undefined}>{pl ? `${Math.round(pl.ers_pct)}%` : "–"}</text>
        <text x="27" y="80" className="s-gagang-kata" transform="rotate(-90 27 80)" textAnchor="middle">{tx("setir.rem")}</text><text x="273" y="80" className="s-gagang-kata" transform="rotate(90 273 80)" textAnchor="middle">{tx("setir.gas")}</text>
      </svg>
    </button>
  );
}
