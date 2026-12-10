import { createContext, useContext, useState, useEffect, ReactNode } from 'react';

interface User {
  id: string;
  username: string;
  createdAt: string;
}

interface AuthContextType {
  user: User | null;
  login: (username: string, password: string) => boolean;
  signup: (username: string, password: string) => boolean;
  logout: () => void;
  isAuthenticated: boolean;
}

const AuthContext = createContext<AuthContextType | undefined>(undefined);

export const AuthProvider = ({ children }: { children: ReactNode }) => {
  const [user, setUser] = useState<User | null>(null);

  // Simple hash function for password (frontend-only, not secure for production)
  const hashPassword = (password: string): string => {
    let hash = 0;
    for (let i = 0; i < password.length; i++) {
      const char = password.charCodeAt(i);
      hash = ((hash << 5) - hash) + char;
      hash = hash & hash; // Convert to 32bit integer
    }
    return hash.toString(36);
  };

  useEffect(() => {
    const userId = localStorage.getItem('user_id');
    const username = localStorage.getItem('username');
    if (userId && username) {
      setUser({
        id: userId,
        username,
        createdAt: localStorage.getItem('user_created_at') || new Date().toISOString(),
      });
    }
  }, []);

  const signup = (username: string, password: string): boolean => {
    const userKey = `user_${username.toLowerCase()}`;
    const existingUser = localStorage.getItem(userKey);
    
    if (existingUser) {
      return false; // Username already exists
    }
    
    const userId = `user_${Date.now()}_${Math.random().toString(36).substr(2, 9)}`;
    const createdAt = new Date().toISOString();
    const passwordHash = hashPassword(password);
    
    // Store user data
    localStorage.setItem(userKey, JSON.stringify({
      userId,
      username,
      passwordHash,
      createdAt,
    }));
    
    // Set current session
    localStorage.setItem('user_id', userId);
    localStorage.setItem('username', username);
    localStorage.setItem('user_created_at', createdAt);
    
    setUser({ id: userId, username, createdAt });
    return true;
  };

  const login = (username: string, password: string): boolean => {
    const userKey = `user_${username.toLowerCase()}`;
    const userDataStr = localStorage.getItem(userKey);
    
    if (!userDataStr) {
      return false; // User not found
    }
    
    const userData = JSON.parse(userDataStr);
    const passwordHash = hashPassword(password);
    
    if (userData.passwordHash !== passwordHash) {
      return false; // Invalid password
    }
    
    // Set current session
    localStorage.setItem('user_id', userData.userId);
    localStorage.setItem('username', userData.username);
    localStorage.setItem('user_created_at', userData.createdAt);
    
    setUser({ 
      id: userData.userId, 
      username: userData.username, 
      createdAt: userData.createdAt 
    });
    return true;
  };

  const logout = () => {
    localStorage.removeItem('user_id');
    localStorage.removeItem('username');
    localStorage.removeItem('user_created_at');
    setUser(null);
  };

  return (
    <AuthContext.Provider value={{ user, login, signup, logout, isAuthenticated: !!user }}>
      {children}
    </AuthContext.Provider>
  );
};

export const useAuth = () => {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error('useAuth must be used within AuthProvider');
  }
  return context;
};

