import { useState } from 'react';
import { Link } from 'react-router-dom';
import { Download, Settings as SettingsIcon, ShieldCheck, Trash2, Users } from 'lucide-react';
import { usersApi } from '../api';
import { errorMessage } from '../api/client';
import { useAuth } from '../context/AuthContext';
import { ConfirmDialog, GlassCard, Notice, PageShell, SmallButton, inputCls } from '../components/ui';
import { CommunitySettings } from '../components/CommunitySettings';

export const Settings = () => {
  const { user, setUser, logout } = useAuth();
  const [form, setForm] = useState(() => ({
    display_name: user?.display_name || '',
    timezone: user?.timezone || 'Asia/Kolkata',
    ai_context_enabled: user?.ai_context_enabled ?? true,
    nudges_enabled: user?.nudges_enabled ?? true,
    max_nudges_per_day: user?.max_nudges_per_day ?? 3,
    quiet_hours_start: user?.quiet_hours_start ?? 22,
    quiet_hours_end: user?.quiet_hours_end ?? 8,
    sos_message: user?.sos_message || '',
  }));
  const [saving, setSaving] = useState(false);
  const [msg, setMsg] = useState<{ tone: 'ok' | 'bad'; text: string } | null>(null);
  const [exporting, setExporting] = useState(false);
  const [deleteOpen, setDeleteOpen] = useState(false);
  const [deletePw, setDeletePw] = useState('');
  const [deleteErr, setDeleteErr] = useState<string | null>(null);
  const [deleting, setDeleting] = useState(false);

  if (!user) return null;

  const save = async () => {
    setSaving(true);
    setMsg(null);
    try {
      const u = await usersApi.update({ ...form, sos_message: form.sos_message.trim() || null });
      setUser(u);
      setMsg({ tone: 'ok', text: 'Settings saved.' });
    } catch (e) {
      setMsg({ tone: 'bad', text: errorMessage(e) });
    } finally {
      setSaving(false);
    }
  };

  const exportData = async () => {
    setExporting(true);
    try {
      const data = await usersApi.exportData();
      const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `emora-data-${new Date().toISOString().slice(0, 10)}.json`;
      a.click();
      setTimeout(() => URL.revokeObjectURL(url), 2000);
    } catch (e) {
      setMsg({ tone: 'bad', text: errorMessage(e) });
    } finally {
      setExporting(false);
    }
  };

  const deleteAccount = async () => {
    setDeleting(true);
    setDeleteErr(null);
    try {
      await usersApi.deleteAccount(deletePw);
      await logout();
    } catch (e) {
      setDeleteErr(errorMessage(e));
      setDeleting(false);
    }
  };

  const hours = Array.from({ length: 24 }, (_, h) => h);
  const browserTz = Intl.DateTimeFormat().resolvedOptions().timeZone;

  return (
    <PageShell title="Settings" subtitle={`Signed in as ${user.email}`} maxWidth="max-w-4xl">
      <div className="space-y-6">
        <GlassCard title="Profile" icon={<SettingsIcon size={20} />}>
          <div className="grid sm:grid-cols-2 gap-4">
            <label className="text-sm text-gray-400">
              Name
              <input className={`${inputCls} mt-1`} value={form.display_name} maxLength={80} onChange={(e) => setForm({ ...form, display_name: e.target.value })} />
            </label>
            <label className="text-sm text-gray-400">
              Time zone
              <input className={`${inputCls} mt-1`} value={form.timezone} onChange={(e) => setForm({ ...form, timezone: e.target.value })} />
              {browserTz !== form.timezone && (
                <button className="text-xs text-cyan-300 underline mt-1" onClick={() => setForm({ ...form, timezone: browserTz })}>
                  Use this device's time zone ({browserTz})
                </button>
              )}
            </label>
          </div>
        </GlassCard>

        <GlassCard title="Privacy & AI" icon={<ShieldCheck size={20} />}>
          <label className="flex items-start gap-3 text-sm text-gray-200">
            <input type="checkbox" className="mt-1" checked={form.ai_context_enabled} onChange={(e) => setForm({ ...form, ai_context_enabled: e.target.checked })} />
            <span>
              Let the companion see the <b>emotions and dates</b> of my recent check-ins and journal entries (never the journal text itself).
            </span>
          </label>
          <div className="text-xs text-gray-500 mt-3 space-y-1">
            <p>What is sent to Google Gemini: the journal entry you ask to reflect on, your chat messages, and (if enabled above) the emotion labels of recent records. Insight summaries use aggregated numbers only.</p>
            <p>What is sent to the email provider: SOS alerts and contact confirmation emails (see Trusted contacts).</p>
            <p>Camera frames are analysed on the EMORA server and are not stored as images.</p>
          </div>
        </GlassCard>

        <CommunitySettings />

        <GlassCard title="Wellness suggestions">
          <label className="flex items-center gap-3 text-sm text-gray-200 mb-4">
            <input type="checkbox" checked={form.nudges_enabled} onChange={(e) => setForm({ ...form, nudges_enabled: e.target.checked })} />
            Show occasional pop-up suggestions when my check-ins or journal suggest a hard moment
          </label>
          <div className="grid sm:grid-cols-3 gap-4 text-sm text-gray-400">
            <label>
              At most per day
              <input className={`${inputCls} mt-1`} type="number" min={0} max={10} value={form.max_nudges_per_day} onChange={(e) => setForm({ ...form, max_nudges_per_day: Math.max(0, Math.min(10, Number(e.target.value) || 0)) })} />
            </label>
            <label>
              Quiet from
              <select className={`${inputCls} mt-1`} value={form.quiet_hours_start} onChange={(e) => setForm({ ...form, quiet_hours_start: Number(e.target.value) })}>
                {hours.map((h) => <option key={h} value={h}>{String(h).padStart(2, '0')}:00</option>)}
              </select>
            </label>
            <label>
              Quiet until
              <select className={`${inputCls} mt-1`} value={form.quiet_hours_end} onChange={(e) => setForm({ ...form, quiet_hours_end: Number(e.target.value) })}>
                {hours.map((h) => <option key={h} value={h}>{String(h).padStart(2, '0')}:00</option>)}
              </select>
            </label>
          </div>
        </GlassCard>

        <GlassCard title="SOS" icon={<Users size={20} />}>
          <label className="text-sm text-gray-400 block">
            Message included in SOS emails (optional)
            <textarea className={`${inputCls} mt-1`} maxLength={500} rows={3} value={form.sos_message} placeholder="e.g. Please call me as soon as you see this." onChange={(e) => setForm({ ...form, sos_message: e.target.value })} />
          </label>
          <Link to="/contacts" className="text-sm text-cyan-300 underline mt-2 inline-block">Manage trusted contacts</Link>
        </GlassCard>

        <div className="flex items-center gap-3">
          <SmallButton tone="accent" onClick={save} disabled={saving}>
            {saving ? 'Saving…' : 'Save settings'}
          </SmallButton>
          {msg && <Notice tone={msg.tone}>{msg.text}</Notice>}
        </div>

        <GlassCard title="Your data">
          <div className="flex flex-wrap gap-3">
            <SmallButton onClick={exportData} disabled={exporting}>
              <Download size={14} /> {exporting ? 'Preparing…' : 'Download all my data (JSON)'}
            </SmallButton>
            <SmallButton tone="danger" onClick={() => setDeleteOpen(true)}>
              <Trash2 size={14} /> Delete my account
            </SmallButton>
          </div>
        </GlassCard>
      </div>

      <ConfirmDialog
        open={deleteOpen}
        danger
        title="Delete your account?"
        busy={deleting}
        confirmLabel="Delete everything"
        onCancel={() => {
          setDeleteOpen(false);
          setDeletePw('');
          setDeleteErr(null);
        }}
        onConfirm={deleteAccount}
        body={
          <div className="space-y-3">
            <p>This permanently deletes your journal, check-ins, conversations, assessments, contacts and SOS history. It cannot be undone.</p>
            <input className={inputCls} type="password" placeholder="Enter your password to confirm" value={deletePw} onChange={(e) => setDeletePw(e.target.value)} />
            {deleteErr && <Notice tone="bad">{deleteErr}</Notice>}
          </div>
        }
      />
    </PageShell>
  );
};
