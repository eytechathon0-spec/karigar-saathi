export type FactName =
  | "business_name"
  | "owner_name"
  | "state"
  | "district"
  | "business_type"
  | "annual_turnover"
  | "supply_category"
  | "product_category"
  | "hsn_code"
  | "manufacturing_method"
  | "handmade_percentage"
  | "intra_state_sales"
  | "inter_state_sales"
  | "inter_state_destinations"
  | "ecommerce_sales"
  | "marketplace_name"
  | "pan_available"
  | "aadhaar_available"
  | "aadhaar_mobile_linked"
  | "existing_gst_registration"
  | "registrations_same_pan_in_state"
  | "b2b_monthly_output_tax"
  | "premises_status";

export type FactKind = "text" | "money" | "count" | "percentage" | "boolean" | "choice" | "text_list" | "hsn";
export type FactStatus = "confirmed" | "pending" | "uncertain" | "conflicting";
export type SourceType = "spoken" | "typed" | "document" | "manual_edit" | "seed";
export type FactValue = string | number | boolean | string[] | null;

export type Verdict = "APPLICABLE" | "CONDITIONAL" | "NOT_APPLICABLE" | "UNRESOLVED";
export type Pathway =
  | "NOT_REQUIRED"
  | "HANDICRAFT_EXEMPTION"
  | "ECOMMERCE_ENROLMENT"
  | "REGULAR_REGISTRATION"
  | "COMPOSITION_SCHEME"
  | "RULE_14A_SIMPLIFIED"
  | "HUMAN_REVIEW";
export type DecisionStatus = "DETERMINED" | "INCOMPLETE" | "HUMAN_REVIEW";
export type EscalationCode =
  | "FACT_CONFLICT"
  | "UNRESOLVED_LEGAL_CASE"
  | "CLASSIFICATION_UNKNOWN"
  | "UNCERTAIN_FACT"
  | "NO_RULE_COVERS"
  | "NO_AUTHORITATIVE_SOURCE";

export interface Citation {
  document_title: string;
  notification: string;
  clause: string;
  page: number | null;
  effective_date: string;
  source_url: string;
  source_kind: "official" | "secondary";
}

export interface RequirementResult {
  id: string;
  title: string;
  verdict: Verdict;
  explanation: string;
  conditions: string[];
  rule_ids: string[];
  citations: Citation[];
  facts_used: FactName[];
  effective_date: string | null;
  ca_verification_required: boolean;
}

export interface ConflictObservation {
  value: FactValue;
  source_type: SourceType;
  source_reference: string | null;
  original_statement: string | null;
}

export interface EscalationReason {
  code: EscalationCode;
  message: string;
  facts: FactName[];
}

export interface UnresolvedCaseResult {
  id: string;
  title: string;
  description: string;
  questions_for_ca: string[];
}

export interface GSTDecision {
  status: DecisionStatus;
  pathway: Pathway | null;
  pathway_label: string | null;
  registration: RequirementResult;
  options: RequirementResult[];
  requirements: RequirementResult[];
  recommended_pathways: Pathway[];
  possible_pathways: Pathway[];
  next_question: FactName | null;
  not_needed_for_pathway: FactName[];
  unresolved_cases: UnresolvedCaseResult[];
  escalation_required: boolean;
  escalation_reasons: EscalationReason[];
  matched_rule_ids: string[];
  citations: Citation[];
  ruleset_version: string;
  as_of: string;
}

export interface FactView {
  name: FactName;
  label: string;
  kind: FactKind;
  choices: string[];
  core: boolean;
  status: FactStatus;
  value: FactValue;
  candidates: FactValue[];
  confidence: number | null;
  source_type: SourceType | null;
  source_reference: string | null;
  original_statement: string | null;
  declared_unknown: boolean;
  conflicting: ConflictObservation[];
}

export interface HsnSuggestion {
  hsn: string;
  description: string;
  rate_percent: number;
}

export type QuestionReason = "missing" | "clarification" | "conflict";

export interface QuestionPrompt {
  fact: FactName;
  reason: QuestionReason;
  kind: FactKind;
  label: string;
  choices: string[];
  candidates: FactValue[];
  suggestion: HsnSuggestion | null;
}

export type InputMode = "typed" | "spoken";
export type TurnKind = "message" | "answer" | "edit" | "observation" | "document";

export interface CapturedFact {
  fact: FactName;
  kind: FactKind;
  method: "rules" | "llm" | "both" | "disagreement" | string;
  value: FactValue;
  status: FactStatus;
  confidence: number | null;
  declared_unknown: boolean;
  candidates: FactValue[];
}

export interface SpeechMeta {
  provider: string;
  model: string;
  confidence: number | null;
  latency_ms: number;
  duration_seconds: number | null;
  estimated_cost_usd: number | null;
}

export interface UnderstandingMeta {
  model: string;
  latency_ms: number | null;
  input_tokens: number | null;
  output_tokens: number | null;
  error: string | null;
  dropped: string[];
}

export interface UnderstandingStatus {
  llm_available: boolean;
  model: string | null;
  mode: string;
  rule_languages: string[];
}

export interface SpeechStatus {
  available: boolean;
  provider: string | null;
  model: string | null;
  max_seconds: number;
  max_bytes: number;
  read_aloud_available?: boolean;
  read_aloud_model?: string | null;
  read_aloud_languages?: string[];
  read_aloud_unlisted?: string[];
}

export interface TurnSummary {
  id: number;
  kind: TurnKind;
  input_mode: InputMode | null;
  text: string | null;
  speech: SpeechMeta | null;
  understanding: UnderstandingMeta | null;
  captured: CapturedFact[];
  rejected: { fact: FactName; reason: string }[];
  understood: boolean;
  at: string;
}

export interface SessionView {
  id: string;
  created_at: string;
  updated_at: string;
  expires_at: string;
  draft_notice: string;
  facts: FactView[];
  decision: GSTDecision;
  question: QuestionPrompt | null;
  turns: TurnSummary[];
  documents?: DocumentView[];
  checklist?: DocumentChecklist | null;
  application_available?: boolean;
}

export type DocumentType =
  | "pan_card"
  | "aadhaar"
  | "utility_bill"
  | "property_tax"
  | "rent_agreement"
  | "rent_undertaking"
  | "consent_letter"
  | "bank_proof"
  | "sales_register"
  | "unknown";

export interface DocumentField {
  key: string;
  label: string;
  value: string;
  confidence: number;
}

export interface DocumentFact {
  fact: FactName;
  label: string;
  value: FactValue;
  display: string;
  confidence: number;
  evidence: string;
  applied: boolean;
}

export interface DocumentIssue {
  code: string;
  severity: "info" | "warning" | "problem";
  message: string;
}

export interface DocumentView {
  id: string;
  document_type: DocumentType;
  label: string;
  declared_type: DocumentType | null;
  file_name: string | null;
  file_format: string;
  pages: number;
  reader: string;
  read_confidence: number;
  quality: "good" | "fair" | "poor";
  status: "read" | "needs_review" | "unreadable";
  fields: DocumentField[];
  facts: DocumentFact[];
  issues: DocumentIssue[];
  latency_ms: number;
  uploaded_at: string;
  stored: boolean;
}

export type ChecklistStatus = "ready" | "check" | "missing" | "keep_ready" | "later" | "optional" | "not_uploaded";

export interface ChecklistItem {
  id: string;
  title: string;
  detail: string;
  need: "required" | "keep_ready" | "later" | "optional" | "not_uploaded";
  status: ChecklistStatus;
  accepts: DocumentType[];
  document_ids: string[];
  citation: Citation | null;
}

export interface DocumentChecklist {
  version: string;
  constitution: string;
  context: "needed" | "maybe" | "not_needed";
  items: ChecklistItem[];
}

export interface DocumentUploadResponse {
  document: DocumentView;
  session: SessionView;
}

export interface DocumentReadStatus {
  available: boolean;
  reader: string;
  languages: string[];
  max_bytes: number;
  max_pages: number;
  per_session: number;
  accepted: string[];
  checklist_version: string;
}

export interface TurnResponse {
  turn: TurnSummary;
  session: SessionView;
}

export interface VoiceTurnResponse {
  transcript: string;
  speech: SpeechMeta;
  needs_confirmation: boolean;
  reason: "low_confidence" | "possible_silence" | null;
  result: TurnResponse | null;
}

export interface FactCatalog {
  facts: { name: FactName; label: string; kind: FactKind; choices: string[]; priority: number; core: boolean }[];
  states: string[];
}

export interface ObservationInput {
  fact: FactName;
  value: FactValue;
  source_type: SourceType;
  source_reference?: string;
  original_statement?: string;
  confidence?: number;
}

export interface HealthResponse {
  status: "ok" | "degraded";
  version: string;
  environment: string;
  ruleset_version: string;
  rules_loaded: number;
  database: "ok" | "unavailable";
  integrations: Record<string, boolean>;
}

export interface UserView {
  id: string;
  name: string;
  phone: string;
  preferred_language: string;
  created_at: string;
  consent_at: string | null;
}

export interface AuthResponse {
  token: string;
  expires_at: string;
  user: UserView;
}

export interface AssessmentSummary {
  id: string;
  title: string;
  saved_at: string;
  status: DecisionStatus;
  pathway: Pathway | null;
  ruleset_version: string;
  highlights: Partial<Record<FactName, FactValue>>;
}

export interface PolicyChangePayload {
  title: string;
  summary: string;
  scenario: string | null;
  effective_date: string;
  assessment_title: string;
  before: { status: DecisionStatus; pathway: Pathway | null };
  after: { status: DecisionStatus; pathway: Pathway | null; explanation: string; citations: Citation[] };
  added_requirements: string[];
  removed_requirements: string[];
}

export interface NotificationView {
  id: string;
  kind: string;
  demo: boolean;
  assessment_id: string | null;
  created_at: string;
  read_at: string | null;
  payload: PolicyChangePayload;
}

export interface NotificationList {
  unread: number;
  items: NotificationView[];
}

export interface ScenarioView {
  id: string;
  title: string;
  description: string;
  effective_from: string;
  label: "DEMO DATA";
}

export interface SimulationResult {
  scenario: string;
  assessments_checked: number;
  notifications_created: number;
}

export type ApplicationFieldKind =
  | "text"
  | "name"
  | "pan"
  | "email"
  | "mobile"
  | "landline"
  | "pin"
  | "date"
  | "birth_date"
  | "choice"
  | "multi"
  | "yesno"
  | "state"
  | "aadhaar_last4"
  | "account_last4"
  | "ifsc"
  | "hsn"
  | "hsn_list"
  | "sac"
  | "fixed"
  | "option";

export type ApplicationOrigin =
  | "you"
  | "spoken"
  | "conversation"
  | "document"
  | "earlier_answer"
  | "suggested"
  | "derived"
  | "rulebook";

export type ApplicationValue = string | string[] | null;

export interface ApplicationField {
  id: string;
  section: string;
  label: string;
  kind: ApplicationFieldKind;
  required: boolean;
  sensitive: boolean;
  value: ApplicationValue;
  display: string | null;
  origin: ApplicationOrigin | null;
  state: "filled" | "missing" | "empty" | "fixed" | "problem";
  problem: string | null;
  options: { value: string; label: string }[];
  note: string | null;
  source: string;
}

export interface ApplicationSection {
  id: string;
  title: string;
  form_ref: string;
  optional: boolean;
  fields: ApplicationField[];
  required_total: number;
  required_filled: number;
  complete: boolean;
}

export interface ApplicationView {
  available: boolean;
  availability: "ready" | "incomplete" | "not_required" | "review";
  form: string;
  version: string;
  sections: ApplicationSection[];
  required_total: number;
  required_filled: number;
  complete: boolean;
  missing: string[];
}

export interface FieldProblem {
  field: string;
  code: string;
  message: string;
  suggestion?: string | null;
}

export interface ApplicationUpdateResponse {
  application: ApplicationView;
  errors: FieldProblem[];
}

export interface SpokenFieldValue {
  field: string;
  transcript: string;
  value: ApplicationValue;
  display: string | null;
  error: FieldProblem | null;
}
