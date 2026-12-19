import apiClient from './client';
import type { Safety } from './types';

const data = <T,>(p: Promise<{ data: T }>) => p.then((r) => r.data);

export type HabitKind = 'water' | 'sleep' | 'exercise' | 'caffeine' | 'steps';
export type Audience = 'followers' | 'close' | 'private';

export interface Goals {
  water: number;
  exercise: number;
  steps: number;
  sleep_min: number;
  sleep_max: number;
  caffeine_limit: number;
}

export interface HabitToday {
  day: string;
  goals: Goals;
  totals: Record<HabitKind, number>;
  logged: Record<HabitKind, boolean>;
  met: Record<HabitKind, boolean>;
  logs: { id: string; kind: HabitKind; value: number; label: string | null; at: string }[];
  caffeine_presets: Record<string, number>;
  xp: Partial<Record<HabitKind, { xp: number; why: string }>>;
  progress: { level: number; xp: number; level_start: number; next_level_at: number; progress: number; xp_today: number; daily_cap: number };
  xp_gained?: number;
}

export interface HabitSeries {
  days: number;
  goals: Goals;
  habits: Partial<Record<HabitKind, { label: string; unit: string; days_met: number; points: { date: string; value: number | null; met: boolean }[] }>>;
}

export interface Badge {
  id: string;
  title: string;
  description: string;
  icon: string;
  earned_at?: string;
}

export interface Streak {
  current: number;
  best: number;
  done_today: boolean;
}

export interface Progress {
  level: number;
  xp: number;
  level_start: number;
  next_level_at: number;
  progress: number;
  xp_week: number;
  xp_today: number;
  daily_cap: number;
  streak: Streak;
  badges: Badge[];
  all_badges: Badge[];
}

export interface Relationship {
  self: boolean;
  you_follow: 'none' | 'pending' | 'accepted';
  follows_you: boolean;
  connected: boolean;
  close: boolean;
  close_request: 'none' | 'sent' | 'received';
  request_from_them?: boolean;
}

export interface UserCard {
  username: string;
  display_name: string;
  bio: string | null;
  level: number;
  xp: number;
  relationship: Relationship;
}

export interface MyCommunity {
  username: string;
  display_name: string;
  bio: string | null;
  habit_audience: Record<HabitKind, Audience>;
  mood_for_close: boolean;
  leaderboard_opt_in: boolean;
  counts: { followers: number; following: number; requests: number; close: number; close_requests: number; unread_messages: number };
  progress: Progress;
}

export interface Profile extends UserCard {
  xp_week: number;
  level_info: { level: number; xp: number; level_start: number; next_level_at: number; progress: number };
  streak: Streak;
  badges: Badge[];
  habits: HabitSeries | null;
  mood: {
    days: { date: string; main_feeling: string; tone: string }[];
    latest: { feelings: string[]; date: string } | null;
    note: string;
  } | null;
  hidden: Record<string, string>;
}

export interface LeaderRow {
  rank: number;
  username: string;
  display_name: string;
  xp: number;
  level: number;
  is_you: boolean;
}

export const habitsApi = {
  today: () => data<HabitToday>(apiClient.get('/api/habits/today')),
  trends: (days = 30) => data<HabitSeries>(apiClient.get('/api/habits', { params: { days } })),
  log: (kind: HabitKind, value: number, label?: string) => data<HabitToday>(apiClient.post('/api/habits', { kind, value, label })),
  remove: (id: string) => data<HabitToday>(apiClient.delete(`/api/habits/${id}`)),
  setGoals: (g: Partial<Pick<Goals, 'water' | 'exercise' | 'steps'>>) => data<Goals>(apiClient.put('/api/habits/goals', g)),
};

export const socialApi = {
  me: () => data<MyCommunity>(apiClient.get('/api/social/me')),
  update: (body: Partial<{ username: string; bio: string; habit_audience: Partial<Record<HabitKind, Audience>>; mood_for_close: boolean; leaderboard_opt_in: boolean }>) =>
    data<MyCommunity>(apiClient.patch('/api/social/me', body)),
  available: (name: string) => data<{ available: boolean; reason?: string }>(apiClient.get('/api/social/username-available', { params: { name } })),
  search: (q: string) => data<{ items: UserCard[] }>(apiClient.get('/api/social/search', { params: { q } })),
  follow: (u: string) => data<UserCard>(apiClient.post(`/api/social/follow/${u}`)),
  unfollow: (u: string) => data<UserCard>(apiClient.delete(`/api/social/follow/${u}`)),
  requests: () => data<{ items: (UserCard & { id: string; requested_at: string })[] }>(apiClient.get('/api/social/requests')),
  answer: (id: string, action: 'accept' | 'decline') => data<UserCard>(apiClient.post(`/api/social/requests/${id}/${action}`)),
  followers: () => data<{ items: UserCard[] }>(apiClient.get('/api/social/followers')),
  following: () => data<{ items: (UserCard & { status: string })[] }>(apiClient.get('/api/social/following')),
  closeList: () => data<{ friends: UserCard[]; incoming: UserCard[]; outgoing: UserCard[] }>(apiClient.get('/api/social/close')),
  requestClose: (u: string) => data<UserCard>(apiClient.post(`/api/social/close/${u}`)),
  acceptClose: (u: string) => data<UserCard>(apiClient.post(`/api/social/close/${u}/accept`)),
  endClose: (u: string) => data<UserCard>(apiClient.delete(`/api/social/close/${u}`)),
  removeFollower: (u: string) => apiClient.delete(`/api/social/followers/${u}`),
  profile: (u: string) => data<Profile>(apiClient.get(`/api/social/users/${u}`)),
  leaderboard: (scope: 'following' | 'everyone', period: 'week' | 'all') =>
    data<{ items: LeaderRow[]; note: string }>(apiClient.get('/api/social/leaderboard', { params: { scope, period } })),
};

export interface DM {
  id: string;
  mine: boolean;
  body: string;
  created_at: string;
  read: boolean;
  concern: boolean;
}

export interface Conversation {
  username: string;
  display_name: string;
  can_message: boolean;
  unread: number;
  last: DM | null;
}

export const messagesApi = {
  list: () => data<{ items: Conversation[]; unread_total: number; note: string }>(apiClient.get('/api/messages')),
  thread: (u: string) =>
    data<{ with: { username: string; display_name: string }; can_message: boolean; items: DM[]; has_more: boolean; support: Safety | null }>(
      apiClient.get(`/api/messages/${u}`),
    ),
  send: (u: string, body: string) =>
    data<{ message: DM; safety: Safety | null }>(
      apiClient.post(`/api/messages/${u}`, { body }),
    ),
};

export const liveApi = {
  ticket: () => data<{ ticket: string; expires_in: number }>(apiClient.post('/api/live/ticket')),
  typing: (username: string) => apiClient.post('/api/live/typing', { username }),
  presence: (usernames: string[]) =>
    data<{ online: Record<string, boolean> }>(apiClient.get('/api/live/presence', { params: { usernames: usernames.join(',') } })),
};
