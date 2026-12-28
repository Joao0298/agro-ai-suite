import React, { createContext, useState, useEffect, useCallback, useContext, ReactNode } from 'react';

type Theme = 'light' | 'dark' | 'auto';

interface ThemeContextType {
  theme: Theme;
  setTheme: (theme: Theme) => void;
  isDarkMode: boolean;
}

const ThemeContext = createContext<ThemeContextType | undefined>(undefined);

export const ThemeProvider: React.FC<{ children: ReactNode }> = ({ children }) => {
  const [theme, setThemeState] = useState<Theme>('auto');
  const [isDarkMode, setIsDarkMode] = useState(false);

  const applyTheme = useCallback((selectedTheme: Theme) => {
    // Determine if it's night time (e.g., 7 PM to 6 AM)
    const hour = new Date().getHours();
    const isNight = hour >= 19 || hour < 6;
    
    let darkMode = false;
    if (selectedTheme === 'auto') {
      darkMode = isNight;
    } else {
      darkMode = selectedTheme === 'dark';
    }
    
    setIsDarkMode(darkMode);
    if (darkMode) {
      document.documentElement.classList.add('dark');
    } else {
      document.documentElement.classList.remove('dark');
    }
  }, []);

  // Effect to set initial theme from localStorage
  useEffect(() => {
    const storedTheme = localStorage.getItem('theme') as Theme | null;
    const initialTheme = storedTheme || 'auto';
    setThemeState(initialTheme);
    applyTheme(initialTheme);
  }, [applyTheme]);

  // Effect to periodically check time for 'auto' mode
  useEffect(() => {
    if (theme === 'auto') {
      const interval = setInterval(() => applyTheme('auto'), 60000); // Check every minute
      return () => clearInterval(interval);
    }
  }, [theme, applyTheme]);

  const setTheme = (newTheme: Theme) => {
    localStorage.setItem('theme', newTheme);
    setThemeState(newTheme);
    applyTheme(newTheme);
  };

  const value = { theme, setTheme, isDarkMode };

  return (
    <ThemeContext.Provider value={value}>
      {children}
    </ThemeContext.Provider>
  );
};

export const useTheme = (): ThemeContextType => {
  const context = useContext(ThemeContext);
  if (context === undefined) {
    throw new Error('useTheme must be used within a ThemeProvider');
  }
  return context;
};
