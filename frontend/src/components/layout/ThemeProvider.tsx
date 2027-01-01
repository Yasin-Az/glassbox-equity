"use client";

import React, { createContext, useContext, useEffect, useState } from "react";

type Theme = "dark" | "light";

interface ThemeContextValue {
  theme: Theme;
  toggleTheme: () => void;
}

const ThemeContext = createContext<ThemeContextValue>({
  theme: "dark",
  toggleTheme: () => {},
});

export function ThemeProvider({ children }: { children: React.ReactNode }) {
  const [theme, setTheme] = useState<Theme>("dark");
  const [mounted, setMounted] = useState(false);

  useEffect(() => {
    setMounted(true);
    try {
      const saved = window.localStorage.getItem("gb-theme");
      if (saved === "light" || saved === "dark") {
        setTheme(saved);
        document.documentElement.classList.toggle("dark", saved === "dark");
      } else {
        document.documentElement.classList.add("dark");
      }
    } catch {
      document.documentElement.classList.add("dark");
    }
  }, []);

  const toggleTheme = () => {
    setTheme((prev) => {
      const next: Theme = prev === "dark" ? "light" : "dark";
      document.documentElement.classList.toggle("dark", next === "dark");
      try {
        window.localStorage.setItem("gb-theme", next);
      } catch {
        // ignore storage errors
      }
      return next;
    });
  };

  // Prevent flicker mismatch while still rendering children immediately
  return (
    <ThemeContext.Provider value={{ theme: mounted ? theme : "dark", toggleTheme }}>
      {children}
    </ThemeContext.Provider>
  );
}

export function useTheme() {
  return useContext(ThemeContext);
}

export function getChartPalette(theme: Theme) {
  const isDark = theme === "dark";
  return {
    isDark,
    text: isDark ? "#94a3b8" : "#475569",
    textStrong: isDark ? "#e2e8f0" : "#0f172a",
    grid: isDark ? "rgba(51, 65, 85, 0.45)" : "rgba(203, 213, 225, 0.7)",
    axisLine: isDark ? "#334155" : "#cbd5e1",
    tooltipBg: isDark ? "#0f172a" : "#ffffff",
    tooltipBorder: isDark ? "#334155" : "#e2e8f0",
    surface: isDark ? "#111827" : "#ffffff",
    emerald: isDark ? "#10b981" : "#059669",
    amber: isDark ? "#f59e0b" : "#d97706",
    crimson: isDark ? "#ef4444" : "#dc2626",
    blue: isDark ? "#3b82f6" : "#2563eb",
    indigo: isDark ? "#6366f1" : "#4f46e5",
    cyan: isDark ? "#06b6d4" : "#0891b2",
    violet: isDark ? "#8b5cf6" : "#7c3aed",
    slate: isDark ? "#64748b" : "#64748b",
  };
}
