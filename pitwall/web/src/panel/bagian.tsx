/** Potongan kecil yang dipakai semua panel supaya angkanya sejajar dan ukurannya sama. */
import type { ReactNode } from "react";

export function Bagian({ judul, anak, children, sorot }: { judul?: string; anak?: ReactNode; children: ReactNode; sorot?: string }) {
  return <section className="p-bagian" data-sorot={sorot} data-judul={judul}>{judul && <header><h3>{judul}</h3>{anak}</header>}{children}</section>;
}
export const Kosong = ({ children }: { children: ReactNode }) => <p className="p-kosong">{children}</p>;
