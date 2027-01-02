/** Folder setelan aplikasi. Namanya tetap yang lama walau aplikasinya sekarang PitCall: letak jendela, pintasan, log, dan data peramban sudah ada di sana.
 *  Kunci satu salinan Electron juga ada di folder ini, jadi salinan lama dan baru tidak bisa berjalan bersamaan dan berebut port. */
"use strict";
const path = require("node:path");
const NAMA_FOLDER = "Pit Wall 3D";
/** Urutan model Gemini bawaan 1.0.0 sampai 1.1.0 mendahulukan model yang sering tidak menjawab tepat waktu. Diganti hanya bila keduanya masih sama persis; pilihan pemakai dibiarkan. */
const MODEL_LAMA = /^(model[ \t]*=[ \t]*)"gemini-4-hydrogen"([^\r\n]*\r?\n)(fallback_models[ \t]*=[ \t]*)\[[ \t]*"gemini-3\.5-flash-lite"[ \t]*,[ \t]*"gemini-3\.8-flash"[ \t]*,?[ \t]*\]/m;
const perbaruiModel = (toml) => toml.replace(MODEL_LAMA, '$1"gemini-3.5-flash-lite"$2$3["gemini-3.8-flash", "gemini-4-hydrogen"]');
module.exports = { NAMA_FOLDER, perbaruiModel, folderSetelan: (appData) => path.join(appData, NAMA_FOLDER) };
