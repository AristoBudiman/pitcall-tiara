/** Mobil 2D di mana pun di aplikasi: bentuknya dilacak dari model pemakai, bagiannya diwarnai sendiri-sendiri. Satuan sentimeter, hidung ke kanan. */
import type { ReactNode } from "react";
import { ATAS, SAMPING } from "./bentuk-mobil";

export type BagianMobil = "sayap_dkr" | "sayap_dkn" | "sayap_blk" | "sidepod" | "gelap" | "badan";
/** Kotak sumbu roda di tampak atas: tengah x, tengah y, panjang, lebar. Urutan data: belakang kiri, belakang kanan, depan kiri, depan kanan. */
export const RODA_ATAS = [[-183, -75, 74, 38], [-183, 75, 74, 38], [160, -79, 74, 31], [160, 79, 74, 31]] as const;
export const PANJANG = { depan: 285, belakang: 254 };
const BADAN = ["gelap", "badan", "sidepod", "aksen", "sayap_blk", "sayap_dkr", "sayap_dkn", "halo"] as const;
const BAN = ["ban_bkr", "ban_bkn", "ban_dkr", "ban_dkn"] as const;

export function MobilAtas({ warna, rusak, tanpaBan, redup }: { warna: string; rusak?: Partial<Record<BagianMobil, string>>; tanpaBan?: boolean; redup?: boolean }): ReactNode {
  const isi: Record<string, string> = { gelap: "#30373e", badan: warna, sidepod: warna, aksen: redup ? warna : "#eef1f2", sayap_blk: warna, sayap_dkr: warna, sayap_dkn: warna, halo: "#14181c" };
  return (
    <g fillRule="evenodd" strokeLinejoin="round">
      <path d={ATAS.siluet} fill="#1a1f25" />
      {!tanpaBan && BAN.map((b) => <path key={b} d={ATAS[b]} fill="#0c0e10" />)}
      {BADAN.map((b) => <path key={b} d={ATAS[b]} fill={rusak?.[b as BagianMobil] ?? isi[b]} />)}
    </g>
  );
}
/** Bayangan polos: lap terbaikku yang sedang kukejar. */
export const HantuAtas = ({ warna }: { warna: string }) => <path d={ATAS.siluet} fill={warna} />;

/** Tampak samping. Pita ban memakai warna kompon, dan menipis menurut keausannya. */
export function MobilSamping({ warna, kompon, balik }: { warna: string; kompon: string; balik?: boolean }): ReactNode {
  const isi: Record<string, string> = { gelap: "#30373e", badan: warna, sidepod: warna, aksen: "#eef1f2", sayap_blk: warna, sayap_dkn: warna, halo: "#14181c" };
  return (
    <g fillRule="evenodd" transform={balik ? "scale(-1 1)" : undefined}>
      <path d={SAMPING.siluet} fill="#1a1f25" />
      {(["gelap", "badan", "sidepod", "aksen", "sayap_blk", "sayap_dkn", "halo"] as const).map((b) => <path key={b} d={SAMPING[b]} fill={isi[b]} />)}
      {[-183, 160].map((x) => <g key={x}><circle cx={x} cy={-36} r="35.500" fill="#0c0e10" /><circle cx={x} cy={-36} r="26" fill="#3d444b" /><circle cx={x} cy={-36} r="28" fill="none" stroke={kompon} strokeWidth="6.5" /><circle cx={x} cy={-36} r="6" fill="#aeb6bc" /></g>)}
    </g>
  );
}
