"use client";

import { useEffect, useState } from "react";
import { Locale, getLocale } from "./i18n";

export function useLocale(): Locale {
  const [locale, setLocaleState] = useState<Locale>("en");
  useEffect(() => {
    const sync = () => setLocaleState(getLocale());
    sync();
    window.addEventListener("aihub-locale", sync);
    window.addEventListener("storage", sync);
    return () => {
      window.removeEventListener("aihub-locale", sync);
      window.removeEventListener("storage", sync);
    };
  }, []);
  return locale;
}
