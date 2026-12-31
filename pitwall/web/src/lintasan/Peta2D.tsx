/** Peta 2D hemat: sama fungsinya dengan peta dashboard lama, digambar sebagai SVG. */
import { tx } from "../bahasa";
import { formatLapTime } from "@lama/utils/format";
import { useState } from "react";
import { pakai } from "../sumber/toko";
import { batasDari } from "./bentuk";

export function Peta2D() {
  const cars = pakai((k) => k.langsung?.cars ?? []), o = pakai((k) => k.langsung?.track_outline ?? []), [pilih, setPilih] = useState<number | null>(null);
  const ada = cars.filter((c) => c.x || c.z), T: number[][] = [...o, ...ada.map((c) => [c.x, c.z])];
  if (!T.length) return <p className="p-kosong">{tx("lintas.peta_tunggu")}</p>;
  const b = batasDari(T, 1), px = Math.max(40, (b[2] - b[0]) * 0.1), pz = Math.max(40, (b[3] - b[1]) * 0.1), W = b[2] - b[0] + 2 * px, H = b[3] - b[1] + 2 * pz, s = Math.max(W, H), g = s * 0.012, r = s * 0.013;
  const urut = [...ada].sort((x, y) => (x.is_player ? 2 : x.is_teammate ? 1 : 0) - (y.is_player ? 2 : y.is_teammate ? 1 : 0)),
    c = cars.find((x) => x.car_index === pilih), pakaiTempat: [number, number, number][] = [], tampak = new Set<number>();
  // nama yang bertumpuk disembunyikan: mobilku, rekan setim, lalu menurut posisi
  for (const m of [...ada].sort((x, y) => (x.is_player ? -2 : x.is_teammate ? -1 : x.position) - (y.is_player ? -2 : y.is_teammate ? -1 : y.position))) { const f = m.is_player ? r * 2 : r * 1.6, l = f * 0.5 * (m.driver_short ?? "").length + r * 0.4, y = m.z - r * 2; if (pakaiTempat.some(([a, q, n]) => Math.abs(a - m.x) < (n + l) / 2 && Math.abs(q - y) < r * 1.9)) continue; pakaiTempat.push([m.x, y, l]); tampak.add(m.car_index); }
  return (
    <div className="peta2d">
      <svg viewBox={`${b[0] - px} ${b[1] - pz} ${W} ${H}`} role="img" aria-label={tx("lintas.peta")}>
        {o.length > 2 && <polygon points={o.map((p) => p.join()).join(" ")} fill="none" stroke="#66737e" strokeWidth={g} strokeLinejoin="round" />}
        {urut.map((m) => { const q = m.is_player ? r * 1.5 : m.is_teammate ? r * 1.22 : r; return (
          <g key={m.car_index} data-mobil={m.car_index} data-x={m.x} data-z={m.z} onClick={() => setPilih(m.car_index === pilih ? null : m.car_index)} style={{ cursor: "pointer" }}>
            {m.is_teammate && <circle cx={m.x} cy={m.z} r={q * 1.42} fill="none" stroke="#facc15" strokeWidth={g * 0.28} strokeDasharray={`${g * 0.8} ${g * 0.5}`} />}
            <circle cx={m.x} cy={m.z} r={q} fill={m.team_color} stroke={m.is_player ? "#fff" : "#12161c"} strokeWidth={m.is_player ? g * 0.5 : g * 0.25} opacity={m.pit_status ? 0.5 : 1} />
            {tampak.has(m.car_index) && <text x={m.x} y={m.z - q * 1.4} fontSize={m.is_player ? r * 2 : r * 1.6} textAnchor="middle" fill="#f1f4f5" stroke="#12161c" strokeWidth={g * 0.4} paintOrder="stroke" fontWeight={m.is_player ? 700 : 600}>{m.driver_short}</text>}
          </g>); })}
      </svg>
      {c && <p>P{c.position} {c.driver_name}, {tx("lintas.peta_mobil", { ban: c.tyre_compound_name, n: c.tyre_age_laps, akhir: formatLapTime(c.last_lap_ms).replace(".", tx("bahasa.desimal")) })}</p>}
    </div>
  );
}
