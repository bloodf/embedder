// The page has to stay under WebView2's size limit (scripts/build.py), so the build ships the other languages' message
// tables as raw-deflated, base64 JSON (vite.config.ts, packLocales) and this unpacks one when the page starts.
import { inflateSync, strFromU8 } from 'fflate';

export function unpack<T>(base64: string): T {
  return JSON.parse(strFromU8(inflateSync(Uint8Array.from(atob(base64), c => c.charCodeAt(0))))) as T;
}
