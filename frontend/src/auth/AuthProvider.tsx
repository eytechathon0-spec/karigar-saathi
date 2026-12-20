import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { findLanguage } from "../i18n/languages";
import { useI18n } from "../i18n/useI18n";
import { ApiError, fetchMe, fetchNotifications, login, register, setAuthToken, updateMe } from "../lib/api";
import type { AuthResponse, UserView } from "../lib/types";
import { AuthContext, type AuthStatus, type AuthValue } from "./context";

const TOKEN_KEY = "karigar-saathi.token";
const POLL_MS = 60000;

function readToken(): string | null {
  try {
    return window.localStorage.getItem(TOKEN_KEY);
  } catch {
    return null;
  }
}

function writeToken(token: string | null): void {
  try {
    if (token) window.localStorage.setItem(TOKEN_KEY, token);
    else window.localStorage.removeItem(TOKEN_KEY);
  } catch {
    return;
  }
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const { language, setLanguage } = useI18n();
  const [status, setStatus] = useState<AuthStatus>(() => (readToken() ? "loading" : "signedOut"));
  const [user, setUser] = useState<UserView | null>(null);
  const [unread, setUnread] = useState(0);
  const syncedLanguage = useRef<string | null>(null);

  const forget = useCallback(() => {
    setAuthToken(null);
    writeToken(null);
    setUser(null);
    setUnread(0);
    setStatus("signedOut");
  }, []);

  const refreshUnread = useCallback(async () => {
    try {
      setUnread((await fetchNotifications()).unread);
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) forget();
    }
  }, [forget]);

  const accept = useCallback(
    (response: AuthResponse) => {
      setAuthToken(response.token);
      writeToken(response.token);
      setUser(response.user);
      setStatus("signedIn");
      syncedLanguage.current = response.user.preferred_language;
      const preferred = findLanguage(response.user.preferred_language);
      if (preferred) setLanguage(preferred.code);
      void refreshUnread();
    },
    [refreshUnread, setLanguage],
  );

  useEffect(() => {
    const token = readToken();
    if (!token) return;
    setAuthToken(token);
    fetchMe()
      .then((me) => {
        setUser(me);
        setStatus("signedIn");
        syncedLanguage.current = me.preferred_language;
        void refreshUnread();
      })
      .catch(() => forget());
  }, [forget, refreshUnread]);

  useEffect(() => {
    if (status !== "signedIn") return;
    const timer = window.setInterval(() => void refreshUnread(), POLL_MS);
    return () => window.clearInterval(timer);
  }, [status, refreshUnread]);

  useEffect(() => {
    if (status !== "signedIn" || syncedLanguage.current === language.code) return;
    syncedLanguage.current = language.code;
    updateMe({ language: language.code })
      .then(setUser)
      .catch(() => undefined);
  }, [language.code, status]);

  const value = useMemo<AuthValue>(
    () => ({
      status,
      user,
      unread,
      signIn: async (phone, pin) => accept(await login(phone, pin)),
      signUp: async (phone, pin, name) => accept(await register(phone, pin, name, language.code)),
      signOut: forget,
      refreshUnread,
      forget,
    }),
    [status, user, unread, accept, forget, refreshUnread, language.code],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}
