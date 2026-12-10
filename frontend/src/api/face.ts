import apiClient from './client';

export interface FaceStatus {
  status: 'running' | 'stopped';
  last_emotions?: {
    happy: number;
    sad: number;
    angry: number;
    neutral: number;
  };
  window_average?: {
    happy: number;
    sad: number;
    angry: number;
    neutral: number;
  };
  stress?: number;
  last_update?: string;
}

export const faceApi = {
  start: async (): Promise<{ status: string }> => {
    const response = await apiClient.post('/api/face/start');
    return response.data;
  },

  stop: async (): Promise<{ status: string }> => {
    const response = await apiClient.post('/api/face/stop');
    return response.data;
  },

  getStatus: async (): Promise<FaceStatus> => {
    const response = await apiClient.get('/api/face/status');
    return response.data;
  },
};

