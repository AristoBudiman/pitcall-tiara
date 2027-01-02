/** Ucapan Race Engineer, melayang di dekat orangnya dan disambung garis pendek. Tidak pernah menempel ke tepi layar atau rel. */
import { tx, type Kunci } from "../bahasa";
import { useEffect, useRef, type RefObject } from "react";
import type { TitikLabel } from "../kantor/Garasi";
import { Tulisan } from "../bahasa/Tulisan";
import { TATA } from "../kantor/tata";
import { dangkal, pakai } from "../sumber/toko";
import type { Peran } from "../tipe";
import { ucapanKini } from "./kini";

export const ASAL: Record<string, Kunci | ""> = { rapat: "ucapan.rapat", ptt: "ucapan.ptt", otomatis: "", santai: "" };
export function UcapanRadio({ lihat, titik }: { lihat: (p: Peran) => void; titik: RefObject<Partial<Record<Peran, TitikLabel>>> }) {
  const r = pakai(ucapanKini, (a, b) => a === b || (!!a && !!b && dangkal(a, b))), ptt = pakai((k) => !!k.langsung?.voice?.ptt_pressed), bisu = pakai((k) => k.bisu), kosong = pakai((k) => !!k.langsung?.voice?.tts_status?.suara_kosong), cari = pakai((k) => k.langsung?.voice?.kru === "cari"), jawab = pakai((k) => k.langsung?.voice?.kru === "jawab") || cari, sibuk = ptt || jawab, el = useRef<HTMLButtonElement>(null), garis = useRef<SVGPathElement>(null), ada = !!r || sibuk;
  useEffect(() => {
    if (!ada) return;
    let id = 0, x = NaN, y = NaN;
    const f = () => {
      id = requestAnimationFrame(f); const e = el.current, G = TATA.garasi, t = titik.current.engineer; if (!e) return;
      const w = e.offsetWidth, h = e.offsetHeight, tampak = !!t?.tampil, kx = tampak ? t!.x : G.x + G.w / 2, kiri = kx - G.x > G.w / 2, badan = tampak ? Math.min(t!.tinggi, G.h * 0.5) : 0;
      // di samping badan pada sisi yang lebih lapang, dan jauh dari rel serta tepi
      const tx = Math.max(G.x + 28, Math.min(G.x + G.w - w - 28, tampak ? (kiri ? kx - w - badan * 0.16 : kx + badan * 0.16) : kx - w / 2)), ty = Math.max(G.y + 96, Math.min(G.y + G.h - h - 40, tampak ? t!.y + badan * 0.5 : G.y + G.h - h - 40));
      const lompat = Number.isNaN(x) || Math.hypot(tx - x, ty - y) > 260, c = lompat ? 1 : 0.08; x = lompat ? tx : x + (tx - x) * c; y = lompat ? ty : y + (ty - y) * c;
      e.style.transform = `translate(${x.toFixed(1)}px, ${y.toFixed(1)}px)`; e.style.visibility = "visible";
      if (garis.current) { const ax = Math.max(x, Math.min(x + w, kx)), dy = y - (t?.y ?? 0) - 26; garis.current.setAttribute("d", tampak && dy > 26 ? `M${ax.toFixed(1)} ${(y - 7).toFixed(1)}L${kx.toFixed(1)} ${(t!.y + 24).toFixed(1)}` : ""); }
    };
    f(); return () => cancelAnimationFrame(id);
  }, [ada, titik]);
  if (!ada) return null;
  return (
    <>
      <svg className="ucapan-garis" aria-hidden="true"><path ref={garis} /></svg>
      <button ref={el} type="button" className="ucapan" style={{ visibility: "hidden" }} onClick={() => lihat("engineer")} data-ptt={ptt || undefined} data-jawab={jawab && !ptt || undefined}>
        <b aria-live="polite" data-ukur="radio">{ptt ? tx("ucapan.dengar") : jawab ? tx(cari ? "ucapan.mencari" : "ucapan.menjawab") : <Tulisan x={r!.teks} bahasa={r!.bahasa} />}</b>
        <small>Race Engineer{!sibuk && ASAL[r!.asal] ? `, ${tx(ASAL[r!.asal] as Kunci)}` : ""}{!sibuk && r!.tanya ? `: “${r!.tanya}”` : ""}{!sibuk && bisu ? `, ${tx("ucapan.bisu")}` : !sibuk && kosong ? `, ${tx("ucapan.kosong")}` : ""}</small>
      </button>
    </>
  );
}
