import { useId, useState, type FormEvent } from "react";
import { format } from "../../i18n/languages";
import { useI18n } from "../../i18n/useI18n";
import { choiceLabel, formatHsn, formatValue, toRupees } from "../../lib/format";
import type { FactKind, FactName, FactValue, HsnSuggestion } from "../../lib/types";

interface ValueInputProps {
  fact: FactName;
  kind: FactKind;
  choices: string[];
  states: string[];
  candidates?: FactValue[];
  candidateLabels?: string[];
  suggestion?: HsnSuggestion | null;
  initial?: FactValue;
  disabled?: boolean;
  allowUnknown?: boolean;
  onSubmit: (value: FactValue) => void;
  onUnknown?: () => void;
}

const chip =
  "inline-flex min-h-11 items-center justify-center gap-2 rounded-full border border-ink-700/30 bg-surface px-4 text-sm font-semibold text-ink-800 transition hover:border-ink-700 hover:bg-ink-50 disabled:cursor-not-allowed disabled:opacity-50";
const primaryChip =
  "inline-flex min-h-11 items-center justify-center gap-2 rounded-full bg-ink-800 px-5 text-sm font-semibold text-paper-50 transition hover:bg-ink-700 disabled:cursor-not-allowed disabled:opacity-50";
const field =
  "min-h-11 rounded-xl border border-ink-700/30 bg-surface px-3 text-base text-ink-900 placeholder:text-ink-700/50 focus:border-ink-700 disabled:opacity-50";

type Unit = "lakh" | "crore" | "rupees";

function initialMoney(value: FactValue): { amount: string; unit: Unit } {
  if (typeof value !== "number") return { amount: "", unit: "lakh" };
  if (value >= 10_000_000) return { amount: String(value / 10_000_000), unit: "crore" };
  if (value >= 100_000) return { amount: String(value / 100_000), unit: "lakh" };
  return { amount: String(value), unit: "rupees" };
}

export function ValueInput({
  fact,
  kind,
  choices,
  states,
  candidates = [],
  candidateLabels,
  suggestion,
  initial = null,
  disabled = false,
  allowUnknown = false,
  onSubmit,
  onUnknown,
}: ValueInputProps) {
  const { t } = useI18n();
  const inputId = useId();
  const money = initialMoney(initial);
  const [amount, setAmount] = useState(money.amount);
  const [unit, setUnit] = useState<Unit>(money.unit);
  const [text, setText] = useState(
    initial === null || typeof initial === "boolean"
      ? ""
      : Array.isArray(initial)
        ? initial.join(", ")
        : String(initial),
  );

  const unknownButton =
    allowUnknown && onUnknown ? (
      <button type="button" className={chip} disabled={disabled} onClick={onUnknown}>
        {t.common.dontKnow}
      </button>
    ) : null;

  const candidateButtons = candidates.map((candidate, index) => (
    <button
      key={`${String(candidate)}-${index}`}
      type="button"
      className={primaryChip}
      disabled={disabled}
      onClick={() => onSubmit(candidate)}
    >
      {formatValue(kind, candidate, t)}
      {candidateLabels?.[index] ? <span className="font-normal opacity-80">· {candidateLabels[index]}</span> : null}
    </button>
  ));

  if (kind === "boolean") {
    return (
      <div className="flex flex-wrap gap-2">
        <button type="button" className={primaryChip} disabled={disabled} onClick={() => onSubmit(true)}>
          {t.common.yes}
        </button>
        <button type="button" className={primaryChip} disabled={disabled} onClick={() => onSubmit(false)}>
          {t.common.no}
        </button>
        {unknownButton}
      </div>
    );
  }

  if (kind === "choice") {
    return (
      <div className="flex flex-wrap gap-2">
        {choices.map((choice) => (
          <button
            key={choice}
            type="button"
            className={initial === choice ? primaryChip : chip}
            disabled={disabled}
            onClick={() => onSubmit(choice)}
          >
            {choiceLabel(choice, t)}
          </button>
        ))}
        {unknownButton}
      </div>
    );
  }

  const submitText = (event: FormEvent) => {
    event.preventDefault();
    const trimmed = text.trim();
    if (!trimmed) return;
    if (kind === "text_list") {
      onSubmit(
        trimmed
          .split(",")
          .map((part) => part.trim())
          .filter(Boolean),
      );
      return;
    }
    if (kind === "count" || kind === "percentage") {
      const number = Number(trimmed);
      if (!Number.isFinite(number) || number < 0) return;
      onSubmit(Math.round(number));
      return;
    }
    if (kind === "hsn") {
      onSubmit(trimmed.replace(/[\s.-]/g, ""));
      return;
    }
    onSubmit(trimmed);
  };

  if (kind === "money") {
    const submitMoney = (event: FormEvent) => {
      event.preventDefault();
      const number = Number(amount.replace(/,/g, ""));
      if (!Number.isFinite(number) || number < 0 || amount.trim() === "") return;
      onSubmit(toRupees(number, unit));
    };
    return (
      <div className="flex flex-col gap-2">
        {candidateButtons.length ? <div className="flex flex-wrap gap-2">{candidateButtons}</div> : null}
        <form className="flex flex-wrap items-center gap-2" onSubmit={submitMoney}>
          <label htmlFor={inputId} className="sr-only">
            {t.chat.amountPlaceholder}
          </label>
          <input
            id={inputId}
            className={`${field} w-32`}
            inputMode="decimal"
            placeholder={t.chat.amountPlaceholder}
            value={amount}
            disabled={disabled}
            onChange={(event) => setAmount(event.target.value)}
          />
          <select
            aria-label={t.chat.amountPlaceholder}
            className={`${field} w-auto`}
            value={unit}
            disabled={disabled}
            onChange={(event) => setUnit(event.target.value as Unit)}
          >
            <option value="lakh">{t.units.lakh}</option>
            <option value="crore">{t.units.crore}</option>
            <option value="rupees">{t.units.rupees}</option>
          </select>
          <button type="submit" className={primaryChip} disabled={disabled || amount.trim() === ""}>
            {t.common.submit}
          </button>
          {unknownButton}
        </form>
      </div>
    );
  }

  if (kind === "count") {
    return (
      <div className="flex flex-wrap gap-2">
        {[0, 1, 2, 3].map((value) => (
          <button
            key={value}
            type="button"
            className={initial === value ? primaryChip : chip}
            disabled={disabled}
            onClick={() => onSubmit(value)}
          >
            {value}
          </button>
        ))}
        {unknownButton}
      </div>
    );
  }

  if (fact === "state") {
    const suggested = candidates.filter((candidate): candidate is string => typeof candidate === "string");
    return (
      <div className="flex flex-col gap-2">
        {suggested.length ? (
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-sm font-semibold text-ink-800">{t.chat.didYouMean}</span>
            {suggested.map((state) => (
              <button
                key={state}
                type="button"
                className={primaryChip}
                disabled={disabled}
                onClick={() => onSubmit(state)}
              >
                {state}
              </button>
            ))}
          </div>
        ) : null}
      <form
        className="flex flex-wrap items-center gap-2"
        onSubmit={(event) => {
          event.preventDefault();
          if (text) onSubmit(text);
        }}
      >
        <label htmlFor={inputId} className="sr-only">
          {t.chat.chooseState}
        </label>
        <select
          id={inputId}
          className={`${field} w-auto min-w-56`}
          value={text}
          disabled={disabled}
          onChange={(event) => setText(event.target.value)}
        >
          <option value="">{t.chat.chooseState}</option>
          {states.map((state) => (
            <option key={state} value={state}>
              {state}
            </option>
          ))}
        </select>
        <button type="submit" className={primaryChip} disabled={disabled || !text}>
          {t.common.submit}
        </button>
        {unknownButton}
      </form>
      </div>
    );
  }

  const placeholder =
    kind === "hsn" ? t.chat.hsnPlaceholder : kind === "percentage" ? "0–100" : t.chat.textPlaceholder;

  return (
    <div className="flex flex-col gap-2">
      {suggestion ? (
        <button
          type="button"
          className="flex min-h-11 flex-col items-start gap-0.5 rounded-2xl border border-brass-500 bg-brass-50 px-4 py-2 text-start text-sm text-ink-900 transition hover:bg-brass-100 disabled:opacity-50"
          disabled={disabled}
          onClick={() => onSubmit(suggestion.hsn)}
        >
          <span className="text-xs font-semibold text-brass-700">{t.chat.suggested}</span>
          <span className="text-base font-bold tabular-nums tracking-wide">{formatHsn(suggestion.hsn)}</span>
          <span lang="en" dir="ltr" className="text-ink-700">
            {suggestion.description} · {format(t.chat.rate, { rate: suggestion.rate_percent })}
          </span>
        </button>
      ) : null}
      {candidateButtons.length ? <div className="flex flex-wrap gap-2">{candidateButtons}</div> : null}
      <form className="flex flex-wrap items-center gap-2" onSubmit={submitText}>
        <label htmlFor={inputId} className="sr-only">
          {placeholder}
        </label>
        <input
          id={inputId}
          className={`${field} ${kind === "text" || kind === "text_list" ? "w-full max-w-sm" : "w-44"}`}
          inputMode={kind === "hsn" || kind === "percentage" ? "numeric" : "text"}
          placeholder={placeholder}
          value={text}
          disabled={disabled}
          onChange={(event) => setText(event.target.value)}
        />
        <button type="submit" className={primaryChip} disabled={disabled || !text.trim()}>
          {t.common.submit}
        </button>
        {unknownButton}
      </form>
    </div>
  );
}
