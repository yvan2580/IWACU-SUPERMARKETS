(() => {
  const host = window.location.hostname || '127.0.0.1';
  const metaBase = document.querySelector('meta[name="iwacu-api-base"]')?.content?.trim();
  const base = (window.IWACU_API_BASE || metaBase || `${window.location.protocol}//${host}:8000/api/v1`).replace(/\/$/, '');
  const TOKEN_KEY = 'iwacu_bearer_token_v1';

  function getToken() {
    try {
      return window.localStorage.getItem(TOKEN_KEY) || window.sessionStorage.getItem(TOKEN_KEY) || '';
    } catch {
      return '';
    }
  }

  function setToken(token, { remember = false } = {}) {
    clearToken();
    if (!token) return;
    try {
      const store = remember ? window.localStorage : window.sessionStorage;
      store.setItem(TOKEN_KEY, token);
    } catch {
      /* ignore storage errors */
    }
  }

  function clearToken() {
    try {
      window.localStorage.removeItem(TOKEN_KEY);
      window.sessionStorage.removeItem(TOKEN_KEY);
    } catch {
      /* ignore storage errors */
    }
  }

  function extractErrorMessage(data, status) {
    if (!data || typeof data !== 'object') return `Request failed (${status}).`;
    if (typeof data.detail === 'string' && data.detail) return data.detail;
    if (typeof data.error === 'string' && data.error) return data.error;
    if (Array.isArray(data.non_field_errors) && data.non_field_errors[0]) return String(data.non_field_errors[0]);
    for (const [key, value] of Object.entries(data)) {
      if (Array.isArray(value) && value[0]) return `${key.replace(/_/g, ' ')}: ${value[0]}`;
      if (typeof value === 'string' && value) return `${key.replace(/_/g, ' ')}: ${value}`;
    }
    return `Request failed (${status}).`;
  }

  async function request(path, options = {}) {
    const method = (options.method || 'GET').toUpperCase();
    const headers = new Headers(options.headers || {});
    const token = getToken();
    if (token && !headers.has('Authorization')) {
      headers.set('Authorization', `Bearer ${token}`);
    }
    const init = { ...options, method, headers };
    if (options.body !== undefined && options.body !== null && typeof options.body !== 'string') {
      headers.set('Content-Type', 'application/json');
      init.body = JSON.stringify(options.body);
    }
    const url = /^https?:\/\//i.test(path) ? path : `${base}${path.startsWith('/') ? path : `/${path}`}`;
    let response;
    try {
      response = await fetch(url, init);
    } catch {
      throw new Error('Iwacu backend is unavailable. Start the Django server on port 8000.');
    }
    if (response.status === 204) {
      return null;
    }
    const data = await response.json().catch(() => null);
    if (!response.ok) {
      if (response.status === 401 && token) {
        clearToken();
      }
      const err = new Error(extractErrorMessage(data, response.status));
      err.status = response.status;
      err.data = data;
      throw err;
    }
    return data;
  }

  async function fetchAll(path) {
    const results = [];
    let nextUrl = path;
    let guard = 0;
    while (nextUrl && guard < 20) {
      const page = await request(nextUrl);
      if (Array.isArray(page)) return page;
      if (Array.isArray(page?.results)) {
        results.push(...page.results);
      }
      nextUrl = page?.next || null;
      guard += 1;
    }
    return results;
  }

  window.IwacuApi = {
    base,
    getToken,
    setToken,
    clearToken,
    request,
    fetchAll,
    get: (path, options) => request(path, { ...options, method: 'GET' }),
    post: (path, body, options) => request(path, { ...options, method: 'POST', body }),
    patch: (path, body, options) => request(path, { ...options, method: 'PATCH', body }),
    put: (path, body, options) => request(path, { ...options, method: 'PUT', body }),
    del: (path, options) => request(path, { ...options, method: 'DELETE' }),
  };
})();
