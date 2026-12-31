import "@fontsource/barlow-semi-condensed/latin-500.css";
import "@fontsource/barlow-semi-condensed/latin-600.css";
import "@fontsource/barlow-semi-condensed/latin-700.css";
import "@fontsource/barlow-condensed/latin-600.css";
import "@fontsource/barlow-condensed/latin-700.css";
import { createRoot } from "react-dom/client";
import { siapkanBahasa } from "./bahasa";

// rancangan awal; foldernya boleh tidak ada
const LAMA = import.meta.glob<{ App: () => React.JSX.Element }>("./gaya-lama/mulai.ts")["./gaya-lama/mulai.ts"];
const akar = createRoot(document.getElementById("root")!);
if (LAMA && /^[abc]$/.test(new URLSearchParams(location.search).get("gaya") ?? "")) void LAMA().then(({ App }) => akar.render(<App />));
else void Promise.all([import("./Aplikasi"), siapkanBahasa()]).then(([{ Aplikasi }]) => akar.render(<Aplikasi />));
