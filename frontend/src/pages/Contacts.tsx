import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Mail, Pencil, Plus, RefreshCw, Trash2, Users } from 'lucide-react';
import { contactsApi } from '../api';
import { errorMessage } from '../api/client';
import type { Contact, WellbeingAlert } from '../api/types';
import { ErrorDisplay } from '../components/ErrorDisplay';
import { LoadingSpinner } from '../components/LoadingSpinner';
import { ConfirmDialog, GlassCard, Notice, PageShell, Pill, SmallButton, inputCls } from '../components/ui';
import { fmtDate } from '../utils/theme';

const STATUS: Record<Contact['verification_status'], { tone: 'ok' | 'warn' | 'bad' | 'muted'; label: string }> = {
  verified: { tone: 'ok', label: 'Confirmed' },
  pending: { tone: 'warn', label: 'Waiting for them to confirm' },
  unverified: { tone: 'muted', label: 'Not confirmed' },
  declined: { tone: 'bad', label: 'Declined' },
};

const empty = { name: '', email: '', relationship: '', priority: 1, notify_enabled: true };

export const Contacts = () => {
  const [items, setItems] = useState<Contact[] | null>(null);
  const [shared, setShared] = useState<string[]>([]);
  const [neverShared, setNeverShared] = useState<string[]>([]);
  const [optInfo, setOptInfo] = useState<{ checkin: string; crisis: string } | null>(null);
  const [alerts, setAlerts] = useState<WellbeingAlert[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [form, setForm] = useState(empty);
  const [editing, setEditing] = useState<string | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [info, setInfo] = useState<string | null>(null);
  const [toDelete, setToDelete] = useState<Contact | null>(null);

  const load = useCallback(() => {
    contactsApi
      .list()
      .then((r) => {
        setItems(r.items);
        setShared(r.shared_during_sos);
        setNeverShared(r.never_shared);
        setOptInfo({ checkin: r.checkin_info, crisis: r.crisis_info });
        setError(null);
      })
      .catch((e) => setError(errorMessage(e)));
    contactsApi
      .alerts()
      .then((r) => setAlerts(r.items))
      .catch(() => undefined);
  }, []);
  useEffect(load, [load]);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!form.name.trim() || !form.email.trim()) return setFormError('Name and email are required.');
    setBusy(true);
    setFormError(null);
    setInfo(null);
    try {
      const body = { ...form, relationship: form.relationship || undefined };
      const c = editing ? await contactsApi.update(editing, body) : await contactsApi.add(body);
      setInfo(
        c.verification_status === 'pending'
          ? `A confirmation email was handed to the email provider for ${c.email}. They will start receiving SOS alerts once they click the confirm link.`
          : c.verification_error
            ? `Saved, but the confirmation email was not sent: ${c.verification_error}`
            : 'Saved.',
      );
      setForm(empty);
      setEditing(null);
      load();
    } catch (err) {
      setFormError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  const toggleFlag = async (c: Contact, flag: 'notify_on_strain' | 'notify_on_crisis') => {
    try {
      await contactsApi.update(c.id, { [flag]: !c[flag] });
      load();
    } catch (e) {
      setError(errorMessage(e));
    }
  };

  const toggleNotify = async (c: Contact) => {
    try {
      await contactsApi.update(c.id, { notify_enabled: !c.notify_enabled });
      load();
    } catch (e) {
      setError(errorMessage(e));
    }
  };

  const resend = async (c: Contact) => {
    setInfo(null);
    try {
      await contactsApi.resendVerification(c.id);
      setInfo(`Confirmation email sent again to ${c.email}.`);
      load();
    } catch (e) {
      setInfo(null);
      setError(errorMessage(e));
    }
  };

  const remove = async () => {
    if (!toDelete) return;
    setBusy(true);
    try {
      await contactsApi.remove(toDelete.id);
      setToDelete(null);
      load();
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <PageShell title="Trusted contacts" subtitle="People EMORA will email if you press SOS. Each person must confirm before they receive alerts.">
      {error && <ErrorDisplay message={error} onRetry={() => { setError(null); load(); }} />}
      <div className="grid lg:grid-cols-3 gap-6">
        <GlassCard title="Your contacts" icon={<Users size={20} />} className="lg:col-span-2">
          {!items && !error && <LoadingSpinner />}
          {items && items.length === 0 && <p className="text-sm text-gray-400">No trusted contacts yet. Add someone you trust on the right.</p>}
          <div className="space-y-3">
            {items?.map((c) => (
              <div key={c.id} className="rounded-xl border border-slate-700 bg-slate-800/40 p-4">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div>
                    <div className="font-semibold text-white">
                      {c.name} {c.relationship && <span className="text-gray-400 font-normal text-sm">· {c.relationship}</span>}
                    </div>
                    <div className="text-sm text-gray-400 flex items-center gap-1">
                      <Mail size={13} /> {c.email}
                    </div>
                  </div>
                  <div className="flex flex-wrap gap-2 items-center">
                    <Pill>priority {c.priority}</Pill>
                    <Pill tone={STATUS[c.verification_status].tone}>{STATUS[c.verification_status].label}</Pill>
                  </div>
                </div>
                <div className="text-xs mt-2">
                  {c.will_receive_sos ? (
                    <span className="text-emerald-300">Will receive SOS alerts.</span>
                  ) : (
                    <span className="text-amber-300">
                      Will NOT receive SOS alerts{!c.notify_enabled ? ' (alerts turned off)' : c.verification_status !== 'verified' ? ' until they confirm' : ''}.
                    </span>
                  )}
                  {c.verification_sent_at && c.verification_status === 'pending' && <span className="text-gray-500"> Confirmation sent {fmtDate(c.verification_sent_at)}.</span>}
                  {c.verification_error && <div className="text-red-300 mt-1">Last confirmation email failed: {c.verification_error}</div>}
                </div>
                <div className="flex flex-wrap gap-2 mt-3">
                  <label className="text-sm text-gray-300 flex items-center gap-2 mr-2">
                    <input type="checkbox" checked={c.notify_enabled} onChange={() => void toggleNotify(c)} /> SOS alerts on
                  </label>
                  <label className="text-sm text-gray-300 flex items-center gap-2 mr-2" title={optInfo?.checkin}>
                    <input type="checkbox" checked={c.notify_on_strain} onChange={() => void toggleFlag(c, 'notify_on_strain')} /> Check-in when my strain stays high
                  </label>
                  <label className="text-sm text-gray-300 flex items-center gap-2 mr-2" title={optInfo?.crisis}>
                    <input type="checkbox" checked={c.notify_on_crisis} onChange={() => void toggleFlag(c, 'notify_on_crisis')} /> Alert automatically in a crisis
                  </label>
                  {c.verification_status !== 'verified' && (
                    <SmallButton onClick={() => void resend(c)}>
                      <RefreshCw size={13} /> Resend confirmation
                    </SmallButton>
                  )}
                  <SmallButton
                    onClick={() => {
                      setEditing(c.id);
                      setForm({ name: c.name, email: c.email, relationship: c.relationship || '', priority: c.priority, notify_enabled: c.notify_enabled });
                    }}
                  >
                    <Pencil size={13} /> Edit
                  </SmallButton>
                  <SmallButton tone="danger" onClick={() => setToDelete(c)}>
                    <Trash2 size={13} /> Remove
                  </SmallButton>
                </div>
              </div>
            ))}
          </div>
        </GlassCard>

        <div className="space-y-6">
          <GlassCard title={editing ? 'Edit contact' : 'Add a contact'} icon={<Plus size={20} />}>
            <form onSubmit={submit} className="space-y-3">
              <input className={inputCls} placeholder="Name" value={form.name} maxLength={100} onChange={(e) => setForm({ ...form, name: e.target.value })} />
              <input className={inputCls} type="email" placeholder="Email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} />
              <input className={inputCls} placeholder="Relationship (optional)" value={form.relationship} maxLength={60} onChange={(e) => setForm({ ...form, relationship: e.target.value })} />
              <label className="block text-sm text-gray-400">
                Priority (1 = contacted first)
                <input className={`${inputCls} mt-1`} type="number" min={1} max={10} value={form.priority} onChange={(e) => setForm({ ...form, priority: Number(e.target.value) || 1 })} />
              </label>
              <label className="text-sm text-gray-300 flex items-center gap-2">
                <input type="checkbox" checked={form.notify_enabled} onChange={(e) => setForm({ ...form, notify_enabled: e.target.checked })} /> Send SOS alerts to this person
              </label>
              {editing && form.email && items?.find((c) => c.id === editing)?.email !== form.email.toLowerCase() && (
                <Notice tone="warn">Changing the email means they must confirm again.</Notice>
              )}
              {formError && <Notice tone="bad">{formError}</Notice>}
              <div className="flex gap-2">
                <SmallButton tone="accent" type="submit" disabled={busy}>
                  {busy ? 'Saving…' : editing ? 'Save changes' : 'Add & send confirmation'}
                </SmallButton>
                {editing && (
                  <SmallButton
                    onClick={() => {
                      setEditing(null);
                      setForm(empty);
                    }}
                  >
                    Cancel
                  </SmallButton>
                )}
              </div>
            </form>
            {info && (
              <div className="mt-3">
                <Notice tone="info">{info}</Notice>
              </div>
            )}
          </GlassCard>

          <GlassCard title="What gets shared">
            <div className="text-sm text-gray-300">
              <div className="text-emerald-300 mb-1">Shared in an SOS email:</div>
              <ul className="list-disc list-inside space-y-1 mb-3">{shared.map((s) => <li key={s}>{s}</li>)}</ul>
              <div className="text-red-300 mb-1">Never shared:</div>
              <ul className="list-disc list-inside space-y-1">{neverShared.map((s) => <li key={s}>{s}</li>)}</ul>
            </div>
            <Link to="/settings" className="text-sm text-cyan-300 underline mt-3 inline-block">Set your SOS message</Link>
          </GlassCard>

          {optInfo && (
            <GlassCard title="Check-ins and crisis alerts (optional)">
              <div className="text-sm text-gray-300 space-y-2">
                <p><span className="text-cyan-200">Check-in when my strain stays high:</span> {optInfo.checkin}</p>
                <p><span className="text-amber-200">Alert automatically in a crisis:</span> {optInfo.crisis}</p>
                <p className="text-gray-400">Both are off until you turn them on for a confirmed contact. In a crisis you can always alert all confirmed contacts with one tap.</p>
              </div>
              {alerts.length > 0 && (
                <div className="mt-4">
                  <div className="text-xs text-gray-400 mb-1">Recently sent</div>
                  <ul className="space-y-1 text-xs text-gray-300">
                    {alerts.map((a) => (
                      <li key={a.id}>
                        {fmtDate(a.created_at)} · {a.kind === 'strain_checkin' ? 'gentle check-in' : a.kind === 'crisis_auto' ? 'automatic crisis alert' : 'crisis alert (you tapped)'} ·{' '}
                        {a.recipients.map((r) => `${r.name} (${r.status === 'provider_accepted' ? 'sent' : r.status})`).join(', ')}
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </GlassCard>
          )}
        </div>
      </div>
      <ConfirmDialog
        open={!!toDelete}
        danger
        title="Remove this contact?"
        body={`${toDelete?.name} will no longer receive SOS alerts.`}
        confirmLabel="Remove"
        busy={busy}
        onCancel={() => setToDelete(null)}
        onConfirm={remove}
      />
    </PageShell>
  );
};
