/* Layar pembuka: menampilkan apa yang sungguh terjadi, bukan bilah kemajuan karangan. */
"use strict";
const P = window.pitwallDesktop.pembuka, el = (n) => document.getElementById(n), URUT = [["siap", "berkas"], ["telemetri", "telemetri"], ["server", "server"], ["garasi", "garasi"]];
const GAMBAR = { tunggu: "<circle cx='8' cy='8' r='2' fill='currentColor'/>", jalan: "<path d='M8 2a6 6 0 1 1-6 6' fill='none' stroke='currentColor' stroke-width='2.4'/>", ok: "<path d='m2.5 8.5 3.5 3.5 7.5-8' fill='none' stroke='currentColor' stroke-width='2.4'/>", awas: "<path d='M8 1.5 15 14H1z' fill='currentColor'/>", gagal: "<path d='m3 3 10 10M13 3 3 13' fill='none' stroke='currentColor' stroke-width='2.4'/>" };
const tombol = (teks, f) => { const b = document.createElement("button"); b.type = "button"; b.textContent = teks; b.onclick = f; return b; };
function gambar(k) {
  const L = k.langkah ?? {}, g = k.galat, K = k.kata; let maju = 0, kini = K.judul; document.documentElement.lang = k.bahasa;
  el("langkah").replaceChildren(...URUT.map(([id, nama]) => {
    const x = L[id], keadaan = g?.langkah === id ? "gagal" : x?.keadaan ?? "tunggu", li = document.createElement("li"), t = document.createElement("span"), s = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    if (keadaan === "ok" || keadaan === "awas") maju++; if (keadaan === "jalan") kini = x.teks;
    s.setAttribute("viewBox", "0 0 16 16"); s.setAttribute("aria-hidden", "true"); s.innerHTML = GAMBAR[keadaan]; t.textContent = keadaan === "gagal" || !x ? K[nama] : x.teks; li.dataset.k = keadaan; li.append(s, t); return li;
  }));
  document.documentElement.style.setProperty("--maju", String(maju / 3)); el("kini").textContent = g ? K.belum_bisa : kini;
  el("galat").hidden = !g; if (!g) return;
  el("galat").firstElementChild.textContent = g.pesan;
  el("galat").lastElementChild.replaceChildren(g.repo ? tombol(K.tombol_folder, () => P.pilihFolder()) : tombol(K.tombol_ulang, () => P.cobaLagi()), ...(g.lewati ? [tombol(K.tombol_lewati, () => P.lewati())] : []), ...(g.repo ? [] : [tombol(K.tombol_log, () => window.pitwallDesktop.bukaLog())]));
}
P.ubah(gambar); void P.keadaan().then(gambar);
