/** Menu kecil di pojok garasi: sumber data, susunan, warna tim, dan panel yang tampil. */
import { tx, type Kunci, type Teks } from "../bahasa";
import { formatSessionClock } from "@lama/utils/format";
import { useEffect, useRef, useState } from "react";
import { BISA, keReplay, keServer, REPLAY_CONTOH } from "../sumber/mulai";
import { dangkal, pakai } from "../sumber/toko";
import { PILIHAN_TIM } from "../warna/palet";
import { Logo, Merek } from "../gambar/Logo";
import { css } from "./alat/umum";
import { sumberKini } from "./kini";
import { Laptop } from "./Laptop";
import { DukungMenu } from "./Pemasangan";
import { PilihBahasa } from "./PilihBahasa";
import { ubah, useSetelan, type NamaSusunan, type PanelBalapan } from "./setelan";

const namaTim = (n: string) => (n === "Tembaga" ? tx("kendali.tembaga") : n);
const NAMA: Record<string, Kunci> = { live: "mode.live", simulasi: "mode.simulasi", replay: "mode.replay", contoh: "mode.contoh" };
const kuotaSiap = (s: Teks) => (typeof s === "string" ? s === "siap" : s.k === "kuota.siap");
export function Kendali({ cari, santai, cobaSantai, tweaks }: { cari: () => void; santai: boolean; cobaSantai: (v: boolean) => void; tweaks: () => void }) {
  const [buka, setBuka] = useState(false), [pesan, setPesan] = useState<string | null>(null), [replay, setReplay] = useState<{ nama: string }[]>([]), S = useSetelan(), ref = useRef<HTMLDivElement>(null);
  const { mode, hz, kuota } = pakai((k) => ({ mode: k.mode, hz: k.hz, kuota: k.kuota }), dangkal), tim = pakai((k) => k.langsung?.cars.find((c) => c.is_player)?.team_name ?? null), sesi = pakai((k) => { const s = k.langsung?.connected ? k.langsung.session : null; return s && s.session_uid !== "0" ? tx("kendali.sesi", { trek: s.track_name, sesi: s.session_type_name, format: s.packet_format, jam: formatSessionClock(s.session_time) }) : null; });
  useEffect(() => {
    if (!buka) return;
    if (BISA.server) void fetch("/pitwall/replay").then((r) => (r.ok ? r.json() : [])).then(setReplay).catch(() => {});
    const luar = (e: PointerEvent) => { if (!ref.current?.contains(e.target as Node)) setBuka(false); }, esc = (e: KeyboardEvent) => { if (e.key === "Escape") { e.stopPropagation(); setBuka(false); } };
    addEventListener("pointerdown", luar); addEventListener("keydown", esc, true);
    return () => { removeEventListener("pointerdown", luar); removeEventListener("keydown", esc, true); };
  }, [buka]);
  const ganti = async (f: Promise<string | null>) => setPesan(await f);
  const S0 = pakai(sumberKini, dangkal), keadaan = S0.kata || (mode === "live" && hz ? `${hz} Hz` : "");
  return (
    <div className="kendali" ref={ref}>
      <button type="button" className="kendali-mode" data-mode={mode} data-t={S0.tingkat} aria-expanded={buka} onClick={() => setBuka(!buka)}><Logo /><b>{tx(NAMA[mode])}</b>{keadaan && <span>{keadaan}</span>}</button>
      <button type="button" className="kendali-cari" onClick={cari} title={tx("kendali.cari_tombol")} aria-label={tx("kendali.cari_data")}><span>{tx("kendali.cari")}</span><svg viewBox="0 0 20 20" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" aria-hidden="true"><circle cx="8.5" cy="8.5" r="5" /><path d="m12.5 12.5 4 4" /></svg></button>
      {buka && (
        <div className="kendali-isi" role="dialog" aria-label={tx("kendali.nama")}>
          <button type="button" className="kendali-tutup" onClick={() => setBuka(false)}>{tx("umum.tutup")}</button>
          <p className="kendali-merek"><Merek /><DukungMenu /></p>
          {sesi && <p className="kendali-sesi">{sesi}</p>}
          <fieldset><legend>{tx("kendali.sumber")}</legend><div className="deret">
            {BISA.server && BISA.tulis && <><button type="button" aria-pressed={mode === "live"} onClick={() => void ganti(keServer("live"))}>{tx("mode.live")}</button><button type="button" aria-pressed={mode === "simulasi"} onClick={() => void ganti(keServer("simulasi"))}>{tx("mode.simulasi")}</button></>}
            <button type="button" onClick={() => void ganti(keReplay(REPLAY_CONTOH))}>{tx("kendali.replay_simulasi")}</button>{__REKAMAN__ && <button type="button" onClick={() => void ganti(keReplay(`${import.meta.env.BASE_URL}replay/rekaman.json.gz`))}>{tx("kendali.replay_asli")}</button>}</div>
            {!!replay.length && <select value="" onChange={(e) => { if (e.target.value) void ganti(keReplay(`/pitwall/replay/${encodeURIComponent(e.target.value)}`)); }} aria-label={tx("kendali.replay_simpan")}><option value="">{tx("kendali.simpanan", { n: replay.length })}</option>{replay.map((r) => <option key={r.nama} value={r.nama}>{r.nama.replace(".json.gz", "")}</option>)}</select>}
            {BISA.server && !BISA.tulis && <p>{mode === "replay" ? <button type="button" className="taut" onClick={() => void ganti(keServer())}>{tx("kendali.siaran")}</button> : tx("kendali.pilih_laptop")}</p>}
            {pesan && <p role="alert">{pesan}</p>}</fieldset>
          <fieldset><legend>{tx("kendali.bahasa")}</legend><PilihBahasa /></fieldset>
          {BISA.server && BISA.tulis && <Laptop />}
          <fieldset><legend>{tx("kendali.susunan")}</legend><div className="deret">{([[null, "susunan.otomatis"], ["santai", "susunan.santai"], ["balapan", "susunan.balapan"], ["rapat", "susunan.rapat"]] as [NamaSusunan | null, Kunci][]).map(([v, n]) => <button key={n} type="button" aria-pressed={S.kunci === v} onClick={() => ubah({ kunci: v })}>{tx(n)}</button>)}</div>
            <label><input type="checkbox" checked={S.sutradara} onChange={(e) => ubah({ sutradara: e.target.checked })} />{tx("kendali.sutradara")}</label><label><input type="checkbox" checked={santai} onChange={(e) => cobaSantai(e.target.checked)} />{tx("kendali.santai")}</label></fieldset>
          <fieldset><legend>{tx("kendali.tampil")}</legend><div className="deret">{([["otomatis", "panggung.otomatis"], ["lintasan", "kendali.selalu_lintasan"], ["mobil", "kendali.selalu_mobil"]] as const).map(([k, n]) => <button key={k} type="button" aria-pressed={S.panggung === k} onClick={() => ubah({ panggung: k })}>{tx(n)}</button>)}</div>{([["klasemen", "kendali.lima"], ["radio", "kendali.ucapan"]] as [PanelBalapan, Kunci][]).map(([k, n]) => <label key={k}><input type="checkbox" checked={S.panel[k]} onChange={(e) => ubah({ panel: { ...S.panel, [k]: e.target.checked } })} />{tx(n)}</label>)}<label><input type="checkbox" checked={S.strip} onChange={(e) => ubah({ strip: e.target.checked })} />{tx("kendali.strip")}</label><label><input type="checkbox" checked={S.spion !== "mati"} onChange={(e) => ubah({ spion: e.target.checked ? "otomatis" : "mati" })} />{tx("kendali.spion")}</label></fieldset>
          <fieldset><legend>{tx("kendali.warna")}</legend><label><input type="radio" name="tim" checked={S.tim === "otomatis"} onChange={() => ubah({ tim: "otomatis" })} />{tx("kendali.tim", { tim })}</label><div className="warna-tim">{PILIHAN_TIM.map((t) => <button key={t.nama} type="button" aria-pressed={S.tim === t.warna} onClick={() => ubah({ tim: t.warna })} style={css({ "--w": t.warna })} title={namaTim(t.nama)} aria-label={namaTim(t.nama)} />)}</div></fieldset>
          {kuota && mode === "live" && <p className="kendali-kuota">{tx("kendali.kuota", kuota)} {kuotaSiap(kuota.status) ? "" : tx("kendali.kuota_aturan", { status: kuota.status })}</p>}
          <p className="kendali-kaki"><button type="button" onClick={() => { setBuka(false); tweaks(); }}>{tx("kendali.tweaks")}</button><a href="https://sketchfab.com/3d-models/f1-2026-concept-polygon-model-ea3bde709b1e4dc9b0ec8557d106ed42" target="_blank" rel="noreferrer">{tx("kendali.kredit")}</a></p>
        </div>
      )}
    </div>
  );
}
