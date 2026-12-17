export const THEME_STORAGE_KEY = 'pc-builder-theme';

export const THEME_BOOTSTRAP = `try {
  if (localStorage.getItem(${JSON.stringify(THEME_STORAGE_KEY)}) === 'light') {
    document.documentElement.dataset.theme = 'light';
    document.documentElement.classList.remove('dark');
  }
} catch {}`;
