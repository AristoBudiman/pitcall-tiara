/** Penyesuaian halus yang jarang dipakai. Terbuka lewat menu atau tombol T. */
import { tx } from "../bahasa";
import { PILIHAN_TIM } from "../warna/palet";
import { ubah, ulangSetelan, useSetelan } from "./setelan";

export function IsiTweaks() {
  const S = useSetelan();
  const G = (n: string, k: "kecerahan" | "teks" | "putar", a: number, b: number, s: number, t: string) => <label><span>{n}<b>{t}</b></span><input type="range" min={a} max={b} step={s} value={S[k]} onChange={(e) => ubah({ [k]: +e.target.value })} /></label>;
  return (
    <div className="tweaks-isi">
      <label><span>{tx("kendali.warna")}</span><input type="color" value={S.tim === "otomatis" ? PILIHAN_TIM[0].warna : S.tim.toLowerCase()} onChange={(e) => ubah({ tim: e.target.value })} /></label>
      {G(tx("tweaks.cahaya"), "kecerahan", 0.6, 1.4, 0.05, `${Math.round(S.kecerahan * 100)}%`)}{G(tx("tweaks.teks"), "teks", 0.9, 1.25, 0.05, `${Math.round(S.teks * 100)}%`)}{G(tx("tweaks.putar"), "putar", -20, 20, 1, `${S.putar}°`)}
      <label><span>{tx("tweaks.obrolan")}</span><select value={S.cerewet} onChange={(e) => ubah({ cerewet: e.target.value as typeof S.cerewet })}><option value="diam">{tx("tweaks.diam")}</option><option value="penting">{tx("tweaks.penting")}</option><option value="ramai">{tx("tweaks.ramai")}</option></select></label>
      <label><span>{tx("tweaks.fps")}</span><select value={S.fps} onChange={(e) => ubah({ fps: +e.target.value as typeof S.fps })}><option value={0}>{tx("tweaks.layar")}</option><option value={60}>60</option><option value={30}>30</option></select></label>
      <label className="centang"><input type="checkbox" checked={S.hemat} onChange={(e) => ubah({ hemat: e.target.checked })} />{tx("tweaks.hemat")}</label>
      <button type="button" className="tweaks-ulang" onClick={ulangSetelan}>{tx("tweaks.ulang")}</button>
    </div>
  );
}
export const Tweaks = ({ tutup }: { tutup: () => void }) => <aside className="tweaks" aria-label={tx("kendali.tweaks")}><header><h2>{tx("kendali.tweaks")}</h2><button type="button" onClick={tutup} aria-label={tx("tweaks.tutup")}>×</button></header><IsiTweaks /></aside>;
