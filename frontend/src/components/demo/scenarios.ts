import type { DemoScenarioId } from "../../i18n/locales/en";
import type { FactKind, FactName, FactValue } from "../../lib/types";

export type DemoStep =
  | { type: "say"; text: string }
  | { type: "answer"; fact: FactName; kind: FactKind; value: FactValue }
  | { type: "document"; fact: FactName; kind: FactKind; value: FactValue; statement: string };

export interface DemoScenario {
  id: DemoScenarioId;
  steps: DemoStep[];
}

export const DEMO_SCENARIOS: DemoScenario[] = [
  {
    id: "handicraft",
    steps: [
      { type: "say", text: "Main Moradabad mein peetal ka artware haath se banata hoon." },
      { type: "say", text: "Jaipur aur Delhi bhi bhejta hoon." },
      { type: "say", text: "Saal ka turnover 15 lakh hai." },
      { type: "say", text: "Amazon ya kisi online site pe nahi bechta." },
      { type: "answer", fact: "hsn_code", kind: "hsn", value: "741980" },
    ],
  },
  {
    id: "machine",
    steps: [
      { type: "say", text: "Main Moradabad mein peetal ke showpiece banata hoon, Jaipur bhejta hoon." },
      { type: "say", text: "Turnover 25 lakh hai." },
      { type: "say", text: "Machine se press karta hoon, online nahi bechta." },
    ],
  },
  {
    id: "local",
    steps: [
      { type: "say", text: "Main sirf Moradabad mein maal bechta hoon." },
      { type: "say", text: "Saal ka 25 lakh ka turnover hai." },
      { type: "say", text: "Online nahi bechta." },
    ],
  },
  {
    id: "ecommerce",
    steps: [
      { type: "say", text: "Moradabad mein brass ke diye banata hoon." },
      { type: "say", text: "Meesho pe bechta hoon, sirf UP mein hi." },
      { type: "say", text: "Turnover 8 lakh hai." },
    ],
  },
  {
    id: "conflict",
    steps: [
      { type: "say", text: "Main Moradabad mein peetal artware haath se banata hoon, Jaipur bhejta hoon." },
      { type: "say", text: "Turnover 15 lakh hai, online nahi bechta." },
      { type: "answer", fact: "hsn_code", kind: "hsn", value: "741980" },
      {
        type: "document",
        fact: "annual_turnover",
        kind: "money",
        value: 3_200_000,
        statement: "Total sales FY 2025-26: Rs 32,00,000",
      },
    ],
  },
  {
    id: "mixed",
    steps: [
      { type: "say", text: "Main Moradabad mein brass ka saman bhi bechta hoon aur polishing ki service bhi deta hoon." },
      { type: "say", text: "Delhi bhi bhejta hoon, turnover 18 lakh." },
    ],
  },
];
