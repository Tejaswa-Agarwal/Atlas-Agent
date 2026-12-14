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
export class UploadError extends Error {
  constructor(message:string, readonly status:number) { super(message); }
}
export function client(csrf = '') {
  return async function request<T>(path: string, method = 'GET', data?: unknown, signal?: AbortSignal,
                                   progress?: (percent:number)=>void): Promise<T> {
    const raw = data instanceof Blob;
    if (raw && progress) return new Promise<T>((resolve,reject)=>{
      const transfer = new XMLHttpRequest();
      const abort = () => transfer.abort();
      if (signal?.aborted) {reject(new Error('Upload cancelled.'));return;}
      transfer.open(method,'/v1/'+path);
      transfer.setRequestHeader('X-Atlas-CSRF',csrf);
      transfer.responseType='json';
      transfer.upload.onprogress=event=>{
        if (event.lengthComputable && event.total) progress(Math.floor(100*event.loaded/event.total));
      };
      transfer.onload=()=>{
        if (transfer.status>=200 && transfer.status<300 && transfer.response) resolve(transfer.response);
        else reject(new UploadError(typeof transfer.response?.detail==='string'?transfer.response.detail:
          'Upload failed ('+transfer.status+'). Check the file type and size.',transfer.status));
      };
      transfer.onerror=()=>reject(new UploadError('Connection lost. Check saved files before retrying.',0));
      transfer.onabort=()=>reject(new Error('Upload cancelled.'));
      transfer.onloadend=()=>signal?.removeEventListener('abort',abort);
      signal?.addEventListener('abort',abort,{once:true});
      transfer.send(data);
    });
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
