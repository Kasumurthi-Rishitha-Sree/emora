/** Page modules, loaded on demand. Hovering a menu item starts loading its page, so the click feels instant. */
export const pageLoaders: Record<string, () => Promise<unknown>> = {
  '/dashboard': () => import('./pages/Dashboard'),
  '/journal': () => import('./pages/Journal'),
  '/session': () => import('./pages/IntegratedSession'),
  '/insights': () => import('./pages/Insights'),
  '/wellness': () => import('./pages/Wellness'),
  '/consultation': () => import('./pages/Consultation'),
  '/contacts': () => import('./pages/Contacts'),
  '/sos': () => import('./pages/Sos'),
  '/settings': () => import('./pages/Settings'),
  '/habits': () => import('./pages/Habits'),
  '/community': () => import('./pages/Community'),
  '/messages': () => import('./pages/Messages'),
  '/reach-out': () => import('./pages/ReachOut'),
  '/circles': () => import('./pages/Circles'),
  '/listeners': () => import('./pages/Listeners'),
  '/meetups': () => import('./pages/Meetups'),
  '/checkups': () => import('./pages/Checkups'),
};

const started = new Set<string>();
export const prefetchRoute = (path: string) => {
  const load = pageLoaders[path];
  if (!load || started.has(path)) return;
  started.add(path);
  void load().catch(() => started.delete(path));
};
