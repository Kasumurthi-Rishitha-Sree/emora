/** Placeholder shapes shown while a page loads, so waiting feels shorter than with a spinner. */
const bar = 'rounded-lg bg-slate-700/40 animate-pulse';

export const SkeletonCard = ({ lines = 3, className = '' }: { lines?: number; className?: string }) => (
  <div className={`glass rounded-2xl p-6 ${className}`} aria-hidden="true">
    <div className={`${bar} h-5 w-1/3 mb-5`} />
    {Array.from({ length: lines }, (_, i) => (
      <div key={i} className={`${bar} h-3 mb-3`} style={{ width: `${90 - i * 12}%` }} />
    ))}
  </div>
);

export const PageSkeleton = () => (
  <div className="grid lg:grid-cols-3 gap-6" role="status" aria-label="Loading">
    <SkeletonCard lines={5} className="lg:col-span-2" />
    <SkeletonCard lines={3} />
    <SkeletonCard lines={4} className="lg:col-span-2" />
    <SkeletonCard lines={2} />
  </div>
);
