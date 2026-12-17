(() => {
  const host = window.location.hostname || '127.0.0.1';
  const base = window.IWACU_API_BASE || `${window.location.protocol}//${host}:8000/api`;
  let csrfToken;

  async function fetchCsrfToken() {
    try {
      const csrfResponse = await fetch(`${base}/auth/csrf/`, { credentials: 'include' });
      const csrfData = await csrfResponse.json().catch(() => ({}));
      if (!csrfResponse.ok) throw new Error(csrfData.error || 'Could not start a secure session.');
      csrfToken = csrfData.csrfToken;
      return csrfToken;
    } catch (error) {
      if (error instanceof TypeError) throw new Error('Iwacu backend is unavailable. Start the Django server on port 8000.');
      throw error;
    }
  }

  async function request(path, options = {}, retriedCsrf = false) {
    const method = (options.method || 'GET').toUpperCase();
    const headers = new Headers(options.headers || {});
    const init = { ...options, method, headers, credentials: 'include' };
    if (options.body && typeof options.body !== 'string') {
      headers.set('Content-Type', 'application/json');
      init.body = JSON.stringify(options.body);
    }
    const needsCsrf = method !== 'GET' && method !== 'HEAD' && path !== '/auth/csrf/';
    if (needsCsrf) {
      if (!csrfToken) {
        await fetchCsrfToken();
      }
      headers.set('X-CSRFToken', csrfToken);
    }
    let response;
    try {
      response = await fetch(`${base}${path}`, init);
    } catch {
      throw new Error('Iwacu backend is unavailable. Start the Django server on port 8000.');
    }
    if (response.status === 403 && needsCsrf && !retriedCsrf) {
      csrfToken = null;
      return request(path, options, true);
    }
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      const fieldError = data.fields && Object.values(data.fields).flat().find(Boolean);
      throw new Error(data.error || fieldError || `Request failed (${response.status}).`);
    }
    return data;
  }

  window.IwacuApi = {
    base,
    get: (path) => request(path),
    post: (path, body) => request(path, { method: 'POST', body }),
  };
})();
