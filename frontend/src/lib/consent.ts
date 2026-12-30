// Versão dos textos legais. Mudou o texto -> aumente a versão (o aceite anterior deixa de valer).
export const LEGAL_VERSION = "2026-12-30-rascunho2";
const COOKIE_KEY = "nexo_cookie_prefs";
const LEGAL_KEY = "nexo_legal_accept";

export type CookiePrefs = { v: string; at: string; nonEssential: boolean };

function read<T>(key: string): T | null {
  try { const raw = localStorage.getItem(key); return raw ? (JSON.parse(raw) as T) : null; }
  catch { return null; }
}
function write(key: string, value: unknown) {
  try { localStorage.setItem(key, JSON.stringify(value)); } catch { /* armazenamento indisponível */ }
}

export const getCookiePrefs = (): CookiePrefs | null => {
  const p = read<CookiePrefs>(COOKIE_KEY);
  return p && p.v === LEGAL_VERSION ? p : null;
};
export const setCookiePrefs = (nonEssential: boolean) =>
  write(COOKIE_KEY, { v: LEGAL_VERSION, at: new Date().toISOString(), nonEssential });

/** Único ponto autorizado a ligar recurso não essencial (analytics, pixel, embed, fonte externa). */
export const nonEssentialAllowed = () => getCookiePrefs()?.nonEssential === true;

/** Registro local (navegador) do aceite dos Termos/Política no login: data e versão. */
export const recordLegalAccept = () => write(LEGAL_KEY, { v: LEGAL_VERSION, at: new Date().toISOString() });
