import apiClient from './client';

export interface VoiceEmotionResponse {
  status: string;
  emotions: Record<string, number>;
}

export interface ChatTextRequest {
  text: string;
}

export interface ChatTextResponse {
  status: string;
  top_emotion: string;
  emotion_confidence: number;
  emotion_distribution: {
    happy: number;
    sad: number;
    angry: number;
    neutral: number;
  };
  reply: string;
}

export interface ChatAudioResponse extends ChatTextResponse {
  transcript: string;
}

export const voiceApi = {
  analyzeEmotion: async (audioFile: File): Promise<VoiceEmotionResponse> => {
    const formData = new FormData();
    formData.append('audio', audioFile);
    const response = await apiClient.post('/api/voice/emotion', formData, {
      headers: {
        'Content-Type': 'multipart/form-data',
      },
    });
    return response.data;
  },

  chatText: async (text: string): Promise<ChatTextResponse> => {
    const response = await apiClient.post('/api/voice/chat-text', { text });
    return response.data;
  },

  chatAudio: async (audioFile: File): Promise<ChatAudioResponse> => {
    const formData = new FormData();
    formData.append('audio', audioFile);
    const response = await apiClient.post('/api/voice/chat-audio', formData, {
      headers: {
        'Content-Type': 'multipart/form-data',
      },
    });
    return response.data;
  },
};

