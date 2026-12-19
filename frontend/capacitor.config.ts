import type { CapacitorConfig } from '@capacitor/cli';

// Android app wrapper. The app ships the built React frontend (dist/) and talks to
// the backend at VITE_BACKEND_URL, which is baked in at build time.
const config: CapacitorConfig = {
  appId: 'com.hacksmith.emora',
  appName: 'EMORA',
  webDir: 'dist',
  server: {
    androidScheme: 'https',
  },
  android: {
    // Lets the app reach a backend on your laptop (http://192.168.x.x:8000) while testing.
    // A deployed backend should use https, which needs neither of these.
    allowMixedContent: true,
  },
};

export default config;
