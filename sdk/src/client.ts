export interface HermesClientConfig {
  baseUrl: string;
  apiKey: string;
  fetch?: typeof fetch;
}

export class HermesHttpError extends Error {
  constructor(public status: number, public body: any, message: string) {
    super(message);
    this.name = 'HermesHttpError';
  }
}

export class HermesClient {
  private baseUrl: string;
  private apiKey: string;
  private fetchFn: typeof fetch;

  constructor(config: HermesClientConfig) {
    this.baseUrl = config.baseUrl.replace(/\/$/, '');
    this.apiKey = config.apiKey;
    this.fetchFn = config.fetch ?? fetch;
  }

  async request<T>(method: string, path: string, body?: any): Promise<T> {
    const r = await this.fetchFn(`${this.baseUrl}${path}`, {
      method,
      headers: {
        'Authorization': `Bearer ${this.apiKey}`,
        'Content-Type': 'application/json',
      },
      body: body ? JSON.stringify(body) : undefined,
    });

    if (r.status === 204) {
      return undefined as T;
    }

    const text = await r.text();
    const data = text ? JSON.parse(text) : null;

    if (!r.ok) {
      const msg = data?.detail || data?.error || r.statusText;
      throw new HermesHttpError(r.status, data, `${method} ${path} → ${r.status}: ${msg}`);
    }

    return data as T;
  }

  get<T>(path: string) { return this.request<T>('GET', path); }
  post<T>(path: string, body?: any) { return this.request<T>('POST', path, body); }
  patch<T>(path: string, body?: any) { return this.request<T>('PATCH', path, body); }
  delete<T>(path: string) { return this.request<T>('DELETE', path); }
}
