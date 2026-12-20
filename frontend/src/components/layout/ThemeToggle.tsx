import { useState } from "react";
import { useI18n } from "../../i18n/useI18n";
import { applyTheme, storedTheme, type Theme } from "../../lib/theme";
import { MoonIcon, SunIcon } from "../icons";

export function ThemeToggle() {
  const { t } = useI18n();
  const [theme, setTheme] = useState<Theme>(storedTheme);
  const next: Theme = theme === "dark" ? "light" : "dark";
  const label = next === "light" ? t.common.themeLight : t.common.themeDark;
  return (
    <button
      type="button"
      onClick={() => {
        applyTheme(next);
        setTheme(next);
      }}
      aria-label={label}
      title={label}
      className="rounded-lg p-2 text-ink-100/80 transition-colors hover:text-white"
    >
      {theme === "dark" ? <SunIcon /> : <MoonIcon />}
    </button>
  );
}
