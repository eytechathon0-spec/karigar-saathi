# Karigar Saathi

Voice-first GST registration navigator for small brass handicraft makers in Moradabad, Uttar Pradesh.
Built for EY Techathon 7.0, Problem Statement 3.

> **DRAFT ONLY – NOT SUBMITTED TO ANY GOVERNMENT PORTAL.**
> Karigar Saathi never files, submits or authenticates anything with the GST portal and never states
> that a business is GST-approved. Every output is a readiness aid for the artisan and their CA.

## What it does

An artisan describes the business by typing or speaking. The system extracts business facts, asks one
follow-up question at a time, and a deterministic, versioned rules engine decides the GST registration
pathway with a citation for every verdict. Conflicting or legally uncertain cases are routed to a CA
instead of being guessed.

The artisan can then photograph a bill, rent agreement or sales register. The document is read on the
server, checked against the official document list for a proprietor, and compared with what was said:
a sales register that disagrees with the turnover the artisan gave sends the case to a CA. The result,
a draft REG-01 field sheet, the document checklist and the questions for a CA can be downloaded as a
PDF marked DRAFT ONLY on every page.

When the result says registration is required, the assistant goes on to collect every detail of FORM
GST REG-01 for a proprietor, tab by tab as on the GST portal, and produces a mock application. When
registration is not required, there is nothing to fill and the result explains why.

The interface is available in nine languages: English, हिन्दी, Hinglish, اردو (right to left), বাংলা,
मराठी, ગુજરાતી, தமிழ் and తెలుగు. Every question can also be answered by tapping an option, so the
assistant is usable in any of these languages even where free-text understanding is not yet available.

| Pathway | When it applies |
| --- | --- |
| Registration not required | Goods sold only within the State, turnover within the State limit |
| Handicraft exemption | Notified handicrafts made predominantly by hand, sold to other States, within the handicraft limit |
| E-commerce enrolment | Goods sold online only within one State, within the limit (Notification 34/2023-CT) |
| Regular REG-01 | Any compulsory or above-threshold case |
| Composition scheme | Offered as an option when regular registration is required and every condition is met |
| Rule 14A simplified registration | Offered as an option from 1 November 2025 when its conditions are met |
| Human review | Conflicting facts, unknown classification or an unresolved legal question |

## Project status

| Phase | Scope | Status |
| --- | --- | --- |
| 1 | Project setup, configuration, FastAPI, database models and migrations | Done |
| 2 | Fact schema, YAML rulebook, deterministic rules engine, tests for all six scenarios | Done |
| 2.5 | Demo assistant: rule-based Hinglish and Hindi fact extraction, conversation sessions, multilingual chat UI with voice input, Live State Panel, result card with citations, DEMO DATA scenarios | Done |
| 2.6 | Whisper speech recognition (Groq, optional local faster-whisper, browser fallback), confirmation of unclear transcripts, evaluation suite with baseline and held-out set | Done |
| 2.7 | Accounts (mobile number and PIN), saved assessments, policy-change alerts with re-evaluation, DEMO DATA policy simulations, data export and deletion, refreshed interface | Done |
| 2.8 | Gemini fact extraction for all nine languages, grounded in the user's own words, merged with the rules and checked against them; multilingual evaluation set | Done |
| 3 | RAG knowledge base over official notifications | Planned |
| 4 | Gemini explanations in the user's language (the decision stays with the rulebook) | Planned |
| 5 | Bhashini ASR and TTS as the first voice provider for Indian languages, with Whisper and Gemini as fallbacks | Done |
| 6 | Document upload, OCR, masked identifiers and the CBIC Circular 257/03/2026-GST checklist | Done |
| 7 | OTP verification of mobile numbers, email or WhatsApp alerts | Planned |
| 8 | Readiness pack as PDF and JSON: result, draft REG-01 field sheet, checklist, questions for a CA | Done |
| 8.1 | Mock FORM GST REG-01: every field for a proprietor, asked by voice or typing, checked, and drafted as a PDF | Done |
| 9 | Integration and deployment | CI ready |

The full plan, database schema, fact schema and engine interface are in
[docs/IMPLEMENTATION_PLAN.md](docs/IMPLEMENTATION_PLAN.md).

## Repository layout

```
karigar-saathi/
├── backend/
│   ├── app/
│   │   ├── accounts/       sign-in, PIN hashing, tokens, saved assessments, in-memory and SQL stores
│   │   ├── api/            HTTP layer: routes, middleware, error handling
│   │   ├── core/           settings, logging with PAN/Aadhaar redaction, rate limiting
│   │   ├── db/             SQLAlchemy models and session management
│   │   ├── documents/      file checks, OpenCV clean-up, Tesseract OCR, document reader, checklist
│   │   ├── domain/         fact catalog, fact sheet with history and conflicts, decision models
│   │   ├── engine/         rulebook loader, three-valued conditions, evaluator
│   │   ├── extraction/     rule-based fact extraction from English, Hindi and Hinglish text
│   │   ├── speech/         Whisper transcription (Groq or local), domain prompts, quality checks
│   │   ├── understanding/  Gemini fact extraction, evidence checks, merging with the rules
│   │   ├── schemas/        request and response models
│   │   ├── policy/         rulebook change detection, re-evaluation, DEMO DATA scenarios
│   │   ├── reports/        readiness pack model and the DRAFT ONLY PDF
│   │   ├── services/       evaluation, conversation sessions and the session store
│   │   └── main.py         FastAPI application factory
│   ├── rules/              versioned YAML rulebook (8 files) and the document checklist
│   ├── evaluation/         extraction and speech benchmarks, recording guide, reports
│   ├── migrations/         Alembic migrations
│   ├── tests/              unit, scenario, API and database tests
│   └── Dockerfile          Hugging Face Spaces image
├── frontend/
│   └── src/
│       ├── components/     chat, quick answers, fact panel, result plate, documents, demo scenarios, layout
│       ├── hooks/          assessment state, speech recognition, catalog
│       ├── i18n/           language provider and nine locale files
│       ├── lib/            API client, types, formatting, reply composer, speech helpers
│       └── pages/          home, assessment, not found
├── docs/                   implementation plan
└── .github/workflows/      CI
```

## Run it locally

### Prerequisites

- Python 3.11 or newer
- Node.js 20 or newer
- Git
- Tesseract OCR with English and Hindi, for reading photos of documents
  (Ubuntu: `sudo apt install tesseract-ocr tesseract-ocr-hin poppler-utils`; macOS:
  `brew install tesseract tesseract-lang poppler`; Windows: the UB Mannheim installer, with Hindi
  selected). PDFs with a text layer are read without it.

### 1. Backend

```bash
cd backend
python -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
cp .env.example .env                 # Windows: copy .env.example .env
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

Open the interactive API documentation at <http://localhost:8000/api/docs>.

The default database is a local SQLite file. To use Supabase Postgres, set the session pooler
connection string from your Supabase project and run the migration again:

```bash
KS_DATABASE_URL=postgresql+psycopg://postgres.<project-ref>:<password>@aws-0-<region>.pooler.supabase.com:5432/postgres?sslmode=require
alembic upgrade head
```

### 2. Frontend

In a second terminal:

```bash
cd frontend
cp .env.example .env
npm install
npm run dev
```

Open <http://localhost:5173>. The interface opens in a dark theme; the sun and moon button in the header switches to light and remembers the choice. The home page lets you pick a language and shows whether the backend is
online. **Start assessment** opens the assistant at `/assess`. In development, Vite forwards `/api` to
`http://localhost:8000`.

Shortcuts from the repository root: `make install`, `make migrate`, `make dev-backend`,
`make dev-frontend`, `make test`, `make lint`, `make eval`.

## Test the prototype

### Automated tests

```bash
cd backend
pytest
```

The suite covers:

- every YAML rule, with a meta-test that fails if a rule is added without a test case
- all six required demonstration scenarios, seeded from `tests/fixtures/demo_scenarios.yaml` (DEMO DATA)
- missing information, uncertain and conflicting facts, low-confidence evidence and manual corrections
- rulebook validation: missing files, invalid YAML, unknown facts or thresholds, missing citations, duplicate IDs
- PAN and Aadhaar redaction in logs, rate limiting and settings
- API endpoints, error format, rate limiting and body size limits
- Alembic migration against the SQLAlchemy models, upgrade and downgrade

Lint and format checks: `ruff check .` and `ruff format --check .`. Frontend type check and build:
`npm run build` in `frontend/`.

### Try the assistant

1. Start the backend and the frontend as above and open <http://localhost:5173>.
2. Pick a language and press **Start assessment**.
3. Type, or press the microphone and say (Chrome or Edge):
   *Main Moradabad mein peetal ka artware haath se banata hoon. Jaipur bhi bhejta hoon.*
   The fact panel fills in the State, district, product, how the goods are made and the other State.
4. The assistant asks for the yearly turnover. Type *15 lakh*, or just *15* and confirm the suggested ₹15 lakh.
5. Answer *online nahi bechta* or tap **No**.
6. Tap the suggested HSN code 7419 80. The result card shows **Handicraft exemption (with conditions)**,
   the PAN and e-way bill requirements and the notifications they come from.
7. Press **Edit** next to *How goods are made*, choose **By machine** and watch the result change to
   regular registration.

The **Demo scenarios** panel (marked DEMO DATA) plays six complete conversations:

| Scenario | Expected result |
| --- | --- |
| Handmade brass, ships to Jaipur | Handicraft exemption, with PAN and e-way bill conditions |
| Machine-pressed brass | Regular GST registration (REG-01) |
| Sells only in Moradabad, ₹25 lakh | Registration not required |
| Meesho seller within UP, ₹8 lakh | E-commerce enrolment without GSTIN |
| Spoken ₹15 lakh vs sales register ₹32 lakh | CA review with both values; tap one to resolve it |
| Goods plus polishing service | CA review, mixed supplier is an unresolved legal question |

The same scripts run in the backend test suite (`tests/scenarios/test_demo_conversations.py`), so the
demo cannot drift away from the engine.

Phrases the extractor understands include amounts such as *15 lakh*, *1.5 crore*, *₹32,00,000*,
*dedh lakh* and *mahine ka 2 lakh* (annualised), places and cities in Roman or Devanagari script,
*haath se* / *machine se* / *dono*, marketplace names, *dusre state*, *sirf local*, *PAN card hai*,
*pata nahi* (recorded as unknown, never as no) and short answers such as *haan* or *nahi* to the
current question. Anything it cannot read is left untouched and the quick-answer buttons remain.

### Accounts and policy alerts

1. Finish an assessment and press **Sign in to save this result and get alerts**.
2. Create an account with a 10-digit mobile number, a 4 to 6 digit PIN and your name, and tick the consent box.
3. Press **Save and get alerts**. The result and the facts behind it are stored.
4. Open **My account** from the header. Under **Try a policy change** (DEMO DATA) press **Apply** next to
   *Handicraft inter-State limit lowered to ₹10 lakh*. A handmade brass seller with ₹15 lakh turnover gets an
   alert: *Handicraft exemption → Regular GST registration from 1 April 2027*, with the new requirements and
   the legal explanation. The bell in the header shows the unread count.
5. **Continue** reopens the saved assessment in the chat, so any fact can be corrected.

How real alerts work: every time the backend starts it compares the rulebook version with the last one it
checked. If the YAML rules changed, it re-evaluates every saved assessment with the new rules and creates an
alert only for users whose result or requirements actually changed. Nothing else is sent.

Privacy: registration needs explicit consent; PINs are stored as scrypt hashes; PAN and Aadhaar numbers are
masked before anything is stored; the phone number is shown masked; **Download my data** exports everything
held about the user and **Delete my account** removes the account, saved assessments and alerts. Five wrong
PINs lock the account for 15 minutes, and obvious PINs such as 1234 are refused.

### Understanding every language (Gemini)

The rule-based extractor reads English, Hindi and Hinglish. With a Gemini key the assistant also understands
Tamil, Telugu, Bengali, Marathi, Gujarati and Urdu, and messy phrasing in any language.

1. Create a free API key at <https://aistudio.google.com/apikey>.
2. Add `KS_GEMINI_API_KEY=...` to `backend/.env` and restart the backend.
3. The chat footer changes to *Type or speak in any of the nine languages*.

How it stays safe:

- **Gemini only extracts facts. The rulebook still makes every decision.** Gemini never sees the rules or the
  result.
- Gemini must quote the exact words that state each fact. If the quote is not in the user's message, the fact is
  thrown away. Every value is validated: unknown States, impossible percentages and invalid choices are dropped.
- Gemini's confidence is capped at 85%. If Gemini and the rules disagree on a fact, the assistant uses neither
  and asks the user to choose.
- In `auto` mode (the default) Gemini is called only when the message is in a language or script the rules do
  not read, or when the rules understood nothing. Most Hinglish turns never leave the server.
- PAN and Aadhaar numbers are masked before anything is sent, and only the current message is sent.
- If Gemini fails or times out, the assistant carries on with the rules alone.
- Facts read by Gemini carry an **AI** tag in the chat, and each turn records the model, latency and tokens.

Data note: on Gemini's free tier Google may use submitted content to improve its products and asks developers
not to send sensitive or personal information. Use a paid key before real users enter real business details.

Evaluation: `python -m evaluation.run_extraction_eval --set multilingual` shows the rules alone reach 3% recall on
18 utterances in the six other languages. Add `--llm` to score rules plus Gemini on the same set and write
`reports/extraction_multilingual_llm.md`.

### Reading replies aloud

Replies are read aloud with the device's own voice when it has one for the chosen language. Most
computers only have English and Hindi voices, so for the other languages the server reads the reply
with Gemini text-to-speech (`gemini-3.8-flash-lite-tts`), using the same `KS_GEMINI_API_KEY`.

| Language | Voice used |
| --- | --- |
| English, Hindi | The device voice; Gemini only if the device has none |
| Hinglish | Gemini first, because an English voice mispronounces romanised Hindi |
| Bengali, Marathi, Gujarati, Tamil, Telugu | Gemini when the device has no voice for the language |
| Urdu | Gemini is tried, but Urdu is not in Gemini's published language list |

Repeated replies are served from a cache, each visitor is limited to 20 new read-aloud requests a
minute, and text is cut to 600 characters. If no voice is available the chat says so instead of
staying silent. Without a Gemini key, read-aloud works only for languages the device has a voice for.

### Documents and the readiness pack

On the assessment page, open **Documents** and add a photo or PDF. Sample pages marked DEMO DATA can
be generated with:

```bash
cd backend
python -c "from tests.document_images import BILL, SALES, RENT, jpeg_bytes; [open(f'{n}.jpg','wb').write(jpeg_bytes(l)) for n, l in (('bill', BILL), ('sales', SALES), ('rent', RENT))]"
```

| Document | What is read | Fact offered |
| --- | --- | --- |
| PAN card | PAN (masked), holder type, name | PAN available, owner name |
| Electricity or water bill, property tax receipt | Name, address, PIN code, bill date | State, district |
| Rent agreement, Annexure V undertaking, consent letter | Address, rent, validity, registration | Premises status |
| Cancelled cheque, passbook, statement | IFSC, account number (masked) | None |
| Sales register | Total, financial year | Annual turnover |
| Aadhaar | Last four digits only | Aadhaar available |

How it stays safe:

- The file is checked by its contents (JPEG, PNG, WebP or PDF, at most 8 MB and 3 pages), read in
  memory and discarded. Nothing is written to disk or a bucket, and the OCR text is never stored.
- PAN, Aadhaar and bank account numbers are masked before they leave the reader. Aadhaar is not an
  upload document for REG-01, so only its last four digits are kept and the user is told why.
- Facts read from a document are only offered. They enter the assessment when the user taps
  **Use these answers**, as observations with source `document`. A value that disagrees with what the
  user said becomes a conflict, and the rules engine sends the case to a CA.
- Low-quality photos are marked for review and their facts stay uncertain. Old bills, expired rent
  agreements, a firm's PAN used for a proprietorship and a PAN that cannot be read are flagged.

The checklist comes from `backend/rules/documents/registration_documents.yaml`, built from the
proprietorship checklist (Annexure II) and the list of proofs of the principal place of business
(Annexure III) in CBIC Circular No. 257/03/2026-GST of 26 October 2026. It changes with the premises
status (owned, rented, consent or shared) and every item carries its paragraph reference.

**Download draft pack (PDF)** builds the readiness pack: the result with its explanation, a draft
FORM GST REG-01 field sheet with each field marked Ready, Check, Missing or On portal, the document
checklist, every fact with where it came from, the questions for a CA, and the sources. Every page
carries DRAFT ONLY, NOT SUBMITTED TO ANY GOVERNMENT PORTAL, NOT GST APPROVAL.

### The mock application (FORM GST REG-01)

The application opens only when the rulebook's result is that registration is required. The chat then
shows **Fill my application**, and an **Application** panel asks for every detail of the form in nine
groups that follow the portal tabs: basic details (Part A), business details, the proprietor, the
principal place of business, goods and services, State-specific details, Aadhaar authentication, the
bank account (optional) and signing.

- The field list is in `backend/rules/forms/reg01_proprietorship.yaml`, taken from FORM GST REG-01 in
  the CGST Rules, 2017 (Part B, Forms) and the GST portal manual for a new registration. Each field
  cites its source.
- Answers from the conversation and from documents are filled in and labelled with where they came
  from. Suggestions, such as the reason for registering or the name split, are marked "please check".
- Composition and Rule 14A are shown as choices only when the rulebook says the option is open;
  otherwise they are fixed at No with the reason. Rule 14A with Aadhaar authentication set to No is
  flagged, as the portal requires Aadhaar for Rule 14A.
- Conditional fields follow the form: a passport number only for a non-citizen, addresses of other
  places only when there are any, an HSN code for goods, a service code (SAC 9988 suggested) for job
  work, and the electricity consumer number required in the seven States where the portal makes it
  mandatory.
- Every value is checked: PAN with P as the fourth letter, 10-digit mobile numbers, PIN codes, email,
  IFSC, HSN and SAC formats, real dates. The portal accepts English letters only, so a name typed in
  Hindi gets a one-tap English spelling.
- Each field has its own microphone. Spoken digits in English or Hindi ("nau aath saat…"), spoken
  email ("at the rate", "dot"), spelled-out PAN and IFSC, and names in Indian scripts are turned into
  the value, shown for the user to check, and saved only when the user taps Save.
- Only the last four digits of Aadhaar and of the bank account are kept. The PAN is shown masked in
  the app. Application details live only in the in-memory session: they are not logged and are not
  part of a saved assessment.

**Download draft application (PDF)** produces the mock REG-01 with every tab, each entry and where it
came from, the missing details listed at the top, the declaration the user will sign on the portal,
and the sources. Every page carries DRAFT ONLY, NOT SUBMITTED TO ANY GOVERNMENT PORTAL, NOT GST
APPROVAL. Nothing is ever submitted, and no OTP, password or portal login is ever asked for.

### Voice

Recording is built for short answers such as a State name. The microphone stays ready for 45 seconds
after each answer so the first syllable is not lost, recording continues for a moment after you tap
stop, and it ends by itself about a second after you stop speaking. Whisper is given a hint that
matches the question being asked: State names for the State question, amounts for turnover, yes and
no for yes-or-no questions. When the State question is being answered, the answer is matched against the fixed list of 36
States and Union Territories by sound, not spelling, in Latin, Devanagari, Bengali, Gujarati, Tamil
and Telugu script: "Aassam", "आसाम", "Bihaar", "Udisa" and "वेस्ट बंगाल" all land on the right State
even when Whisper is unsure of a one-word clip. A close call is offered as a one-tap suggestion
("Did you mean: Assam"), and words such as "haan", "nahi" or "goods" are never turned into a State.

The microphone button records audio in the browser and sends it to the backend, which transcribes it
with **Whisper large-v3 on Groq**. To turn it on:

1. Create a free API key at <https://console.groq.com>.
2. Put it in `backend/.env` as `KS_GROQ_API_KEY=...`. Never put it in the frontend or in Git.
3. Restart the backend. The chat footer changes from *Voice: browser speech recognition* to
   *Voice: Whisper (whisper-large-v3)*.

How a recording is handled:

- Whisper receives a short domain prompt (Moradabad, peetal, HSN, lakh, Meesho and so on) in the script of
  the chosen language, so these words come back spelled correctly.
- Empty audio and the phrases Whisper is known to invent on silence ("Thank you for watching", "धन्यवाद")
  are rejected as no speech.
- If Whisper's confidence is below 55%, or the clip looks like silence, the transcript is **not** used.
  The user sees "Did I hear this correctly?", can fix any word, and sends it.
- Facts taken from speech never get a higher confidence than the transcript itself.
- Each spoken message shows the model and confidence, and the API reports latency and estimated cost.

Without a key the app still works: if `requirements-voice-local.txt` is installed it runs faster-whisper
on the server (`KS_STT_PROVIDER=faster_whisper`), otherwise it falls back to the browser's speech
recognition in Chrome and Edge.

#### Bhashini (Government of India)

With Bhashini keys set, Bhashini is tried first for speech recognition in हिन्दी, বাংলা, मराठी,
ગુજરાતી, தமிழ், తెలుగు and اردو, and for reading replies aloud in हिन्दी, বাংলা, मराठी, ગુજરાતી,
தமிழ் and తెలుగు. English and Hinglish stay with Whisper and Gemini, which handle code-mixed speech
in Latin script better. If Bhashini is unreachable, refuses the key, is busy or has no model for a
language, the request moves to Whisper (speech) or Gemini (read-aloud) without the user noticing.

1. Sign in to the Bhashini dashboard and copy your credentials. Put them only in `backend/.env`:
   - with a user ID and ULCA API key: `KS_BHASHINI_USER_ID=...` and `KS_BHASHINI_API_KEY=...`. The
     backend makes the pipeline config call (MeitY pipeline `64392f96daac500b55c543cd` by default),
     reads the model for each language and the inference key from the answer, and caches them for an
     hour.
   - with only an inference API key: `KS_BHASHINI_INFERENCE_KEY=...`. The backend calls the Dhruva
     inference endpoint directly with the AI4Bharat models for each language.
2. Restart the backend. `GET /api/speech/status` then reports `bhashini+groq` (or `bhashini` alone).

Bhashini takes WAV or FLAC, so when it is active the browser converts each recording to 16 kHz mono WAV
before upload; Whisper accepts the same file. Bhashini returns no confidence score, so a Bhashini
transcript is used as heard; the State matching, the confirmation chips and the fact panel still let
the user correct it. Set `KS_BHASHINI_ENABLED=false` to switch Bhashini off without removing the keys,
or `KS_STT_PROVIDER=bhashini` to use only Bhashini for speech.

Cost: Groq charges USD 0.111 per hour of audio for Whisper large-v3 (USD 0.04 for large-v3-turbo), with a
10-second minimum per request. A ten-turn spoken assessment therefore costs about USD 0.003, well under one rupee.

### Evaluation

```bash
cd backend
python -m evaluation.run_extraction_eval          # text benchmark, runs offline
python -m evaluation.run_asr_eval                 # audio benchmark, needs recordings and a Groq key
```

`run_extraction_eval` scores the fact extractor against a keyword baseline on two sets of DEMO DATA
utterances written the way a speech recogniser returns them (Hinglish, Devanagari, English, recogniser
noise, negation, code-mixing, short answers and distractors):

| Set | Utterances | Karigar Saathi F1 | Keyword baseline F1 |
| --- | --- | --- | --- |
| Development (used while building the extractor) | 53 | 99.4% | 69.9% |
| Held-out (written afterwards, scored once, not tuned) | 25 | 96.7% | 61.5% |

The held-out number is the honest estimate. Every failed case is listed in `evaluation/reports/`.

`run_asr_eval` measures word and character error rate, fact accuracy on the transcripts, latency and
cost for your own recordings. It compares Whisper large-v3 with and without the domain prompt, and
against large-v3-turbo, and `--noise 0.03` adds pink noise to test noisy conditions. See
`evaluation/RECORDING_GUIDE.md` for the 15 sentences to record and how to write the manifest.
Recordings stay out of Git.

### Try the rules engine by hand

With the backend running, send business facts to the evaluation endpoint. This example is a
handmade brass artware seller shipping to other States with ₹30 lakh turnover:

```bash
curl -s http://localhost:8000/api/gst/evaluate \
  -H "Content-Type: application/json" \
  -d '{
    "as_of": "2026-12-20",
    "observations": [
      {"fact": "state", "value": "Uttar Pradesh", "source_type": "spoken"},
      {"fact": "supply_category", "value": "goods", "source_type": "spoken"},
      {"fact": "hsn_code", "value": "741980", "source_type": "typed"},
      {"fact": "manufacturing_method", "value": "handmade", "source_type": "spoken"},
      {"fact": "inter_state_sales", "value": true, "source_type": "spoken"},
      {"fact": "ecommerce_sales", "value": false, "source_type": "spoken"},
      {"fact": "annual_turnover", "value": 3000000, "source_type": "spoken"}
    ]
  }'
```

Expected result: `status` is `DETERMINED`, `pathway` is `REGULAR_REGISTRATION`, matched rule `HC-010`,
with the explanation *"The handicraft exemption ends at ₹20 lakh, not at the ₹40 lakh limit for
intra-State sellers."* Composition is `NOT_APPLICABLE` because of the inter-State sales, and Rule 14A is
`CONDITIONAL` until the number of registrations under the PAN is known.

Things to try next:

| Change | What you should see |
| --- | --- |
| `annual_turnover` to `1500000` | `HANDICRAFT_EXEMPTION`, with PAN and e-way bill conditions |
| `manufacturing_method` to `machine` | `REGULAR_REGISTRATION` at any turnover, rule `REG-020` |
| `manufacturing_method` to `mixed` | `INCOMPLETE`, next question `handmade_percentage` |
| Remove `annual_turnover` | `INCOMPLETE`, next question `annual_turnover`, no pathway |
| Add `{"fact": "annual_turnover", "value": 3200000, "source_type": "document"}` after a spoken ₹15 lakh | `HUMAN_REVIEW` with both values and their sources |
| `hsn_code` to `4420` (woodcraft) with ₹10 lakh turnover | `HUMAN_REVIEW`, classification not established |

`GET /api/gst/rules` lists every rule with its notification, clause, effective date and source URL.

## How the rules engine decides

- Rules live in `backend/rules/*.yaml`. Each rule has an ID, conditions, threshold, outcome,
  notification, clause, effective date, source URL, status and a CA-verification flag. The loader
  rejects the rulebook at startup if any of these are missing or inconsistent.
- Conditions use three-valued logic: a missing fact is unknown, never false.
- Facts that are pending or uncertain are evaluated across every value they could take. If every
  branch reaches the same pathway, the decision stands and the fact is reported as not needed.
  Otherwise the engine asks for exactly one missing fact, starting with the most decisive.
- A conflict between spoken and documented values on a fact the rules depend on always blocks a
  final recommendation and produces escalation reasons with both values and their sources.
- Some questions are deliberately left unresolved until a CA confirms them, for example the
  handicraft exemption for marketplace sales to other States and how mixed sellers count against the
  handicraft limit.
- Job work on someone else's goods is a supply of services (CGST Act, Schedule II, para 3), so the
  services limit decides registration, including for work done for clients in other States
  (Notification 10/2017-Integrated Tax). Only the GST rate for job work is flagged for a CA.
- The handicraft list is marked incomplete. An HSN code not found in it is treated as an unknown
  classification and escalated, never as proof that the goods are not handicrafts.
- `evaluate_gst_pathway(facts, as_of=...)` is a pure function: same facts and date, same decision.

## API

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/health` | Service, database and ruleset status |
| POST | `/api/gst/evaluate` | Evaluate the pathway from ordered fact observations |
| GET | `/api/gst/rules` | Every encoded rule with its citation, plus unresolved cases |
| POST | `/api/sessions` | Start an assessment; returns facts, decision and the first question |
| GET | `/api/sessions/catalog` | Facts the assistant records and the recognised States |
| GET | `/api/sessions/{id}` | Current facts, decision, next question and turn history |
| POST | `/api/sessions/{id}/messages` | Send typed or spoken text; facts are extracted and the pathway re-evaluated |
| POST | `/api/sessions/{id}/answers` | Answer the current question with a structured value or "don't know" |
| PATCH | `/api/sessions/{id}/facts/{fact}` | Correct a fact from the fact panel |
| POST | `/api/sessions/{id}/observations` | Record a structured observation, for example a value read from a document |
| DELETE | `/api/sessions/{id}` | End an assessment and discard its facts |
| POST | `/api/sessions/{id}/voice` | Upload a recording (multipart `audio`, `language`); transcribed and processed, or returned for confirmation |
| GET | `/api/speech/status` | Whether server speech recognition and read-aloud are available, and which models |
| POST | `/api/speech/speak` | Read text aloud (`text`, `language`); returns WAV audio |
| GET | `/api/documents/status` | Whether photos can be read, the OCR languages and upload limits |
| POST | `/api/sessions/{id}/documents` | Upload a photo or PDF (multipart `file`, optional `document_type`); returns what was read |
| POST | `/api/sessions/{id}/documents/{document_id}/apply` | Add the facts read from a document (optional `facts` list) |
| DELETE | `/api/sessions/{id}/documents/{document_id}` | Remove a document from the assessment |
| GET | `/api/sessions/{id}/report` | Readiness pack as JSON |
| GET | `/api/sessions/{id}/report.pdf` | Readiness pack as a PDF marked DRAFT ONLY |
| GET, PUT | `/api/sessions/{id}/application` | The mock REG-01 with every field, or save details (invalid values come back as errors) |
| POST | `/api/sessions/{id}/application/{field}/voice` | Speak one detail; returns the value heard for checking, saves nothing |
| POST | `/api/sessions/{id}/application/{field}/heard` | Check a detail recognised by the browser; saves nothing |
| GET | `/api/sessions/{id}/application.pdf` | The mock REG-01 as a PDF marked DRAFT ONLY |
| GET | `/api/understanding/status` | Whether Gemini reads messages, which model, and the mode |
| POST | `/api/auth/register`, `/api/auth/login` | Create an account or sign in; returns a bearer token |
| GET, PATCH, DELETE | `/api/me` | Profile, language preference, account deletion |
| GET | `/api/me/export` | Everything stored about the user |
| GET, POST | `/api/me/assessments` | List or save assessments |
| GET, DELETE | `/api/me/assessments/{id}` | One saved assessment with facts and decision |
| POST | `/api/me/assessments/{id}/resume` | Reopen a saved assessment as a new conversation |
| GET | `/api/me/notifications` | Policy alerts with the unread count |
| POST | `/api/me/notifications/read` | Mark alerts as read |
| GET | `/api/policy/scenarios` | DEMO DATA hypothetical rule changes |
| POST | `/api/me/policy-simulations` | Apply a DEMO DATA rule change to the user's saved assessments |

Errors use one shape: `{"error": {"code", "message", "details", "request_id"}}`. Every response carries
an `X-Request-ID` header. Requests are rate limited per client and request bodies are size limited.

## Configuration

All settings are environment variables with the `KS_` prefix. See `backend/.env.example`.

| Variable | Purpose | Default |
| --- | --- | --- |
| `KS_ENVIRONMENT` | `development`, `test` or `production` | `development` |
| `KS_DATABASE_URL` | SQLAlchemy URL (SQLite or Supabase Postgres) | local SQLite file |
| `KS_CORS_ORIGINS` | Comma-separated allowed origins | `http://localhost:5173` |
| `KS_RATE_LIMIT_PER_MINUTE` | Requests per client per minute | `120` |
| `KS_RULES_DIR` | Rulebook directory | `backend/rules` |
| `KS_SESSION_TTL_MINUTES` | Idle time before an assessment is discarded | `360` |
| `KS_MAX_SESSIONS` | Assessments kept in memory at once | `1000` |
| `KS_MAX_TURNS_PER_SESSION` | Messages and answers per assessment | `200` |
| `KS_STT_PROVIDER` | `auto`, `groq`, `faster_whisper`, `bhashini` or `none` | `auto` |
| `KS_STT_MODEL` | Groq Whisper model | `whisper-large-v3` |
| `KS_STT_LOCAL_MODEL` | faster-whisper model size | `small` |
| `KS_MAX_AUDIO_SECONDS`, `KS_MAX_AUDIO_BYTES` | Recording limits | `30`, `5242880` |
| `KS_GROQ_API_KEY` | Whisper speech recognition | unset |
| `KS_GEMINI_API_KEY` | Gemini fact extraction | unset |
| `KS_LLM_MODE` | `auto`, `always` or `off` | `auto` |
| `KS_LLM_MODEL` | Gemini model | `gemini-3.6-flash` |
| `KS_TTS_ENABLED` | Read replies aloud with Gemini when a key is set | `true` |
| `KS_TTS_MODEL`, `KS_TTS_VOICE` | Gemini text-to-speech model and voice | `gemini-3.8-flash-lite-tts`, `Kore` |
| `KS_BHASHINI_USER_ID`, `KS_BHASHINI_API_KEY` | Bhashini with the ULCA pipeline config call | unset |
| `KS_BHASHINI_INFERENCE_KEY` | Bhashini with an inference API key only | unset |
| `KS_BHASHINI_PIPELINE_ID` | Bhashini pipeline | `64392f96daac500b55c543cd` |
| `KS_BHASHINI_ENABLED` | Switch Bhashini off without removing keys | `true` |
| `KS_SARVAM_API_KEY` | Reserved | unset |
| `KS_OCR_ENABLED`, `KS_OCR_LANGUAGES` | Read photos of documents with Tesseract | `true`, `eng+hin` |
| `KS_DOCUMENT_MAX_BYTES`, `KS_DOCUMENT_MAX_PAGES` | Upload limits | `8000000`, `3` |
| `KS_SUPABASE_URL`, `KS_SUPABASE_SERVICE_ROLE_KEY` | Reserved for optional document storage; documents are not stored | unset |
| `KS_JWT_SECRET` | Signs sign-in tokens; at least 32 characters, required in production | random per start in development |
| `KS_TOKEN_TTL_HOURS` | How long a sign-in lasts | `168` |
| `KS_ACCOUNT_STORE` | `database` or `memory` | `database` |

Frontend: `VITE_API_BASE_URL` (default `/api`). Secrets are never read by the frontend.

## Deployment

Everything below runs on free tiers: the backend on Hugging Face Spaces (Docker, with Tesseract for
document reading), the frontend on Vercel and, optionally, the database on Supabase.

### 1. Database (optional, recommended)

Without a database URL the backend uses SQLite inside the Space, which is wiped whenever the Space
restarts, so accounts and saved assessments are lost. To keep them:

1. Create a free project at <https://supabase.com>.
2. Open **Connect**, choose the **Session pooler** connection string (the direct one needs IPv6, which
   Spaces does not have) and replace `[YOUR-PASSWORD]` with the database password.
3. Use it as `KS_DATABASE_URL`. A plain `postgresql://` URL is converted to the installed driver
   automatically, and the tables are created by the migrations when the Space starts.

### 2. Backend on Hugging Face Spaces

1. Create a Space at <https://huggingface.co/new-space>: SDK **Docker**, template **Blank**, hardware
   **CPU basic (free)**. Its address will be `https://<user>-<space>.hf.space`.
2. In the Space, open **Settings → Variables and secrets** and add these as **secrets**:

   | Secret | Value |
   | --- | --- |
   | `KS_ENVIRONMENT` | `production` |
   | `KS_JWT_SECRET` | 32+ random characters: `python -c "import secrets; print(secrets.token_urlsafe(48))"` |
   | `KS_CORS_ORIGINS` | The Vercel address from step 3, for example `https://karigar-saathi.vercel.app` |
   | `KS_DATABASE_URL` | The Supabase string from step 1 (leave out to use SQLite) |
   | `KS_GEMINI_API_KEY`, `KS_GROQ_API_KEY` | Understanding, Whisper and read-aloud |
   | `KS_BHASHINI_USER_ID`, `KS_BHASHINI_API_KEY` or `KS_BHASHINI_INFERENCE_KEY` | Bhashini voice |

3. Send the code. Automatic: create a **write** token at <https://huggingface.co/settings/tokens>, then
   in the GitHub repository open **Settings → Secrets and variables → Actions** and add the secret
   `HF_TOKEN` (the token) and the variable `HF_SPACE` (for example `eytechathon0/karigar-saathi-api`).
   Every push to `main` that passes CI now updates the Space; run **Deploy backend to Hugging Face**
   from the Actions tab for the first deploy. Manual alternative from the repository root:

   ```bash
   git subtree split --prefix backend -b space
   git push --force https://<user>:<token>@huggingface.co/spaces/<user>/<space> space:main
   ```

4. The first build takes a few minutes. When the Space shows **Running**, open
   `https://<user>-<space>.hf.space/api/health`. A free Space sleeps after two days without visits and
   wakes on the next request, which takes about a minute, so open it before a demo.

### 3. Frontend on Vercel

1. At <https://vercel.com/new>, import the GitHub repository and set **Root Directory** to `frontend`.
   Vercel detects Vite from `frontend/vercel.json`.
2. Add the environment variable `VITE_API_BASE_URL` = `https://<user>-<space>.hf.space/api`.
3. Deploy. If the Vercel address differs from the one you gave `KS_CORS_ORIGINS`, update that secret;
   the Space restarts by itself. Several addresses can be listed, separated by commas.

### Checks after deploying

- `/api/health` shows the database and ruleset; `/api/speech/status` shows the voice providers and
  `/api/documents/status` shows `"available": true` (Tesseract is in the image).
- The site loads, a typed answer gets a reply, and the browser console shows no CORS errors.
- CI (`.github/workflows/ci.yml`) lints and tests the backend, builds the frontend and builds the image.

## Known limitations

- Threshold overrides for some States and the composition and services thresholds cite secondary
  sources. These rules carry `status: secondary_source` and should be confirmed against primary
  notifications before production use.
- Source page numbers are empty until the RAG pipeline (Phase 3) indexes the official PDFs.
- The prototype assesses registration for a single principal place of business and one PAN.
- Without a Gemini key, free text is understood only in English, Hindi and Hinglish; other languages rely on
  the quick-answer buttons. The multilingual set has no Gemini numbers until someone runs it with a key.
- Without a Groq key or local faster-whisper, voice input falls back to the browser's Web Speech API,
  which works best in Chrome and Edge. Without a Gemini key, read-aloud uses only the browser's voices.
- The Bhashini integration is tested against recorded API shapes, not live calls, because the build
  environment cannot reach Bhashini. In inference-key-only mode the model for each language is a
  built-in AI4Bharat default; with a user ID and ULCA key the models come from Bhashini itself.
- The audio benchmark has no numbers until the team records clips; the text benchmark uses DEMO DATA
  utterances written by the developers, not real user speech.
- OCR is tuned for printed documents. Handwritten registers, very dark or angled photos and scanned
  PDFs without poppler are marked unreadable or for review. The document reader uses keyword and
  pattern rules, not a trained layout model; field accuracy has not been measured on real documents.
- Documents belong to the live session. A saved assessment keeps the facts taken from documents but
  not the document cards, and the readiness pack cannot render text in Indian scripts, so such values
  are replaced with a note pointing to the app.
- The checklist links to a third-party copy of Circular 257/03/2026-GST; replace it with the CBIC link
  once confirmed.
- Assessment sessions are held in server memory and expire after six hours of inactivity; they are not
  yet saved to the database. PAN and Aadhaar numbers in messages are masked before they are stored.
- Mobile numbers are not verified by OTP yet, so anyone can register any number. The sign-in token is kept
  in the browser's local storage. Both are acceptable for a prototype and listed for production hardening.
- The mock application covers a proprietorship with one principal place of business. Partners,
  authorised representatives, additional places one by one and document uploads per field are not
  modelled, and the portal's jurisdiction drop-downs are left to the portal. Application details are not
  kept when an assessment is saved, by design, so they must be filled again after a resume.
- Names spoken or typed in Indian scripts are turned into English letters by a simple transliteration;
  the user must check the spelling against the PAN card.
- Policy alerts appear in the app. Email, SMS or WhatsApp delivery is not built.
- Interface translations should be reviewed by native speakers before real users see them. Legal
  explanations and citations are deliberately shown in English, exactly as written in the rulebook.

## Disclaimer

This is a hackathon prototype for guidance only. It is not legal or tax advice. Confirm the
registration position with a chartered accountant or the jurisdictional GST officer.
