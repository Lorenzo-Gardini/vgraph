import { createRoot } from "react-dom/client";
import "@xyflow/react/dist/style.css";
import "./styles.css";
import App from "./App";
import { STATUS_COLOR } from "./logic/status";

// Status colours as CSS variables (--st-ok …), so styles.css never repeats the hex values.
for (const [s, c] of Object.entries(STATUS_COLOR)) document.documentElement.style.setProperty(`--st-${s}`, c);

createRoot(document.getElementById("root")!).render(<App />);
