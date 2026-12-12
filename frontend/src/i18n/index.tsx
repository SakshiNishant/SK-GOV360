import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import type { Language } from "../api/types";
import { en, type TranslationDictionary } from "./en";
import { mr } from "./mr";
import { hi } from "./hi";

function withEnglishFallback(localized: TranslationDictionary): TranslationDictionary {
  const merge = (value: unknown, fallback: unknown): unknown => {
    if (typeof value === "string") return /\?{3,}/.test(value) ? fallback : value;
    if (Array.isArray(value)) return value;
    if (value && typeof value === "object" && fallback && typeof fallback === "object") {
      const localRecord = value as Record<string, unknown>;
      const fallbackRecord = fallback as Record<string, unknown>;
      return Object.fromEntries(Object.entries(fallbackRecord).map(([key, fallbackValue]) => [
        key, merge(localRecord[key], fallbackValue),
      ]));
    }
    return value ?? fallback;
  };
  return merge(localized, en) as TranslationDictionary;
}

const DICTIONARIES: Record<Language, TranslationDictionary> = {
  mr: withEnglishFallback(mr),
  hi: withEnglishFallback(hi),
  en,
};

const STORAGE_KEY = "sk_gov360_lang";

interface I18nContextValue {
  language: Language;
  setLanguage: (language: Language) => void;
  t: TranslationDictionary;
  formatMessage: (template: string, values: Record<string, string | number>) => string;
}

const I18nContext = createContext<I18nContextValue | null>(null);

function resolveInitialLanguage(): Language {
  try {
    const saved = window.localStorage.getItem(STORAGE_KEY);
    if (saved === "mr" || saved === "hi" || saved === "en") {
      return saved;
    }
  } catch {
    // Fallback
  }
  return "mr";
}

export function formatMessage(template: string, values: Record<string, string | number>): string {
  return template.replace(/\{(\w+)\}/g, (_match, key: string) =>
    Object.prototype.hasOwnProperty.call(values, key) ? String(values[key]) : `{${key}}`,
  );
}

export function I18nProvider({ children }: { children: ReactNode }) {
  const [language, setLanguageState] = useState<Language>(resolveInitialLanguage);

  useEffect(() => {
    document.documentElement.lang = language;
    try {
      window.localStorage.setItem(STORAGE_KEY, language);
    } catch {
      // Ignore storage failures
    }
  }, [language]);

  const setLanguage = (next: Language) => setLanguageState(next);

  return (
    <I18nContext.Provider
      value={{
        language,
        setLanguage,
        t: DICTIONARIES[language],
        formatMessage,
      }}
    >
      {children}
    </I18nContext.Provider>
  );
}

export function useI18n(): I18nContextValue {
  const ctx = useContext(I18nContext);
  if (!ctx) {
    throw new Error("useI18n must be used within I18nProvider");
  }
  return ctx;
}
