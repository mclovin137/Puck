// Preferência de apresentação; não armazena dados de formulário ou autenticação.
export function normalizeTheme(value) {
  return ['system', 'light', 'dark'].includes(value) ? value : 'system';
}
export function effectiveTheme(preference, systemDark) {
  const value = normalizeTheme(preference);
  return value === 'system' ? (systemDark ? 'dark' : 'light') : value;
}
export function readTheme(storage) {
  try { return normalizeTheme(storage.getItem('base-theme')); }
  catch { return 'system'; }
}
export function writeTheme(storage, value) {
  try { storage.setItem('base-theme', normalizeTheme(value)); return true; }
  catch { return false; }
}
export function mountTheme(select, body, media, storage) {
  let preference = readTheme(storage);
  const apply = () => {
    const theme = effectiveTheme(preference, media.matches);
    body.classList.toggle('dark', theme === 'dark');
    body.style.colorScheme = theme;
    select.value = preference;
  };
  const change = () => { preference = normalizeTheme(select.value); writeTheme(storage, preference); apply(); };
  const systemChange = () => { if (preference === 'system') apply(); };
  select.addEventListener('change', change);
  media.addEventListener('change', systemChange);
  apply();
  return () => { select.removeEventListener('change', change); media.removeEventListener('change', systemChange); };
}
if (typeof document !== 'undefined') {
  const select = document.querySelector('#theme');
  if (select) {
    let storage;
    try { storage = window.localStorage; } catch { storage = null; }
    mountTheme(select, document.body, window.matchMedia('(prefers-color-scheme: dark)'), storage);
  }
}
