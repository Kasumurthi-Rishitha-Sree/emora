import { useState } from 'react';
import { motion } from 'framer-motion';
import { User, Phone, MapPin, Clock, Loader2, Crosshair, Globe, Navigation } from 'lucide-react';
import { supportApi } from '../api';
import { ApiError, errorMessage } from '../api/client';
import type { CrisisResource, SupportPlace } from '../api/types';
import { useUserLocation } from '../context/LocationContext';

const HELPLINES: CrisisResource[] = [
  { name: 'Emergency services (India)', phone: '112', note: 'Immediate danger' },
  { name: 'Tele-MANAS', phone: '14416', note: 'Free national mental health helpline, 24x7' },
  { name: 'Tele-MANAS (alternate)', phone: '1-800-891-4416', note: 'Toll-free, 20+ languages' },
];

const KINDS = [
  { id: 'all', label: 'All nearby' },
  { id: 'mental_health', label: 'Psychiatrists & therapists' },
  { id: 'hospitals', label: 'Hospitals' },
] as const;
type Kind = (typeof KINDS)[number]['id'];

export const Consultation = () => {
  const { requestLocation } = useUserLocation();
  const [radius, setRadius] = useState(5);
  const [kind, setKind] = useState<Kind>('all');
  const [searchedAt, setSearchedAt] = useState<{ lat: number; lng: number; accuracy: number | null } | null>(null);
  const [results, setResults] = useState<SupportPlace[] | null>(null);
  const [note, setNote] = useState<string | null>(null);
  const [mapSearch, setMapSearch] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const search = async (opts: { radius?: number; kind?: Kind; reuseLocation?: boolean } = {}) => {
    const r = opts.radius ?? radius;
    const kd = opts.kind ?? kind;
    setError(null);
    setLoading(true);
    try {
      // live location: asked fresh for every new search (reused only when you just change the filters)
      const loc =
        opts.reuseLocation && searchedAt
          ? { status: 'granted' as const, lat: searchedAt.lat, lng: searchedAt.lng, accuracy: searchedAt.accuracy, error: null }
          : await requestLocation(10000, true);
      if (loc.status !== 'granted' || loc.lat === null || loc.lng === null) {
        setError(loc.error || 'Location is needed to find nearby support.');
        setMapSearch('https://www.google.com/maps/search/psychiatrist+near+me');
        return;
      }
      setSearchedAt({ lat: loc.lat, lng: loc.lng, accuracy: loc.accuracy });
      const res = await supportApi.search(loc.lat, loc.lng, r, kd);
      setResults(res.results);
      setNote(`${res.note} Source: ${res.source}.`);
      setMapSearch(res.map_search_url);
    } catch (err) {
      setError(errorMessage(err));
      if (err instanceof ApiError && err.details?.map_search_url) setMapSearch(err.details.map_search_url as string);
      setResults(null);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-gradient-to-b from-slate-900 via-slate-950 to-black p-4">
      <div className="container mx-auto max-w-7xl">
        <motion.div initial={{ opacity: 0, y: -20 }} animate={{ opacity: 1, y: 0 }} className="mb-8">
          <h1 className="text-4xl font-bold mb-4 text-cyan-400">Professional Support</h1>
          <p className="text-gray-400">Find psychiatrists, psychologists, therapists, clinics and hospitals near your current location.</p>
          <div className="mt-4 flex flex-wrap gap-2">
            {KINDS.map((k) => (
              <button
                key={k.id}
                onClick={() => {
                  setKind(k.id);
                  if (searchedAt) void search({ kind: k.id, reuseLocation: true });
                }}
                className={`px-3 py-1.5 rounded-full border text-sm ${kind === k.id ? 'border-cyan-400 text-cyan-200 bg-cyan-400/10' : 'border-slate-700 text-gray-400 hover:border-slate-500'}`}
              >
                {k.label}
              </button>
            ))}
          </div>
          <div className="mt-4 flex flex-wrap gap-3 items-center text-sm text-gray-300">
            <button
              onClick={() => void search()}
              disabled={loading}
              className="inline-flex items-center gap-2 px-3 py-2 rounded-lg border border-cyan-500/40 text-cyan-200 hover:bg-cyan-500/10 transition-colors disabled:opacity-50"
            >
              {loading ? <Loader2 className="animate-spin" size={16} /> : <Crosshair size={16} />}
              {loading ? 'Searching…' : results ? 'Search again' : 'Search near my location'}
            </button>
            {loading && <span className="text-gray-400">Map servers can be slow; this may take up to a minute.</span>}
            <label className="inline-flex items-center gap-2">
              within
              <select
                value={radius}
                aria-label="Search distance"
                onChange={(e) => {
                  const v = Number(e.target.value);
                  setRadius(v);
                  if (searchedAt) void search({ radius: v, reuseLocation: true });
                }}
                className="bg-slate-800/60 border border-slate-700 rounded-lg px-2 py-1"
              >
                {[1, 2, 5, 10, 15, 25].map((r) => (
                  <option key={r} value={r}>
                    {r} km
                  </option>
                ))}
              </select>
            </label>
            {searchedAt && (
              <span className="text-gray-400">
                Your location{searchedAt.accuracy ? ` (±${Math.round(searchedAt.accuracy)} m)` : ''} is used only for this search and is not stored.
              </span>
            )}
          </div>
          {error && <div className="mt-3 text-sm text-red-300">{error}</div>}
          {note && results && <div className="mt-3 text-xs text-gray-500">{note}</div>}
          {mapSearch && (
            <a href={mapSearch} target="_blank" rel="noreferrer" className="inline-block mt-2 text-sm text-cyan-300 hover:text-cyan-100 underline">
              Search on Google Maps instead →
            </a>
          )}
        </motion.div>

        {results && results.length === 0 && (
          <div className="mb-12 text-gray-400">Nothing listed within {radius} km. Try a larger distance, or use the Google Maps link above.</div>
        )}

        {results && results.length > 0 && (
          <div className="text-sm text-gray-400 mb-3">
            {results.length} place{results.length === 1 ? '' : 's'} within {radius} km, nearest first
          </div>
        )}
        {results && results.length > 0 && (
          <div className="grid md:grid-cols-3 gap-6 mb-12">
            {results.map((p, idx) => (
              <motion.div
                key={p.id}
                initial={{ opacity: 0, y: 20 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ delay: Math.min(idx, 8) * 0.05 }}
                className="bg-slate-900/60 backdrop-blur-md border border-cyan-500/30 rounded-2xl p-6 shadow-[0_0_20px_rgba(0,255,255,0.2)]"
              >
                <div className="flex items-center gap-4 mb-4">
                  <div className="w-14 h-14 shrink-0 rounded-full bg-cyan-500/20 flex items-center justify-center border border-cyan-500/50">
                    <User size={28} className="text-cyan-400" />
                  </div>
                  <div>
                    <h3 className="text-lg font-semibold text-white">{p.name}</h3>
                    <p className="text-sm text-gray-400">
                      {p.category} · <span className="text-cyan-300">{p.distance_km < 1 ? `${Math.round(p.distance_km * 1000)} m` : `${p.distance_km.toFixed(1)} km`}</span>
                    </p>
                    {p.mental_health_specific && <span className="text-[11px] px-2 py-0.5 rounded-full border border-purple-400/60 text-purple-200">mental health</span>}
                  </div>
                </div>
                <div className="space-y-2 text-sm">
                  <div className="flex items-center gap-2 text-gray-300">
                    <MapPin size={16} className="text-cyan-400 shrink-0" />
                    {p.address || <span className="text-gray-500">Address not listed</span>}
                  </div>
                  <div className="flex items-center gap-2 text-gray-300">
                    <Phone size={16} className="text-cyan-400 shrink-0" />
                    {p.phone ? (
                      <a href={`tel:${p.phone.replace(/[^0-9+]/g, '')}`} className="hover:text-cyan-400">
                        {p.phone}
                      </a>
                    ) : (
                      <span className="text-gray-500">Phone not listed</span>
                    )}
                  </div>
                  {p.opening_hours && (
                    <div className="flex items-center gap-2 text-gray-300">
                      <Clock size={16} className="text-cyan-400 shrink-0" />
                      {p.opening_hours}
                    </div>
                  )}
                  {p.website && (
                    <div className="flex items-center gap-2 text-gray-300">
                      <Globe size={16} className="text-cyan-400 shrink-0" />
                      <a href={p.website} target="_blank" rel="noreferrer" className="hover:text-cyan-400 truncate">
                        {p.website}
                      </a>
                    </div>
                  )}
                </div>
                <div className="mt-4 pt-4 border-t border-slate-700 flex gap-3 text-sm">
                  <a href={p.directions_url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-cyan-300 hover:text-cyan-100">
                    <Navigation size={14} /> Directions
                  </a>
                  <a href={p.map_url} target="_blank" rel="noreferrer" className="text-gray-400 hover:text-gray-200">
                    View on map
                  </a>
                </div>
              </motion.div>
            ))}
          </div>
        )}

        <motion.div
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          className="bg-slate-900/60 backdrop-blur-md border border-red-500/30 rounded-2xl p-8 shadow-[0_0_20px_rgba(255,0,0,0.2)]"
        >
          <h2 className="text-2xl font-semibold mb-6 text-red-400">Helplines</h2>
          <div className="grid md:grid-cols-3 gap-4">
            {HELPLINES.map((c) => (
              <a key={c.phone} href={`tel:${c.phone.replace(/[^0-9+]/g, '')}`} className="p-4 bg-red-500/10 border border-red-500/50 rounded-lg hover:border-red-400">
                <div className="font-semibold mb-2 text-white">{c.name}</div>
                <div className="text-cyan-400 mb-1">{c.phone}</div>
                <div className="text-xs text-gray-400">{c.note}</div>
              </a>
            ))}
          </div>
        </motion.div>
      </div>
    </div>
  );
};
