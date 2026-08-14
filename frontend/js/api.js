/**
 * api.js - Cliente HTTP centralizado.
 *
 * Detección automática de URL del backend:
 *  - Local:       mismo origen (frontend servido por FastAPI)
 *  - Producción:  lee BACKEND_URL desde window._env o localStorage,
 *                 o usa el endpoint /api/config/public del backend configurado.
 */

const Api = (() => {

  // ── Resolución de URL base ───────────────────────────────────────────────
  //
  // En producción (Vercel) el frontend es estático y el backend está en Railway.
  // La URL se inyecta en index.html como window._env.BACKEND_URL, o se puede
  // guardar manualmente en localStorage con la clave "backend_url".
  //
  // En local, el backend sirve el frontend directamente → mismo origen.

  function getApiBase() {
    // 1. Variable inyectada en el HTML en build (Vercel env var)
    if (window._env && window._env.BACKEND_URL) {
      return window._env.BACKEND_URL.replace(/\/$/, '') + '/api';
    }
    // 2. Guardada manualmente por el usuario en localStorage
    const stored = localStorage.getItem('backend_url');
    if (stored) {
      return stored.replace(/\/$/, '') + '/api';
    }
    // 3. Mismo origen (modo local: FastAPI sirve el frontend)
    return window.location.origin + '/api';
  }

  // ── Token JWT ────────────────────────────────────────────────────────────
  function getToken()          { return sessionStorage.getItem('admin_token'); }
  function setToken(token)     { sessionStorage.setItem('admin_token', token); }
  function clearToken()        { sessionStorage.removeItem('admin_token'); }
  function isAuthenticated()   { return !!getToken(); }

  // ── Petición HTTP ────────────────────────────────────────────────────────
  async function request(path, options = {}) {
    const url = getApiBase() + path;
    const token = getToken();

    const headers = {
      'Content-Type': 'application/json',
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...(options.headers || {}),
    };

    if (options.body instanceof FormData) {
      delete headers['Content-Type'];
    }

    const response = await fetch(url, { ...options, headers });

    if (!response.ok) {
      let errorDetail = `Error ${response.status}`;
      try {
        const errData = await response.json();
        errorDetail = errData.detail || errData.message || errorDetail;
      } catch (_) {}
      const err = new Error(errorDetail);
      err.status = response.status;
      throw err;
    }

    if (response.status === 204) return null;
    return response.json();
  }

  // ── Chat ──────────────────────────────────────────────────────────────────
  async function sendMessage(question, sessionId = null) {
    return request('/chat', {
      method: 'POST',
      body: JSON.stringify({ question, session_id: sessionId }),
    });
  }

  async function getSessionHistory(sessionId) {
    return request(`/chat/session/${sessionId}/history`);
  }

  // ── Health ────────────────────────────────────────────────────────────────
  async function healthCheck() {
    return request('/health');
  }

  // ── Admin Auth ────────────────────────────────────────────────────────────
  async function login(username, password) {
    const data = await request('/admin/login', {
      method: 'POST',
      body: JSON.stringify({ username, password }),
    });
    if (data.access_token) setToken(data.access_token);
    return data;
  }

  function logout() { clearToken(); }

  async function getMe() { return request('/admin/me'); }

  // ── Documents ─────────────────────────────────────────────────────────────
  async function listDocuments({ search = '', status = '', page = 1, pageSize = 20 } = {}) {
    const params = new URLSearchParams({
      page, page_size: pageSize,
      ...(search ? { search } : {}),
      ...(status ? { status } : {}),
    });
    return request(`/documents?${params}`);
  }

  async function getDocumentStats() {
    return request('/documents/stats/summary');
  }

  async function uploadDocument(file, onProgress) {
    const formData = new FormData();
    formData.append('file', file);

    return new Promise((resolve, reject) => {
      const xhr = new XMLHttpRequest();
      const token = getToken();
      const url = getApiBase() + '/documents/upload';

      xhr.open('POST', url);
      if (token) xhr.setRequestHeader('Authorization', `Bearer ${token}`);

      xhr.upload.onprogress = (e) => {
        if (e.lengthComputable && onProgress) {
          onProgress(Math.round((e.loaded / e.total) * 100));
        }
      };

      xhr.onload = () => {
        if (xhr.status >= 200 && xhr.status < 300) {
          resolve(JSON.parse(xhr.responseText));
        } else {
          let msg = `Error ${xhr.status}`;
          try { msg = JSON.parse(xhr.responseText).detail || msg; } catch (_) {}
          reject(new Error(msg));
        }
      };

      xhr.onerror = () => reject(new Error('Error de red al subir archivo.'));
      xhr.send(formData);
    });
  }

  async function deleteDocument(documentId) {
    return request(`/documents/${documentId}`, { method: 'DELETE' });
  }

  async function reindexDocument(documentId) {
    return request(`/documents/${documentId}/reindex`, { method: 'POST' });
  }

  async function reindexAll() {
    return request('/documents/reindex-all', { method: 'POST' });
  }

  // ── Config ────────────────────────────────────────────────────────────────
  async function getConfig()       { return request('/admin/config'); }
  async function updateConfig(data) {
    return request('/admin/config', { method: 'PUT', body: JSON.stringify(data) });
  }
  async function getOllamaModels() { return request('/admin/ollama/models'); }
  async function getSystemInfo()   { return request('/admin/system/info'); }

  // ── URL del backend (configurable en producción) ──────────────────────────
  function getBackendUrl() {
    return localStorage.getItem('backend_url') || '';
  }

  function setBackendUrl(url) {
    if (url) {
      localStorage.setItem('backend_url', url.replace(/\/$/, ''));
    } else {
      localStorage.removeItem('backend_url');
    }
  }

  // ── Exports ───────────────────────────────────────────────────────────────
  return {
    getToken, setToken, clearToken, isAuthenticated,
    login, logout, getMe,
    sendMessage, getSessionHistory,
    healthCheck,
    listDocuments, getDocumentStats, uploadDocument,
    deleteDocument, reindexDocument, reindexAll,
    getConfig, updateConfig, getOllamaModels, getSystemInfo,
    getBackendUrl, setBackendUrl, getApiBase,
  };
})();
