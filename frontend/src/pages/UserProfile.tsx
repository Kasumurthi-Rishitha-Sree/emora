import { useCallback, useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { Heart, Lock } from 'lucide-react';
import { Notice } from '../components/ui';
import { socialApi, type Profile } from '../api/community';
import { errorMessage } from '../api/client';
import { ErrorDisplay } from '../components/ErrorDisplay';
import { LoadingSpinner } from '../components/LoadingSpinner';
import { GlassCard, PageShell, Pill, SmallButton } from '../components/ui';
import { BadgeGrid, CloseButton, HabitCharts, LevelRing, MoodStrip, StreakChip, XpBar } from '../components/community';

export const UserProfile = () => {
  const { username = '' } = useParams();
  const [p, setP] = useState<Profile | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const load = useCallback(() => {
    setError(null);
    socialApi.profile(username).then(setP).catch((e) => setError(errorMessage(e)));
  }, [username]);
  useEffect(load, [load]);

  const act = async () => {
    if (!p) return;
    try {
      if (p.relationship.you_follow === 'none') await socialApi.follow(p.username);
      else await socialApi.unfollow(p.username);
      load();
    } catch (e) {
      setError(errorMessage(e));
    }
  };

  if (error) return <PageShell title="Profile"><ErrorDisplay message={error} onRetry={load} /></PageShell>;
  if (!p) return <PageShell title="Profile"><LoadingSpinner /></PageShell>;
  const r = p.relationship;

  return (
    <PageShell title={p.display_name} subtitle={`@${p.username}${p.bio ? ` · ${p.bio}` : ''}`}
      actions={
        r.self ? (
          <Link to="/settings" className="text-sm text-cyan-300 underline">Edit what you share</Link>
        ) : (
          <div className="flex items-center gap-2">
            {r.follows_you && <Pill>follows you</Pill>}
            <CloseButton u={p} onDone={(m) => { setNotice(m); load(); }} />
            <SmallButton tone={r.you_follow === 'none' ? 'accent' : 'default'} onClick={() => void act()}>
              {r.you_follow === 'none' ? (r.follows_you ? 'Follow back' : 'Follow') : r.you_follow === 'pending' ? 'Requested (cancel)' : 'Unfollow'}
            </SmallButton>
          </div>
        )
      }>
      {notice && <div className="mb-4"><Notice>{notice}</Notice></div>}
      <div className="grid lg:grid-cols-3 gap-6">
        <GlassCard title="Progress" className="lg:col-span-2">
          <div className="flex flex-wrap items-center gap-4 mb-4">
            <LevelRing level={p.level_info.level} progress={p.level_info.progress} />
            <div className="flex-1 min-w-[200px]">
              <div className="text-sm text-gray-400 mb-2">{p.xp_week} XP this week</div>
              <XpBar p={p.level_info} />
            </div>
          </div>
          <StreakChip streak={p.streak} />
        </GlassCard>
        <GlassCard title={`Badges (${p.badges.length})`}>
          <BadgeGrid earned={p.badges} />
        </GlassCard>

        <GlassCard title="Habits (last 30 days)" className="lg:col-span-3">
          {p.habits ? (
            <>
              <HabitCharts series={p.habits} />
              {p.hidden.some_habits && <p className="text-xs text-gray-500 mt-2">{p.hidden.some_habits}</p>}
            </>
          ) : (
            <div className="flex items-center gap-2 text-sm text-gray-400">
              <Lock size={16} /> {p.hidden.habits || 'No habits shared.'}
            </div>
          )}
        </GlassCard>

        <GlassCard title="Mood (close friends only)" className="lg:col-span-3" icon={<Heart size={20} />}>
          {p.mood ? (
            <MoodStrip mood={p.mood} />
          ) : (
            <div className="flex items-center gap-2 text-sm text-gray-400">
              <Lock size={16} /> {p.hidden.mood}
            </div>
          )}
        </GlassCard>
      </div>
    </PageShell>
  );
};
