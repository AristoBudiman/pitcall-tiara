/** Tulisan jadi yang bahasanya berbeda dari layar (naskah Gemini, jawaban lisan, rekaman lama) ditampilkan apa adanya dengan tanda bahasanya. */
import { Fragment, type ReactNode } from "react";
import { asalBahasa, tp, tx, type Teks } from "./index";

export function TandaBahasa({ x, bahasa }: { x: Teks | null | undefined; bahasa?: string }) {
  const b = asalBahasa(x, bahasa); if (!b) return null;
  return <abbr className="tanda-bahasa" title={tx("bahasa_asal", { bahasa: b })}>{b.toUpperCase()}</abbr>;
}
export function Tulisan({ x, bahasa }: { x: Teks | null | undefined; bahasa?: string }) {
  const b = asalBahasa(x, bahasa);
  return b ? <><span lang={b}>{tp(x)}</span> <TandaBahasa x={x} bahasa={bahasa} /></> : <>{tp(x)}</>;
}
/** Kalimat bersisipan elemen: "Lap <b>3</b> dari 5". Letak elemennya ikut pola bahasanya, jadi urutan katanya bebas. Bawaannya hanya <b>. */
export function Kaya({ x, el }: { x: string; el?: Record<string, (isi: string) => ReactNode> }): ReactNode {
  return x.split(/(<(\w+)>.*?<\/\2>)/g).map((p, i) => { if (i % 3 === 2) return null; const m = /^<(\w+)>(.*)<\/\1>$/.exec(p); return <Fragment key={i}>{m ? el?.[m[1]]?.(m[2]) ?? <b>{m[2]}</b> : p}</Fragment>; });
}
