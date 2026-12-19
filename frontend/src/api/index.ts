import apiClient, { tokenStore } from './client';
import type {
  Activity,
  AssessmentSession,
  AuthResponse,
  ChatMessage,
  ChatResponse,
  CheckIn,
  Contact,
  CrisisResource,
  EmergencyEvent,
  Insights,
  JournalAnalysis,
  JournalEntry,
  JournalEntrySummary,
  ModalityPrediction,
  ModelStatus,
  Safety,
  Strain,
  WellbeingAlert,
  SupportPlace,
  User,
  EffectiveEmotions,
  Correction,
  Fusion,
} from './types';

const data = <T,>(p: Promise<{ data: T }>) => p.then((r) => r.data);

export const authApi = {
  register: (email: string, password: string, display_name: string, username?: string) =>
    data<AuthResponse>(
      apiClient.post('/api/auth/register', {
        email,
        password,
        display_name,
        username: username || undefined,
        timezone: Intl.DateTimeFormat().resolvedOptions().timeZone,
      }),
    ),
  login: (email: string, password: string) => data<AuthResponse>(apiClient.post('/api/auth/login', { email, password })),
  me: () => data<User>(apiClient.get('/api/auth/me')),
  logout: () => apiClient.post('/api/auth/logout').catch(() => undefined).finally(() => tokenStore.clear()),
};

export const usersApi = {
  update: (patch: Partial<User>) => data<User>(apiClient.patch('/api/users/me', patch)),
  exportData: () => data<Record<string, unknown>>(apiClient.get('/api/users/me/export')),
  deleteAccount: (password: string) => apiClient.delete('/api/users/me', { data: { password } }),
};

export interface Dashboard {
  user: { display_name: string };
  checkin: { today: boolean; latest: CheckIn | null; streak_days: number };
  journal: {
    total: number;
    recent: { id: string; title: string; status: string; updated_at: string; preview: string; emotions: EffectiveEmotions | null }[];
  };
  last_assessment: null | { id: string; completed_at: string; summary: string; fusion: Fusion | null };
  stress: ModelStatus;
  week: {
    sufficiency: Insights['sufficiency'];
    checkin_emotions: Insights['checkins']['emotion_frequency'];
    journal_emotions: Insights['journal']['emotion_frequency'];
    timeline: Insights['timeline'];
    observations: string[];
  };
  safety_net: { contacts_total: number; contacts_ready: number };
}

export const dashboardApi = { get: () => data<Dashboard>(apiClient.get('/api/dashboard')) };

export const journalApi = {
  emotions: () => data<{ emotions: string[] }>(apiClient.get('/api/journal/emotions')),
  list: (limit = 50, offset = 0) =>
    data<{ items: JournalEntrySummary[]; total: number }>(apiClient.get('/api/journal', { params: { limit, offset } })),
  get: (id: string) => data<JournalEntry>(apiClient.get(`/api/journal/${id}`)),
  create: (body: { title: string; content: string; status: 'draft' | 'saved' }) =>
    data<JournalEntry>(apiClient.post('/api/journal', body)),
  update: (id: string, body: { title: string; content: string; status: 'draft' | 'saved'; base_version: number }) =>
    data<JournalEntry>(apiClient.put(`/api/journal/${id}`, body)),
  remove: (id: string) => apiClient.delete(`/api/journal/${id}`),
  analyze: (id: string) =>
    data<{ analysis: JournalAnalysis; cached: boolean; safety: Safety | null }>(
      apiClient.post(`/api/journal/${id}/analyze`, null, { timeout: 90000 }),
    ),
  feedback: (
    id: string,
    analysisId: string,
    body: { verdict: Correction['verdict']; primary_emotion?: string; secondary_emotions?: string[]; note?: string },
  ) =>
    data<{ correction: Correction; analysis: JournalAnalysis; emotions: EffectiveEmotions | null }>(
      apiClient.post(`/api/journal/${id}/analyses/${analysisId}/feedback`, body),
    ),
};

export const checkinsApi = {
  create: (body: { emotions: string[]; intensity?: number | null; note?: string }) =>
    data<CheckIn>(apiClient.post('/api/checkins', body)),
  list: (days = 30) => data<{ items: CheckIn[] }>(apiClient.get('/api/checkins', { params: { days } })),
  remove: (id: string) => apiClient.delete(`/api/checkins/${id}`),
};

export const chatApi = {
  send: (body: { message: string; conversation_id?: string | null; mode: 'support' | 'listen'; use_context?: boolean }) =>
    data<ChatResponse>(apiClient.post('/api/chat', body, { timeout: 90000 })),
  conversations: () =>
    data<{ items: { id: string; title: string; updated_at: string }[] }>(apiClient.get('/api/chat/conversations')),
  conversation: (id: string) =>
    data<{ id: string; title: string; messages: ChatMessage[] }>(apiClient.get(`/api/chat/conversations/${id}`)),
  remove: (id: string) => apiClient.delete(`/api/chat/conversations/${id}`),
};

export const speechApi = {
  transcribe: (file: File) => {
    const fd = new FormData();
    fd.append('audio', file);
    return data<{ status: string; text: string | null; message: string | null }>(
      apiClient.post('/api/speech/transcribe', fd, { timeout: 120000 }),
    );
  },
};

export const assessmentsApi = {
  models: () =>
    data<{ face: ModelStatus; voice: ModelStatus; speech: ModelStatus; face_lab?: boolean; face_in_browser?: boolean }>(apiClient.get('/api/assessments/models')),
  start: () => data<AssessmentSession>(apiClient.post('/api/assessments')),
  list: () => data<{ items: AssessmentSession[] }>(apiClient.get('/api/assessments')),
  /** a frame analysed on this device: only the numbers are sent */
  faceResult: (id: string, body: { status: string; probabilities?: Record<string, number>; quality: Record<string, number>; message?: string; model_version: string }) =>
    data<ModalityPrediction>(apiClient.post(`/api/assessments/${id}/face-result`, body)),
  frame: (id: string, blob: Blob) => {
    const fd = new FormData();
    fd.append('image', blob, 'frame.jpg');
    return data<ModalityPrediction | { status: 'unavailable'; message: string }>(
      apiClient.post(`/api/assessments/${id}/face-frame`, fd, { timeout: 20000 }),
    );
  },
  audio: (id: string, file: File, opts: { transcribe?: boolean } = {}) => {
    const fd = new FormData();
    fd.append('audio', file);
    return data<{ voice: ModalityPrediction; speech: ModalityPrediction | null; safety: Safety | null; crisis_alert: WellbeingAlert | null }>(
      apiClient.post(`/api/assessments/${id}/audio`, fd, { timeout: 120000, params: { transcribe: opts.transcribe ?? true } }),
    );
  },
  text: (id: string, text: string) =>
    data<{ text: ModalityPrediction; safety: Safety | null; crisis_alert: WellbeingAlert | null }>(
      apiClient.post(`/api/assessments/${id}/text`, { text }, { timeout: 30000 }),
    ),
  strain: (id: string) => data<Strain>(apiClient.get(`/api/assessments/${id}/strain`)),
  discard: (id: string) => apiClient.delete(`/api/assessments/${id}`),
  complete: (id: string) => data<AssessmentSession>(apiClient.post(`/api/assessments/${id}/complete`)),
};

export const stressApi = { status: () => data<ModelStatus>(apiClient.get('/api/stress/status')) };

export const insightsApi = {
  get: (days: number) => data<Insights>(apiClient.get('/api/insights', { params: { days } })),
  summary: (days: number) =>
    data<{ summary: string; model: string; based_on: string }>(
      apiClient.post('/api/insights/summary', null, { params: { days }, timeout: 90000 }),
    ),
  pdf: (days: number) =>
    apiClient.get('/api/reports/pdf', { params: { days }, responseType: 'blob', timeout: 60000 }).then((r) => r.data as Blob),
  periodPdf: (period: 'all' | 'day' | 'week' | 'month' | 'year') =>
    apiClient.get('/api/reports/pdf', { params: { period }, responseType: 'blob', timeout: 90000 }).then((r) => r.data as Blob),
};

export const wellnessApi = {
  recommendations: () =>
    data<{ items: Activity[]; has_personal_context: boolean; skipped: Record<string, string>; catalog: Activity[] }>(
      apiClient.get('/api/recommendations'),
    ),
  nudge: () => data<{ nudge: Activity | null; reason: string | null }>(apiClient.get('/api/recommendations/nudge')),
  record: (body: {
    activity_id: string;
    action: 'started' | 'completed' | 'dismissed' | 'snoozed' | 'helped' | 'not_helpful';
    source: 'nudge' | 'wellness' | 'chat' | 'dashboard';
    reason?: string;
    snooze_minutes?: number;
  }) => data<{ id: string }>(apiClient.post('/api/interventions', body)),
  history: () =>
    data<{ items: { id: string; activity_id: string; title: string; action: string; source: string; created_at: string }[] }>(
      apiClient.get('/api/interventions'),
    ),
};

export interface ReachOutSummary {
  version: string;
  week: { count: number; people: string[] };
  ladder: { step: number; title: string; detail: string; done: boolean }[];
  next_step: number | null;
  nudges: { name: string; relationship: string | null; message: string }[];
  contacts: { name: string; relationship: string | null }[];
}

export const reachOutApi = {
  summary: () => data<ReachOutSummary>(apiClient.get('/api/reach-out')),
  draft: (body: { person?: string; relationship?: string; situation?: string; tone: 'gentle' | 'direct' | 'light'; language?: string }) =>
    data<{ drafts: string[]; source: 'ai_generated' | 'template'; model: string | null; safety: Safety | null }>(
      apiClient.post('/api/reach-out/draft', body, { timeout: 45000 }),
    ),
  act: (body: { kind: 'message' | 'ladder' | 'reconnect'; step?: number; person?: string }) =>
    data<{ id: string; xp: number; summary: ReachOutSummary }>(apiClient.post('/api/reach-out/actions', body)),
};

export const voiceAgentApi = {
  status: () => data<{ available: boolean; provider: string }>(apiClient.get('/api/voice-agent/status')),
  session: () =>
    data<{ signed_url: string; dynamic_variables: Record<string, string>; overrides?: Record<string, unknown> }>(
      apiClient.post('/api/voice-agent/session'),
    ),
  turn: (body: { conversation_id?: string | null; role: 'user' | 'agent'; text: string }) =>
    data<{ conversation_id: string; safety: Safety | null; crisis_alert: WellbeingAlert | null }>(
      apiClient.post('/api/voice-agent/turn', body),
    ),
};

export const contactsApi = {
  list: () =>
    data<{ items: Contact[]; shared_during_sos: string[]; never_shared: string[]; checkin_info: string; crisis_info: string }>(
      apiClient.get('/api/contacts'),
    ),
  add: (body: { name: string; email: string; relationship?: string; priority?: number; notify_enabled?: boolean }) =>
    data<Contact>(apiClient.post('/api/contacts', body)),
  crisisAlert: () => data<WellbeingAlert>(apiClient.post('/api/contacts/crisis-alert')),
  alerts: () => data<{ items: WellbeingAlert[] }>(apiClient.get('/api/contacts/alerts')),
  update: (
    id: string,
    body: Partial<{ name: string; email: string; relationship: string; priority: number; notify_enabled: boolean; notify_on_strain: boolean; notify_on_crisis: boolean }>,
  ) =>
    data<Contact>(apiClient.patch(`/api/contacts/${id}`, body)),
  remove: (id: string) => apiClient.delete(`/api/contacts/${id}`),
  resendVerification: (id: string) => data<Contact>(apiClient.post(`/api/contacts/${id}/send-verification`)),
};

export const sosApi = {
  readiness: () =>
    data<{
      email_provider: string;
      email_configured: boolean;
      contacts_total: number;
      contacts_ready: number;
      ready_contacts: { name: string; email: string }[];
      emergency_numbers: CrisisResource[];
    }>(apiClient.get('/api/sos/readiness')),
  activate: (
    idempotencyKey: string,
    body: { location: { lat: number; lng: number; accuracy_m: number | null } | null; location_status: string },
  ) =>
    data<EmergencyEvent>(
      apiClient.post('/api/sos/activate', body, { headers: { 'Idempotency-Key': idempotencyKey }, timeout: 20000 }),
    ),
  get: (id: string) => data<EmergencyEvent>(apiClient.get(`/api/sos/${id}`)),
  events: () => data<{ items: EmergencyEvent[] }>(apiClient.get('/api/sos/events')),
  cancel: (id: string) => data<EmergencyEvent>(apiClient.post(`/api/sos/${id}/cancel`)),
  resolve: (id: string) => data<EmergencyEvent>(apiClient.post(`/api/sos/${id}/resolve`)),
  retry: (id: string) => data<EmergencyEvent>(apiClient.post(`/api/sos/${id}/retry`)),
};

export const supportApi = {
  search: (lat: number, lng: number, radius_km = 5, kind: 'all' | 'mental_health' | 'hospitals' = 'all') =>
    data<{ results: SupportPlace[]; source: string; note: string; map_search_url: string; helplines: CrisisResource[] }>(
      apiClient.get('/api/support/search', { params: { lat, lng, radius_km, kind }, timeout: 75000 }),
    ),
  helplines: () => data<{ helplines: CrisisResource[] }>(apiClient.get('/api/support/helplines')),
};

export const healthApi = { check: () => data<Record<string, unknown>>(apiClient.get('/health')) };
