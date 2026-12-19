import apiClient from './client';
import type { Safety, WellbeingAlert } from './types';

const data = <T,>(p: Promise<{ data: T }>) => p.then((r) => r.data);

// ---------------- circles ----------------
export interface CircleInfo {
  id: string; name: string; topic: string; topic_label: string; language: string; description: string | null;
  members: number; max_members: number; prompt: string | null; joined: boolean; role: string | null;
  alias: string | null; show_name: boolean;
}
export interface CirclePostItem {
  id: string; body: string; author: string; mine: boolean; status: string; created_at: string; reports: number | null;
}
export const circlesApi = {
  list: (language?: string) =>
    data<{ items: CircleInfo[]; topics: Record<string, string> }>(apiClient.get('/api/circles', { params: language ? { language } : {} })),
  create: (body: { name: string; topic: string; language: string; description?: string }) =>
    data<CircleInfo>(apiClient.post('/api/circles', body)),
  join: (id: string) => data<CircleInfo>(apiClient.post(`/api/circles/${id}/join`)),
  leave: (id: string) => apiClient.post(`/api/circles/${id}/leave`),
  showName: (id: string, show: boolean) => data<CircleInfo>(apiClient.patch(`/api/circles/${id}/me`, null, { params: { show } })),
  posts: (id: string) => data<{ circle: CircleInfo; items: CirclePostItem[] }>(apiClient.get(`/api/circles/${id}/posts`)),
  post: (id: string, body: string) =>
    data<{ id: string; status: string; safety: Safety | null; crisis_alert: WellbeingAlert | null }>(apiClient.post(`/api/circles/${id}/posts`, { body })),
  report: (id: string, pid: string) => data<{ status: string }>(apiClient.post(`/api/circles/${id}/posts/${pid}/report`, {})),
  moderate: (id: string, pid: string, action: 'hide' | 'show') =>
    data<{ status: string }>(apiClient.post(`/api/circles/${id}/posts/${pid}/${action}`)),
};

// ---------------- peer listeners ----------------
export interface Standing { level: 'listener' | 'trusted' | 'mentor' | null; score: number | null; ratings: number; would_talk_again_pct: number | null }
export interface ListenerProfileInfo extends Standing {
  status: 'training' | 'active' | 'paused'; languages: string[]; topics: string[]; bio: string | null; paused_reason: string | null;
}
export interface ListenerCard extends Standing {
  username: string; display_name: string; bio: string | null; languages: string[]; topics: string[]; online: boolean;
}
export interface ListenerChatInfo {
  id: string; status: 'open' | 'ended'; topic: string | null; created_at: string; role: 'seeker' | 'listener';
  with: { username: string | null; display_name: string }; rated: boolean;
}
export const listenersApi = {
  me: () => data<{ profile: ListenerProfileInfo | null; quiz: { q: string; options: string[] }[] }>(apiClient.get('/api/listeners/me')),
  become: (body: { languages: string[]; bio?: string }) => data<ListenerProfileInfo>(apiClient.post('/api/listeners/me', body)),
  training: (answers: number[]) =>
    data<{ passed: boolean; wrong: number[]; profile: ListenerProfileInfo }>(apiClient.post('/api/listeners/me/training', { answers })),
  pause: (paused: boolean) => data<ListenerProfileInfo>(apiClient.post('/api/listeners/me/pause', null, { params: { paused } })),
  find: (language?: string) => data<{ items: ListenerCard[] }>(apiClient.get('/api/listeners', { params: language ? { language } : {} })),
  chats: () => data<{ items: ListenerChatInfo[] }>(apiClient.get('/api/listeners/chats')),
  start: (listener: string) => data<ListenerChatInfo>(apiClient.post('/api/listeners/chats', { listener })),
  read: (id: string) =>
    data<{ chat: ListenerChatInfo; items: { id: string; body: string; mine: boolean; created_at: string }[]; handover: string | null }>(
      apiClient.get(`/api/listeners/chats/${id}`),
    ),
  send: (id: string, body: string) =>
    data<{ id: string; safety: Safety | null; crisis_alert: WellbeingAlert | null }>(apiClient.post(`/api/listeners/chats/${id}/messages`, { body })),
  end: (id: string) => data<ListenerChatInfo>(apiClient.post(`/api/listeners/chats/${id}/end`)),
  rate: (id: string, body: { heard: number; kind: number; again: boolean }) => apiClient.post(`/api/listeners/chats/${id}/rate`, body),
  report: (id: string, reason: string) => apiClient.post(`/api/listeners/chats/${id}/report`, { reason }),
};

// ---------------- meetups ----------------
export interface MeetupInfo {
  id: string; title: string; description: string | null; category: string; area: string; venue: string | null;
  starts_at: string; ends_at: string; max_people: number; women_only: boolean; status: string; people: number;
  confirmed: boolean; min_people: number; host: string; is_host: boolean;
  my_rsvp: { status: string; checked_in: boolean; home_safe: boolean } | null;
  requests?: { id: string; name: string; status: string; checked_in: boolean; home_safe: boolean }[];
}
export const meetupsApi = {
  list: () => data<{ items: MeetupInfo[]; can_join: boolean }>(apiClient.get('/api/meetups')),
  create: (body: Record<string, unknown>) => data<MeetupInfo>(apiClient.post('/api/meetups', body)),
  rsvp: (id: string, body: { adult: boolean; woman: boolean }) => data<MeetupInfo>(apiClient.post(`/api/meetups/${id}/rsvp`, body)),
  cancel: (id: string) => data<MeetupInfo>(apiClient.post(`/api/meetups/${id}/cancel`)),
  answer: (id: string, rid: string, action: 'accept' | 'decline') => data<MeetupInfo>(apiClient.post(`/api/meetups/${id}/requests/${rid}/${action}`)),
  checkIn: (id: string) => data<MeetupInfo>(apiClient.post(`/api/meetups/${id}/check-in`)),
  homeSafe: (id: string) => data<MeetupInfo>(apiClient.post(`/api/meetups/${id}/home-safe`)),
  report: (id: string, reason: string) => apiClient.post(`/api/meetups/${id}/report`, { reason }),
};

// ---------------- check-ups (PHQ-9, GAD-7) ----------------
export interface ScreeningForm { kind: 'phq9' | 'gad7'; name: string; stem: string; options: string[]; questions: string[]; disclaimer: string }
export interface ScreeningOutcome {
  id: string; kind: string; name: string; score: number; max: number; severity: string; advice: string; disclaimer: string;
  urgent: boolean; resources: { name: string; phone: string; note: string }[] | null;
}
export const screeningApi = {
  form: (kind: 'phq9' | 'gad7') => data<ScreeningForm>(apiClient.get(`/api/screening/${kind}`)),
  submit: (kind: 'phq9' | 'gad7', answers: number[]) => data<ScreeningOutcome>(apiClient.post(`/api/screening/${kind}`, { answers })),
  history: () => data<{ items: { kind: string; score: number; severity: string; created_at: string }[]; disclaimer: string }>(apiClient.get('/api/screening')),
};
