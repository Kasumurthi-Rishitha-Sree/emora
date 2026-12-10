import { EmotionChunk, SessionSummary } from './storage';

const fmtPct = (value: number | null | undefined, digits = 1) => {
  if (value === null || value === undefined || Number.isNaN(value)) return 'not available';
  return `${value.toFixed(digits)}%`;
};

const summarizeEmotions = (data?: { happy: number; sad: number; angry: number; neutral: number }) => {
  if (!data) return 'not available';
  return [
    `happy ${fmtPct(data.happy)}`,
    `sad ${fmtPct(data.sad)}`,
    `angry ${fmtPct(data.angry)}`,
    `neutral ${fmtPct(data.neutral)}`,
  ].join(', ');
};

export interface StressTrendSummary {
  points: number;
  min: number | null;
  max: number | null;
  avg: number | null;
  latest: number | null;
  change: number | null;
  direction: 'up' | 'down' | 'flat' | 'unknown';
}

export interface StressPoint {
  time: string;
  timestamp: string;
  stress: number;
}

interface ReportInput {
  userName?: string;
  latestChunk: EmotionChunk | null;
  sessionSummary: SessionSummary | null;
  weeklySummary?: { happy: number; sad: number; angry: number; neutral: number } | null;
  monthlySummary?: { happy: number; sad: number; angry: number; neutral: number } | null;
  stressTrend: StressTrendSummary;
  suggestions: string[];
  stressSeries: StressPoint[];
}

const sparkline = (values: number[]) => {
  if (!values.length) return 'not available';
  const blocks = ['▁', '▂', '▃', '▄', '▅', '▆', '▇', '█'];
  const min = Math.min(...values);
  const max = Math.max(...values);
  if (min === max) return blocks[0].repeat(values.length);
  return values
    .map((v) => {
      const norm = (v - min) / (max - min);
      const idx = Math.min(blocks.length - 1, Math.floor(norm * blocks.length));
      return blocks[idx];
    })
    .join('');
};

const formatSeriesWindow = (series: StressPoint[]) => {
  if (!series.length) return 'not available';
  const start = series[0];
  const end = series[series.length - 1];
  return `${start.time} → ${end.time}`;
};

export const buildMegaModelReport = ({
  userName,
  latestChunk,
  sessionSummary,
  weeklySummary,
  monthlySummary,
  stressTrend,
  suggestions,
   stressSeries,
}: ReportInput) => {
  const now = new Date();
  const stressValues = stressSeries.map((p) => p.stress);
  const trendLine = sparkline(stressValues);
  const trendWindow = formatSeriesWindow(stressSeries);
  const latestFromSeries = stressSeries.length ? stressSeries[stressSeries.length - 1].stress : null;
  const latestTimestamp = stressSeries.length ? stressSeries[stressSeries.length - 1].timestamp : null;
  const latestStressDisplay = latestChunk?.stress ?? latestFromSeries;
  const latestTimeDisplay = latestChunk?.timestamp || latestTimestamp || 'no timestamp';

  const header = [
    '=== Mental Health AI Suite — Mega Model Report ===',
    `User: ${userName || 'Unknown user'}`,
    `Generated: ${now.toLocaleString()}`,
    '',
  ];

  const faceSection = [
    '[1] Vision Model (Face) — Stress & Emotions',
    `Latest live stress: ${fmtPct(latestStressDisplay)} at ${latestTimeDisplay}`,
    `Stress trend: points ${stressTrend.points}, avg ${fmtPct(stressTrend.avg)}, min ${fmtPct(stressTrend.min)}, max ${fmtPct(stressTrend.max)}, change ${fmtPct(stressTrend.change)} (${stressTrend.direction})`,
    `Stress trend chart: ${trendLine}`,
    `Time window: ${trendWindow}`,
    `Latest live emotions: ${summarizeEmotions(latestChunk || undefined)}`,
    `Session average stress: ${fmtPct(sessionSummary?.avg_stress)}`,
    `Session average emotions: ${summarizeEmotions(
      sessionSummary
        ? {
            happy: sessionSummary.avg_happy,
            sad: sessionSummary.avg_sad,
            angry: sessionSummary.avg_angry,
            neutral: sessionSummary.avg_neutral,
          }
        : undefined
    )}`,
    `Weekly average emotions: ${summarizeEmotions(weeklySummary || undefined)}`,
    `Monthly average emotions: ${summarizeEmotions(monthlySummary || undefined)}`,
    '',
  ];

  const voiceSection = [
    '[2] Voice Model — Acoustic Emotion & Prosody',
    'Tip: Persist your voice emotion results to include them here.',
    '',
  ];

  const languageSection = [
    '[3] Language Model — Conversational Insights',
    'Tip: Persist chat/session summaries to add key conversation insights.',
    '',
  ];

  const recommendationSection = [
    '[4] Personalized Suggestions',
    ...suggestions.map((s, idx) => `${idx + 1}. ${s}`),
    '',
  ];

  const nextSteps = [
    'Next steps:',
    '- Run a full session to refresh live stress/emotion data.',
    '- Save voice/chat summaries to enrich this report automatically.',
    '',
    'End of report.',
  ];

  return [...header, ...faceSection, ...voiceSection, ...languageSection, ...recommendationSection, ...nextSteps].join('\n');
};

export const downloadReport = (filename: string, content: string) => {
  const blob = new Blob([content], { type: 'text/plain' });
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
};

