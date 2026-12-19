/** Types mirroring the backend API responses. */

export interface User {
  id: string;
  email: string;
  display_name: string;
  username?: string | null;
  created_at: string;
  timezone: string;
  ai_context_enabled: boolean;
  nudges_enabled: boolean;
  max_nudges_per_day: number;
  quiet_hours_start: number;
  quiet_hours_end: number;
  sos_message: string | null;
  language?: string;
}

export interface AuthResponse {
  access_token: string;
  expires_at: string;
  user: User;
}

export interface EffectiveEmotions {
  primary: string;
  secondary: string[];
  source: 'ai' | 'user_confirmed' | 'user_corrected';
}

export interface JournalAnalysisResult {
  primary_emotion: string;
  secondary_emotions: string[];
  expressed_emotions: string[];
  inferred_emotions: string[];
  intensity: number;
  confidence: number;
  evidence: string[];
  possible_concerns: string[];
  interpretation: string;
  reflection_question: string;
  response: string;
  is_ambiguous: boolean;
  uncertainty: string | null;
}

export interface Correction {
  id: string;
  verdict: 'confirmed' | 'corrected' | 'inaccurate';
  primary_emotion: string | null;
  secondary_emotions: string[];
  note: string | null;
  created_at: string;
}

export interface JournalAnalysis {
  id: string;
  status: 'completed' | 'failed';
  model: string;
  prompt_version: string;
  result: JournalAnalysisResult | null;
  error_code: string | null;
  created_at: string;
  corrections: Correction[];
  latest_correction: Correction | null;
}

export type AnalysisStatus = 'not_analyzed' | 'analyzed' | 'failed' | 'outdated';

export interface JournalEntrySummary {
  id: string;
  title: string;
  status: 'draft' | 'saved';
  version: number;
  created_at: string;
  updated_at: string;
  analysis_status: AnalysisStatus;
  emotions: EffectiveEmotions | null;
  word_count: number;
  preview?: string;
}

export interface JournalEntry extends JournalEntrySummary {
  content: string;
  analyses: JournalAnalysis[];
}

export interface CrisisResource {
  name: string;
  phone: string;
  note: string;
}

export interface Safety {
  flag: 'method_request' | 'suicide_plan' | 'self_harm' | 'immediate_danger';
  crisis?: boolean;
  message: string;
  resources: CrisisResource[];
}

export interface WellbeingAlert {
  id: string;
  kind: 'strain_checkin' | 'crisis_manual' | 'crisis_auto';
  status: 'sending' | 'sent' | 'partially_sent' | 'failed' | 'no_contacts';
  created_at: string;
  recipients: { name: string; status: string }[];
}

export interface Strain {
  status: 'ok' | 'insufficient_data';
  version: string;
  score: number | null;
  level: 'low' | 'moderate' | 'high' | null;
  trend?: 'rising' | 'falling' | 'steady' | null;
  used_modalities: string[];
  excluded_modalities: Record<string, string>;
  reliability?: string;
  disclaimer: string;
  /** Face and words disagree strongly; EMORA trusted the words (personal-v1). */
  disagreement?: Disagreement | null;
  /** Compared with the person's own usual range. */
  comparison?: { position: 'above' | 'within' | 'below'; message: string } | null;
}

export interface Disagreement {
  kind: 'masking' | 'happy_words' | 'mismatch';
  face_strain: number;
  words_strain: number;
  message: string;
}

export interface PersonalResult {
  version: string;
  factors: Record<string, number>;
  signals: Record<string, { factor: number; spread: number; sessions: number; message: string | null }>;
  disagreement: Disagreement | null;
  baseline: { usual: number; spread: number; low: number; high: number; sessions: number } | null;
  comparison: { position: 'above' | 'within' | 'below'; message: string } | null;
  past_sessions: number;
}

export interface CheckIn {
  id: string;
  emotions: string[];
  intensity: number | null;
  note: string | null;
  created_at: string;
}

export interface ChatMessage {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  status: string;
  safety_flag: string | null;
  model?: string | null;
  created_at: string;
}

export interface ChatResponse {
  conversation_id: string;
  user_message: ChatMessage;
  assistant_message: ChatMessage;
  safety: Safety | null;
  context_used: boolean;
  suggested_actions: string[];
}

export interface ModelStatus {
  available: boolean;
  version?: string | null;
  name?: string | null;
  message: string | null;
}

export interface ModalityPrediction {
  id: string;
  modality: 'face' | 'voice' | 'speech';
  status: string;
  probabilities: Record<string, number> | null;
  confidence: number | null;
  quality: Record<string, number> | null;
  transcript: string | null;
  model_version: string | null;
  message: string | null;
  created_at: string;
}

export interface Fusion {
  status: 'ok' | 'insufficient_data';
  fusion_version: string;
  used_modalities: string[];
  excluded_modalities: Record<string, string>;
  weights?: Record<string, number>;
  probabilities: Record<string, number> | null;
  dominant: string | null;
  overall_reliability: 'high' | 'medium' | 'low' | 'none';
  reliability_score: number;
}

export interface Consolidated {
  assessment_version: string;
  modalities: {
    face: Record<string, unknown> & { status: string; probabilities?: Record<string, number>; message?: string };
    voice: Record<string, unknown> & { status: string; message?: string };
    speech: Record<string, unknown> & { status: string; transcript?: string; message?: string };
  };
  available_modalities: string[];
  missing_modalities: string[];
  fusion: Fusion;
  strain?: Strain;
  personal?: PersonalResult;
  summary: string;
  disclaimer: string;
}

export interface AssessmentSession {
  id: string;
  status: 'active' | 'completed';
  assessment_version: string;
  started_at: string;
  completed_at: string | null;
  consolidated: Consolidated | null;
  audio_results: ModalityPrediction[];
  face_frames: number;
  models?: { face: ModelStatus; voice: ModelStatus; speech: ModelStatus; face_lab?: boolean };
  strain_checkin?: WellbeingAlert | null;
}

export interface EmotionCount {
  emotion: string;
  count: number;
  valence: 'pleasant' | 'unpleasant' | 'other';
}

export interface TimelineDay {
  date: string;
  pleasant: number;
  unpleasant: number;
  other: number;
  checkins: number;
  avg_checkin_intensity: number | null;
  journal_labels: number;
}

export interface Insights {
  range: { days: number; from: string; to: string; timezone: string };
  sufficiency: {
    checkins: number;
    journal_analyzed: number;
    assessments: number;
    stress_assessments: number;
    days_with_data: number;
    enough_for_trends: boolean;
    min_days_for_trends: number;
  };
  checkins: { count: number; emotion_frequency: EmotionCount[]; avg_intensity: number | null };
  journal: {
    entries_saved: number;
    analyzed: number;
    corrected: number;
    confirmed: number;
    marked_inaccurate: number;
    emotion_frequency: EmotionCount[];
    avg_ai_intensity: number | null;
    note: string;
  };
  timeline: TimelineDay[];
  emotion_lines: { keys: string[]; days: ({ date: string } & Record<string, number | string>)[]; note: string };
  strain_by_day: { date: string; avg_strain: number; sessions: number }[];
  strain_sessions: { at: string; date: string; local_time: string; score: number; level: string | null }[];
  strain_baseline?: { usual: number; spread: number; low: number; high: number; sessions: number } | null;
  signals?: { version: string; items: { key: string; title: string; detail: string; basis: string }[]; disclaimer: string };
  screening?: { kind: string; score: number; severity: string; at: string }[];
  events: { at: string; local_time: string; date: string; source: string; emotions: string[]; detail: string | null }[];
  assessments: {
    completed: number;
    dominant_expression_frequency: Record<string, number>;
    items: { id: string; date: string; dominant: string | null; reliability: string | null; available_modalities: string[] }[];
    note: string;
  };
  stress: { available: boolean; message: string; count: number; items: { date: string; output: Record<string, unknown>; model_version: string }[] };
  interventions: { started: number; completed: number; dismissed: number; snoozed: number; completed_by_activity: Record<string, number> };
  association: null | {
    description: string;
    with_activity: number;
    days_with: number;
    without_activity: number;
    days_without: number;
    caveat: string;
  };
  observations: string[];
}

export interface Activity {
  activity_id: string;
  title: string;
  category: string;
  minutes: number;
  description: string;
  link: string | null;
  reason: string;
  basis: 'personal' | 'general' | 'catalog';
  why?: string | null;
  references?: { type: 'paper' | 'book' | 'report'; citation: string; url: string | null }[];
  personal_note?: string | null;
}

export interface Contact {
  id: string;
  name: string;
  email: string;
  relationship: string | null;
  priority: number;
  notify_enabled: boolean;
  verification_status: 'unverified' | 'pending' | 'verified' | 'declined';
  verification_sent_at: string | null;
  verification_error: string | null;
  verified_at: string | null;
  will_receive_sos: boolean;
  notify_on_strain: boolean;
  notify_on_crisis: boolean;
  created_at: string;
}

export interface NotificationAttempt {
  id: string;
  contact_name: string;
  contact_email: string;
  kind: 'alert' | 'cancellation' | 'resolved';
  channel: string;
  status: 'queued' | 'sending' | 'provider_accepted' | 'failed' | 'not_sent';
  delivery_status: string;
  provider: string | null;
  attempt_count: number;
  last_error: string | null;
  updated_at: string;
}

export type SosStatus = 'sending' | 'sent' | 'partially_sent' | 'failed' | 'no_contacts' | 'cancelled' | 'resolved';

export interface EmergencyEvent {
  id: string;
  status: SosStatus;
  status_text: string;
  created_at: string;
  updated_at: string;
  cancelled_at: string | null;
  resolved_at: string | null;
  location_status: string;
  location: { lat: number; lng: number; accuracy_m: number | null; map_url: string } | null;
  summary: {
    contacts: number;
    provider_accepted: number;
    failed: number;
    not_sent: number;
    pending: number;
    delivery_confirmed: number;
  };
  notifications: NotificationAttempt[];
  emergency_numbers: CrisisResource[];
  duplicate?: boolean;
  followups_queued?: number;
}

export interface SupportPlace {
  id: string;
  name: string;
  category: string;
  mental_health_specific: boolean;
  address: string | null;
  phone: string | null;
  website: string | null;
  opening_hours: string | null;
  lat: number;
  lng: number;
  distance_km: number;
  map_url: string;
  directions_url: string;
}
