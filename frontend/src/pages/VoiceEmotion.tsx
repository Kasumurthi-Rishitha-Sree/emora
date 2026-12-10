import { useState, useEffect } from 'react';
import { motion } from 'framer-motion';
import { Mic, Upload, FileAudio } from 'lucide-react';
import { useAudioRecorder } from '../hooks/useAudioRecorder';
import { voiceApi, VoiceEmotionResponse } from '../api/voice';
import { NeonButton } from '../components/NeonButton';
import { LoadingSpinner } from '../components/LoadingSpinner';
import { ErrorDisplay } from '../components/ErrorDisplay';
import { EmotionCard } from '../components/EmotionCard';
import { Smile, Frown, Angry, Meh } from 'lucide-react';

export const VoiceEmotion = () => {
  const { isRecording, audioBlob, error: recorderError, startRecording, stopRecording, reset } = useAudioRecorder();
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [emotions, setEmotions] = useState<Record<string, number> | null>(null);

  const handleFileUpload = async (file: File) => {
    setLoading(true);
    setError(null);
    try {
      const response: VoiceEmotionResponse = await voiceApi.analyzeEmotion(file);
      setEmotions(response.emotions);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to analyze emotion');
    } finally {
      setLoading(false);
    }
  };

  const handleRecordedAudio = async () => {
    if (!audioBlob) return;
    const file = new File([audioBlob], 'recording.wav', { type: 'audio/wav' });
    await handleFileUpload(file);
    reset();
  };
  
  useEffect(() => {
    if (audioBlob && !isRecording) {
      handleRecordedAudio();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [audioBlob, isRecording]);

  const normalizedEmotions = emotions ? {
    happy: emotions.happy || emotions.joy || emotions.happiness || 0,
    sad: emotions.sad || emotions.sadness || 0,
    angry: emotions.angry || emotions.anger || 0,
    neutral: emotions.neutral || 0,
  } : null;

  return (
    <div className="min-h-screen bg-gradient-to-br from-dark-bg via-dark-card to-dark-bg p-4">
      <div className="container mx-auto max-w-4xl">
        <motion.div
          initial={{ opacity: 0, y: -20 }}
          animate={{ opacity: 1, y: 0 }}
          className="mb-8"
        >
          <h1 className="text-4xl font-bold mb-4 text-neon-cyan">Voice Emotion Analysis</h1>
        </motion.div>

        <div className="grid md:grid-cols-2 gap-6 mb-8">
          <motion.div
            initial={{ opacity: 0, x: -20 }}
            animate={{ opacity: 1, x: 0 }}
            className="card-glow p-8 text-center"
          >
            <h2 className="text-2xl font-semibold mb-6 text-neon-cyan">Record Audio</h2>
            <NeonButton
              onClick={isRecording ? stopRecording : startRecording}
              active={isRecording}
              className="w-full mb-4"
            >
              <Mic className="inline mr-2" size={20} />
              {isRecording ? 'Stop Recording' : 'Start Recording'}
            </NeonButton>
            {recorderError && <ErrorDisplay message={recorderError} />}
          </motion.div>

          <motion.div
            initial={{ opacity: 0, x: 20 }}
            animate={{ opacity: 1, x: 0 }}
            className="card-glow p-8"
          >
            <h2 className="text-2xl font-semibold mb-6 text-neon-cyan">Upload File</h2>
            <label className="block">
              <input
                type="file"
                accept="audio/*"
                onChange={(e) => {
                  const file = e.target.files?.[0];
                  if (file) handleFileUpload(file);
                }}
                className="hidden"
              />
              <div className="neon-button w-full text-center cursor-pointer">
                <Upload className="inline mr-2" size={20} />
                Choose Audio File
              </div>
            </label>
          </motion.div>
        </div>

        {loading && <LoadingSpinner />}
        {error && <ErrorDisplay message={error} onRetry={() => setError(null)} />}

        {normalizedEmotions && (
          <motion.div
            initial={{ opacity: 0, y: 20 }}
            animate={{ opacity: 1, y: 0 }}
            className="grid md:grid-cols-4 gap-4"
          >
            <EmotionCard
              label="Happy"
              value={normalizedEmotions.happy}
              icon={Smile}
              color="#00ff88"
            />
            <EmotionCard
              label="Sad"
              value={normalizedEmotions.sad}
              icon={Frown}
              color="#0088ff"
            />
            <EmotionCard
              label="Angry"
              value={normalizedEmotions.angry}
              icon={Angry}
              color="#ff0088"
            />
            <EmotionCard
              label="Neutral"
              value={normalizedEmotions.neutral}
              icon={Meh}
              color="#888888"
            />
          </motion.div>
        )}

        {!emotions && !loading && (
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            className="card-glow p-8 text-center"
          >
            <FileAudio size={64} className="mx-auto mb-4 text-gray-500" />
            <p className="text-gray-400">Record or upload audio to analyze emotions</p>
          </motion.div>
        )}
      </div>
    </div>
  );
};

