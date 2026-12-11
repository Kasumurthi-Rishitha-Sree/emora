import { useEffect, useState } from 'react';
import { Users } from 'lucide-react';
import { socialApi, type Audience, type HabitKind, type MyCommunity } from '../api/community';
import { errorMessage } from '../api/client';
import { GlassCard, Notice, SmallButton, inputCls } from './ui';
import { HABIT_META } from './community';

const AUDIENCE_LABEL: Record<Audience, string> = { followers: 'Followers', close: 'Close friends', private: 'Only me' };

/** Username, bio and who sees what in the community. */
export const CommunitySettings = () => {
  const [me, setMe] = useState<MyCommunity | null>(null);
  const [username, setUsername] = useState('');
  const [bio, setBio] = useState('');
  const [msg, setMsg] = useState<{ tone: 'ok' | 'bad'; text: string } | null>(null);
  const [avail, setAvail] = useState<string | null>(null);

  useEffect(() => {
    socialApi.me().then((m) => {
      setMe(m);
      setUsername(m.username);
      setBio(m.bio || '');
    }).catch((e) => setMsg({ tone: 'bad', text: errorMessage(e) }));
  }, []);

  useEffect(() => {
    if (!me || username === me.username || username.length < 3) return setAvail(null);
    const t = setTimeout(() => {
      socialApi.available(username).then((r) => setAvail(r.available ? 'available' : r.reason || 'taken')).catch(() => undefined);
    }, 300);
    return () => clearTimeout(t);
  }, [username, me]);

  const save = async (body: Parameters<typeof socialApi.update>[0], ok = 'Saved.') => {
    try {
      setMe(await socialApi.update(body));
      setMsg({ tone: 'ok', text: ok });
    } catch (e) {
      setMsg({ tone: 'bad', text: errorMessage(e) });
    }
  };

  if (!me) return <GlassCard title="Community & sharing" icon={<Users size={20} />}>{msg ? <Notice tone="bad">{msg.text}</Notice> : <p className="text-sm text-gray-400">Loading…</p>}</GlassCard>;

  return (
    <GlassCard title="Community & sharing" icon={<Users size={20} />}>
      <div className="space-y-4 text-sm">
        <div>
          <label className="block text-gray-400 mb-1" htmlFor="cs-username">Username (others find you by this)</label>
          <div className="flex gap-2">
            <input id="cs-username" value={username} onChange={(e) => setUsername(e.target.value.toLowerCase().replace(/[^a-z0-9_.]/g, ''))} className={inputCls} />
            <SmallButton tone="accent" disabled={username === me.username || avail !== 'available'} onClick={() => void save({ username }, 'Username updated.')}>Save</SmallButton>
          </div>
          {avail && <p className={`text-xs mt-1 ${avail === 'available' ? 'text-emerald-300' : 'text-amber-300'}`}>{avail}</p>}
        </div>
        <div>
          <label className="block text-gray-400 mb-1" htmlFor="cs-bio">Short bio (public)</label>
          <div className="flex gap-2">
            <input id="cs-bio" maxLength={160} value={bio} onChange={(e) => setBio(e.target.value)} className={inputCls} placeholder="e.g. Trying to sleep 8 hours this month" />
            <SmallButton onClick={() => void save({ bio })}>Save</SmallButton>
          </div>
        </div>
        <div>
          <div className="text-gray-400 mb-1">Who can see each habit</div>
          <div className="grid sm:grid-cols-2 gap-2">
            {(Object.keys(HABIT_META) as HabitKind[]).map((k) => (
              <label key={k} className="flex items-center justify-between gap-2 rounded-lg border border-slate-700 px-3 py-2">
                <span style={{ color: HABIT_META[k].color }}>{HABIT_META[k].label}</span>
                <select aria-label={`Who can see ${HABIT_META[k].label}`} value={me.habit_audience[k]}
                  onChange={(e) => void save({ habit_audience: { [k]: e.target.value as Audience } })}
                  className="bg-slate-800 border border-slate-600 rounded px-2 py-1 text-gray-200 text-xs">
                  {(Object.keys(AUDIENCE_LABEL) as Audience[]).map((a) => <option key={a} value={a}>{AUDIENCE_LABEL[a]}</option>)}
                </select>
              </label>
            ))}
          </div>
        </div>
        <label className="flex items-start gap-3 text-gray-200">
          <input type="checkbox" className="mt-1" checked={me.mood_for_close} onChange={(e) => void save({ mood_for_close: e.target.checked })} />
          <span>Let my <b>close friends</b> see a limited mood view: my main check-in feeling per day and whether it was mostly pleasant or difficult. Never my journal, chats, sessions, notes or intensity.</span>
        </label>
        <label className="flex items-start gap-3 text-gray-200">
          <input type="checkbox" className="mt-1" checked={me.leaderboard_opt_in} onChange={(e) => void save({ leaderboard_opt_in: e.target.checked })} />
          <span>Show me on the public "Everyone" leaderboard (friends who follow you always see your XP).</span>
        </label>
        <p className="text-xs text-gray-500">Always public to signed-in users: your username, name, bio, level, XP, day streak and badges. Your email is never shown.</p>
        {msg && <Notice tone={msg.tone === 'ok' ? 'ok' : 'bad'}>{msg.text}</Notice>}
      </div>
    </GlassCard>
  );
};
