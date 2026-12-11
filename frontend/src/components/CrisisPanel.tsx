import { useState } from 'react';
import { Link } from 'react-router-dom';
import { Phone, Send, ShieldAlert } from 'lucide-react';
import { contactsApi } from '../api';
import { errorMessage } from '../api/client';
import type { Safety, WellbeingAlert } from '../api/types';
import { CrisisResources, Notice } from './ui';

const names = (a: WellbeingAlert) => a.recipients.map((r) => r.name).join(', ');

/** Shown whenever crisis language is detected: helplines first, then a one-tap alert to trusted contacts. */
export const CrisisPanel = ({ safety, autoAlert }: { safety: Safety; autoAlert?: WellbeingAlert | null }) => {
  const [sending, setSending] = useState(false);
  const [sent, setSent] = useState<WellbeingAlert | null>(null);
  const [error, setError] = useState<string | null>(null);

  const alertContacts = async () => {
    setSending(true);
    setError(null);
    try {
      setSent(await contactsApi.crisisAlert());
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setSending(false);
    }
  };

  return (
    <div className="space-y-3" role="alert">
      <CrisisResources resources={safety.resources} message={safety.message} />
      <div className="flex flex-wrap gap-2">
        <a href="tel:14416" className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-red-500/20 border border-red-400/60 text-red-100 font-semibold hover:bg-red-500/30">
          <Phone size={16} /> Call Tele-MANAS 14416
        </a>
        <a href="tel:112" className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-red-600/30 border border-red-400/60 text-red-100 font-semibold hover:bg-red-600/40">
          <Phone size={16} /> Call 112
        </a>
        {safety.crisis !== false && !sent && !autoAlert && (
          <button
            onClick={alertContacts}
            disabled={sending}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg border border-amber-400/60 text-amber-100 hover:bg-amber-500/10 disabled:opacity-60"
          >
            <Send size={16} /> {sending ? 'Sending…' : 'Let my trusted contacts know'}
          </button>
        )}
        <Link to="/sos" className="inline-flex items-center gap-2 px-4 py-2 rounded-lg border border-slate-600 text-gray-200 hover:bg-slate-800">
          <ShieldAlert size={16} /> Open SOS
        </Link>
      </div>
      {autoAlert && (
        <Notice tone="info">
          We have emailed {names(autoAlert)}, asking them to reach out to you now. Nothing you wrote was shared. Please also call 14416 or
          112 if you might act on these thoughts.
        </Notice>
      )}
      {sent && (
        <Notice tone="ok">
          We emailed {names(sent)} asking them to reach out to you now. Nothing you wrote was shared. Please also call 14416 or 112 if you
          might act on these thoughts.
        </Notice>
      )}
      {error && <Notice tone="warn">{error}</Notice>}
    </div>
  );
};
