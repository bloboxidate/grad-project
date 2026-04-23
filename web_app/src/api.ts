/**
 * Base URL for backend API calls.
 *
 * - In dev: defaults to "/api", which Vite proxies to http://localhost:8000.
 * - In prod: set VITE_API_BASE (e.g. "https://grc.example.com/api") at build
 *   time to point the bundle at a real backend.
 */
export const API_BASE: string = (import.meta.env.VITE_API_BASE ?? '/api').replace(/\/$/, '');

// Return the JWT stored after login, if any.
export function getAuthToken(): string | null {
  return localStorage.getItem('token');
}

// Persist JWT after successful login.
export function setAuthToken(token: string) {
  localStorage.setItem('token', token);
}

// Remove token and role (e.g. logout or 401).
export function clearAuth() {
  localStorage.removeItem('token');
  localStorage.removeItem('userRole');
}

/*
Purpose: Authenticated fetch for JSON APIs; redirects to login on 401/403.
Used by: All src/pages/* and components calling REST endpoints under API_BASE.
Flow: Merge headers, attach Bearer token, parse JSON or throw with error text.
*/
export async function apiJson<T = unknown>(
  path: string,
  options: RequestInit = {},
): Promise<T> {
  const token = getAuthToken();

  const headers: HeadersInit = {
    'Content-Type': 'application/json',
    ...(options.headers || {}),
  };

  if (token) {
    (headers as Record<string, string>).Authorization = `Bearer ${token}`;
  }

  const response = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
  });

  if (response.status === 401 || response.status === 403) {
    // Auth expired or invalid – clear and send user back to login
    clearAuth();
    window.location.href = '/login';
    throw new Error('Unauthorized');
  }

  if (!response.ok) {
    const text = await response.text();
    throw new Error(`API error ${response.status}: ${text}`);
  }

  return (await response.json()) as T;
}

// GET binary response and trigger browser download; honors Content-Disposition filename when set.
export async function apiDownloadBlob(path: string, suggestedFilename: string): Promise<void> {
  const token = getAuthToken();
  const headers: HeadersInit = {};
  if (token) (headers as Record<string, string>).Authorization = `Bearer ${token}`;
  const response = await fetch(`${API_BASE}${path}`, { headers });
  if (response.status === 401 || response.status === 403) {
    clearAuth();
    window.location.href = '/login';
    throw new Error('Unauthorized');
  }
  if (!response.ok) {
    const text = await response.text();
    throw new Error(`Download failed: ${response.status}: ${text.slice(0, 200)}`);
  }
  let filename = suggestedFilename;
  const disp = response.headers.get('Content-Disposition');
  if (disp) {
    const match = /filename="?([^";\n]+)"?/.exec(disp);
    if (match) filename = match[1].trim();
  }
  const blob = await response.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
}

// Download analyzed policy body as .txt for the employee/admin document viewers.
export async function apiDownloadPolicyDocument(documentId: number, filename: string): Promise<void> {
  const token = getAuthToken();
  const headers: HeadersInit = {};
  if (token) (headers as Record<string, string>).Authorization = `Bearer ${token}`;
  const response = await fetch(`${API_BASE}/policy-documents/${documentId}/download`, { headers });
  if (response.status === 401 || response.status === 403) {
    clearAuth();
    window.location.href = '/login';
    throw new Error('Unauthorized');
  }
  if (!response.ok) throw new Error(`Download failed: ${response.status}`);
  const blob = await response.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename.endsWith('.txt') ? filename : `${filename.replace(/\.[^.]+$/, '')}.txt`;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
}

// Authenticated DELETE; clears session and redirects on 401/403.
export async function apiDelete(path: string): Promise<void> {
  const token = getAuthToken();
  const headers: HeadersInit = {};
  if (token) (headers as Record<string, string>).Authorization = `Bearer ${token}`;
  const response = await fetch(`${API_BASE}${path}`, { method: 'DELETE', headers });
  if (response.status === 401 || response.status === 403) {
    clearAuth();
    window.location.href = '/login';
    throw new Error('Unauthorized');
  }
  if (!response.ok) {
    const text = await response.text();
    throw new Error(`API error ${response.status}: ${text}`);
  }
}

// Multipart POST (file uploads); leaves Content-Type unset so the browser adds the boundary.
export async function apiFormData<T = unknown>(
  path: string,
  formData: FormData,
  options: RequestInit = {},
): Promise<T> {
  const token = getAuthToken();
  const headers: HeadersInit = { ...(options.headers || {}) };
  if (token) {
    (headers as Record<string, string>).Authorization = `Bearer ${token}`;
  }
  // Leave Content-Type unset so the browser sets multipart/form-data; boundary=...
  const h = headers as Record<string, string>;
  if (h['Content-Type'] !== undefined) delete h['Content-Type'];
  if (h['content-type'] !== undefined) delete h['content-type'];

  const response = await fetch(`${API_BASE}${path}`, {
    method: 'POST',
    body: formData,
    ...options,
    headers,
  });

  if (response.status === 401 || response.status === 403) {
    clearAuth();
    window.location.href = '/login';
    throw new Error('Unauthorized');
  }

  if (!response.ok) {
    const text = await response.text();
    throw new Error(`API error ${response.status}: ${text}`);
  }

  return (await response.json()) as T;
}

