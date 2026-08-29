const API_URL = process.env.NEXT_PUBLIC_API_URL ?? 'http://localhost:8000';

export function getToken(): string | null {
  if (typeof window === 'undefined') return null;
  return window.localStorage.getItem('token');
}

export function setToken(token: string | null) {
  if (token) window.localStorage.setItem('token', token);
  else window.localStorage.removeItem('token');
}

export async function api<T>(path: string, options: RequestInit = {}): Promise<T> {
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    ...(options.headers as Record<string, string>),
  };
  const token = getToken();
  if (token) headers.Authorization = `Bearer ${token}`;

  const res = await fetch(`${API_URL}${path}`, { ...options, headers });
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(body.detail ?? `Request failed (${res.status})`);
  }
  return res.json();
}

export interface Property {
  id: string;
  property_name: string | null;
  address_line_1: string;
  city: string | null;
  state: string | null;
  property_type: string | null;
  building_class: string | null;
  building_area_sf: number | null;
  year_built: number | null;
}

export interface BovProject {
  id: string;
  project_name: string;
  status: string;
  valuation_date: string;
  client_name: string | null;
}
