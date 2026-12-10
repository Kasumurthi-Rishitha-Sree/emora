import apiClient from './client';

export const healthApi = {
  check: async (): Promise<{ status: string; message: string }> => {
    const response = await apiClient.get('/health');
    return response.data;
  },
};

