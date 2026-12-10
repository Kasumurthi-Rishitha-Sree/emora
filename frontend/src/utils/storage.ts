export interface EmotionChunk {
  timestamp: string;
  happy: number;
  sad: number;
  angry: number;
  neutral: number;
  stress: number;
}

export interface SessionSummary {
  sessionId: string;
  date: string;
  startTime: string;
  endTime: string;
  chunks: EmotionChunk[];
  avg_happy: number;
  avg_sad: number;
  avg_angry: number;
  avg_neutral: number;
  avg_stress: number;
}

export interface DailySummary {
  date: string;
  sessions: SessionSummary[];
  avg_happy: number;
  avg_sad: number;
  avg_angry: number;
  avg_neutral: number;
  avg_stress: number;
}

const getStorageKey = (userId: string, key: string) => `mh_${userId}_${key}`;

export const storage = {
  saveChunk: (userId: string, chunk: EmotionChunk) => {
    const key = getStorageKey(userId, 'current_session_chunks');
    const chunks = storage.getCurrentSessionChunks(userId);
    chunks.push(chunk);
    localStorage.setItem(key, JSON.stringify(chunks));
  },

  getCurrentSessionChunks: (userId: string): EmotionChunk[] => {
    const key = getStorageKey(userId, 'current_session_chunks');
    const data = localStorage.getItem(key);
    return data ? JSON.parse(data) : [];
  },

  clearCurrentSession: (userId: string) => {
    const key = getStorageKey(userId, 'current_session_chunks');
    localStorage.removeItem(key);
  },

  saveSessionSummary: (userId: string, summary: SessionSummary) => {
    const key = getStorageKey(userId, 'session_summaries');
    const summaries = storage.getSessionSummaries(userId);
    summaries.push(summary);
    localStorage.setItem(key, JSON.stringify(summaries));
  },

  getSessionSummaries: (userId: string): SessionSummary[] => {
    const key = getStorageKey(userId, 'session_summaries');
    const data = localStorage.getItem(key);
    return data ? JSON.parse(data) : [];
  },

  getDailySummaries: (userId: string): DailySummary[] => {
    const summaries = storage.getSessionSummaries(userId);
    const dailyMap = new Map<string, SessionSummary[]>();

    summaries.forEach((summary) => {
      const date = summary.date;
      if (!dailyMap.has(date)) {
        dailyMap.set(date, []);
      }
      dailyMap.get(date)!.push(summary);
    });

    const dailySummaries: DailySummary[] = [];
    dailyMap.forEach((sessions, date) => {
      const totalChunks = sessions.flatMap((s) => s.chunks);
      const avg_happy = totalChunks.reduce((sum, c) => sum + c.happy, 0) / totalChunks.length;
      const avg_sad = totalChunks.reduce((sum, c) => sum + c.sad, 0) / totalChunks.length;
      const avg_angry = totalChunks.reduce((sum, c) => sum + c.angry, 0) / totalChunks.length;
      const avg_neutral = totalChunks.reduce((sum, c) => sum + c.neutral, 0) / totalChunks.length;
      const avg_stress = totalChunks.reduce((sum, c) => sum + c.stress, 0) / totalChunks.length;

      dailySummaries.push({
        date,
        sessions,
        avg_happy: isNaN(avg_happy) ? 0 : avg_happy,
        avg_sad: isNaN(avg_sad) ? 0 : avg_sad,
        avg_angry: isNaN(avg_angry) ? 0 : avg_angry,
        avg_neutral: isNaN(avg_neutral) ? 0 : avg_neutral,
        avg_stress: isNaN(avg_stress) ? 0 : avg_stress,
      });
    });

    return dailySummaries.sort((a, b) => new Date(b.date).getTime() - new Date(a.date).getTime());
  },

  getWeeklySummary: (userId: string): DailySummary[] => {
    const daily = storage.getDailySummaries(userId);
    return daily.slice(0, 7);
  },

  getMonthlySummary: (userId: string, month?: string, year?: number): DailySummary[] => {
    const daily = storage.getDailySummaries(userId);
    const now = new Date();
    const targetMonth = month ? parseInt(month) - 1 : now.getMonth();
    const targetYear = year || now.getFullYear();

    return daily.filter((d) => {
      const date = new Date(d.date);
      return date.getMonth() === targetMonth && date.getFullYear() === targetYear;
    });
  },
};

