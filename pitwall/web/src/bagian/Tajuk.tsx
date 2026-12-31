/** Kalimat utama, diatur seperti tajuk: yang terjadi di baris pertama, yang harus dilakukan di baris kedua. Kegentingan terasa dari ukurannya. */
import { tp, tx } from "../bahasa";
import { PERAN } from "../tipe";
import { dangkal, pakai } from "../sumber/toko";
import { cari, useArti } from "../panggung/arti";
import { Istilah, Kalimat } from "../panggung/Istilah";
import type { Bukti } from "../sumber/toko";
import { css, type Buka } from "../susunan/alat/umum";
import { teksTim, useKotak } from "./alat";

export const BuktiSatu = ({ b }: { b: Bukti }) => <span className="bukti" data-arah={b.arah}><Istilah kata={tp(b.nama)} /> <b>{tp(b.nilai)}</b> <small><Kalimat>{tp(b.banding)}</Kalimat></small></span>;

/** Kode pembalap di dalam kalimat memakai warna timnya. */
export function Bernama({ teks }: { teks: string }) {
  const w = pakai((k) => Object.fromEntries((k.langsung?.cars ?? []).map((c) => [c.driver_short, c.team_color ?? "#9aa6af"])), dangkal);
  return <>{teks.split(/([A-Z]{3})(?![A-Za-z])/).map((x, i) => (i % 2 && w[x] ? <span key={i} style={{ color: teksTim(w[x]) }}>{x}</span> : x))}</>;
}
/** Dipenggal di koma atau kata sambung, bukan di tepi kotak. */
export const penggal = (t: string): [string, string] => { const i = t.indexOf(", "); return i > 3 && i < t.length - 4 ? [t.slice(0, i + 1), t.slice(i + 2)] : [t, ""]; };

export function Tajuk({ buka }: { buka: Buka }) {
  const a = useArti(), u = a && cari(a, a.utama), [ref, lebar] = useKotak<HTMLElement>();
  if (!u) return <header className="tajuk" ref={ref} data-t="x"><b className="tajuk-isi" style={css({ "--f": "44px" })}><span>{tx("tajuk.awal")}</span></b></header>;
  const [p, q] = penggal(tp(u.jawab)), t = u.tingkat ?? 0, dasar = [0.05, 0.062, 0.079][t] * Math.min(1100, Math.max(700, innerHeight)), panjang = Math.max(p.length, q.length * 0.86), f = Math.round(Math.max(30, Math.min(dasar, lebar / (panjang * 0.435))));
  return (
    <header className="tajuk" ref={ref} data-t={u.tingkat ?? "x"} data-kunci={u.kunci}>
      <button type="button" className="tajuk-isi" style={css({ "--f": `${f}px` })} onClick={(e) => buka(u.panel, e.currentTarget)} aria-label={tx("tajuk.aria", { t, teks: u.jawab })}>
        <span data-ukur="penting" aria-live="polite"><Bernama teks={p} /></span>{q && <span className="tajuk-aksi"><Bernama teks={q} /></span>}
      </button>
      <p className="tajuk-bukti"><span style={css({ "--peran": PERAN[u.penjaga].warna })} className="tajuk-siapa">{PERAN[u.penjaga].nama}</span>{u.bukti.map((b) => <BuktiSatu key={tp(b.nama)} b={b} />)}</p>
      {u.lanjut && t > 0 && <p className="tajuk-lanjut"><Kalimat>{tp(u.lanjut)}</Kalimat></p>}
    </header>
  );
}
