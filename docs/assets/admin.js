const rows = document.querySelector('#business-rows');
const notice = document.querySelector('#admin-notice');
const searchInput = document.querySelector('#business-search');
const statusFilter = document.querySelector('#business-status-filter');
const businessCount = document.querySelector('#business-count');
let allBusinesses = [];

function escapeHtml(value) {
  return String(value ?? '').replace(/[&<>"']/g, (char) => ({ '&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;' }[char]));
}

function normalizedStatus(item) {
  return String(item?.status || 'unknown').trim().toLowerCase().replace(/[ -]+/g, '_');
}

function renderBusinesses() {
  const query = searchInput.value.trim().toLowerCase();
  const selectedStatus = statusFilter.value;
  const businesses = allBusinesses.filter((item) => {
    const status = normalizedStatus(item);
    const matchesStatus = selectedStatus === 'all' || status === selectedStatus;
    const searchable = [item.business_name, item.branch_name, item.district, item.province, item.status]
      .filter(Boolean).join(' ').toLowerCase();
    return matchesStatus && searchable.includes(query);
  });

  businessCount.textContent = businesses.length === allBusinesses.length
    ? `${businesses.length} ${businesses.length === 1 ? 'business' : 'businesses'}`
    : `Showing ${businesses.length} of ${allBusinesses.length} businesses`;
  rows.innerHTML = businesses.length ? businesses.map((item) => {
    const status = normalizedStatus(item);
    const created = item.created_at ? new Date(item.created_at).toLocaleDateString() : '—';
    const action = status === 'pending' ? 'Review pending' : status === 'active' ? 'Storefront live' : 'Check status';
    const searchLocation = [item.district, item.province].filter(Boolean).join(', ');
    return `<tr><td><span class="business-name">${escapeHtml(item.business_name || item.branch_name || 'Unnamed business')}</span>${searchLocation ? `<small class="business-location">${escapeHtml(searchLocation)}</small>` : ''}</td><td><a class="row-link" href="market.html">Open directory</a></td><td><span class="status ${escapeHtml(status)}">${escapeHtml(status.replace(/_/g, ' '))}</span></td><td>${escapeHtml(created)}</td><td>${action}</td></tr>`;
  }).join('') : `<tr><td colspan="5" class="table-empty">${allBusinesses.length ? 'No businesses match these filters.' : 'No businesses have registered yet.'}</td></tr>`;
}

async function loadBusinesses() {
  notice.textContent = '';
  businessCount.textContent = 'Loading businesses…';
  rows.innerHTML = '<tr><td colspan="5">Loading businesses…</td></tr>';
  try {
    const result = await window.IwacuApi.get('/platform/supermarkets/');
    allBusinesses = Array.isArray(result) ? result : (result.results || []);
    document.querySelector('#metric-total').textContent = allBusinesses.length;
    document.querySelector('#metric-pending').textContent = allBusinesses.filter((item) => normalizedStatus(item) === 'pending').length;
    document.querySelector('#metric-active').textContent = allBusinesses.filter((item) => normalizedStatus(item) === 'active').length;
    renderBusinesses();
  } catch (error) {
    rows.innerHTML = '<tr><td colspan="5">Unable to load partner businesses.</td></tr>';
    businessCount.textContent = 'Business list unavailable';
    notice.textContent = error.status === 403 || error.status === 401
      ? 'Sign in with a platform operator account that has partner viewing permission.'
      : error.status === 404 || /mock endpoint not found/i.test(error.message || '')
        ? 'Partner records are unavailable in this local preview because the admin API is not connected.'
        : 'Could not load partner records. Check the admin API connection and try again.';
    document.querySelectorAll('.metric strong').forEach((node) => { node.textContent = '—'; });
  }
}

document.querySelector('#refresh').addEventListener('click', loadBusinesses);
searchInput.addEventListener('input', renderBusinesses);
statusFilter.addEventListener('change', renderBusinesses);
loadBusinesses();
