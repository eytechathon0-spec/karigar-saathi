import type { Messages } from "../i18n/locales/en";
import { ApiError } from "./api";

export function authErrorMessage(error: unknown, t: Messages): string {
  if (error instanceof ApiError) {
    const known = (t.auth.errors as Record<string, string>)[error.code];
    if (known) return known;
  }
  return t.auth.errors.generic;
}
