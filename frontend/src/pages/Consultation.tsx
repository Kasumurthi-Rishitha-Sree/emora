import { useEffect, useMemo, useState } from 'react';
import { motion } from 'framer-motion';
import { User, Phone, Mail, MapPin, Clock, Loader2, Crosshair } from 'lucide-react';
import { useStressContext } from '../context/StressContext';

type Provider = {
  name: string;
  specialization: string;
  experience?: string;
  location?: string;
  phone?: string;
  email?: string;
  availability?: string;
  distanceKm?: number;
};

const emergencyContacts = [
  { name: 'National Suicide Prevention Lifeline', phone: '988', available: '24/7' },
  { name: 'Crisis Text Line', phone: 'Text HOME to 741741', available: '24/7' },
  { name: 'Emergency Services', phone: '911', available: '24/7' },
];

export const Consultation = () => {
  const { userLocation, requestLocation } = useStressContext();
  const [providers, setProviders] = useState<Provider[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const hasLocation = userLocation.lat !== null && userLocation.lng !== null;

  useEffect(() => {
    const fetchProviders = async () => {
      if (!hasLocation) return;
      setLoading(true);
      setError(null);
      try {
        // Simplified query with smaller radius and shorter timeout to avoid 504 errors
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
          headers: { 'Content-Type': 'text/plain' },
          signal: controller.signal,
        });
        
        clearTimeout(timeoutId);
        
        if (!res.ok) {
          // If 504 or timeout, fall back to demo data silently
          if (res.status === 504 || res.status === 408) {
            setError(null); // Don't show error, just use fallback
            setProviders([]);
            return;
          }
          throw new Error(`Provider lookup failed (${res.status})`);
        }
        
        const data = await res.json();
        const elements = Array.isArray(data.elements) ? data.elements : [];
        
        if (elements.length === 0) {
          // No results found, use fallback
          setProviders([]);
          return;
        }
        
        const mapped: Provider[] = elements
          .filter((el: any) => el.tags && el.tags.name) // Only include entries with names
          .map((el: any) => {
            const tags = el.tags || {};
            const specialization = tags.healthcare === 'psychotherapist' || tags.healthcare === 'psychiatrist' 
              ? 'Psychiatrist' 
              : tags.healthcare === 'clinic' 
              ? 'Mental Health Clinic' 
              : tags.amenity === 'doctors' 
              ? 'Medical Professional' 
              : 'Healthcare Provider';
            
            return {
              name: tags.name || 'Nearby Provider',
              specialization,
              phone: tags.phone || tags['contact:phone'] || tags['contact:mobile'],
              email: tags.email || tags['contact:email'],
              location: [tags['addr:street'], tags['addr:housenumber'], tags['addr:city'], tags['addr:postcode']].filter(Boolean).join(', ') || tags['addr:full'] || 'Location available on request',
              availability: tags.opening_hours || undefined,
              distanceKm: typeof el.distance === 'number' ? el.distance / 1000 : undefined,
            };
          })
          .filter((p: Provider) => p.name && p.name !== 'Nearby Provider') // Filter out unnamed entries
          .slice(0, 6);
        
        setProviders(mapped.length > 0 ? mapped : []);
      } catch (err) {
        // Handle abort/timeout gracefully
        if (err instanceof Error && err.name === 'AbortError') {
          setError(null); // Use fallback silently
          setProviders([]);
        } else {
          setError(err instanceof Error ? err.message : 'Unable to load nearby providers');
          setProviders([]);
        }
      } finally {
        setLoading(false);
      }
    };

    fetchProviders();
  }, [hasLocation, userLocation.lat, userLocation.lng]);

  const fallbackProviders: Provider[] = [
    {
      name: 'On-Call Psychiatrist',
      specialization: 'Psychiatrist',
      experience: 'Telehealth available',
      location: 'Local',
      phone: '+1 (555) 201-9922',
      availability: '24/7',
    },
    {
      name: 'Community Mental Health Clinic',
      specialization: 'Clinic',
      experience: 'Walk-in friendly',
      location: 'Nearby',
      phone: '+1 (555) 445-1188',
      availability: 'Mon-Sat, 8 AM - 8 PM',
    },
    {
      name: 'Behavioral Health Urgent Care',
      specialization: 'Psychiatry',
      experience: 'Crisis stabilization',
      location: 'Nearby',
      phone: '+1 (555) 784-3310',
      availability: '24/7',
    },
  ];

  const displayProviders = useMemo(() => {
    if (providers.length > 0) return providers;
    return fallbackProviders;
  }, [providers]);

  return (
    <div className="min-h-screen bg-gradient-to-b from-slate-900 via-slate-950 to-black p-4">
      <div className="container mx-auto max-w-7xl">
        <motion.div
          initial={{ opacity: 0, y: -20 }}
          animate={{ opacity: 1, y: 0 }}
          className="mb-8"
        >
          <h1 className="text-4xl font-bold mb-4 text-cyan-400">Doctor Consultation</h1>
          <p className="text-gray-400">Connect with licensed mental health professionals</p>
          <div className="mt-4 flex flex-wrap gap-3 items-center text-sm text-gray-300">
            <button
              onClick={requestLocation}
              className="inline-flex items-center gap-2 px-3 py-2 rounded-lg border border-cyan-500/40 text-cyan-200 hover:bg-cyan-500/10 transition-colors"
            >
              <Crosshair size={16} />
              Use my location
            </button>
            {loading && (
              <span className="inline-flex items-center gap-2 text-gray-300">
                <Loader2 className="animate-spin" size={14} /> Loading nearby providers…
              </span>
            )}
            {hasLocation && !loading && (
              <span className="text-gray-400">Using your location for nearby providers.</span>
            )}
            {error && error !== 'Provider lookup failed (504)' && error !== 'Provider lookup failed (408)' && (
              <span className="text-red-300">Provider lookup issue: {error}</span>
            )}
            {providers.length === 0 && !loading && hasLocation && !error && (
              <span className="text-gray-400">Showing general providers. Real-time lookup may be slow—check back in a moment.</span>
            )}
          </div>
        </motion.div>

        <div className="grid md:grid-cols-3 gap-6 mb-12">
          {displayProviders.map((doctor, idx) => (
            <motion.div
              key={idx}
              initial={{ opacity: 0, y: 20 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: idx * 0.1 }}
              className="bg-slate-900/60 backdrop-blur-md border border-cyan-500/30 rounded-2xl p-6 shadow-[0_0_20px_rgba(0,255,255,0.2)]"
            >
              <div className="flex items-center gap-4 mb-4">
                <div className="w-16 h-16 rounded-full bg-cyan-500/20 flex items-center justify-center border border-cyan-500/50">
                  <User size={32} className="text-cyan-400" />
                </div>
                <div>
                  <h3 className="text-xl font-semibold text-white">{doctor.name}</h3>
                  <p className="text-sm text-gray-400">{doctor.specialization}</p>
                </div>
              </div>
              <div className="space-y-2 text-sm">
                <div className="flex items-center gap-2 text-gray-300">
                  <MapPin size={16} className="text-cyan-400" />
                  {doctor.location || 'Location unavailable'}
                </div>
                <div className="flex items-center gap-2 text-gray-300">
                  <Phone size={16} className="text-cyan-400" />
                  {doctor.phone ? (
                    <a href={`tel:${doctor.phone}`} className="hover:text-cyan-400">
                      {doctor.phone}
                    </a>
                  ) : (
                    <span className="text-gray-400">Phone unavailable</span>
                  )}
                </div>
                {(doctor.email || doctor.availability) && (
                  <>
                    {doctor.email && (
                      <div className="flex items-center gap-2 text-gray-300">
                        <Mail size={16} className="text-cyan-400" />
                        {doctor.email}
                      </div>
                    )}
                    {doctor.availability && (
                      <div className="flex items-center gap-2 text-gray-300">
                        <Clock size={16} className="text-cyan-400" />
                        {doctor.availability}
                      </div>
                    )}
                  </>
                )}
                {doctor.distanceKm !== undefined && (
                  <div className="text-xs text-gray-400">~{doctor.distanceKm.toFixed(1)} km away</div>
                )}
              </div>
              <div className="mt-4 pt-4 border-t border-slate-700">
                <span className="text-xs text-gray-400">
                  {doctor.experience ? `Experience: ${doctor.experience}` : 'Experience: —'}
                </span>
              </div>
            </motion.div>
          ))}
        </div>

        <motion.div
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          className="bg-slate-900/60 backdrop-blur-md border border-red-500/30 rounded-2xl p-8 shadow-[0_0_20px_rgba(255,0,0,0.2)]"
        >
          <h2 className="text-2xl font-semibold mb-6 text-red-400">Emergency Contacts</h2>
          <div className="grid md:grid-cols-3 gap-4">
            {emergencyContacts.map((contact, idx) => (
              <div
                key={idx}
                className="p-4 bg-red-500/10 border border-red-500/50 rounded-lg"
              >
                <div className="font-semibold mb-2 text-white">{contact.name}</div>
                <div className="text-cyan-400 mb-1">{contact.phone}</div>
                <div className="text-xs text-gray-400">{contact.available}</div>
              </div>
            ))}
          </div>
        </motion.div>
      </div>
    </div>
  );
};
