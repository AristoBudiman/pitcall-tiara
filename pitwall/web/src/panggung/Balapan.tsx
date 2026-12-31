/** Layar balapan: satu panggung (lintasan, atau mobilku saat ia butuh perhatian), duel di aspal, alat kemudi, dan jalan menuju finis. */
import { tp, tx, type Kunci } from "../bahasa";
import { useEffect, useRef, useState, type RefObject } from "react";
import { BanAtas } from "../bagian/BanAtas";
import { Bentang, stripPerlu, useKabarLap } from "../bagian/Bentang";
import { Delta } from "../bagian/Delta";
import { Finis } from "../bagian/Finis";
import { Jalan } from "../bagian/Jalan";
import { Jalur } from "../bagian/Jalur";
import { Setir } from "../bagian/Setir";
import { Bernama, BuktiSatu, Tajuk } from "../bagian/Tajuk";
import { TATA } from "../kantor/tata";
import { CERITA, type KameraLintasan, type ModeKamera } from "../lintasan/AdeganLintasan";
import { PanelLintasan } from "../lintasan/PanelLintasan";
import { SOROT } from "../lintasan/Trek3D";
import { baca, dangkal, pakai, type Jawaban, type KunciArti } from "../sumber/toko";
import type { Buka } from "../susunan/alat/umum";
import { useSekitar } from "../susunan/lintas";
import { ubah, useSetelan, type PilihPanggung } from "../susunan/setelan";
import { SASARAN } from "./AdeganMobil";
import { cari, useArti } from "./arti";
import { rute, tata, type Kisi, type Letak } from "./garis";
import { dekatHujan } from "./langit";

/** Kotak panggung diukur tiap bingkai karena ikut bergerak saat susunan berubah. */
function useUkur(ref: RefObject<HTMLElement | null>, pasang: (r: DOMRect | null) => void) {
  useEffect(() => { let id = 0; const f = () => { id = requestAnimationFrame(f); pasang(ref.current?.getBoundingClientRect() ?? null); }; f(); return () => { cancelAnimationFrame(id); pasang(null); }; }, [ref, pasang]);
}
const pasangSpion = (r: DOMRect | null) => { TATA.spion = r && r.width > 8 ? { x: r.x, y: r.y, w: r.width, h: r.height } : null; };
const pasangMobil = (r: DOMRect | null) => { TATA.panggung = r ? { x: r.x, y: r.y, w: r.width, h: r.height, geser: r.height * 0.13, kanan: r.width * 0.1 } : null; };

/** Kisi mobil ditambah kotak kalimat utama, supaya garis yang lewat atas mobil tidak mencoret tulisannya. */
function tulisan(K: Kisi, T: { x: number; y: number }): Kisi {
  const sel = K.sel.slice();
  for (const e of document.querySelectorAll(".tajuk-isi > span, .tajuk-bukti > span, .tajuk-lanjut")) { const r = e.getBoundingClientRect(); for (let j = Math.max(0, Math.floor((r.top - T.y - 4) / K.k)); j <= Math.min(K.m - 1, Math.floor((r.bottom - T.y + 4) / K.k)); j++) for (let i = Math.max(0, Math.floor((r.left - T.x - 6) / K.k)); i <= Math.min(K.n - 1, Math.floor((r.right - T.x + 6) / K.k)); i++) sel[j * K.n + i] |= 32; }
  return { ...K, sel };
}
/** Panggung mobil: paling banyak tiga keterangan, garisnya tidak bersilangan. */
function Mobilku({ isi, buka }: { isi: Jawaban[]; buka: Buka }) {
  const kotak = useRef<HTMLDivElement>(null), el = useRef(new Map<string, HTMLElement>()), svg = useRef<SVGSVGElement>(null);
  useUkur(kotak, pasangMobil);
  useEffect(() => {
    let id = 0, lalu = 0, L: Letak[] = []; const kini = new Map<string, [number, number]>(), ujung = new Map<string, [number, number][]>();
    const f = (t: number) => {
      id = requestAnimationFrame(f); const T = TATA.panggung, s = svg.current; if (!T || !s || !el.current.size) return;
      const atas = (document.querySelector(".tajuk")?.getBoundingClientRect().bottom ?? T.y + T.h * 0.3) - T.y + 18, D = document.querySelector(".b-dukung")?.getBoundingClientRect(), bawah = D?.height ? Math.min(T.h - 14, D.top - T.y - 14) : T.h - 14;
      if (t - lalu > 260 || L.length !== el.current.size) { lalu = t; const K = SASARAN.kisi && tulisan(SASARAN.kisi, T); if (!K) return; const semua = [...el.current.entries()].map(([k, e]) => { const s0 = SASARAN.kunci[k as KunciArti]!; return { id: k, x: s0.titik[0][0], y: s0.titik[0][1], w: e.offsetWidth, h: e.offsetHeight, jalur: (awal: [number, number][]) => rute(K, awal, s0.titik, s0.tuju) }; }); L = []; for (let n = semua.length; n && !L.length; n--) L = tata(semua.slice(0, n), { kiri: [36, atas, bawah], kanan: [T.w - 230, T.w > 1150 ? 40 : T.h, T.h - 14] }); for (const [k, e] of el.current) if (!L.some((l) => l.id === k)) { e.style.visibility = "hidden"; { ujung.delete(k); s.querySelector(`[data-k="${k}"]`)?.setAttribute("points", ""); s.querySelector(`[data-u="${k}"]`)?.setAttribute("r", "0"); } } }
      for (const l of L) {
        const e = el.current.get(l.id); if (!e) continue;
        const [x, y] = kini.get(l.id) ?? [l.x, l.y], q: [number, number] = [x + (l.x - x) * 0.14, y + (l.y - y) * 0.14]; kini.set(l.id, q);
        e.style.transform = `translate(${q[0].toFixed(1)}px, ${q[1].toFixed(1)}px)`; e.style.visibility = "visible"; e.dataset.sisi = l.sisi;
        const g = l.garis.slice(0, 2).map(([a, b]) => [a + q[0] - l.x, b + q[1] - l.y]), lama = ujung.get(l.id), tuju = l.garis.slice(2), u = lama?.length === tuju.length ? tuju.map((t, i) => [lama[i][0] + (t[0] - lama[i][0]) * 0.2, lama[i][1] + (t[1] - lama[i][1]) * 0.2] as [number, number]) : tuju; ujung.set(l.id, u);
        s.querySelector(`[data-k="${l.id}"]`)?.setAttribute("points", [...g, ...u].map((r) => r.map((v) => v.toFixed(1)).join()).join(" "));
        const o = s.querySelector(`[data-u="${l.id}"]`), z = u[u.length - 1]; o?.setAttribute("cx", z[0].toFixed(1)); o?.setAttribute("cy", z[1].toFixed(1)); o?.setAttribute("r", "4.5");
      }
    };
    id = requestAnimationFrame(f); return () => cancelAnimationFrame(id);
  }, []);
  return (
    <>
      <div ref={kotak} className="b-kanvas" />
      <svg ref={svg} className="b-tunjuk" aria-hidden="true">{isi.map((x) => <g key={x.kunci} data-t={x.tingkat ?? 0}><polyline data-k={x.kunci} /><circle data-u={x.kunci} r="0" /></g>)}</svg>
      {isi.map((x) => <button key={x.kunci} ref={(e) => { if (e) el.current.set(x.kunci, e); else el.current.delete(x.kunci); }} type="button" className="b-keterangan" data-t={x.tingkat ?? 0} style={{ visibility: "hidden" }} onClick={(e) => buka(x.panel, e.currentTarget)}><b>{tp(x.jawab).split(",")[0]}</b>{x.bukti[0] && <BuktiSatu b={x.bukti[0]} />}</button>)}
    </>
  );
}
function Spion({ buka }: { buka: Buka }) {
  const kaca = useRef<HTMLSpanElement>(null), x = useSekitar("belakang"), biru = pakai((k) => !!k.hitungan?.lintas?.biru), b = { kode: x?.c.driver_short };
  useUkur(kaca, pasangSpion);
  return <button type="button" className="b-spion" onClick={(e) => buka("gap", e.currentTarget)} aria-label={tx("balapan.spion", { kode: b?.kode })}><span ref={kaca} />{x && !!x.lap && <em className="tanda-lap">{biru ? tx("lintas.bendera_biru") : tx("umum.beda_lap", { n: x.lap })} {x.c.driver_short}</em>}</button>;
}
const KAMERA: [ModeKamera, Kunci][] = [["siaran", "kamera.siaran"], ["semua", "kamera.semua"], ["ikuti", "kamera.ikuti"], ["duel", "kamera.duel"], ["atas", "kamera.atas"]];
const PILIH: Record<PilihPanggung, Kunci> = { otomatis: "panggung.otomatis", lintasan: "panggung.lintasan", mobil: "panggung.mobil" };

/** Data yang dibutuhkan kamera dan cahaya panggung, ditulis ke luar React. */
function useCerita(aktif: boolean) {
  const a = useArti(), u = cari(a, a?.utama ?? "keadaan"), h = pakai((k) => k.hitungan?.hujan ?? null, (x, y) => x === y || (!!x && !!y && dangkal(x, y))), pit = pakai((k) => k.hitungan?.pit ?? null), g = pakai((k) => ({ d: k.hitungan?.gap.depan?.car_index ?? null, dm: k.hitungan?.gap.depan?.ms?.v ?? 1e6, b: k.hitungan?.gap.belakang?.car_index ?? null, bm: k.hitungan?.gap.belakang?.ms?.v ?? 1e6 }), dangkal);
  // mobil yang akan disusul atau menyusul satu lap juga layak dibingkai, walaupun bukan lawan posisi
  const x = pakai((k) => { const l = k.hitungan?.lintas; return { d: l?.beriring && l.depan && l.depan.detik < 2 ? l.depan.car_index : null, b: l?.jenis === "balap" && l.belakang && l.belakang.detik < 2 ? l.belakang.car_index : null }; }, dangkal);
  useEffect(() => {
    if (!aktif) return;
    const k = baca(), p = k.langsung?.player, L = k.langsung?.session.track_length, sc = (k.langsung?.session.safety_car_status ?? 0) % 3 > 0, lawan = u?.kunci === "ancaman" ? x.b ?? g.b : u?.kunci === "keadaan" ? x.d ?? g.d : null;
    Object.assign(CERITA, { hujan: dekatHujan(h), tegang: u?.tingkat ?? 0, depan: x.d ?? (g.dm < 1500 ? g.d : null), belakang: x.b ?? (g.bm < 1500 ? g.b : null), boleh: !sc && !p?.pit_status && u?.kunci !== "pit" && u?.kunci !== "waktu" });
    SOROT.nilai = { mobil: lawan !== null ? [lawan] : [], keluar: u?.kunci === "pit" && pit?.loss && p && L && p.last_lap_time_ms ? p.lap_distance / L - pit.loss.v / (p.last_lap_time_ms / 1000) : null };
  }, [aktif, u?.kunci, u?.tingkat, g, h, pit, x]);
  useEffect(() => () => { Object.assign(CERITA, { tegang: 0, depan: null, belakang: null }); SOROT.nilai = { mobil: [], keluar: null }; }, []);
}

export function Balapan({ buka, kamLintas, sembunyi }: { buka: Buka; kamLintas: RefObject<KameraLintasan>; sembunyi: boolean }) {
  const S = useSetelan(), a = useArti(), dari = pakai((k) => k.hitungan?.panggung?.mode ?? "lintasan"), bagian = pakai((k) => (k.hitungan?.panggung?.bagian ?? []).join()), mode = S.panggung === "otomatis" ? dari : S.panggung, tunjuk = mode === "mobil" ? bagian.split(",").filter(Boolean) : [];
  const dukung = (a?.dukung ?? []).filter((x) => x !== a?.utama && !tunjuk.includes(x)).map((x) => cari(a, x)).filter((x): x is Jawaban => !!x).slice(0, 2), awas = pakai((k) => cari(k.hitungan?.arti, "ancaman")?.tingkat === 2 && !!(k.hitungan?.gap.belakang || k.hitungan?.lintas?.belakang)), spion = S.spion === "mati" ? false : S.spion === "nyala" || awas;
  useCerita(true);   // juga saat panel terbuka: lintasan di panel memakai sutradara yang sama
  // strip grafik: latihan, setelah lap yang rugi, atau disematkan
  const lap = useKabarLap(), tLap = useRef(-1e9), [, segar] = useState(0);
  useEffect(() => { if (!lap) return; tLap.current = performance.now(); segar((x) => x + 1); const id = setTimeout(() => segar((x) => x + 1), 22100); return () => clearTimeout(id); }, [lap?.lap]); // eslint-disable-line react-hooks/exhaustive-deps
  const latihan = pakai((k) => !!k.langsung?.connected && (!k.langsung.session.total_laps || k.langsung.session.session_type < 15 || k.langsung.session.session_type === 18)), genting = cari(a, a?.utama ?? "keadaan")?.tingkat === 2, strip = S.strip || mode === "lintasan" && (latihan || !genting && stripPerlu(baca(), performance.now() - tLap.current));
  const akar = useRef<HTMLElement>(null), pg = useRef<HTMLElement>(null);
  useEffect(() => { let id = 0; const f = () => {
    id = requestAnimationFrame(f); const hp = innerWidth < 760, r = hp && !sembunyi ? akar.current?.getBoundingClientRect() : null; TATA.jendela = r ? { x: r.x, y: r.y, w: r.width, h: r.height } : null;
    // ruang bebas untuk trek: di bawah tajuk, di kiri jalur, di atas pendukung
    const P = pg.current?.getBoundingClientRect(), t = pg.current?.querySelector(".tajuk")?.getBoundingClientRect(), d = pg.current?.querySelector(".b-dukung")?.getBoundingClientRect(), j = pg.current?.querySelector(".b-jalur")?.getBoundingClientRect(), sp = pg.current?.querySelector(".b-spion")?.getBoundingClientRect();
    if (sembunyi || !P) { if (sembunyi) kamLintas.current.tepi = undefined; return; }
    if (hp) { kamLintas.current.tepi = [24, 20, 20, 20]; return; }
    // spion menutup kiri bawah, jadi mobilnya digeser ke kanannya. Panggung yang pendek memakai ruang di kanan tajuk, bukan di bawahnya
    const kanan = (j ? P.right - j.left : 0) * 0.62 + 16, bawah = d && d.height ? P.bottom - d.top + 12 : 26, kiri = sp ? sp.right - P.left + 24 : 40, atas = (t ? t.bottom - P.top : 0) + 34, samping = Math.max(kiri, ...[...(pg.current?.querySelectorAll(".tajuk-isi, .tajuk .bukti, .tajuk-lanjut") ?? [])].map((e) => e.getBoundingClientRect().right - P.left + 30));
    const muat = (a: number, l: number) => Math.min((P.width - kanan - l) / 1.3, P.height - bawah - a), sisi = muat(26, samping) > muat(atas, kiri) * 1.3;
    kamLintas.current.tepi = sisi ? [26, kanan, bawah, samping] : [atas, kanan, bawah, kiri];
  }; f(); return () => { cancelAnimationFrame(id); TATA.jendela = null; kamLintas.current.tepi = undefined; }; }, [sembunyi, kamLintas]);
  const kamera: ModeKamera = S.kamera;
  return (
    <main className="balapan" ref={akar} data-strip={strip || undefined} data-panggung={mode}>
      <section className="b-panggung" ref={pg} aria-label={mode === "mobil" ? tx("panggung.mobilku") : tx("panggung.trek")} data-t={cari(a, a?.utama ?? "keadaan")?.tingkat ?? 0}>
        {!sembunyi && <>
          {mode === "lintasan" ? <PanelLintasan kendali={kamLintas} buka={buka} siaran /> : <Mobilku isi={tunjuk.map((x) => cari(a, x as KunciArti)).filter((x): x is Jawaban => !!x)} buka={buka} />}
          <i className="b-tirai" key={mode} />
          <Tajuk buka={buka} />
          <div className="b-kiri">
            {spion && mode === "lintasan" && <Spion buka={buka} />}
            {dukung.length > 0 && <div className="b-dukung">{dukung.map((x) => <button key={x.kunci} type="button" data-t={x.tingkat ?? 0} onClick={(e) => buka(x.panel, e.currentTarget)}><b><Bernama teks={tp(x.jawab)} /></b>{!!x.bukti[0] && <BuktiSatu b={x.bukti[0]} />}</button>)}</div>}
          </div>
          {S.panel.klasemen && <Jalur buka={buka} />}
          <nav className="b-kamera" aria-label={tx("panggung.aria")}>
            <button type="button" data-utama onClick={() => ubah({ panggung: S.panggung === "otomatis" ? "lintasan" : S.panggung === "lintasan" ? "mobil" : "otomatis" })}>{tx(PILIH[S.panggung])}</button>
            {mode === "lintasan" && KAMERA.map(([k, n]) => <button key={k} type="button" aria-pressed={kamera === k} onClick={() => { kamLintas.current.jauh = 1; ubah({ kamera: k }); }}>{tx(n)}</button>)}
            <button type="button" aria-pressed={S.strip} onClick={() => ubah({ strip: !S.strip })}>{tx("panggung.grafik")}</button>
          </nav>
        </>}
      </section>
      {strip && <Bentang buka={buka} />}
      <Jalan buka={buka} />
      <div className="b-kemudi" aria-label={tx("panggung.kemudi")}><Setir buka={buka} /><Delta buka={buka} /><BanAtas buka={buka} /></div>
      <Finis buka={buka} />
    </main>
  );
}
