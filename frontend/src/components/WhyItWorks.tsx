import { useState } from 'react';
import { BookOpen, ChevronDown, ExternalLink, FlaskConical } from 'lucide-react';
import type { Activity } from '../api/types';

/** "Why this works" note with the research papers and books behind it. */
export const WhyItWorks = ({ activity, defaultOpen = false }: { activity: Activity; defaultOpen?: boolean }) => {
  const [open, setOpen] = useState(defaultOpen);
  if (!activity.why) return null;
  return (
    <div className="mt-2">
      <button
        onClick={() => setOpen(!open)}
        aria-expanded={open}
        className="text-xs text-cyan-300 hover:text-cyan-200 inline-flex items-center gap-1"
      >
        <ChevronDown size={13} className={`transition-transform ${open ? 'rotate-180' : ''}`} /> Why this works
      </button>
      {open && (
        <div className="mt-2 rounded-lg border border-slate-700 bg-slate-900/60 p-3 text-xs text-gray-300 space-y-2">
          <p>{activity.why}</p>
          {!!activity.references?.length && (
            <ul className="space-y-1.5">
              {activity.references.map((r) => (
                <li key={r.citation} className="flex gap-2 text-gray-400">
                  {r.type === 'book' ? <BookOpen size={13} className="shrink-0 mt-0.5" /> : <FlaskConical size={13} className="shrink-0 mt-0.5" />}
                  <span>
                    {r.citation}{' '}
                    {r.url && (
                      <a href={r.url} target="_blank" rel="noreferrer" className="text-cyan-400 hover:underline inline-flex items-center gap-0.5">
                        source <ExternalLink size={10} />
                      </a>
                    )}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  );
};
