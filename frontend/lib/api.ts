// Thin fetch wrapper. Errors carry the backend's plain-language message.
export async function api<T = any>(path: string, opts?: { method?: string; body?: unknown }): Promise<T> {
  const init: RequestInit = { method: opts?.method ?? 'GET' };
  if (opts?.body !== undefined) { init.body = JSON.stringify(opts.body); init.headers = { 'Content-Type': 'application/json' }; }
  const res = await fetch(path, init);
  const isJson = (res.headers.get('content-type') || '').includes('json');
  const data = isJson ? await res.json() : await res.text();
  if (!res.ok) {
    const d = (data as any)?.detail;
    throw new Error(typeof d === 'string' ? d : d?.errors ? d.errors.join(' | ') : typeof data === 'string' ? data : JSON.stringify(d ?? data));
  }
  return data as T;
}
export const downloadUrl = (id: string, format: string, run?: string, file?: string) =>
  `/api/reports/${id}/download?format=${format}${run ? `&run=${encodeURIComponent(run)}` : ''}${file ? `&file=${file}` : ''}`;
