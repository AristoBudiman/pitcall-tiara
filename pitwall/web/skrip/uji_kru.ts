/** Uji otak kru tanpa peramban: jalankan N menit simulasi untuk beberapa benih lalu periksa aturannya.
 *  Pakai: node skrip/uji_kru.ts [menit=15] [benih=6] [log.csv] [benih pertama=1]
 *  Langkah waktunya sengaja tidak rata (20 sampai 60 fps), seperti di peramban saat komputer sibuk. */
import { appendFileSync, readFileSync, writeFileSync } from "node:fs";
import { Kru, URUT, type Naskah } from "../src/kantor/otak/kru.ts";

const [menit = "15", nb = "6", log = "", b0 = "1"] = process.argv.slice(2), baca = (f: string) => JSON.parse(readFileSync(new URL(`../public/${f}`, import.meta.url), "utf8"));
const d = baca("ruang/garasi.json"), u = { f: baca("model/ukuran-f.json"), m: baca("model/ukuran-m.json") };
const N: Naskah = { id: "x", judul: "Hujan", baris: [{ agent: "cuaca", ucapan: "Hujan masuk sepuluh menit lagi, intensitasnya ringan." }, { agent: "ban", ucapan: "Medium masih oke, tapi licin di sektor dua." }, { agent: "strategi", ucapan: "Tahan dulu. Box ke inters begitu trek basah." }, { agent: "performa", ucapan: "Rem lebih awal di tikungan cepat." }], radio: "Hujan sebentar lagi. Tahan, inters disiapkan." };
let buruk = 0;
const pakai: Record<string, Record<string, number>> = {};
for (const uji of ["santai", "campur"]) for (let b = +b0; b < +b0 + +nb; b++) {
  let acak = b * 131 + 7; const goyang = () => (acak = (acak * 48271) % 2147483647) / 2147483647, beku: Record<string, [number, number, number]> = {}; let lamaBeku = 0, bekuDi = "";
  const k = new Kru(d, u, b * 7919, "santai"), G = k.gerak, diam: Record<string, number> = {}, lalu: Record<string, [number, number, number]> = {};
  let jMin = 9, tembus = 0, tembusDi = "", ganda = 0, lompat = 0, lompatDi = "", macet = 0, macetDi = "", obrol = 0, meluncur = 0, rapat = 0, kumpul = 0, balon = 0, bahas = "";
  if (log && uji === "santai" && b === +b0) writeFileSync(log, "detik,peran,x,z,klip,kegiatan\n");
  let t = 0;
  for (let i = 0; t < +menit * 60; i++) {
    const dt = 1 / 60 + goyang() ** 2 / 30; t += dt;
    if (uji === "campur") { if (t % 240 < dt) k.aturSuasana("siaga"); if (Math.abs((t % 240) - 200) < dt / 2) k.aturSuasana("santai"); if (t % 60 > 30 && t % 60 < 30 + dt * 1.01 && k.mulaiRapat(N)) { rapat++; bahas = `${t}`; } if (k.rapat?.fase === "bicara" && k.rapat.i === 0 && bahas) { kumpul = Math.max(kumpul, t - +bahas); bahas = ""; } }
    k.langkah(dt);
    if (k.balon.length > balon) obrol++;
    balon = k.balon.length;
    for (const p of URUT) {
      const g = G[p], o = k.orang.find((x) => x.peran === p)!;
      // titik duduk memang menempel pada perabotnya; di luar itu badan harus bebas
      const dekatDuduk = Object.values(d.pos as Record<string, { p: number[]; jenis: string }>).some((q) => q.jenis !== "berdiri" && Math.hypot(q.p[0] - g.x, q.p[1] - g.z) < 0.9);
      for (const q of URUT) if (q > p) { const j = Math.hypot(g.x - G[q].x, g.z - G[q].z); if (process.env.RINCI && j < 0.44 && jMin >= 0.44) console.log(`  rapat ${uji} ${b} t=${t.toFixed(1)} ${j.toFixed(2)} ${[p, q].map((n) => { const x = k.orang.find((y) => y.peran === n)!; return `${n}[${x.kegiatan}] ${x.g.klip} (${x.g.x.toFixed(2)},${x.g.z.toFixed(2)}) ${x.duduk ? "duduk " : ""}${x.sibuk ? "sibuk " : ""}${x.obrol ? "obrol " : ""}pos=${x.pos} v=${x.v.toFixed(2)}`; }).join(" | ")}`); jMin = Math.min(jMin, j); }
      if (o.jalur.length && !dekatDuduk && k.peta.jarak(g.x, g.z) < 0.1) { tembus++; tembusDi ||= `${p} ${o.kegiatan} (${g.x.toFixed(2)},${g.z.toFixed(2)}) luang ${k.peta.jarak(g.x, g.z).toFixed(2)}`; }
      const l = lalu[p], s = l ? Math.hypot(g.x - l[0], g.z - l[1]) : 0;
      if (s > 0.02 + dt * (/Duduk/.test(g.klip) ? 2.5 : 1.75)) { lompat++; lompatDi ||= `${p} ${g.klip} ${s.toFixed(2)}m t=${t.toFixed(1)}`; }
      // bergeser tanpa klip jalan berarti kaki meluncur (kursi, duduk, dan simulator dikecualikan)
      if (s > 0.004 && !/Jalan|Duduk|Mengetik|Menyetir/.test(g.klip)) meluncur++;
      diam[p] = o.jalur.length && !o.obrol && s < 0.0005 ? (diam[p] ?? 0) + dt : 0;
      if (diam[p] > 9) { macet++; macetDi ||= `${p} ${o.kegiatan} t=${t.toFixed(0)} (${g.x.toFixed(2)},${g.z.toFixed(2)}) ${URUT.filter((q) => q !== p).map((q) => `${q}:${G[q].x.toFixed(1)},${G[q].z.toFixed(1)}`).join(" ")}`; diam[p] = -1e9; }
      // berdiri menunggu: masih punya jalur, atau tidak sedang berada di tempat mana pun
      const q0 = beku[p];
      if (!q0 || Math.hypot(g.x - q0[0], g.z - q0[1]) > 0.06 || o.obrol || o.sibuk || (!o.jalur.length && o.pos)) beku[p] = [g.x, g.z, t];
      else if (t - q0[2] > lamaBeku) { lamaBeku = t - q0[2]; bekuDi = `${p} ${o.kegiatan} t=${t.toFixed(0)} (${g.x.toFixed(2)},${g.z.toFixed(2)}) jalur ${o.jalur.length} obrol ${!!o.obrol}`; }
      if (process.env.RINCI && beku[p] && t - beku[p][2] > 8 && t - beku[p][2] < 8 + dt * 1.01) console.log(`  beku ${uji} ${b} t=${t.toFixed(0)} ${p}`, k.orang.map((x) => `${x.peran}[${x.kegiatan}] (${x.g.x.toFixed(2)},${x.g.z.toFixed(2)}) ${x.duduk ? "duduk " : ""}${x.obrol ? "obrol " : ""}pos=${x.pos} kini=${JSON.stringify(x.kini)?.slice(0, 60)} jalur=${x.jalur.length} gagal=${x.gagal}`).join("\n     "));
      lalu[p] = [g.x, g.z, g.rot];
      (pakai[p] ??= {})[o.kegiatan] = ((pakai[p][o.kegiatan]) ?? 0) + dt;
      if (log && uji === "santai" && b === +b0 && i % 15 === 0) appendFileSync(log, `${t.toFixed(1)},${p},${g.x.toFixed(2)},${g.z.toFixed(2)},${g.klip},${o.kegiatan}\n`);
    }
    const duduk = k.orang.filter((o) => o.pos && !o.jalur.length).map((o) => o.pos);
    if (new Set(duduk).size !== duduk.length) ganda++;
  }
  const jelek = jMin < 0.44 || tembus || ganda || lompat || macet || lamaBeku > 12 || meluncur > 20;
  buruk += +!!jelek;
  console.log(`${uji} benih ${b}: ${jelek ? "GAGAL" : "ok"} jarak min ${jMin.toFixed(2)} tembus ${tembus} ${tembusDi} ganda ${ganda} lompat ${lompat} ${lompatDi} macet ${macet} ${macetDi} beku terlama ${lamaBeku.toFixed(1)} dtk ${lamaBeku > 12 ? bekuDi : ""} meluncur ${meluncur} buntu ${k.buntu} obrolan ${obrol}${uji === "campur" ? ` rapat ${rapat} kumpul maks ${kumpul.toFixed(1)} dtk` : ""}`);
}
for (const p of URUT) console.log(p.padEnd(9), Object.entries(pakai[p]).sort((a, b) => b[1] - a[1]).slice(0, 9).map(([k, v]) => `${k || "-"} ${Math.round(v / (+menit * 60 * +nb * 2) * 100)}%`).join(" "));
process.exitCode = buruk ? 1 : 0;
