/** Folder setelan aplikasi. Namanya tetap yang lama walau aplikasinya sekarang PitCall: letak jendela, pintasan, log, dan data peramban sudah ada di sana.
 *  Kunci satu salinan Electron juga ada di folder ini, jadi salinan lama dan baru tidak bisa berjalan bersamaan dan berebut port. */
"use strict";
const path = require("node:path");
const NAMA_FOLDER = "Pit Wall 3D";
module.exports = { NAMA_FOLDER, folderSetelan: (appData) => path.join(appData, NAMA_FOLDER) };
