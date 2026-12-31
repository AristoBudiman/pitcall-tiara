/** Logo PitCall, "Satu lintasan": bentuknya dari docs/merek/simbol-gelap.svg dan tidak diubah. Jalur pitnya memakai warna tim. */
import type { ReactNode } from "react";

export const LINTASAN = "M21 94V32a17 17 0 0 1 17-17h22a21 21 0 0 1 0 42", JALUR_PIT = "M60 57H57a14 14 0 0 0-14 14V94";
/** Kotak tepat di tepi gambarnya: x, y, lebar, tinggi. */
export const TEPI = [13, 7, 76, 87] as const;
export const Logo = ({ tinggi = "1em", nama }: { tinggi?: string; nama?: boolean }): ReactNode => (
  <svg viewBox={TEPI.join(" ")} style={{ height: tinggi, width: "auto", aspectRatio: `${TEPI[2]} / ${TEPI[3]}` }} className="logo" fill="none" strokeWidth="16" {...(nama ? { role: "img", "aria-label": "PitCall" } : { "aria-hidden": true })}>
    <path d={LINTASAN} stroke="#f2efe6" /><path d={JALUR_PIT} stroke="var(--logo, #ff7a3c)" />
  </svg>
);
/** Logo dengan tulisannya. */
export const Merek = (): ReactNode => <span className="merek"><Logo />PitCall</span>;
