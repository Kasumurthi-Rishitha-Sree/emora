import { useState, useEffect } from 'react';
import { motion } from 'framer-motion';
import { Send, Mic, Upload, MessageSquare } from 'lucide-react';
import { useAudioRecorder } from '../hooks/useAudioRecorder';
import { voiceApi, ChatTextResponse, ChatAudioResponse } from '../api/voice';
import { NeonButton } from '../components/NeonButton';
import { LoadingSpinner } from '../components/LoadingSpinner';
import { ErrorDisplay } from '../components/ErrorDisplay';

export const Chatbot = () => {
  const [messages, setMessages] = useState<Array<{ role: 'user' | 'assistant'; text: string; emotion?: string }>>([]);
  const [inputText, setInputText] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const { isRecording, audioBlob, error: recorderError, startRecording, stopRecording, reset } = useAudioRecorder();

  const handleTextSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!inputText.trim() || loading) return;

    const userMessage = inputText.trim();
    setInputText('');
    setMessages(prev => [...prev, { role: 'user', text: userMessage }]);
    setLoading(true);
    setError(null);

    try {
      const response: ChatTextResponse = await voiceApi.chatText(userMessage);
      setMessages(prev => [...prev, {
        role: 'assistant',
        text: response.reply,
        emotion: response.top_emotion,
      }]);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to get response');
      setMessages(prev => prev.slice(0, -1));
    } finally {
      setLoading(false);
    }
  };

  const handleAudioSubmit = async () => {
    if (!audioBlob || loading) return;

    setLoading(true);
    setError(null);

    try {
      const file = new File([audioBlob], 'recording.wav', { type: 'audio/wav' });
      const response: ChatAudioResponse = await voiceApi.chatAudio(file);
      setMessages(prev => [...prev,
        { role: 'user', text: response.transcript },
        { role: 'assistant', text: response.reply, emotion: response.top_emotion },
      ]);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to process audio');
    } finally {
      setLoading(false);
      reset();
    }
  };

  useEffect(() => {
    if (audioBlob && !isRecording) {
      handleAudioSubmit();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [audioBlob, isRecording]);

  return (
    <div className="min-h-screen bg-gradient-to-br from-dark-bg via-dark-card to-dark-bg p-4">
      <div className="container mx-auto max-w-4xl h-screen flex flex-col">
        <motion.div
          initial={{ opacity: 0, y: -20 }}
          animate={{ opacity: 1, y: 0 }}
          className="mb-6"
        >
          <h1 className="text-4xl font-bold mb-4 text-neon-cyan">Mental Health Chatbot</h1>
        </motion.div>

        <div className="flex-1 card-glow p-6 mb-4 overflow-y-auto">
          {messages.length === 0 ? (
            <div className="text-center text-gray-400 py-12">
              <MessageSquare size={64} className="mx-auto mb-4 opacity-50" />
              <p>Start a conversation to get mental health support</p>
            </div>
          ) : (
            <div className="space-y-4">
              {messages.map((msg, idx) => (
                <motion.div
                  key={idx}
                  initial={{ opacity: 0, x: msg.role === 'user' ? 20 : -20 }}
                  animate={{ opacity: 1, x: 0 }}
                  className={`flex ${msg.role === 'user' ? 'justify-end' : 'justify-start'}`}
                >
                  <div
                    className={`max-w-[80%] p-4 rounded-lg ${
                      msg.role === 'user'
                        ? 'bg-neon-cyan/20 border border-neon-cyan/50'
                        : 'bg-dark-card border border-dark-border'
                    }`}
                  >
                    <div className="text-sm text-gray-400 mb-1">
                      {msg.role === 'user' ? 'You' : 'Assistant'}
                      {msg.emotion && ` • ${msg.emotion}`}
                    </div>
                    <div>{msg.text}</div>
                  </div>
                </motion.div>
              ))}
            </div>
          )}
          {loading && <LoadingSpinner />}
        </div>

        {error && <ErrorDisplay message={error} onRetry={() => setError(null)} />}
        {recorderError && <ErrorDisplay message={recorderError} />}

        <div className="card-glow p-4">
          <form onSubmit={handleTextSubmit} className="flex gap-2 mb-2">
            <input
              type="text"
              value={inputText}
              onChange={(e) => setInputText(e.target.value)}
              placeholder="Type your message..."
              className="flex-1 bg-dark-bg border border-dark-border rounded-lg px-4 py-2 focus:outline-none focus:border-neon-cyan"
              disabled={loading}
            />
            <NeonButton type="submit" disabled={loading || !inputText.trim()}>
              <Send size={20} />
            </NeonButton>
          </form>
          <NeonButton
            onClick={isRecording ? stopRecording : startRecording}
            active={isRecording}
            disabled={loading}
            className="w-full"
          >
            <Mic className="inline mr-2" size={20} />
            {isRecording ? 'Stop Recording' : 'Record Audio'}
          </NeonButton>
        </div>
      </div>
    </div>
  );
};

