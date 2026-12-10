import { useCallback, useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { motion } from 'framer-motion';
import { MapPin, PhoneCall, RefreshCw, ShieldAlert } from 'lucide-react';
import { sosApi } from '../api';
import { errorMessage } from '../api/client';
import type { CrisisResource, EmergencyEvent, NotificationAttempt } from '../api/types';
import { useUserLocation } from '../context/LocationContext';
import { LoadingSpinner } from '../components/LoadingSpinner';
import { GlassCard, Notice, PageShell, Pill, SmallButton } from '../components/ui';
import { fmtDate, newIdempotencyKey } from '../utils/theme';

type Phase = 'idle' | 'confirm' | 'locating' | 'sending' | 'active' | 'send_failed';
const COUNTDOWN = 5;
const TERMINAL = new Set(['cancelled', 'resolved']);

const FALLBACK_NUMBERS: CrisisResource[] = [
  { name: 'Emergency services (India)', phone: '112', note: 'Immediate danger to you or someone else' },
  { name: 'Tele-MANAS (national mental health helpline)', phone: '14416', note: 'Free, 24x7. Also 1-800-891-4416' },
];

const ATTEMPT_LABEL: Record<NotificationAttempt['status'], { tone: 'ok' | 'warn' | 'bad' | 'muted' | 'info'; text: string }> = {
  queued: { tone: 'info', text: 'queued' },
  sending: { tone: 'info', text: 'sending…' },
  provider_accepted: { tone: 'ok', text: 'accepted by email provider (delivery not confirmed)' },
  failed: { tone: 'bad', text: 'failed' },
  not_sent: { tone: 'bad', text: 'not sent' },
};

export const Sos = () => {
  const { requestLocation } = useUserLocation();
  const [readiness, setReadiness] = useState<Awaited<ReturnType<typeof sosApi.readiness>> | null>(null);
  const [phase, setPhase] = useState<Phase>('idle');
  const [count, setCount] = useState(COUNTDOWN);
  const [shareLocation, setShareLocation] = useState(true);
  const [event, setEvent] = useState<EmergencyEvent | null>(null);
  const [history, setHistory] = useState<EmergencyEvent[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [actionBusy, setActionBusy] = useState(false);
  const keyRef = useRef<string>('');
  const payloadRef = useRef<Parameters<typeof sosApi.activate>[1] | null>(null);

  const loadMeta = useCallback(() => {
    sosApi.readiness().then(setReadiness).catch(() => undefined);
    sosApi
      .events()
      .then((r) => {
        setHistory(r.items);
        const open = r.items.find((e) => !TERMINAL.has(e.status) && Date.now() - Date.parse(e.created_at) < 6 * 3600_000);
        if (open && phase === 'idle') {
          setEvent(open);
          setPhase('active');
        }
      })
      .catch(() => undefined);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  useEffect(loadMeta, [loadMeta]);

  const numbers = event?.emergency_numbers || readiness?.emergency_numbers || FALLBACK_NUMBERS;

  const send = useCallback(async () => {
    if (!payloadRef.current) return;
    setPhase('sending');
    setError(null);
    try {
      // same Idempotency-Key on retry: the server never creates a second event or sends twice
      const ev = await sosApi.activate(keyRef.current, payloadRef.current);
      setEvent(ev);
      setPhase('active');
    } catch (err) {
      setError(errorMessage(err));
      setPhase('send_failed');
    }
  }, []);

  const go = useCallback(async () => {
    keyRef.current = newIdempotencyKey();
    let location: { lat: number; lng: number; accuracy_m: number | null } | null = null;
    let status = 'not_requested';
    if (shareLocation) {
      setPhase('locating');
      const loc = await requestLocation(8000);
      status = loc.status === 'unknown' ? 'unavailable' : loc.status;
      if (loc.status === 'granted' && loc.lat !== null && loc.lng !== null) location = { lat: loc.lat, lng: loc.lng, accuracy_m: loc.accuracy };
    }
    payloadRef.current = { location, location_status: status };
    await send();
  }, [requestLocation, send, shareLocation]);

  // confirmation countdown
  useEffect(() => {
    if (phase !== 'confirm') return;
    if (count <= 0) {
      void go();
      return;
    }
    const t = setTimeout(() => setCount((c) => c - 1), 1000);
    return () => clearTimeout(t);
  }, [phase, count, go]);

  // poll real status while alerts are in flight
  useEffect(() => {
    if (phase !== 'active' || !event) return;
    const inFlight = event.status === 'sending' || event.notifications.some((n) => n.status === 'queued' || n.status === 'sending');
    if (!inFlight) return;
    const t = setTimeout(() => {
      sosApi
        .get(event.id)
        .then((ev) => {
          setEvent(ev);
          if (ev.status !== 'sending') sosApi.events().then((r) => setHistory(r.items)).catch(() => undefined);
        })
        .catch((e) => setError(errorMessage(e)));
    }, 2000);
    return () => clearTimeout(t);
  }, [phase, event]);

  const act = async (fn: (id: string) => Promise<EmergencyEvent>) => {
    if (!event) return;
    setActionBusy(true);
    setError(null);
    try {
      setEvent(await fn(event.id));
      sosApi.events().then((r) => setHistory(r.items)).catch(() => undefined);
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setActionBusy(false);
    }
  };

  const reset = () => {
    setEvent(null);
    setPhase('idle');
    setCount(COUNTDOWN);
    loadMeta();
  };

  const alerts = event?.notifications.filter((n) => n.kind === 'alert') || [];
  const followups = event?.notifications.filter((n) => n.kind !== 'alert') || [];

  return (
    <PageShell title="SOS" subtitle="Alert your confirmed trusted contacts by email. EMORA is not an emergency service." maxWidth="max-w-4xl">
      <div className="rounded-2xl border border-red-500/50 bg-red-500/10 p-4 mb-6">
        <div className="flex items-center gap-2 text-red-300 font-semibold mb-3">
          <PhoneCall size={18} /> If you are in immediate danger, call now
        </div>
        <div className="grid sm:grid-cols-2 gap-3">
          {numbers.map((n) => (
            <a key={n.phone} href={`tel:${n.phone.replace(/[^0-9+]/g, '')}`} className="p-3 rounded-lg border border-red-500/40 bg-slate-900/60 hover:border-red-400">
              <div className="text-2xl font-bold text-white">{n.phone}</div>
              <div className="text-sm text-gray-200">{n.name}</div>
              <div className="text-xs text-gray-400">{n.note}</div>
            </a>
          ))}
        </div>
      </div>

      {error && (
        <div className="mb-4">
          <Notice tone="bad">{error}</Notice>
        </div>
      )}

      {(phase === 'idle' || phase === 'confirm') && (
        <GlassCard>
          {readiness && (
            <div className="mb-6 space-y-2">
              {readiness.contacts_ready > 0 ? (
                <Notice tone="ok">
                  Pressing SOS will email {readiness.contacts_ready} confirmed contact{readiness.contacts_ready > 1 ? 's' : ''}:{' '}
                  {readiness.ready_contacts.map((c) => c.name).join(', ')}.
                </Notice>
              ) : (
                <Notice tone="warn">
                  You have no confirmed trusted contacts{readiness.contacts_total ? ' yet (they still need to click the confirmation link)' : ''}, so nobody will be emailed. Please call the numbers above if you need help.{' '}
                  <Link to="/contacts" className="underline">Manage contacts</Link>
                </Notice>
              )}
              {!readiness.email_configured && <Notice tone="bad">Email sending is not configured on the server, so alerts cannot be delivered right now.</Notice>}
            </div>
          )}
          <div className="flex flex-col items-center py-4">
            {phase === 'idle' ? (
              <motion.button
                onClick={() => {
                  setCount(COUNTDOWN);
                  setPhase('confirm');
                }}
                whileHover={{ scale: 1.05 }}
                whileTap={{ scale: 0.95 }}
                className="w-48 h-48 rounded-full bg-red-600/80 border-4 border-red-400 text-white text-4xl font-black shadow-[0_0_50px_rgba(239,68,68,0.6)] flex flex-col items-center justify-center"
                aria-label="Activate SOS"
              >
                <ShieldAlert size={48} />
                SOS
              </motion.button>
            ) : (
              <div className="text-center" role="alertdialog" aria-live="assertive">
                <div className="text-6xl font-black text-red-400 mb-2">{count}</div>
                <p className="text-gray-200 mb-4">Sending alerts in {count} seconds…</p>
                <div className="flex gap-3 justify-center">
                  <button onClick={() => setPhase('idle')} className="px-6 py-3 rounded-lg border-2 border-slate-500 text-white font-semibold hover:bg-slate-800">
                    Cancel
                  </button>
                  <button onClick={() => setCount(0)} className="px-6 py-3 rounded-lg border-2 border-red-500 bg-red-500/30 text-red-100 font-semibold">
                    Send now
                  </button>
                </div>
              </div>
            )}
            <label className="mt-6 text-sm text-gray-300 flex items-center gap-2">
              <input type="checkbox" checked={shareLocation} onChange={(e) => setShareLocation(e.target.checked)} disabled={phase !== 'idle'} />
              <MapPin size={14} /> Include my current location (asked once, only for this alert)
            </label>
          </div>
        </GlassCard>
      )}

      {phase === 'locating' && (
        <GlassCard>
          <LoadingSpinner />
          <p className="text-center text-gray-300">Getting your location (up to 8 seconds)…</p>
          <div className="text-center mt-3">
            <SmallButton
              onClick={() => {
                payloadRef.current = { location: null, location_status: 'not_requested' };
                void send();
              }}
            >
              Skip location and send now
            </SmallButton>
          </div>
        </GlassCard>
      )}

      {phase === 'sending' && (
        <GlassCard>
          <LoadingSpinner />
          <p className="text-center text-gray-300">Creating your SOS…</p>
        </GlassCard>
      )}

      {phase === 'send_failed' && (
        <GlassCard>
          <Notice tone="bad">The SOS could not be sent to the EMORA server. Please call your contacts or the numbers above directly.</Notice>
          <div className="flex gap-2 mt-4">
            <SmallButton tone="danger" onClick={() => void send()}>
              <RefreshCw size={14} /> Try again
            </SmallButton>
            <SmallButton onClick={reset}>Back</SmallButton>
          </div>
        </GlassCard>
      )}

      {phase === 'active' && event && (
        <GlassCard title="SOS status" icon={<ShieldAlert size={20} />} right={<Pill tone={event.status === 'sent' ? 'ok' : event.status === 'sending' ? 'info' : TERMINAL.has(event.status) ? 'muted' : 'bad'}>{event.status.replace('_', ' ')}</Pill>}>
          <p className="text-gray-200 mb-2">{event.status_text}</p>
          <p className="text-xs text-gray-500 mb-4">
            Started {fmtDate(event.created_at)} · reference {event.id.slice(0, 8)}
            {event.duplicate && ' · this is the SOS you already started'}
          </p>
          <div className="text-sm mb-4">
            {event.location ? (
              <a href={event.location.map_url} target="_blank" rel="noreferrer" className="text-cyan-300 underline inline-flex items-center gap-1">
                <MapPin size={14} /> Location shared (±{Math.round(event.location.accuracy_m || 0)} m)
              </a>
            ) : (
              <span className="text-gray-400">Location not shared ({event.location_status.replace('_', ' ')}).</span>
            )}
          </div>
          {alerts.length > 0 && (
            <div className="space-y-2 mb-4">
              {alerts.map((a) => (
                <div key={a.id} className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-700 bg-slate-800/40 p-3 text-sm">
                  <div>
                    <div className="text-white">{a.contact_name}</div>
                    <div className="text-xs text-gray-400">{a.contact_email}</div>
                    {a.last_error && <div className="text-xs text-red-300">{a.last_error}</div>}
                  </div>
                  <div className="text-right">
                    <Pill tone={ATTEMPT_LABEL[a.status].tone}>{ATTEMPT_LABEL[a.status].text}</Pill>
                    {a.attempt_count > 1 && <div className="text-xs text-gray-500 mt-1">{a.attempt_count} attempts</div>}
                  </div>
                </div>
              ))}
            </div>
          )}
          {followups.length > 0 && (
            <p className="text-xs text-gray-400 mb-4">
              Follow-up emails: {followups.map((f) => `${f.contact_name} (${ATTEMPT_LABEL[f.status].text})`).join(', ')}
            </p>
          )}
          <div className="flex flex-wrap gap-2">
            {!TERMINAL.has(event.status) && (
              <>
                <SmallButton tone="accent" onClick={() => void act(sosApi.resolve)} disabled={actionBusy}>
                  I'm safe now
                </SmallButton>
                <SmallButton onClick={() => void act(sosApi.cancel)} disabled={actionBusy}>
                  Cancel (pressed by mistake)
                </SmallButton>
              </>
            )}
            {(event.status === 'failed' || event.status === 'partially_sent') && (
              <SmallButton tone="danger" onClick={() => void act(sosApi.retry)} disabled={actionBusy}>
                <RefreshCw size={14} /> Retry failed alerts
              </SmallButton>
            )}
            {TERMINAL.has(event.status) && <SmallButton onClick={reset}>Done</SmallButton>}
          </div>
        </GlassCard>
      )}

      {history.length > 0 && (
        <GlassCard title="Past SOS events" className="mt-6">
          <div className="space-y-2 text-sm">
            {history.slice(0, 10).map((h) => (
              <div key={h.id} className="flex justify-between border-b border-slate-800 pb-1">
                <span className="text-gray-400">{fmtDate(h.created_at)}</span>
                <span className="text-gray-200">{h.status.replace('_', ' ')}</span>
                <span className="text-gray-500">
                  {h.summary.provider_accepted}/{h.summary.contacts} accepted
                </span>
              </div>
            ))}
          </div>
        </GlassCard>
      )}
    </PageShell>
  );
};
