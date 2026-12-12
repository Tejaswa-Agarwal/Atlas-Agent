export type User = {id: string; role: 'owner' | 'admin' | 'member' | 'viewer'};
export type Session = {setup: boolean; registration?: boolean; user: User | null; csrf?: string; version?: string};
export type Thread = {id: string; name: string};
export type Project = Thread;
export type Turn = {id: number; author: string; prompt: string; reply: string; run_id?: string; file_id?: string; artifacts?: {id: string; name: string; size: number; version:number; parent_id:string|null}[]};
export type Run = {id: string; status: string; prompt?: string; error?: string; background?: boolean; warning?: boolean};
export type RunEvent = {id: number; kind: string; value: string};

export const query = (values: Record<string, string>) => {
  const params = new URLSearchParams(Object.entries(values).filter(([, value]) => value));
  return params.size ? '?' + params.toString() : '';
};
export function client(csrf = '') {
  return async function request<T>(path: string, method = 'GET', data?: unknown, signal?: AbortSignal): Promise<T> {
    const raw = data instanceof Blob;
    const response = await fetch('/v1/' + path, {
      method, signal, cache: 'no-store', credentials: 'same-origin',
      headers: {'X-Atlas-CSRF': csrf, ...(!raw && data !== undefined ? {'Content-Type': 'application/json'} : {})},
      body: raw ? data : data === undefined ? undefined : JSON.stringify(data),
    });
    if (!response.ok) {
      const body = await response.json().catch(() => ({}));
      const detail = body.detail;
      throw new Error(typeof detail === 'string' ? detail : Array.isArray(detail) ?
        detail.map(item => item.msg).join('. ') : `Request failed (${response.status})`);
    }
    return response.json() as Promise<T>;
  };
}
export type Api = ReturnType<typeof client>;
export const errorText = (error: unknown) => error instanceof Error ? error.message : 'Request failed';
