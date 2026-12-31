/** Istilah asing yang bisa disentuh atau diarahkan untuk penjelasan singkat. */
import { bahasa, td } from "../bahasa";
import { Fragment, useId, useState, type ReactNode } from "react";

const ID = ["drs", "ers", "undercut", "delta", "pit_stop", "lift_and_coast", "inters", "safety_car", "aus", "lap_acuan", "grip"];
/** Istilah dan pola pencarinya dalam bahasa yang tampil; disusun sekali untuk tiap bahasa. */
const siap = new Map<string, { kata: Map<string, string>; pola: RegExp }>();
function istilah() {
  let x = siap.get(bahasa());
  if (!x) { const kata = new Map(ID.map((id) => [td("istilah", id, "kata").toLowerCase(), id])); x = { kata, pola: new RegExp(`(?<![\\p{L}])(${[...kata.keys()].sort((a, b) => b.length - a.length).join("|")})(?![\\p{L}])`, "iu") }; siap.set(bahasa(), x); }
  return x;
}
export function Istilah({ kata }: { kata: string }) {
  const id = useId(), [buka, setBuka] = useState(false), n = istilah().kata.get(kata.toLowerCase());
  if (!n) return <>{kata}</>;
  return (
    <span className="istilah" onPointerEnter={(e) => { if (e.pointerType === "mouse") setBuka(true); }} onPointerLeave={() => setBuka(false)}>
      <span role="button" tabIndex={0} aria-describedby={buka ? id : undefined} aria-expanded={buka} onClick={(e) => { e.stopPropagation(); e.preventDefault(); setBuka(!buka); }} onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.stopPropagation(); e.preventDefault(); setBuka(!buka); } }} onBlur={() => setBuka(false)}>{kata}</span>
      {buka && <span role="tooltip" id={id} className="istilah-isi"><b>{td("istilah", n, "kata")}</b> {td("istilah", n, "isi")}</span>}
    </span>
  );
}
/** Teks biasa yang istilahnya otomatis bisa disentuh; tiap istilah hanya ditandai sekali. */
export function Kalimat({ children }: { children: string }): ReactNode {
  const pakai = new Set<string>();
  return children.split(istilah().pola).map((x, i) => { const n = i % 2 ? x.toLowerCase() : ""; if (!n || pakai.has(n)) return <Fragment key={i}>{x}</Fragment>; pakai.add(n); return <Istilah key={i} kata={x} />; });
}
