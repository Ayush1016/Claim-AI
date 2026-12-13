const API_BASE = '/api/v1';

export interface User {
  id: string;
  email: string;
  full_name: string;
  role: 'policyholder' | 'reviewer' | 'admin';
  is_active: boolean;
  created_at: string;
}

function getAccessToken(): string | null {
  return localStorage.getItem('claimai_access_token');
}

export function setTokens(access: string, refresh: string) {
  localStorage.setItem('claimai_access_token', access);
  localStorage.setItem('claimai_refresh_token', refresh);
}

export function clearTokens() {
  localStorage.removeItem('claimai_access_token');
  localStorage.removeItem('claimai_refresh_token');
}

export async function apiFetch<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  const token = getAccessToken();
  if (token) {
    headers.set('Authorization', `Bearer ${token}`);
  }
  if (!(init.body instanceof FormData) && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json');
  }

  let res = await fetch(`${API_BASE}${path}`, { ...init, headers });

  if (res.status === 401 && path !== '/auth/login' && path !== '/auth/register') {
    const refreshToken = localStorage.getItem('claimai_refresh_token');
    if (refreshToken) {
      const refRes = await fetch(`${API_BASE}/auth/refresh`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ refresh_token: refreshToken }),
      });
      if (refRes.ok) {
        const data = await refRes.json();
        setTokens(data.access_token, data.refresh_token);
        headers.set('Authorization', `Bearer ${data.access_token}`);
        res = await fetch(`${API_BASE}${path}`, { ...init, headers });
      } else {
        clearTokens();
        window.dispatchEvent(new Event('claimai:auth-expired'));
      }
    } else {
      clearTokens();
      window.dispatchEvent(new Event('claimai:auth-expired'));
    }
  }

  if (!res.ok) {
    const errBody = await res.json().catch(() => ({ detail: res.statusText }));
    let msg = `Request failed (${res.status})`;
    if (typeof errBody?.detail === 'string' && errBody.detail.trim()) {
      msg = errBody.detail;
    } else if (Array.isArray(errBody?.detail)) {
      msg = errBody.detail
        .map((item: any) => (typeof item === 'string' ? item : item?.msg || JSON.stringify(item)))
        .join('; ');
    }
    throw new Error(msg);
  }

  if (res.status === 204) {
    return undefined as T;
  }
  return res.json();
}

export async function downloadAuthenticatedFile(path: string, filename: string): Promise<void> {
  const token = localStorage.getItem('claimai_access_token');
  const res = await fetch(`${API_BASE}${path}`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  if (!res.ok) {
    throw new Error(`Download failed (${res.status})`);
  }
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

export async function fetchAuthenticatedBlobUrl(path: string): Promise<string> {
  const token = localStorage.getItem('claimai_access_token');
  const res = await fetch(`${API_BASE}${path}`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  if (!res.ok) {
    throw new Error(`Preview fetch failed (${res.status})`);
  }
  const blob = await res.blob();
  return URL.createObjectURL(blob);
}

export const api = {
  // Auth
  register: (body: { email: string; password: string; full_name: string }) =>
    apiFetch<User>('/auth/register', { method: 'POST', body: JSON.stringify(body) }),
  login: (body: { email: string; password: string }) =>
    apiFetch<{ access_token: string; refresh_token: string }>('/auth/login', {
      method: 'POST',
      body: JSON.stringify(body),
    }),
  me: () => apiFetch<User>('/auth/me'),
  logout: () =>
    apiFetch<void>('/auth/logout', {
      method: 'POST',
      body: JSON.stringify({ refresh_token: localStorage.getItem('claimai_refresh_token') || '' }),
    }),

  // Dashboard
  dashboardSummary: () => apiFetch<any>('/dashboard/summary'),

  // Policies
  listPolicies: () => apiFetch<any[]>('/policies'),
  getPolicy: (id: string) => apiFetch<any>(`/policies/${id}`),
  uploadPolicy: (formData: FormData) =>
    apiFetch<any>('/policies/upload', { method: 'POST', body: formData }),
  comparePolicies: (policy_ids: string[]) =>
    apiFetch<any>('/policies/compare', { method: 'POST', body: JSON.stringify({ policy_ids }) }),

  // Documents
  listDocuments: () => apiFetch<any[]>('/documents'),
  getDocument: (id: string) => apiFetch<any>(`/documents/${id}`),
  uploadDocument: (formData: FormData) =>
    apiFetch<any>('/documents/upload', { method: 'POST', body: formData }),
  updateExtraction: (docId: string, fieldId: string, field_value: string) =>
    apiFetch<any>(`/documents/${docId}/extractions/${fieldId}`, {
      method: 'PATCH',
      body: JSON.stringify({ field_value, is_verified: true }),
    }),
  reprocessDocument: (id: string) =>
    apiFetch<any>(`/documents/${id}/reprocess`, { method: 'POST' }),
  deleteDocument: (id: string) => apiFetch<void>(`/documents/${id}`, { method: 'DELETE' }),

  // Claims
  listClaims: (status?: string) =>
    apiFetch<any[]>(`/claims${status ? `?status=${encodeURIComponent(status)}` : ''}`),
  getClaim: (id: string) => apiFetch<any>(`/claims/${id}`),
  createClaim: (body: any) => apiFetch<any>('/claims', { method: 'POST', body: JSON.stringify(body) }),
  attachDocument: (claimId: string, document_id: string, document_role = 'supporting') =>
    apiFetch<any>(`/claims/${claimId}/documents`, {
      method: 'POST',
      body: JSON.stringify({ document_id, document_role }),
    }),
  assessClaim: (claim_id: string) =>
    apiFetch<any>('/claims/assess', { method: 'POST', body: JSON.stringify({ claim_id }) }),
  listReviews: () => apiFetch<any[]>('/claims/reviews'),
  submitReviewDecision: (taskId: string, body: any) =>
    apiFetch<any>(`/claims/reviews/${taskId}/decision`, {
      method: 'POST',
      body: JSON.stringify(body),
    }),
  updateExternalStatus: (claimId: string, external_status: string, status: string) =>
    apiFetch<any>(`/claims/${claimId}/external-status`, {
      method: 'PATCH',
      body: JSON.stringify({ external_status, status }),
    }),

  // Appeals
  listAppeals: () => apiFetch<any[]>('/appeals'),
  createAppeal: (body: any) =>
    apiFetch<any>('/appeals', { method: 'POST', body: JSON.stringify(body) }),
  updateAppeal: (id: string, body: any) =>
    apiFetch<any>(`/appeals/${id}`, { method: 'PATCH', body: JSON.stringify(body) }),

  // Chat
  listConversations: () => apiFetch<any[]>('/chat/conversations'),
  createConversation: (body: any) =>
    apiFetch<any>('/chat/conversations', { method: 'POST', body: JSON.stringify(body) }),
  listMessages: (convId: string) => apiFetch<any[]>(`/chat/conversations/${convId}/messages`),
  askAssistant: (convId: string, question: string) =>
    apiFetch<any>(`/chat/conversations/${convId}/ask`, {
      method: 'POST',
      body: JSON.stringify({ question }),
    }),
  deleteConversation: (convId: string) =>
    apiFetch<void>(`/chat/conversations/${convId}`, { method: 'DELETE' }),

  // Notifications & Profile
  listNotifications: () => apiFetch<any[]>('/notifications'),
  markNotificationRead: (id: string) =>
    apiFetch<any>(`/notifications/${id}/read`, { method: 'PATCH' }),
  getProfile: () => apiFetch<any>('/users/me/profile'),
  updateProfile: (body: any) =>
    apiFetch<any>('/users/me/profile', { method: 'PATCH', body: JSON.stringify(body) }),

  // Admin
  adminOverview: () => apiFetch<any>('/admin/overview'),
  listUsers: () => apiFetch<User[]>('/users'),
  updateUserRole: (userId: string, role: string) =>
    apiFetch<User>(`/users/${userId}/role`, { method: 'PATCH', body: JSON.stringify({ role }) }),
  auditLogs: () => apiFetch<any[]>('/admin/audit-logs'),
};
