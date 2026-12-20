import { useState, type FormEvent } from "react";
import { Navigate, useNavigate, useSearchParams } from "react-router-dom";
import { useAuth } from "../auth/useAuth";
import { ShieldIcon } from "../components/icons";
import { AppShell } from "../components/layout/AppShell";
import { useI18n } from "../i18n/useI18n";
import { authErrorMessage } from "../lib/errors";

type Mode = "signIn" | "register";

const field =
  "min-h-12 w-full rounded-xl border border-navy-700/30 bg-white px-4 text-lg text-navy-900 placeholder:text-navy-700/40 focus:border-navy-700";

function safeNext(value: string | null): string {
  return value && value.startsWith("/") && !value.startsWith("//") ? value : "/account";
}

export function SignInPage() {
  const { t } = useI18n();
  const { status, signIn, signUp } = useAuth();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const next = safeNext(params.get("next"));
  const [mode, setMode] = useState<Mode>(params.get("mode") === "register" ? "register" : "signIn");
  const [phone, setPhone] = useState("");
  const [pin, setPin] = useState("");
  const [name, setName] = useState("");
  const [consent, setConsent] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [working, setWorking] = useState(false);

  if (status === "signedIn") return <Navigate to={next} replace />;

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setError(null);
    if (mode === "register" && !consent) {
      setError(t.auth.errors.consent_required);
      return;
    }
    setWorking(true);
    try {
      if (mode === "register") await signUp(phone, pin, name);
      else await signIn(phone, pin);
      navigate(next, { replace: true });
    } catch (caught) {
      setError(authErrorMessage(caught, t));
    } finally {
      setWorking(false);
    }
  };

  const tab = (value: Mode, label: string) => (
    <button
      type="button"
      role="tab"
      aria-selected={mode === value}
      onClick={() => {
        setMode(value);
        setError(null);
      }}
      className={`min-h-11 flex-1 rounded-xl text-sm font-bold transition ${
        mode === value ? "bg-white text-navy-900 shadow-sm" : "text-navy-700 hover:text-navy-900"
      }`}
    >
      {label}
    </button>
  );

  return (
    <AppShell>
      <main className="mx-auto grid w-full max-w-5xl flex-1 items-start gap-8 px-4 py-10 md:grid-cols-2">
        <section className="rounded-3xl bg-linear-to-br from-navy-800 to-navy-700 p-8 text-cream-50 shadow-lg">
          <ShieldIcon className="h-10 w-10 text-brass-500" />
          <h1 className="mt-4 text-3xl font-bold">{t.auth.title}</h1>
          <p className="mt-2 text-lg text-brass-100">{t.auth.subtitle}</p>
          <ul className="mt-6 space-y-3 text-sm">
            {t.home.features.map((feature) => (
              <li key={feature.title} className="rounded-2xl bg-white/10 p-3">
                <p className="font-semibold">{feature.title}</p>
                <p className="text-brass-100">{feature.body}</p>
              </li>
            ))}
          </ul>
        </section>
        <section className="rounded-3xl bg-white p-6 shadow-sm ring-1 ring-navy-100 sm:p-8">
          <div role="tablist" className="flex gap-1 rounded-2xl bg-navy-100 p-1">
            {tab("signIn", t.auth.signInTab)}
            {tab("register", t.auth.registerTab)}
          </div>
          <form onSubmit={submit} className="mt-6 space-y-4" noValidate>
            {mode === "register" ? (
              <label className="block">
                <span className="mb-1 block text-sm font-semibold text-navy-800">{t.auth.name}</span>
                <input
                  className={field}
                  value={name}
                  autoComplete="name"
                  maxLength={100}
                  onChange={(event) => setName(event.target.value)}
                  required
                />
              </label>
            ) : null}
            <label className="block">
              <span className="mb-1 block text-sm font-semibold text-navy-800">{t.auth.phone}</span>
              <input
                className={field}
                type="tel"
                inputMode="tel"
                autoComplete="tel-national"
                dir="ltr"
                placeholder="98765 43210"
                value={phone}
                maxLength={16}
                onChange={(event) => setPhone(event.target.value)}
                required
              />
              <span className="mt-1 block text-xs text-navy-700">{t.auth.phoneHelp}</span>
            </label>
            <label className="block">
              <span className="mb-1 block text-sm font-semibold text-navy-800">{t.auth.pin}</span>
              <input
                className={`${field} tracking-[0.5em]`}
                type="password"
                inputMode="numeric"
                autoComplete={mode === "register" ? "new-password" : "current-password"}
                dir="ltr"
                pattern="[0-9]*"
                maxLength={6}
                value={pin}
                onChange={(event) => setPin(event.target.value.replace(/\D/g, ""))}
                required
              />
              {mode === "register" ? <span className="mt-1 block text-xs text-navy-700">{t.auth.pinHelp}</span> : null}
            </label>
            {mode === "register" ? (
              <label className="flex gap-3 rounded-2xl bg-cream-100 p-3 text-sm text-navy-800">
                <input
                  type="checkbox"
                  className="mt-1 h-5 w-5 shrink-0 accent-navy-800"
                  checked={consent}
                  onChange={(event) => setConsent(event.target.checked)}
                />
                <span>{t.auth.consent}</span>
              </label>
            ) : null}
            {error ? (
              <p role="alert" className="rounded-xl bg-danger-50 px-3 py-2 text-sm font-semibold text-danger-700">
                {error}
              </p>
            ) : null}
            <button
              type="submit"
              disabled={working}
              className="min-h-12 w-full rounded-2xl bg-brass-700 text-lg font-bold text-white shadow-md transition hover:bg-brass-500 disabled:opacity-60"
            >
              {working ? t.auth.working : mode === "register" ? t.auth.submitRegister : t.auth.submitSignIn}
            </button>
            <p className="text-center text-xs text-navy-700">{t.auth.noOtp}</p>
          </form>
        </section>
      </main>
    </AppShell>
  );
}
