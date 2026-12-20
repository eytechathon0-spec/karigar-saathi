# Implementation plan

This plan follows the phase order of the project brief. Phases 1 and 2 are implemented; each later
phase is reviewed before it starts.

## 1. Starting point

The repository was created from scratch. There was no existing code to preserve.

## 2. Phases

| Phase | Deliverables | Depends on |
| --- | --- | --- |
| 1. Setup | FastAPI app factory, settings, structured logging with redaction, rate limiting, error format, SQLAlchemy models, Alembic migration, Supabase-ready configuration, frontend scaffold, CI | – |
| 2. Rules engine | Fact catalog and fact sheet, eight YAML rule files, `evaluate_gst_pathway`, four verdicts, tests for every rule and all six scenarios, `/api/gst/evaluate` | 1 |
| 3. RAG | PDF ingestion with page numbers, chunking, sentence-transformers embeddings, ChromaDB (local) or pgvector (Supabase), retrieval that returns only stored clauses, citation validation | 2 |
| 4. AI extraction | Gemini Flash-Lite client with Groq fallback, strict JSON schema, validation and retry, glossary normaliser with multiple meanings, conflict detection through the fact sheet | 2 |
| 5. Voice | Bhashini ASR and TTS, Faster-Whisper fallback, optional Sarvam, language selection (Hindi, Urdu, Hinglish), latency logging | 4 |
| 6. OCR | Upload validation, in-memory reading with no storage, OpenCV preprocessing, Tesseract (Hindi and English), field extraction for PAN, Aadhaar (masked), rent agreement, electricity bill and sales register, document statuses | 2 |
| 7. Frontend | Authentication, dashboard, voice assistant, Live State Panel with manual edits, pathway indicator, document checklist, reports, PWA, RTL for Urdu | 3–6 |
| 8. Reports | Readiness pack, mock REG-01 field sheet and escalation report as PDF (ReportLab, no system libraries) and JSON | 2, 6 |
| 9. Deployment | Hugging Face Spaces (Docker), Vercel, Supabase, GitHub Actions, production smoke tests | all |

## 3. Dependencies and API keys

| Service | Used for | Phase | Key or setting |
| --- | --- | --- | --- |
| Supabase Postgres | Database | 1 | `KS_DATABASE_URL` |
| Supabase Storage | Uploaded documents | 6 | `KS_SUPABASE_URL`, `KS_SUPABASE_SERVICE_ROLE_KEY` |
| Gemini API | Fact extraction | 4 | `KS_GEMINI_API_KEY` |
| Groq | Extraction fallback | 4 | `KS_GROQ_API_KEY` |
| Bhashini (ULCA) | ASR and TTS | 5 | `KS_BHASHINI_USER_ID`, `KS_BHASHINI_API_KEY` |
| Sarvam AI | Optional voice fallback | 5 | `KS_SARVAM_API_KEY` |
| JWT | Session authentication | 7 | `KS_JWT_SECRET` |

Every key is read from the environment on the backend only. Without a key, the related feature is
reported as unavailable by `/api/health` and the rest of the system keeps working.

## 4. Database schema

Implemented in `backend/app/db/models.py` and migration `0001`.

| Table | Columns | Notes |
| --- | --- | --- |
| `users` | id, name, preferred_language, created_at | Authentication columns are added in Phase 7 with their own migration |
| `sessions` | id, user_id, session_status, current_pathway, created_at, updated_at | `user_id` is nullable so an artisan can start without an account |
| `business_profiles` | id, session_id, business_name, business_type, annual_turnover, state, district, product_category, updated_at | One per session |
| `business_facts` | id, session_id, sequence, field_name, field_value, candidates, confidence, status, source_type, source_reference, original_statement, declared_unknown, updated_at | Append-only: one row per observation, so the full fact history is kept |
| `documents` | id, session_id, document_type, storage_path, ocr_result, confidence, verification_status, created_at | |
| `gst_decisions` | id, session_id, status, pathway, verdict, matched_rules, citations, decision, ruleset_version, created_at | Stores the full decision and the ruleset version used |
| `audit_logs` | id, session_id, event_type, input_data, output_data, timestamp | Redacted before storage |

Additions to the brief's schema: `sequence`, `candidates`, `original_statement` and `declared_unknown`
on `business_facts` keep history, uncertainty and the user's own words; `status`, `decision` and
`ruleset_version` on `gst_decisions` make every past decision reproducible.

## 5. Fact schema

Defined in `backend/app/domain/catalog.py` and `backend/app/domain/facts.py`.

Each fact has a kind (text, money, count, percentage, boolean, choice, list or HSN), a label and a
question priority. Each observation records the value or candidate values, source type (spoken,
typed, document, manual edit), source reference, original statement, confidence and time.

Fact status follows these rules:

| Situation | Status |
| --- | --- |
| Nothing said yet | `pending` |
| Clear value from one channel, or a correction in the same channel | `confirmed` |
| Ambiguous statement, candidate values, low-confidence evidence, or "I don't know" | `uncertain` |
| Spoken and documented values disagree beyond tolerance (10% for money) | `conflicting` |
| User edits the value manually | `confirmed`, clears any conflict |

The Phase 4 extraction schema maps onto observations:

```json
{
  "facts": [
    {"field": "annual_turnover", "value": 2500000, "candidates": [], "confidence": 0.95,
     "evidence": "Saal ka turnover lagbhag 25 lakh hai"},
    {"field": "inter_state_sales", "value": true, "candidates": [], "confidence": 0.9,
     "evidence": "Jaipur mein bhi maal bhejta hoon"},
    {"field": "supply_category", "value": null, "candidates": ["goods", "job_work"], "confidence": 0.5,
     "evidence": "party ka maal"}
  ],
  "inter_state_destinations": ["Rajasthan"],
  "original_statement": "…"
}
```

The extractor never returns a verdict, and every field it returns is validated against the fact
catalog before it reaches the fact sheet.

## 6. Rules engine interface

```python
from app.domain.facts import FactSheet
from app.engine import evaluate_gst_pathway

decision = evaluate_gst_pathway(facts: FactSheet, as_of: date | None = None) -> GSTDecision
```

`GSTDecision` contains the status (`DETERMINED`, `INCOMPLETE`, `HUMAN_REVIEW`), the pathway, the
registration result, composition and Rule 14A options with their own verdicts, requirements such as
PAN and Aadhaar authentication, open questions with the next question, conflicts with every source,
unresolved cases with questions for a CA, escalation reasons, matched rule IDs, citations, the ruleset
version and the evaluation date.

Verdicts are `APPLICABLE`, `CONDITIONAL`, `NOT_APPLICABLE` and `UNRESOLVED`.

## 7. Safety boundaries

- No code path submits, files or authenticates with the GST portal.
- The LLM extracts facts only; the rules engine alone produces verdicts.
- A missing fact is never treated as false.
- A decision that depends on a conflicting fact is never final.
- Every verdict carries a citation; a decision without one is escalated with
  "Official supporting source not found. Human verification required."
- PAN and Aadhaar numbers are masked in logs.
