/** Jembatan sempit antara halaman dan aplikasi. Tidak ada akses berkas atau proses dari halaman. */
"use strict";
const { contextBridge, ipcRenderer } = require("electron");
const dengar = (kanal) => (f) => { const g = (_, x) => f(x); ipcRenderer.on(kanal, g); return () => ipcRenderer.removeListener(kanal, g); };
let jendela = { penuh: false, depan: false }; ipcRenderer.on("jendela", (_, x) => { jendela = x; });
contextBridge.exposeInMainWorld("pitwallDesktop", {
  bukaLog: () => ipcRenderer.invoke("buka-log"),
  bukaLisensi: () => ipcRenderer.invoke("buka-lisensi"),
  layarPenuh: () => ipcRenderer.invoke("layar-penuh"),
  telemetri: () => ipcRenderer.invoke("telemetri"),
  nyalakanTelemetri: () => ipcRenderer.invoke("nyalakan-telemetri"),
  layanan: dengar("layanan"),
  tampilkan: () => ipcRenderer.invoke("tampilkan"),
  keadaanJendela: () => jendela,
  pintasan: (isi) => ipcRenderer.invoke("pintasan", isi),
  ...(location.protocol === "file:" ? { pembuka: { keadaan: () => ipcRenderer.invoke("keadaan"), ubah: dengar("pembuka"), cobaLagi: () => ipcRenderer.invoke("coba-lagi"), lewati: () => ipcRenderer.invoke("lewati"), pilihFolder: () => ipcRenderer.invoke("pilih-folder") } } : {}),
});
