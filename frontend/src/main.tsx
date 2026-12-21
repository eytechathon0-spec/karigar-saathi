import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import { App } from "./App";
import { AuthProvider } from "./auth/AuthProvider";
import { I18nProvider } from "./i18n/I18nProvider";
import "./index.css";
import { startReveal } from "./lib/reveal";
import { applyTheme, storedTheme } from "./lib/theme";

const container = document.getElementById("root");
if (!container) {
  throw new Error("Root element #root not found");
}

applyTheme(storedTheme());
startReveal();

createRoot(container).render(
  <StrictMode>
    <I18nProvider>
      <AuthProvider>
        <BrowserRouter>
          <App />
        </BrowserRouter>
      </AuthProvider>
    </I18nProvider>
  </StrictMode>,
);
