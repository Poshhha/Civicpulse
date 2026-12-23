import React, {useState, useEffect} from 'react';
import {Moon, Sun} from 'lucide-react';
import {useI18n} from '../../i18n';

const key = 'civicpulse_theme';
function storedTheme() {
  try { return localStorage.getItem(key) === 'light' ? 'light' : 'dark'; }
  catch { return 'dark'; }
}
export function applyInitialTheme() {
  document.documentElement.dataset.theme = storedTheme();
}
export default function ThemeSwitcher() {
  const {lang} = useI18n();
  const [theme,setTheme] = useState(storedTheme);
  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    try { localStorage.setItem(key, theme); } catch {}
  }, [theme]);
  const label = theme === 'dark' ? (lang === 'ms' ? 'Tema cerah' : 'Light theme')
    : (lang === 'ms' ? 'Tema gelap' : 'Dark theme');
  return <button type="button" className="cp-btn cp-btn-secondary cp-btn-sm"
    title={label} aria-label={label} onClick={() => setTheme(x => x === 'dark' ? 'light' : 'dark')}>
    {theme === 'dark' ? <Sun size={17}/> : <Moon size={17}/>}
  </button>;
}
