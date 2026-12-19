import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { MessageCircle, Search, Trophy, UserPlus, Users, X } from 'lucide-react';
import { socialApi, type LeaderRow, type MyCommunity, type UserCard } from '../api/community';
import { errorMessage } from '../api/client';
import { ErrorDisplay } from '../components/ErrorDisplay';
import { LoadingSpinner } from '../components/LoadingSpinner';
import { PageSkeleton } from '../components/Skeleton';
import { GlassCard, Notice, PageShell, Pill, SmallButton, inputCls } from '../components/ui';
import { Avatar, BadgeGrid, HeartButton, LevelRing, StreakChip, XpBar } from '../components/community';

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

const QUOTES = [
  'Be true to yourself, be kind to each other. We are not racing to beat anyone; we are growing together, one honest step at a time.',
  'Every glass of water, every early night, every honest log is a quiet promise kept to yourself. Let us keep them together.',
  'Compete with heart, celebrate each other, and never trade honesty for points. The real win is feeling better, together.',
  'Some days you lead, some days you cheer. Both are how we rise together.',
]

export const Community = () => {
  const [me, setMe] = useState<MyCommunity | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [q, setQ] = useState('');
  const [results, setResults] = useState<UserCard[] | null>(null);
  const [requests, setRequests] = useState<(UserCard & { id: string })[]>([]);
  const [followers, setFollowers] = useState<UserCard[]>([]);
  const [closeIncoming, setCloseIncoming] = useState<UserCard[]>([]);
  const [justAccepted, setJustAccepted] = useState<UserCard[]>([]);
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
  const followBack = async (u: UserCard) => {
    try {
      await socialApi.follow(u.username);
      setJustAccepted((j) => j.filter((x) => x.username !== u.username));
      setNotice(`You now follow ${u.display_name} back. Tap the heart in Following to ask them to be close friends.`);
      loadPeople();
    } catch (e) {
      setNotice(errorMessage(e));
    }
  };
  const removeFollower = async (u: UserCard) => {
    await socialApi.removeFollower(u.username).catch(() => undefined);
    loadPeople();
  };
  const unfollow = async (u: UserCard) => {
    await socialApi.unfollow(u.username).catch(() => undefined);
    loadPeople();
  };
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
      const c = await socialApi.answer(id, action);
      if (action === 'accept' && c.relationship.you_follow === 'none') setJustAccepted((j) => [c, ...j]);
      window.dispatchEvent(new Event('emora:social-changed'));
      loadPeople();
    } catch (e) {
      setNotice(errorMessage(e));
    }
  };

  if (error) return <PageShell title="Community"><ErrorDisplay message={error} onRetry={loadPeople} /></PageShell>;
  if (!me) return <PageShell title="Community"><PageSkeleton /></PageShell>;
  const p = me.progress;
  const quote = QUOTES[Math.floor(Date.now() / 86400000) % QUOTES.length];

  return (
    <PageShell title="Community" subtitle="Find friends, cheer each other on, and compete to stay healthy.">
      {notice && (
        <div className="mb-4">
          <Notice>{notice}</Notice>
        </div>
      )}
      <figure className="mb-6 rounded-2xl border border-purple-400/20 bg-gradient-to-r from-cyan-500/5 via-purple-500/5 to-pink-500/5 px-5 py-4 text-center" data-testid="community-quote">
        <blockquote className="text-base md:text-lg italic text-gray-100">“{quote}”</blockquote>
        <figcaption className="text-[11px] text-gray-500 mt-1">EMORA community promise</figcaption>
      </figure>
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
                    <div className="flex items-center gap-2 text-sm text-white mb-2">
                      <Avatar name={r.display_name} username={r.username} size={30} />
                      <span><Link to={`/u/${r.username}`}>{r.display_name} <span className="text-gray-400">@{r.username}</span></Link> wants to be close friends</span>
                    </div>
                    <div className="flex gap-2">
                      <SmallButton tone="accent" onClick={() => void socialApi.acceptClose(r.username).then(() => { window.dispatchEvent(new Event('emora:social-changed')); changed(`You and ${r.display_name} are now close friends.`); })}>Accept</SmallButton>
                      <SmallButton onClick={() => void socialApi.endClose(r.username).then(() => { window.dispatchEvent(new Event('emora:social-changed')); changed('Request declined.'); })}>Decline</SmallButton>
                    </div>
                  </li>
                ))}
              </ul>
            )}
            {requests.length > 0 && (
              <ul className="space-y-2">
                {requests.map((r) => (
                  <li key={r.id} className="rounded-lg border border-slate-700 p-2">
                    <div className="flex items-center gap-2 text-sm mb-2">
                      <Avatar name={r.display_name} username={r.username} size={30} />
                      <Link to={`/u/${r.username}`} className="text-white">{r.display_name} <span className="text-gray-400">@{r.username}</span></Link>
                      <span className="text-gray-400">wants to follow you</span>
                    </div>
                    <div className="flex gap-2">
                      <SmallButton tone="accent" onClick={() => void answer(r.id, 'accept')}>Accept</SmallButton>
                      <SmallButton onClick={() => void answer(r.id, 'decline')}>Decline</SmallButton>
                    </div>
                  </li>
                ))}
              </ul>
            )}
            {justAccepted.map((u) => (
              <div key={u.username} className="flex items-center justify-between gap-2 rounded-lg border border-cyan-400/30 bg-cyan-500/5 p-2 mt-2 text-sm">
                <span className="flex items-center gap-2"><Avatar name={u.display_name} username={u.username} size={30} /> {u.display_name} now follows you</span>
                <SmallButton tone="accent" onClick={() => void followBack(u)}>Follow back</SmallButton>
              </div>
            ))}
            {requests.length + closeIncoming.length + justAccepted.length === 0 && <p className="text-sm text-gray-400">No requests.</p>}
          </GlassCard>

          <GlassCard title={`Followers (${followers.length})`} icon={<Users size={20} />}>
            {followers.length === 0 ? (
              <p className="text-sm text-gray-400">No followers yet.</p>
            ) : (
              <ul className="divide-y divide-slate-800" aria-label="Followers">
                {followers.map((f) => (
                  <li key={f.username} className="flex items-center gap-3 py-2">
                    <Avatar name={f.display_name} username={f.username} />
                    <Link to={`/u/${f.username}`} className="flex-1 min-w-0 text-sm">
                      <div className="text-white truncate">{f.display_name}</div>
                      <div className="text-gray-500 truncate">@{f.username}</div>
                    </Link>
                    {f.relationship.you_follow === 'none' ? (
                      <SmallButton tone="accent" onClick={() => void followBack(f)}>Follow back</SmallButton>
                    ) : (
                      <Pill tone={f.relationship.you_follow === 'accepted' ? 'info' : 'muted'}>{f.relationship.you_follow === 'accepted' ? 'Following' : 'Requested'}</Pill>
                    )}
                    <button onClick={() => void removeFollower(f)} aria-label={`Remove follower ${f.display_name}`} title="Remove follower" className="text-gray-500 hover:text-red-300 p-1">
                      <X size={14} />
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </GlassCard>

          <GlassCard title={`Following (${following.filter((f) => f.status === 'accepted').length})`}>
            {following.length === 0 ? (
              <p className="text-sm text-gray-400">Search for a friend's username to follow them.</p>
            ) : (
              <ul className="divide-y divide-slate-800" aria-label="Following">
                {following.map((f) => (
                  <li key={f.username} className="flex items-center gap-3 py-2">
                    <Avatar name={f.display_name} username={f.username} />
                    <Link to={`/u/${f.username}`} className="flex-1 min-w-0 text-sm">
                      <div className="text-white truncate">{f.display_name}</div>
                      <div className="text-gray-500 truncate">@{f.username}{f.status !== 'accepted' ? ' · requested' : ''}</div>
                    </Link>
                    {f.status === 'accepted' && f.relationship.close && (
                      <Link to={`/messages/${f.username}`} aria-label={`Message ${f.display_name}`} title="Message" className="p-1.5 rounded-full text-cyan-300 hover:bg-slate-800">
                        <MessageCircle size={19} />
                      </Link>
                    )}
                    {f.status === 'accepted' && <HeartButton u={f} onDone={changed} />}
                    <button onClick={() => void unfollow(f)} aria-label={`${f.status === 'accepted' ? 'Unfollow' : 'Cancel request to'} ${f.display_name}`} title={f.status === 'accepted' ? 'Unfollow' : 'Cancel request'} className="text-gray-500 hover:text-red-300 p-1">
                      <X size={14} />
                    </button>
                  </li>
                ))}
              </ul>
            )}
            <p className="text-[11px] text-gray-500 mt-2">
              Tap the heart to ask someone to be close friends. When they accept, the heart turns red for both of you: you can message each other and see each other's main check-in feeling per day (never journals, chats with EMORA or anything detailed).
            </p>
          </GlassCard>
        </div>
      </div>
    </PageShell>
  );
};
