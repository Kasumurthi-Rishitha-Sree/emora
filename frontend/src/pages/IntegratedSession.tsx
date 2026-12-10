import { useState, useEffect, useRef } from 'react';
import { motion } from 'framer-motion';
import { Send, Mic, Camera, CameraOff, Volume2, VolumeX } from 'lucide-react';
import { useFaceMonitoring } from '../hooks/useFaceMonitoring';
import { useAudioRecorder } from '../hooks/useAudioRecorder';
import { useTextToSpeech } from '../hooks/useTextToSpeech';
import { useTheme } from '../context/ThemeContext';
import { voiceApi, ChatTextResponse, ChatAudioResponse, VoiceEmotionResponse } from '../api/voice';
import { NeonButton } from '../components/NeonButton';
import { LoadingSpinner } from '../components/LoadingSpinner';
import { ErrorDisplay } from '../components/ErrorDisplay';
import { EmotionRing } from '../components/EmotionRing';
import { StressMeter } from '../components/StressMeter';
import { convertWebmToWav } from '../utils/audioConverter';

interface Message {
  role: 'user' | 'assistant';
  text: string;
  emotion?: string;
  emotionDistribution?: Record<string, number>;
}

export const IntegratedSession = () => {
  const {
    isRunning: faceRunning,
    loading: faceLoading,
    error: faceError,
    start: startFace,
    stop: stopFace,
    lastEmotions,
    stress,
  } = useFaceMonitoring();

  const chatRecorder = useAudioRecorder();
  const emotionRecorder = useAudioRecorder();
  const { speak, stop: stopSpeech } = useTextToSpeech();
  const { colors } = useTheme();

  const [messages, setMessages] = useState<Message[]>([
    {
      role: 'assistant',
      text: 'How are you feeling today? What\'s on your mind?',
    },
  ]);
  const [inputText, setInputText] = useState('');
  const [chatLoading, setChatLoading] = useState(false);
  const [chatError, setChatError] = useState<string | null>(null);
  const [voiceEmotions, setVoiceEmotions] = useState<Record<string, number> | null>(null);
  const [voiceLoading, setVoiceLoading] = useState(false);
  const [voiceError, setVoiceError] = useState<string | null>(null);
  const [voiceEnabled, setVoiceEnabled] = useState(true);
  const processingAudioRef = useRef(false);
  const initialMessageSpokenRef = useRef(false);

  const handleTextSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!inputText.trim() || chatLoading) return;

    const userText = inputText.trim();
    setInputText('');
    setMessages(prev => [...prev, { role: 'user', text: userText }]);
    setChatLoading(true);
    setChatError(null);

    try {
      const response: ChatTextResponse = await voiceApi.chatText(userText);
      const assistantMessage = {
        role: 'assistant' as const,
        text: response.reply,
        emotion: response.top_emotion,
        emotionDistribution: response.emotion_distribution,
      };
      setMessages(prev => [...prev, assistantMessage]);
      
      if (voiceEnabled && response.reply) {
        speak(response.reply);
      }
    } catch (err) {
      setChatError(err instanceof Error ? err.message : 'Failed to get response');
      setMessages(prev => prev.slice(0, -1));
    } finally {
      setChatLoading(false);
    }
  };

  const handleAudioChat = async (blob: Blob) => {
    if (processingAudioRef.current || !blob || blob.size === 0) {
      if (blob && blob.size === 0) {
        setChatError('No audio data recorded. Please try again.');
      }
      return;
    }
    
    processingAudioRef.current = true;
    setChatLoading(true);
    setChatError(null);

    try {
      let wavBlob: Blob = blob;
      
      if (blob.type.includes('webm') || blob.type.includes('ogg')) {
        try {
          wavBlob = await convertWebmToWav(blob);
          if (!wavBlob || wavBlob.size === 0) {
            throw new Error('Conversion produced empty file');
          }
        } catch (convErr) {
          console.error('WAV conversion failed:', convErr);
          setChatError('Failed to convert audio format. Please try again.');
          processingAudioRef.current = false;
          chatRecorder.reset();
          return;
        }
      }

      const file = new File([wavBlob], 'recording.wav', { type: 'audio/wav' });
      const response: ChatAudioResponse = await voiceApi.chatAudio(file);
      
      const assistantMessage = {
        role: 'assistant' as const,
        text: response.reply,
        emotion: response.top_emotion,
        emotionDistribution: response.emotion_distribution,
      };
      
      setMessages(prev => [...prev,
        { role: 'user', text: response.transcript },
        assistantMessage,
      ]);
      
      if (voiceEnabled && response.reply) {
        speak(response.reply);
      }
    } catch (err) {
      const errorMessage = err instanceof Error ? err.message : 'Failed to process audio';
      setChatError(errorMessage);
      console.error('Audio chat error:', err);
    } finally {
      setChatLoading(false);
      chatRecorder.reset();
      lastChatBlobRef.current = null;
      processingAudioRef.current = false;
    }
  };

  const handleVoiceEmotion = async (blob: Blob) => {
    if (!blob || blob.size === 0) {
      setVoiceError('No audio data recorded. Please try again.');
      return;
    }

    setVoiceLoading(true);
    setVoiceError(null);

    try {
      let wavBlob: Blob = blob;
      
      if (blob.type.includes('webm') || blob.type.includes('ogg')) {
        try {
          wavBlob = await convertWebmToWav(blob);
          if (!wavBlob || wavBlob.size === 0) {
            throw new Error('Conversion produced empty file');
          }
        } catch (convErr) {
          console.error('WAV conversion failed:', convErr);
          setVoiceError('Failed to convert audio format. Please try again.');
          emotionRecorder.reset();
          lastEmotionBlobRef.current = null;
          return;
        }
      }

      const file = new File([wavBlob], 'recording.wav', { type: 'audio/wav' });
      const response: VoiceEmotionResponse = await voiceApi.analyzeEmotion(file);
      setVoiceEmotions(response.emotions);
    } catch (err) {
      const errorMessage = err instanceof Error ? err.message : 'Failed to analyze emotion';
      setVoiceError(errorMessage);
      console.error('Voice emotion error:', err);
    } finally {
      setVoiceLoading(false);
      emotionRecorder.reset();
      lastEmotionBlobRef.current = null;
    }
  };

  const lastChatBlobRef = useRef<Blob | null>(null);
  const lastEmotionBlobRef = useRef<Blob | null>(null);

  useEffect(() => {
    if (chatRecorder.audioBlob && 
        !chatRecorder.isRecording && 
        !processingAudioRef.current &&
        chatRecorder.audioBlob !== lastChatBlobRef.current) {
      lastChatBlobRef.current = chatRecorder.audioBlob;
      handleAudioChat(chatRecorder.audioBlob);
    }
  }, [chatRecorder.audioBlob, chatRecorder.isRecording]);

  useEffect(() => {
    if (emotionRecorder.audioBlob && 
        !emotionRecorder.isRecording &&
        emotionRecorder.audioBlob !== lastEmotionBlobRef.current) {
      lastEmotionBlobRef.current = emotionRecorder.audioBlob;
      handleVoiceEmotion(emotionRecorder.audioBlob);
    }
  }, [emotionRecorder.audioBlob, emotionRecorder.isRecording]);

  useEffect(() => {
    if (voiceEnabled && messages.length === 1 && messages[0].role === 'assistant' && !initialMessageSpokenRef.current) {
      speak(messages[0].text);
      initialMessageSpokenRef.current = true;
    }
    
    return () => {
      stopSpeech();
    };
  }, [speak, stopSpeech]);

  const dominantEmotion = lastEmotions
    ? (Object.entries(lastEmotions) as [string, number][]).reduce((a, b) => (a[1] > b[1] ? a : b))[0]
    : null;

  const emotionColors: Record<string, string> = {
    happy: '#00ff88',
    sad: '#0088ff',
    angry: '#ff0088',
    neutral: '#888888',
  };

  return (
    <div className="min-h-screen bg-gradient-to-b from-slate-900 via-slate-950 to-black p-4">
      <div className="container mx-auto max-w-7xl">
        <div className="grid lg:grid-cols-3 gap-6">
          <motion.div
            initial={{ opacity: 0, x: -20 }}
            animate={{ opacity: 1, x: 0 }}
            className="bg-slate-900/60 backdrop-blur-md border rounded-2xl p-6 transition-all duration-300"
            style={{
              borderColor: colors.primaryBorder.includes('cyan') ? 'rgba(6, 182, 212, 0.3)' : colors.primaryBorder.includes('green') ? 'rgba(34, 197, 94, 0.3)' : 'rgba(168, 85, 247, 0.3)',
              boxShadow: `0 0 20px ${colors.primaryGlow.replace('0.5', '0.2')}`,
            }}
            whileHover={{
              boxShadow: `0 0 30px ${colors.primaryGlow.replace('0.5', '0.3')}`,
            }}
          >
            <div className="flex items-center justify-between mb-4">
              <h2 className={`text-2xl font-bold text-${colors.primaryText}`}>AI Chatbot</h2>
              <button
                onClick={() => {
                  setVoiceEnabled(!voiceEnabled);
                  if (!voiceEnabled === false) {
                    stopSpeech();
                  }
                }}
                className={`p-2 rounded-lg border transition-all ${
                  voiceEnabled
                    ? `border-${colors.primary} bg-${colors.primary}/20 text-${colors.primaryText}`
                    : 'border-slate-700 text-gray-500'
                }`}
                style={{
                  borderColor: voiceEnabled ? undefined : undefined,
                  color: voiceEnabled ? undefined : undefined,
                }}
                onMouseEnter={(e) => {
                  if (!voiceEnabled) {
                    e.currentTarget.style.color = colors.primaryText.includes('cyan') ? '#22d3ee' : colors.primaryText.includes('green') ? '#4ade80' : '#a78bfa';
                  }
                }}
                onMouseLeave={(e) => {
                  if (!voiceEnabled) {
                    e.currentTarget.style.color = '#6b7280';
                  }
                }}
                title={voiceEnabled ? 'Disable voice' : 'Enable voice'}
              >
                {voiceEnabled ? <Volume2 size={20} /> : <VolumeX size={20} />}
              </button>
            </div>
            
            <div className="h-96 overflow-y-auto mb-4 space-y-3">
              {messages.map((msg, idx) => (
                <motion.div
                  key={idx}
                  initial={{ opacity: 0, x: msg.role === 'user' ? 20 : -20 }}
                  animate={{ opacity: 1, x: 0 }}
                  className={`p-3 rounded-lg ${
                    msg.role === 'user'
                      ? `bg-${colors.primary}/20 border ml-auto max-w-[80%]`
                      : 'bg-slate-800/50 border border-slate-700 max-w-[90%]'
                  }`}
                  style={msg.role === 'user' ? {
                    borderColor: colors.primaryGlow.replace('0.5', '0.5'),
                  } : {}}
                >
                  <div className="text-xs text-gray-400 mb-1">
                    {msg.role === 'user' ? 'You' : 'Assistant'}
                    {msg.emotion && ` • ${msg.emotion}`}
                  </div>
                  <div className="text-sm">{msg.text}</div>
                </motion.div>
              ))}
              {chatLoading && <LoadingSpinner />}
            </div>

            {chatError && (
              <div className="mb-2">
                <ErrorDisplay message={chatError} onRetry={() => setChatError(null)} />
              </div>
            )}
            {chatRecorder.error && (
              <div className="mb-2">
                <ErrorDisplay message={chatRecorder.error} onRetry={() => chatRecorder.reset()} />
              </div>
            )}

            <form onSubmit={handleTextSubmit} className="flex gap-2 mb-2">
              <input
                type="text"
                value={inputText}
                onChange={(e) => setInputText(e.target.value)}
                placeholder="Type your message..."
                className={`flex-1 bg-slate-800/50 border border-slate-700 rounded-lg px-4 py-2 text-sm focus:outline-none focus:border-${colors.primary}`}
                disabled={chatLoading || chatRecorder.isRecording}
              />
              <NeonButton type="submit" disabled={chatLoading || chatRecorder.isRecording || !inputText.trim()}>
                <Send size={18} />
              </NeonButton>
            </form>

            <NeonButton
              onClick={chatRecorder.isRecording ? chatRecorder.stopRecording : () => chatRecorder.startRecording(7000)}
              active={chatRecorder.isRecording}
              disabled={chatLoading}
              className="w-full"
            >
              <Mic className="inline mr-2" size={18} />
              {chatRecorder.isRecording ? 'Stop Recording' : 'Record Audio'}
            </NeonButton>
          </motion.div>

          <motion.div
            initial={{ opacity: 0, y: 20 }}
            animate={{ opacity: 1, y: 0 }}
            className="bg-slate-900/60 backdrop-blur-md border rounded-2xl p-6 transition-all duration-300"
            style={{
              borderColor: colors.primaryBorder.includes('cyan') ? 'rgba(6, 182, 212, 0.3)' : colors.primaryBorder.includes('green') ? 'rgba(34, 197, 94, 0.3)' : 'rgba(168, 85, 247, 0.3)',
              boxShadow: `0 0 20px ${colors.primaryGlow.replace('0.5', '0.2')}`,
            }}
            whileHover={{
              boxShadow: `0 0 30px ${colors.primaryGlow.replace('0.5', '0.3')}`,
            }}
          >
            <h2 className={`text-2xl font-bold mb-4 text-${colors.primaryText}`}>Live Face Analysis</h2>

            <div className="mb-4">
              <NeonButton
                onClick={faceRunning ? stopFace : startFace}
                disabled={faceLoading}
                active={faceRunning}
                className="w-full mb-4"
              >
                {faceRunning ? (
                  <>
                    <CameraOff className="inline mr-2" size={18} />
                    Stop Face Analysis
                  </>
                ) : (
                  <>
                    <Camera className="inline mr-2" size={18} />
                    Start Face Analysis
                  </>
                )}
              </NeonButton>
              {faceError && <ErrorDisplay message={faceError} />}
            </div>

            {faceRunning && lastEmotions && (
              <>
                <div className="mb-4">
                  <EmotionRing emotions={lastEmotions} />
                </div>

                {dominantEmotion && (
                  <div className={`mb-4 p-4 bg-slate-800/50 rounded-lg border text-center`}
                    style={{
                      borderColor: colors.primaryBorder.includes('cyan') ? 'rgba(6, 182, 212, 0.3)' : colors.primaryBorder.includes('green') ? 'rgba(34, 197, 94, 0.3)' : 'rgba(168, 85, 247, 0.3)',
                    }}
                  >
                    <div className="text-sm text-gray-400 mb-1">Dominant Emotion</div>
                    <div className="text-2xl font-bold capitalize" style={{ color: emotionColors[dominantEmotion] }}>
                      {dominantEmotion}
                    </div>
                    <div className="text-sm text-gray-400 mt-1">
                      {dominantEmotion && lastEmotions[dominantEmotion as keyof typeof lastEmotions]?.toFixed(1)}%
                    </div>
                  </div>
                )}

                {stress !== null && <StressMeter stress={stress} />}

                <div className="mt-4 text-xs text-gray-400 text-center">
                  Camera is in use for real-time analysis
                </div>
              </>
            )}

            {!faceRunning && (
              <div className="text-center text-gray-500 py-12">
                <Camera size={48} className="mx-auto mb-4 opacity-50" />
                <p className="text-sm">Start face analysis to see real-time emotions</p>
              </div>
            )}
          </motion.div>

          <motion.div
            initial={{ opacity: 0, x: 20 }}
            animate={{ opacity: 1, x: 0 }}
            className="bg-slate-900/60 backdrop-blur-md border rounded-2xl p-6 transition-all duration-300"
            style={{
              borderColor: colors.primaryBorder.includes('cyan') ? 'rgba(6, 182, 212, 0.3)' : colors.primaryBorder.includes('green') ? 'rgba(34, 197, 94, 0.3)' : 'rgba(168, 85, 247, 0.3)',
              boxShadow: `0 0 20px ${colors.primaryGlow.replace('0.5', '0.2')}`,
            }}
            whileHover={{
              boxShadow: `0 0 30px ${colors.primaryGlow.replace('0.5', '0.3')}`,
            }}
          >
            <h2 className={`text-2xl font-bold mb-4 text-${colors.primaryText}`}>Voice Emotion Snapshot</h2>

            <NeonButton
              onClick={emotionRecorder.isRecording ? emotionRecorder.stopRecording : () => emotionRecorder.startRecording(7000)}
              active={emotionRecorder.isRecording}
              disabled={voiceLoading}
              className="w-full mb-4"
            >
              <Mic className="inline mr-2" size={18} />
              {emotionRecorder.isRecording ? 'Stop Recording' : 'Record Voice Sample'}
            </NeonButton>

            {voiceLoading && <LoadingSpinner />}
            {voiceError && (
              <div className="mb-2">
                <ErrorDisplay message={voiceError} onRetry={() => setVoiceError(null)} />
              </div>
            )}
            {emotionRecorder.error && (
              <div className="mb-2">
                <ErrorDisplay message={emotionRecorder.error} onRetry={() => emotionRecorder.reset()} />
              </div>
            )}

            {messages.length > 0 && messages[messages.length - 1].emotionDistribution && (
              <div className="mt-4">
                <div className="text-sm text-gray-400 mb-2">Last Chat Audio Emotion</div>
                <div className="space-y-2">
                  {Object.entries(messages[messages.length - 1].emotionDistribution!).map(([emotion, value]) => (
                    <div key={emotion} className="flex items-center justify-between text-sm">
                      <span className="capitalize">{emotion}</span>
                      <span className="font-semibold" style={{ color: emotionColors[emotion] || '#888' }}>
                        {value.toFixed(1)}%
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {!voiceEmotions && !voiceLoading && (
              <div className="text-center text-gray-500 py-12">
                <Mic size={48} className="mx-auto mb-4 opacity-50" />
                <p className="text-sm">Record a voice sample to analyze emotions</p>
              </div>
            )}
          </motion.div>
        </div>
      </div>
    </div>
  );
};
