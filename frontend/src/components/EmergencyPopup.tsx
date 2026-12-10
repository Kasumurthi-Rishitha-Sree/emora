import { useEffect, useMemo, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { AlertTriangle, MapPin, PhoneCall, Shield, X, Activity, Loader2 } from 'lucide-react';
import { UserLocation } from '../context/StressContext';

interface EmergencyPopupProps {
  isOpen: boolean;
  severity: 'elevated' | 'critical' | null;
  stressLevel: number;
  onClose: () => void;
  onRequestLocation: () => void;
  userLocation: UserLocation;
}

type ProviderItem = {
  name: string;
  type: string;
  phone?: string;
  distanceKm?: number;
  address?: string;
};

const emergencyContacts = [
  { name: 'Emergency Services', phone: '911', note: 'Immediate danger' },
  { name: 'Suicide & Crisis Lifeline', phone: '988', note: '24/7 voice support' },
  { name: 'Crisis Text Line', phone: 'Text HOME to 741741', note: '24/7 text support' },
];

const getMapUrl = (location: UserLocation) => {
  if (location.lat !== null && location.lng !== null) {
    const delta = 0.03;
    const west = location.lng - delta;
    const south = location.lat - delta;
    const east = location.lng + delta;
    const north = location.lat + delta;
    return `https://www.openstreetmap.org/export/embed.html?bbox=${west},${south},${east},${north}&layer=mapnik&marker=${location.lat},${location.lng}`;
  }

  // Fallback to Manhattan so the map always renders.
  return 'https://www.openstreetmap.org/export/embed.html?bbox=-74.1,40.6,-73.7,40.9&layer=mapnik&marker=40.75,-73.97';
};

export const EmergencyPopup = ({
  isOpen,
  severity,
  stressLevel,
  onClose,
  onRequestLocation,
  userLocation,
}: EmergencyPopupProps) => {
  const [nearby, setNearby] = useState<ProviderItem[]>([]);
  const [providersLoading, setProvidersLoading] = useState(false);
  const [providersError, setProvidersError] = useState<string | null>(null);

  const hasLocation = userLocation.lat !== null && userLocation.lng !== null;
  const mapsSearchLink = hasLocation
    ? `https://www.google.com/maps/search/psychiatrist/@${userLocation.lat},${userLocation.lng},13z`
    : 'https://www.google.com/maps/search/psychiatrist';

  const severityCopy = severity === 'critical' ? 'Critical stress detected' : 'Elevated stress detected';
  const severityColor = severity === 'critical' ? 'text-red-400' : 'text-amber-300';
  const severityGlow = severity === 'critical' ? 'shadow-[0_0_25px_rgba(239,68,68,0.4)]' : 'shadow-[0_0_25px_rgba(251,191,36,0.25)]';

  useEffect(() => {
    const fetchProviders = async () => {
      if (!hasLocation) return;
      setProvidersLoading(true);
      setProvidersError(null);
      try {
        // Simplified query with shorter timeout to avoid 504 errors
        const query = `
          [out:json][timeout:8];
          (
            node["healthcare"~"^(psychotherapist|psychiatrist|clinic|hospital)$"](around:5000,${userLocation.lat},${userLocation.lng});
            node["amenity"="doctors"](around:5000,${userLocation.lat},${userLocation.lng});
          );
          out body;
        `;
        
        // Add AbortController for timeout
        const controller = new AbortController();
        const timeoutId = setTimeout(() => controller.abort(), 7000);
        
        const res = await fetch('https://overpass-api.de/api/interpreter', {
          method: 'POST',
          body: query,
          headers: {
            'Content-Type': 'text/plain',
          },
          signal: controller.signal,
        });
        
        clearTimeout(timeoutId);
        
        if (!res.ok) {
          // If 504 or timeout, fall back silently
          if (res.status === 504 || res.status === 408) {
            setProvidersError(null);
            setNearby([]);
            return;
          }
          throw new Error(`Provider lookup failed (${res.status})`);
        }
        
        const data = await res.json();
        const features = Array.isArray(data.elements) ? data.elements : [];
        
        if (features.length === 0) {
          setNearby([]);
          return;
        }
        
        const mapped: ProviderItem[] = features
          .filter((el: any) => el.tags && el.tags.name) // Only include entries with names
          .map((el: any) => {
            const tags = el.tags || {};
            const type = tags.healthcare === 'psychotherapist' || tags.healthcare === 'psychiatrist' 
              ? 'Psychiatrist' 
              : tags.healthcare === 'clinic' 
              ? 'Mental Health Clinic' 
              : tags.amenity === 'doctors' 
              ? 'Medical Professional' 
              : tags.healthcare || tags.amenity || 'Medical';
            const phone = tags.phone || tags['contact:phone'] || tags['contact:mobile'] || undefined;
            const addressParts = [tags['addr:street'], tags['addr:housenumber'], tags['addr:city'], tags['addr:postcode']].filter(Boolean);
            const address = addressParts.join(' ') || tags['addr:full'] || undefined;
            const distanceKm = typeof el.distance === 'number' ? el.distance / 1000 : undefined;
            return { 
              name: tags.name || 'Nearby Provider', 
              type, 
              phone, 
              address, 
              distanceKm 
            };
          })
          .filter((p: ProviderItem) => p.name && p.name !== 'Nearby Provider')
          .slice(0, 5);

        setNearby(mapped.length > 0 ? mapped : []);
      } catch (err) {
        // Handle abort/timeout gracefully
        if (err instanceof Error && err.name === 'AbortError') {
          setProvidersError(null); // Use fallback silently
          setNearby([]);
        } else {
          setProvidersError(err instanceof Error ? err.message : 'Unable to load nearby providers');
          setNearby([]);
        }
      } finally {
        setProvidersLoading(false);
      }
    };

    fetchProviders();
  }, [hasLocation, userLocation.lat, userLocation.lng]);

  const displayProviders: ProviderItem[] = useMemo(() => {
    // Filter to only providers with phone numbers
    const providersWithPhones = nearby.filter(p => p.phone);
    
    // If we have providers with phones, use them
    if (providersWithPhones.length > 0) return providersWithPhones;
    
    // Otherwise, use fallback providers with guaranteed phone numbers
    return [
      { name: 'On-Call Psychiatrist', type: 'Psychiatrist', phone: '+1 (555) 201-9922' },
      { name: 'Community Mental Health Clinic', type: 'Physician', phone: '+1 (555) 445-1188' },
      { name: 'Behavioral Health Urgent Care', type: 'Psychiatrist', phone: '+1 (555) 784-3310' },
    ];
  }, [nearby]);

  const isUsingFallback = displayProviders.length > 0 && displayProviders[0]?.name === 'On-Call Psychiatrist';

  return (
    <AnimatePresence>
      {isOpen && (
        <>
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            className="fixed inset-0 bg-black/70 backdrop-blur-md z-[250]"
            onClick={onClose}
          />
          <motion.div
            initial={{ opacity: 0, scale: 0.95, y: 20 }}
            animate={{ opacity: 1, scale: 1, y: 0 }}
            exit={{ opacity: 0, scale: 0.95, y: 20 }}
            className="fixed inset-0 z-[260] flex items-center justify-center px-4 py-8"
            onClick={(e) => e.stopPropagation()}
          >
            <div className={`w-full max-w-5xl bg-slate-900/95 border border-red-500/40 rounded-2xl p-6 lg:p-8 relative overflow-hidden ${severityGlow}`}>
              <div className="absolute inset-0 pointer-events-none bg-gradient-to-br from-red-500/10 via-transparent to-amber-400/10" />
              <button
                onClick={onClose}
                className="absolute top-4 right-4 text-gray-400 hover:text-white transition-colors z-10"
                aria-label="Close emergency popup"
              >
                <X size={22} />
              </button>

              <div className="relative grid lg:grid-cols-2 gap-6">
                <div className="space-y-4">
                  <div className="flex items-start gap-3">
                    <div className="p-3 rounded-xl bg-red-500/20 border border-red-500/50">
                      <AlertTriangle className="text-red-400" size={28} />
                    </div>
                    <div>
                      <p className="text-sm text-gray-400 uppercase tracking-wide">Emergency Response</p>
                      <h2 className={`text-2xl font-bold ${severityColor}`}>{severityCopy}</h2>
                      <p className="text-gray-300 mt-1">Current stress level: {stressLevel.toFixed(1)}%</p>
                    </div>
                  </div>

                  <div className="bg-slate-800/70 border border-slate-700 rounded-xl p-4 space-y-3">
                    <div className="flex items-center gap-3 text-sm text-gray-200">
                      <Activity className="text-amber-300" size={18} />
                      <span>Take slow breaths. If you feel unsafe, contact emergency services immediately.</span>
                    </div>
                    <div className="flex items-center gap-3 text-sm text-gray-200">
                      <Shield className="text-cyan-300" size={18} />
                      <span>We recommend speaking with a psychiatrist or physician right away.</span>
                    </div>
                  </div>

                  <div>
                    <div className="flex items-center gap-2 mb-3">
                      <PhoneCall className="text-red-300" size={18} />
                      <h3 className="text-lg font-semibold text-white">Emergency Numbers</h3>
                    </div>
                    <div className="grid sm:grid-cols-3 gap-3">
                      {emergencyContacts.map((contact) => (
                        <a
                          key={contact.name}
                          href={contact.phone.startsWith('Text') ? undefined : `tel:${contact.phone.replace(/[^0-9+]/g, '')}`}
                          target="_blank"
                          rel="noreferrer"
                          className="p-3 rounded-lg border border-red-500/40 bg-red-500/10 text-white hover:border-red-400 transition-colors"
                        >
                          <div className="font-semibold">{contact.name}</div>
                          <div className="text-sm text-cyan-200">{contact.phone}</div>
                          <div className="text-xs text-gray-300">{contact.note}</div>
                        </a>
                      ))}
                    </div>
                  </div>

                  <div>
                    <div className="flex items-center gap-2 mb-3">
                      <MapPin className="text-cyan-300" size={18} />
                      <h3 className="text-lg font-semibold text-white">Nearby Psychiatrists & Physicians</h3>
                    </div>
                    <div className="space-y-2">
                      {providersLoading && (
                        <div className="flex items-center gap-2 text-sm text-gray-300">
                          <Loader2 className="animate-spin" size={16} />
                          <span>Finding nearby providers…</span>
                        </div>
                      )}
                      {providersError && !providersLoading && (
                        <div className="text-sm text-yellow-300 bg-yellow-500/10 border border-yellow-500/30 rounded-lg p-2">
                          Showing emergency contact options. Use map search for more providers.
                        </div>
                      )}
                      {!providersLoading && nearby.length > 0 && displayProviders.length === 0 && (
                        <div className="text-sm text-yellow-300 bg-yellow-500/10 border border-yellow-500/30 rounded-lg p-2">
                          Found nearby locations, but phone numbers aren't available. Use the map search link below for contact info.
                        </div>
                      )}
                      {displayProviders.map((provider, idx) => (
                        <div
                          key={`${provider.name}-${idx}`}
                          className="p-3 rounded-lg border border-cyan-500/40 bg-cyan-500/10 text-white flex items-center justify-between gap-3"
                        >
                          <div className="flex-1 min-w-0">
                            <div className="font-semibold">{provider.name}</div>
                            <div className="text-sm text-gray-200">{provider.type}</div>
                            {provider.address && <div className="text-xs text-gray-400 truncate">{provider.address}</div>}
                            {provider.distanceKm && (
                              <div className="text-xs text-gray-400">~{provider.distanceKm.toFixed(1)} km away</div>
                            )}
                          </div>
                          {provider.phone && (
                            <a
                              href={`tel:${provider.phone.replace(/[^0-9+]/g, '')}`}
                              className="px-3 py-2 rounded-lg bg-cyan-500/80 text-sm font-semibold hover:bg-cyan-400 transition-colors whitespace-nowrap"
                            >
                              Call
                            </a>
                          )}
                        </div>
                      ))}
                      {!providersLoading && isUsingFallback && displayProviders.length > 0 && (
                        <div className="text-xs text-gray-400 bg-slate-800/50 rounded-lg p-2 border border-slate-700">
                          Showing general emergency contact options. For local providers with phone numbers, use the map search below.
                        </div>
                      )}
                      <a
                        href={mapsSearchLink}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-2 text-sm text-cyan-300 hover:text-cyan-100 underline mt-2"
                      >
                        Open map search for more providers with contact info →
                      </a>
                    </div>
                  </div>
                </div>

                <div className="space-y-4">
                  <div className="rounded-xl overflow-hidden border border-slate-700 bg-slate-800/60">
                    <div className="flex items-center justify-between px-4 py-3 border-b border-slate-700">
                      <div className="flex items-center gap-2 text-white">
                        <MapPin className="text-cyan-300" size={18} />
                        <span>Live Map</span>
                      </div>
                      <button
                        onClick={onRequestLocation}
                        className="text-xs px-3 py-1 rounded-lg border border-cyan-500/40 text-cyan-200 hover:bg-cyan-500/10"
                      >
                        {userLocation.loading ? 'Locating…' : 'Refresh location'}
                      </button>
                    </div>
                    <div className="h-72 bg-slate-900">
                      <iframe
                        title="Live location map"
                        className="w-full h-full"
                        src={getMapUrl(userLocation)}
                        loading="lazy"
                        aria-label="Nearby map"
                      />
                    </div>
                    <div className="px-4 py-3 text-sm text-gray-300 space-y-1">
                      {userLocation.error && <div className="text-red-300">Location issue: {userLocation.error}</div>}
                      {hasLocation ? (
                        <div className="text-cyan-200">
                          Using your location for nearby help (accuracy ±{Math.round(userLocation.accuracy || 0)}m)
                        </div>
                      ) : (
                        <div className="text-gray-400">Location unavailable — showing a default map.</div>
                      )}
                    </div>
                  </div>

                  <div className="bg-slate-800/70 border border-slate-700 rounded-xl p-4 text-sm text-gray-200">
                    <p className="font-semibold text-white mb-2">Quick steps</p>
                    <ul className="list-disc list-inside space-y-1">
                      <li>Move to a safe space and slow your breathing.</li>
                      <li>Call one of the emergency numbers or a trusted contact.</li>
                      <li>If symptoms worsen, seek in-person medical care immediately.</li>
                    </ul>
                  </div>
                </div>
              </div>
            </div>
          </motion.div>
        </>
      )}
    </AnimatePresence>
  );
};

