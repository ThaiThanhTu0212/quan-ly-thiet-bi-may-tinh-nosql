'use client';

import { Moon, Sun } from 'lucide-react';
import { useEffect, useState, type MouseEvent } from 'react';
import { flushSync } from 'react-dom';
import { THEME_STORAGE_KEY } from '@/lib/theme';
import styles from './ThemeToggle.module.css';

export default function ThemeToggle() {
  const [dark, setDark] = useState(true);

  useEffect(() => {
    setDark(document.documentElement.dataset.theme !== 'light');
  }, []);

  function toggleTheme(event: MouseEvent<HTMLButtonElement>) {
    const root = document.documentElement;
    const nextDark = root.dataset.theme === 'light';
    const theme = nextDark ? 'dark' : 'light';
    function applyTheme() {
      root.dataset.theme = theme;
      root.classList.toggle('dark', nextDark);
      setDark(nextDark);
      try { localStorage.setItem(THEME_STORAGE_KEY, theme); } catch {}
    }

    if (!document.startViewTransition || window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
      applyTheme();
      return;
    }
    if (root.dataset.themeTransition) return;

    const bounds = event.currentTarget.getBoundingClientRect();
    const x = bounds.left + bounds.width / 2;
    const y = bounds.top + bounds.height / 2;
    const radius = Math.hypot(Math.max(x, window.innerWidth - x), Math.max(y, window.innerHeight - y));
    root.style.setProperty('--theme-x', x + 'px');
    root.style.setProperty('--theme-y', y + 'px');
    root.style.setProperty('--theme-radius', radius + 'px');
    root.dataset.themeTransition = 'active';

    function cleanup() {
      delete root.dataset.themeTransition;
      root.style.removeProperty('--theme-x');
      root.style.removeProperty('--theme-y');
      root.style.removeProperty('--theme-radius');
    }
    const transition = document.startViewTransition(() => flushSync(applyTheme));
    void transition.finished.then(cleanup, cleanup);
  }

  return (
    <button type="button" className={styles.toggle} aria-label="Chế độ tối" aria-pressed={dark}
      title={dark ? 'Chuyển sang chế độ sáng' : 'Chuyển sang chế độ tối'} onClick={toggleTheme}>
      <span className={styles.icons} aria-hidden="true">
        <Sun size={19} className={styles.sun} />
        <Moon size={19} className={styles.moon} />
      </span>
    </button>
  );
}
