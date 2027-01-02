/** Panel yang memakai logika dan formulir dashboard lama; rupanya mengikuti garasi lewat panel.css. Berguna di semua mode. */
import { td, tp, tx, type Kunci } from "../../bahasa";
import { CoachPage } from "@lama/pages/CoachPage";
import { SettingsPage } from "@lama/pages/SettingsPage";
import { Rekaman } from "../../susunan/Rekaman";
import { Fragment, useEffect, useState } from "react";
import { AKSI, desktop, type Pintasan } from "../../aksi/aksi";
import { simpanTabDeckit, tabDeckit } from "../../aksi/deckit";
import { fokuskan } from "../../lap/AnalisisLap";
import { BISA } from "../../sumber/mulai";
import { trekSekarang } from "../../lintasan/bentuk";
import { AMBANG, baca, isikan, pakai } from "../../sumber/toko";
import { IsiTweaks } from "../../susunan/Tweaks";
import { Kaya } from "../../bahasa/Tulisan";
import { KunciAI } from "../../susunan/KunciAI";
import { CaraTelemetri, PengenalUcapan, SuaraWindows, Tentang, TombolSetir } from "../../susunan/Pemasangan";
import { PilihBahasa } from "../../susunan/PilihBahasa";
import { AturPro, TrenPro, useAdaPro } from "../../susunan/Pro";
import { koma } from "../../susunan/alat/umum";
import { Bagian } from "../bagian";
import type { IsiProps } from "../daftar";

import { AnalisisLap } from "../../lap/AnalisisLap";
export function Analisis(p: IsiProps) { const ada = useAdaPro(); return <><AnalisisLap {...p} />{ada && <Bagian judul={tx("pro.tren")}><TrenPro buka={() => p.buka("pengaturan")} /></Bagian>}</>; }

/** hidup: aplikasi telemetri menjawab. simpan: mati, tetapi berkasnya masih bisa dibaca lewat server pit wall. tidak: situs statis. */
function useAplikasi(): "tunggu" | "hidup" | "simpan" | "tidak" {
  const hulu = pakai((k) => k.hulu), mode = pakai((k) => k.mode), [x, setX] = useState<"tunggu" | "hidup" | "simpan" | "tidak">("tunggu");
  useEffect(() => {
    let batal = false; const json = (r: Response) => r.ok && /json/.test(r.headers.get("content-type") ?? "");
    void (async () => {
      const a = await fetch("/api/health").then(json, () => false); if (batal) return; if (a) return setX("hidup");
      const b = await fetch("/api/settings").then(json, () => false); if (!batal) setX(b ? "simpan" : "tidak");
    })();
    return () => { batal = true; };
  }, [hulu, mode]);
  return x;
}

/** Potongan trek 170 meter di sekitar puncak tikungan, diputar supaya arah masuknya dari bawah. */
function Tikungan({ apex }: { apex: number }) {
  const T = trekSekarang(), L = baca().langsung?.session.track_length ?? 0; if (!T?.tertutup || !L) return <svg viewBox="0 0 100 100" aria-hidden="true" />;
  const n = T.titik.length, i0 = Math.round((apex / L) * n), r = Math.max(6, Math.round((170 / L) * n)), P = Array.from({ length: r * 2 + 1 }, (_, i) => T.titik[(((i0 - r + i) % n) + n) % n]), a = Math.atan2(P[3][2] - P[0][2], P[3][0] - P[0][0]) + Math.PI / 2, R = P.map((p) => { const x = p[0] - P[0][0], y = p[2] - P[0][2]; return [x * Math.cos(-a) - y * Math.sin(-a), x * Math.sin(-a) + y * Math.cos(-a)]; });
  const xs = R.map((p) => p[0]), ys = R.map((p) => p[1]), sk = 74 / Math.max(Math.max(...xs) - Math.min(...xs), Math.max(...ys) - Math.min(...ys), 1), cx = (Math.max(...xs) + Math.min(...xs)) / 2, cy = (Math.max(...ys) + Math.min(...ys)) / 2, Q = R.map((p) => [50 + (p[0] - cx) * sk, 50 + (p[1] - cy) * sk]), jalur = (x: number[][]) => x.map((p, i) => `${i ? "L" : "M"}${p[0].toFixed(1)} ${p[1].toFixed(1)}`).join("");
  return <svg viewBox="0 0 100 100" aria-hidden="true"><path d={jalur(Q)} className="tk-tepi" /><path d={jalur(Q)} className="tk-aspal" /><path d={jalur(Q.slice(Math.round(r * 0.72), Math.round(r * 1.3)))} className="tk-rugi" /></svg>;
}
const SISA_PELATIH = ["delta", "kontrol", "acuan", "buruk", "metrik"];
export function Pelatih({ penuh, buka }: IsiProps) {
  const c = pakai((k) => k.langsung?.coach ?? null), delta = pakai((k) => k.langsung?.player?.live_delta_s ?? null), lap = pakai((k) => k.hitungan?.lap_selesai ?? null), d = useAplikasi();
  const buruk = (c?.worst_corners ?? []).filter((x) => x.time_loss_s > 0.03), ke = (n: number) => { const s = c?.corners.find((x) => x.corner_number === n); fokuskan(s?.apex_m ?? null, lap?.lap ?? null); buka("analisis"); };
  return (
    <>
      <section className="q-tikungan" data-judul={tx("pelatih_p.tempat")}>
        {buruk.length ? <ul>{buruk.map((x, i) => { const sebab = (x.brake_delta_m ?? 0) < -3 ? tx("pelatih_p.rem") : (x.throttle_delta_m ?? 0) > 5 ? tx("pelatih_p.gas") : x.min_speed_delta_kph < -2 ? tx("pelatih_p.tengah") : tx("pelatih_p.hilang"); return <li key={x.corner_number} data-utama={!i || undefined}><button type="button" onClick={() => ke(x.corner_number)} aria-label={tx("pelatih_p.buka", { nama: x.name })}><Tikungan apex={c?.corners.find((q) => q.corner_number === x.corner_number)?.apex_m ?? 0} /><b>{x.name}</b><span>{sebab}</span><strong>{koma(x.time_loss_s, 2)}</strong></button></li>; })}</ul>
          : lap?.meter && lap.di ? <ul><li data-utama=""><button type="button" onClick={() => { fokuskan(lap.meter, lap.lap); buka("analisis"); }}><Tikungan apex={lap.meter} /><b>{tp(lap.di)}</b><span>{tx("pelatih_p.rugi_lap", { lap: lap.lap })}</span><strong>{koma(lap.rugi ?? 0, 2)}</strong></button></li></ul>
          : <p className="q-kalimat">{tx("pelatih_p.kosong")} <button type="button" className="taut" onClick={() => buka("analisis")}>{tx("pelatih_p.lihat")}</button></p>}
        {!!buruk.length && <p className="q-kecil">{tx("pelatih_p.petunjuk")}</p>}
      </section>
      {d !== "hidup" && d !== "tunggu" && <p className="p-tautan">{tx("pelatih_p.live")}</p>}
      <Bagian judul={tx("pelatih_p.aba")}><div className="lama tanpa-judul"><CoachPage liveCoach={c} liveDeltaS={delta} bagian={["aba"]} /></div></Bagian>
      {d === "hidup" ? <div className="lama"><CoachPage liveCoach={c} liveDeltaS={delta} bagian={SISA_PELATIH} /></div> : <Bagian judul={tx("pelatih_p.semua")}><div className="lama tanpa-judul"><CoachPage liveCoach={c} liveDeltaS={delta} bagian={penuh ? ["buruk", "metrik"] : ["metrik"]} /></div></Bagian>}
    </>
  );
}
const SEMUA_PINTAS = ["", "Shift+", "Ctrl+", "Ctrl+Shift+"].flatMap((m) => Array.from({ length: 12 }, (_, i) => `${m}F${13 + i}`));
/** Pintasan global dan alamat untuk stream deck. Yang gagal didaftarkan disebut, bukan didiamkan. */
function StreamDeck() {
  const [p, setP] = useState<Pintasan | null>(null); useEffect(() => { void desktop?.pintasan?.().then(setP); }, []);
  const atur = (isi: Parameters<NonNullable<NonNullable<typeof desktop>["pintasan"]>>[0]) => void desktop?.pintasan?.(isi).then(setP), dari = new Map(p?.isi.map((x) => [x.id, x])), gagal = p?.isi.filter((x) => x.gagal) ?? [], kelompok = [...new Set(AKSI.map((a) => a.kelompok))];
  return (
    <Bagian judul={tx("atur.deck")}>
      <p><Kaya x={tx("atur.semua", { n: AKSI.length, port: String(location.port || 8100), desktop: !!p })} /></p>
      <p className="q-deckit">{tx("atur.simpan_tab")} {tabDeckit().map((t) => <button key={t.berkas} type="button" className="taut" onClick={() => simpanTabDeckit(t, p)}>{t.isi.page.name}</button>)}</p>
      <p>{tx("atur.masukkan")}</p>
      {p && <><label className="centang"><input type="checkbox" checked={p.aktif} onChange={(e) => atur({ aktif: e.target.checked })} /> {tx("atur.global")}</label>{!!gagal.length && <p data-nada="buruk">{tx("atur.gagal", { isi: gagal.map((x) => `${td("aksi", x.id, "nama")} (${x.pintasan})`).join(", ") })}</p>}
        <ul className="q-pintas">{kelompok.map((g) => <Fragment key={g}><h4>{td("aksi_kelompok", g)}</h4>{AKSI.filter((a) => a.kelompok === g).map((a) => <li key={a.id} data-gagal={dari.get(a.id)?.gagal || undefined}><span>{td("aksi", a.id, "nama")}</span><select aria-label={tx("atur.pintasan", { nama: td("aksi", a.id, "nama") })} value={dari.get(a.id)?.pintasan ?? ""} onChange={(e) => atur({ id: a.id, pintasan: e.target.value || null })}><option value="">{tx("atur.tanpa")}</option>{SEMUA_PINTAS.map((x) => <option key={x}>{x}</option>)}</select></li>)}</Fragment>)}</ul>
        <button type="button" className="taut" onClick={() => atur({ ulang: true })}>{tx("atur.bawaan")}</button></>}
    </Bagian>);
}
const ISI_ATUR: Kunci[] = ["atur.isi1", "atur.isi2", "atur.isi3", "atur.isi4", "atur.isi5"];
export function Pengaturan() {
  const v = pakai((k) => k.langsung?.voice ?? null), a = pakai((k) => k.langsung?.alerts ?? null), d = useAplikasi(), adaPro = useAdaPro();
  const segarkan = () => { void fetch("/api/config/thresholds").then((r) => (r.ok ? r.json() : AMBANG)).then((x) => isikan({ ambang: x })); }, bisa = d === "hidup" && BISA.tulis;
  return (
    <>
      <Bagian judul={tx("pasang.tentang")}><Tentang /></Bagian>
      <Bagian judul={tx("atur.bahasa")}><PilihBahasa kru />{BISA.server && <SuaraWindows />}</Bagian>
      <Bagian judul={tx("kunci.judul")}><KunciAI /></Bagian>
      {BISA.server && <Bagian judul={tx("pasang.radio")}><TombolSetir hidup={d === "hidup"} /><PengenalUcapan /></Bagian>}
      <Bagian judul={tx("pasang.game")}><CaraTelemetri /></Bagian>
      <Bagian judul={tx("atur.tampilan")}><IsiTweaks /></Bagian>
      <StreamDeck />
      {BISA.server && <Bagian judul={tx("rekaman.judul")}><Rekaman hidup={d === "hidup"} /></Bagian>}
      <Bagian judul={tx("atur.telemetri")}>
        {d === "tunggu" ? <p>{tx("atur.membaca")}</p> : d === "tidak" ? <><p>{tx("atur.demo")}</p><ul className="p-butir">{ISI_ATUR.map((x) => <li key={x}>{tx(x)}</li>)}</ul></>
          : <>{!bisa && <p>{d === "simpan" ? tx("atur.simpan") : tx("atur.hp")}</p>}<fieldset className="p-kunci" disabled={!bisa}><div className="lama"><SettingsPage tanpaPerekam liveVoice={v} liveAlerts={a} onSettingsSaved={segarkan} /></div></fieldset></>}
      </Bagian>
      {adaPro && <Bagian judul="PitCall Pro"><AturPro /></Bagian>}
    </>
  );
}
