import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Search, Trophy, UserPlus, Users } from 'lucide-react';
import { socialApi, type LeaderRow, type MyCommunity, type UserCard } from '../api/community';
import { errorMessage } from '../api/client';
import { ErrorDisplay } from '../components/ErrorDisplay';
import { LoadingSpinner } from '../components/LoadingSpinner';
import { GlassCard, Notice, PageShell, Pill, SmallButton, inputCls } from '../components/ui';
import { BadgeGrid, CloseButton, LevelRing, StreakChip, XpBar } from '../components/community';

const FollowButton = ({ u, onChange }: { u: UserCard; onChange: (c: UserCard) => void }) => {
  const st = u.relationship.you_follow;
  const act = async () => {
    onChange(st === 'none' ? await socialApi.follow(u.username) : await socialApi.unfollow(u.username));
  };
  return (
    <SmallButton tone={st === 'none' ? 'accent' : 'default'} onClick={() => void act()}>
      {st === 'none' ? (u.relationship.follows_you ? 'Follow back' : 'Follow') : st === 'pending' ? 'Requested' : 'Following'}
    </SmallButton>
  );
};

export const Community = () => {
  const [me, setMe] = useState<MyCommunity | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [q, setQ] = useState('');
  const [results, setResults] = useState<UserCard[] | null>(null);
  const [requests, setRequests] = useState<(UserCard & { id: string })[]>([]);
  const [followers, setFollowers] = useState<UserCard[]>([]);
  const [closeIncoming, setCloseIncoming] = useState<UserCard[]>([]);
  const [following, setFollowing] = useState<(UserCard & { status: string })[]>([]);
  const [scope, setScope] = useState<'following' | 'everyone'>('following');
  const [period, setPeriod] = useState<'week' | 'all'>('week');
  const [board, setBoard] = useState<{ items: LeaderRow[]; note: string } | null>(null);

  const loadPeople = useCallback(() => {
    socialApi.me().then(setMe).catch((e) => setError(errorMessage(e)));
    socialApi.requests().then((r) => setRequests(r.items)).catch(() => undefined);
    socialApi.followers().then((r) => setFollowers(r.items)).catch(() => undefined);
    socialApi.following().then((r) => setFollowing(r.items)).catch(() => undefined);
    socialApi.closeList().then((r) => setCloseIncoming(r.incoming)).catch(() => undefined);
  }, []);
  const changed = (msg: string) => {
    setNotice(msg);
    loadPeople();
  };
  useEffect(loadPeople, [loadPeople]);

  useEffect(() => {
    socialApi.leaderboard(scope, period).then(setBoard).catch(() => undefined);
  }, [scope, period, following.length]);

  useEffect(() => {
    const term = q.trim();
    if (!term) return setResults(null);
    const t = setTimeout(() => {
      socialApi.search(term).then((r) => setResults(r.items)).catch((e) => setNotice(errorMessage(e)));
    }, 250);
    return () => clearTimeout(t);
  }, [q]);

  const answer = async (id: string, action: 'accept' | 'decline') => {
    try {
      await socialApi.answer(id, action);
      window.dispatchEvent(new Event('emora:social-changed'));
      loadPeople();
    } catch (e) {
      setNotice(errorMessage(e));
    }
  };

  if (error) return <PageShell title="Community"><ErrorDisplay message={error} onRetry={loadPeople} /></PageShell>;
  if (!me) return <PageShell title="Community"><LoadingSpinner /></PageShell>;
  const p = me.progress;

  return (
    <PageShell title="Community" subtitle="Find friends, cheer each other on, and compete to stay healthy.">
      {notice && (
        <div className="mb-4">
          <Notice>{notice}</Notice>
        </div>
      )}
      <div className="grid lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 space-y-6">
          <GlassCard title="You" right={<Link to={`/u/${me.username}`} className="text-sm text-cyan-300 underline">View my profile</Link>}>
            <div className="flex flex-wrap items-center gap-4 mb-4">
              <LevelRing level={p.level} progress={p.progress} />
              <div className="flex-1 min-w-[200px]">
                <div className="text-lg font-semibold text-white">{me.display_name} <span className="text-gray-400 text-sm">@{me.username}</span></div>
                <div className="text-sm text-gray-400 mb-2">
                  {p.xp_today} XP today (max {p.daily_cap}) · {p.xp_week} XP this week · {me.counts.followers} follower{me.counts.followers === 1 ? '' : 's'} · {me.counts.following} following
                </div>
                <XpBar p={p} />
              </div>
            </div>
            <StreakChip streak={p.streak} />
          </GlassCard>

          <GlassCard title="Find people" icon={<Search size={20} />}>
            <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search by username or name" aria-label="Search people" className={inputCls} />
            {results && (
              <div className="mt-3 space-y-2">
                {results.length === 0 && <p className="text-sm text-gray-400">No one found.</p>}
                {results.map((u) => (
                  <div key={u.username} className="flex items-center justify-between rounded-lg border border-slate-700 p-2">
                    <Link to={`/u/${u.username}`} className="text-sm">
                      <span className="text-white font-semibold">{u.display_name}</span> <span className="text-gray-400">@{u.username}</span>
                      <span className="ml-2"><Pill>level {u.level}</Pill></span>
                    </Link>
                    <FollowButton u={u} onChange={(c) => { setResults((r) => r?.map((x) => (x.username === c.username ? c : x)) || null); loadPeople(); }} />
                  </div>
                ))}
              </div>
            )}
          </GlassCard>

          <GlassCard title="Leaderboard" icon={<Trophy size={20} />}
            right={
              <div className="flex flex-wrap gap-1">
                <SmallButton tone={scope === 'following' ? 'accent' : 'default'} onClick={() => setScope('following')}>Friends</SmallButton>
                <SmallButton tone={scope === 'everyone' ? 'accent' : 'default'} onClick={() => setScope('everyone')}>Everyone</SmallButton>
                <SmallButton tone={period === 'week' ? 'accent' : 'default'} onClick={() => setPeriod('week')}>This week</SmallButton>
                <SmallButton tone={period === 'all' ? 'accent' : 'default'} onClick={() => setPeriod('all')}>All time</SmallButton>
              </div>
            }>
            {!board ? (
              <LoadingSpinner />
            ) : (
              <>
                <ol className="space-y-1" aria-label="Leaderboard">
                  {board.items.map((r) => (
                    <li key={r.username} className={`flex items-center justify-between rounded-lg px-3 py-2 ${r.is_you ? 'bg-cyan-500/10 border border-cyan-400/40' : 'border border-slate-800'}`}>
                      <span className="flex items-center gap-3">
                        <span className={`w-6 text-center font-bold ${r.rank === 1 ? 'text-amber-300' : r.rank === 2 ? 'text-gray-300' : r.rank === 3 ? 'text-orange-300' : 'text-gray-500'}`}>{r.rank}</span>
                        <Link to={`/u/${r.username}`} className="text-sm text-white hover:underline">
                          {r.display_name} <span className="text-gray-400">@{r.username}</span>
                        </Link>
                        <Pill>level {r.level}</Pill>
                      </span>
                      <span className="text-sm font-semibold text-cyan-200">{r.xp} XP</span>
                    </li>
                  ))}
                </ol>
                <p className="text-[11px] text-gray-500 mt-2">{board.note}</p>
              </>
            )}
          </GlassCard>

          <GlassCard title="Badges">
            <BadgeGrid earned={p.badges} all={p.all_badges} />
          </GlassCard>
        </div>

        <div className="space-y-6">
          <GlassCard title={`Requests${requests.length + closeIncoming.length ? ` (${requests.length + closeIncoming.length})` : ''}`} icon={<UserPlus size={20} />}>
            {closeIncoming.length > 0 && (
              <ul className="space-y-2 mb-3">
                {closeIncoming.map((r) => (
                  <li key={r.username} className="rounded-lg border border-pink-400/40 bg-pink-500/5 p-2">
                    <div className="text-sm text-white mb-1">
                      <Link to={`/u/${r.username}`}>{r.display_name} <span className="text-gray-400">@{r.username}</span></Link> wants to be close friends
                    </div>
                    <CloseButton u={r} onDone={changed} />
                  </li>
                ))}
              </ul>
            )}
            {requests.length === 0 && closeIncoming.length === 0 ? (
              <p className="text-sm text-gray-400">No requests.</p>
            ) : (
              <ul className="space-y-2">
                {requests.map((r) => (
                  <li key={r.id} className="rounded-lg border border-slate-700 p-2">
                    <Link to={`/u/${r.username}`} className="text-sm text-white">{r.display_name} <span className="text-gray-400">@{r.username}</span></Link>
                    <div className="flex gap-2 mt-2">
                      <SmallButton tone="accent" onClick={() => void answer(r.id, 'accept')}>Accept</SmallButton>
                      <SmallButton onClick={() => void answer(r.id, 'decline')}>Decline</SmallButton>
                    </div>
                  </li>
                ))}
              </ul>
            )}
            <p className="text-[11px] text-gray-500 mt-2">Accepted followers can see the habits you share with them.</p>
          </GlassCard>

          <GlassCard title="Followers" icon={<Users size={20} />}>
            {followers.length === 0 ? (
              <p className="text-sm text-gray-400">No followers yet.</p>
            ) : (
              <ul className="space-y-2">
                {followers.map((f) => (
                  <li key={f.username} className="flex items-center justify-between gap-2 text-sm">
                    <Link to={`/u/${f.username}`} className="text-gray-200 truncate">
                      {f.display_name} <span className="text-gray-500">@{f.username}</span>
                    </Link>
                    <CloseButton u={f} onDone={changed} />
                  </li>
                ))}
              </ul>
            )}
            <p className="text-[11px] text-gray-500 mt-2">
              Close friends is mutual: either of you can ask, the other accepts, and then you both see each other's main check-in feeling per day (never journals, chats, sessions or anything detailed). Either of you can end it any time.
            </p>
          </GlassCard>

          <GlassCard title="Following">
            {following.length === 0 ? (
              <p className="text-sm text-gray-400">Search for a friend's username to follow them.</p>
            ) : (
              <ul className="space-y-2">
                {following.map((f) => (
                  <li key={f.username} className="flex items-center justify-between gap-2 text-sm">
                    <Link to={`/u/${f.username}`} className="text-gray-200 truncate">{f.display_name} <span className="text-gray-500">@{f.username}</span></Link>
                    <span className="flex items-center gap-1">
                      {f.status === 'accepted' ? <CloseButton u={f} onDone={changed} /> : <Pill tone="muted">requested</Pill>}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </GlassCard>
        </div>
      </div>
    </PageShell>
  );
};
