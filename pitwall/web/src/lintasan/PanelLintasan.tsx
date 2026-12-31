/** Kotak panel lintasan: DOM untuk label, tombol kamera, dan gestur; gambarnya digambar kanvas utama di belakangnya. */
import { tx, type Kunci } from "../bahasa";
import { useEffect, useRef, useState, type RefObject } from "react";
import { teksTim } from "../bagian/alat";
import { TATA } from "../kantor/tata";
import { dangkal, pakai } from "../sumber/toko";
import { bedaLap } from "../susunan/lintas";
import { ubah, useSetelan } from "../susunan/setelan";
import { jarak, tulisGap } from "../susunan/serempak";
import { formatLapTime } from "@lama/utils/format";
import type { KameraLintasan, ModeKamera } from "./AdeganLintasan";
import { trekSekarang } from "./bentuk";

const MODE: [ModeKamera, Kunci][] = [["siaran", "kamera.siaran"], ["semua", "lintas.semua"], ["ikuti", "kamera.ikuti"], ["duel", "kamera.duel"], ["atas", "lintas.atas"]];
const SUMBER: Record<string, Kunci | ""> = { live: "", database: "lintas.tersimpan", bertahap: "lintas.digambar" };

/** Kamera lintasan satu untuk semua tempat: panggung, panel, dan stream deck memakai pilihan yang sama. */
export function PanelLintasan({ kendali, buka, besar, siaran }: { kendali: RefObject<KameraLintasan>; buka?: (t: string, e?: HTMLElement) => void; besar?: boolean; siaran?: boolean }) {
  const kotak = useRef<HTMLDivElement>(null);
  const mode = useSetelan().kamera, [pilih, setPilih] = useState<number | null>(null);
  const { cars, sc, hidup } = pakai((k) => ({ cars: k.langsung?.cars ?? [], sc: k.langsung?.session.safety_car_status ?? 0, hidup: !!k.langsung?.connected }), dangkal);
  const trek = trekSekarang(), J = pakai(jarak), beda = pakai(bedaLap);
  useEffect(() => { kendali.current.mode = mode; }, [mode, kendali]);
  useEffect(() => {
    const el = kotak.current!;
    let jalan = true;
    kendali.current.segar = performance.now() + 700;
    // kotak diukur tiap bingkai karena ikut bergerak saat susunan berubah
    const ukur = () => { if (!jalan) return; const r = el.getBoundingClientRect(); TATA.lintasan = { x: r.x, y: r.y, w: r.width, h: r.height }; kendali.current.lebar = r.width; kendali.current.tinggi = r.height; requestAnimationFrame(ukur); };
    ukur();
    return () => { jalan = false; TATA.lintasan = null; };
  }, [kendali]);

  const tarik = useRef<{ x: number; y: number; jauh: boolean } | null>(null);
  const dipilih = cars.find((c) => c.car_index === pilih);
  return (
    <div className="panel-lintasan" data-besar={besar || undefined} data-sorot="lintasan">
      <div ref={kotak} className="l-kotak"
        onPointerDown={(e) => { tarik.current = { x: e.clientX, y: e.clientY, jauh: false }; e.currentTarget.setPointerCapture(e.pointerId); }}
        onPointerMove={(e) => { const t = tarik.current; if (!t) return; const dx = e.clientX - t.x, dy = e.clientY - t.y; if (Math.abs(dx) + Math.abs(dy) > 5) t.jauh = true; if (t.jauh) { kendali.current.putar -= dx * 0.006; kendali.current.miring = Math.min(1.45, Math.max(0.3, kendali.current.miring + dy * 0.004)); t.x = e.clientX; t.y = e.clientY; } }}
        onPointerUp={(e) => {
          const t = tarik.current; tarik.current = null;
          if (!t || t.jauh) return;
          // klik: mobil terdekat dari titik tekan
          const r = e.currentTarget.getBoundingClientRect(), x = e.clientX - r.x, y = e.clientY - r.y;
          let d = 34, id: number | null = null;
          for (const [i, el] of kendali.current.label) { const m = /translate\(([\d.-]+)px, ([\d.-]+)px\)/.exec(el.style.transform); if (!m) continue; const q = Math.hypot(+m[1] - x, +m[2] - y); if (q < d) { d = q; id = i; } }
          setPilih(id === pilih ? null : id);
        }}
        onWheel={(e) => { kendali.current.jauh = Math.min(1.8, Math.max(0.45, kendali.current.jauh * (1 + e.deltaY * 0.0008))); }}>
        {cars.map((c) => (
          <span key={c.car_index} ref={(e) => { if (e) kendali.current.label.set(c.car_index, e); else kendali.current.label.delete(c.car_index); }} className="l-label" data-saya={c.is_player || undefined} data-kawan={c.is_teammate || undefined} data-pilih={c.car_index === pilih || undefined} data-pit={c.pit_status ? "" : undefined} style={{ "--tim-mobil": c.team_color, "--teks-mobil": teksTim(c.team_color) } as React.CSSProperties}>
            <i>{c.position}</i>{c.driver_short}{!!beda.get(c.car_index) && <em data-lap>{tx("umum.beda_lap", { n: beda.get(c.car_index)! })}</em>}{!!c.pit_status && <em>pit</em>}
          </span>
        ))}
        {!trek && <p className="l-kosong">{hidup ? tx("lintas.tunggu") : tx("lintas.kosong")}</p>}
        {trek && SUMBER[trek.sumber] && <p className="l-sumber">{tx(SUMBER[trek.sumber] as Kunci)}</p>}
      </div>
      {!siaran && <div className="l-atas">
        <div className="l-kamera" role="group" aria-label={tx("lintas.kamera")}>{MODE.map(([m, n]) => <button key={m} type="button" aria-pressed={mode === m} onClick={() => { kendali.current.jauh = 1; ubah({ kamera: m }); }}>{tx(n)}</button>)}</div>
        {!!sc && besar && <span className="l-sc">{sc === 1 ? tx("keadaan.sc") : sc === 2 ? tx("lintas.vsc") : tx("lintas.formasi")}</span>}
        {buka && <button type="button" className="l-perbesar" onClick={(e) => buka("lintasan", e.currentTarget)}>{tx("lintas.perbesar")}</button>}
      </div>}
      {dipilih && (
        <div className="l-rinci" style={{ "--tim-mobil": dipilih.team_color } as React.CSSProperties}>
          <b>P{dipilih.position} {dipilih.driver_name}</b><button type="button" onClick={() => setPilih(null)} aria-label={tx("lintas.tutup")}>×</button>
          <span>{tx("lintas.interval")} <strong>{dipilih.position === 1 ? tx("lintas.leader") : `+${tulisGap(J.get(dipilih.car_index)?.depan ?? 0)}`}</strong></span>
          <span>{tx("fitur.ban.rel")} <strong>{dipilih.tyre_compound_name}, {dipilih.tyre_age_laps} lap</strong></span>
          <span>{tx("lintas.lap_terakhir")} <strong>{formatLapTime(dipilih.last_lap_ms).replace(".", tx("bahasa.desimal"))}</strong></span>
          <span>{tx("lintas.pit")} <strong>{dipilih.pit_status ? tx("keadaan.di_pit") : `${dipilih.num_pit_stops}×`}</strong></span>
        </div>
      )}
    </div>
  );
}
