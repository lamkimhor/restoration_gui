// The first file the browser runs. It puts the <App /> component into the page.
import { createRoot } from "react-dom/client";
import "@fontsource-variable/inter";
import "@fontsource-variable/space-grotesk";
import "./style.css";
import App from "./App.jsx";

createRoot(document.getElementById("root")).render(<App />);
