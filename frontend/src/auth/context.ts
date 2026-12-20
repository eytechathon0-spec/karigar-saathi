import { createContext } from "react";
import type { UserView } from "../lib/types";

export type AuthStatus = "loading" | "signedOut" | "signedIn";

export interface AuthValue {
  status: AuthStatus;
  user: UserView | null;
  unread: number;
  signIn: (phone: string, pin: string) => Promise<void>;
  signUp: (phone: string, pin: string, name: string) => Promise<void>;
  signOut: () => void;
  refreshUnread: () => Promise<void>;
  forget: () => void;
}

export const AuthContext = createContext<AuthValue | null>(null);
