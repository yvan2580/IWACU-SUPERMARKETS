(() => {
  const STORAGE_KEY = 'iwacu_market_manager_products_demo_v1';
  const sampleProducts = [
    { id: 'mwezi-1', name: 'Nyota woven basket', category: 'Home & living', variant: 'Medium · Natural', price: 18500, stock: 4 },
    { id: 'mwezi-2', name: 'Imena ceramic table lamp', category: 'Home & living', variant: 'Warm white', price: 42000, stock: 8 },
    { id: 'mwezi-3', name: 'Akagera side table', category: 'Home & living', variant: 'Eucalyptus · Natural', price: 76000, stock: 3 },
    { id: 'mwezi-4', name: 'Inzira cotton throw', category: 'Home & living', variant: '130 × 180 cm', price: 29500, stock: 14 },
    { id: 'mwezi-5', name: 'Kigali linen tote', category: 'Clothing', variant: 'One size · Sand', price: 12000, stock: 21 },
    { id: 'mwezi-6', name: 'Hand-thrown tea set', category: 'Home & living', variant: 'Four pieces', price: 33500, stock: 5 },
  ];
  const sampleAnalytics = {
    week: { revenue: 1184500, orders: 46, label: 'Revenue this week', days: [['M', 42], ['T', 58], ['W', 36], ['T', 76], ['F', 62], ['S', 94], ['S', 51]] },
    month: { revenue: 4726800, orders: 183, label: 'Revenue this month', days: [['W1', 48], ['W2', 67], ['W3', 56], ['W4', 91]] },
    quarter: { revenue: 12754800, orders: 492, label: 'Revenue this quarter', days: [['Oct', 55], ['Nov', 73], ['Dec', 92]] },
  };

  const rows = document.querySelector('#product-rows');
  const search = document.querySelector('#product-search');
  const categoryFilter = document.querySelector('#category-filter');
  const count = document.querySelector('#inventory-count');
  const empty = document.querySelector('#inventory-empty');
  const details = document.querySelector('#new-product');
  const form = document.querySelector('#product-form');
  const feedback = document.querySelector('#form-feedback');
  const money = (amount) => `RWF ${Number(amount || 0).toLocaleString('en-US')}`;
  const escapeHtml = (value) => String(value ?? '').replace(/[&<>"']/g, (char) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[char]));

  function readProducts() {
    try {
      const saved = JSON.parse(localStorage.getItem(STORAGE_KEY) || 'null');
      return Array.isArray(saved) ? saved : sampleProducts.map((item) => ({ ...item }));
    } catch {
      return sampleProducts.map((item) => ({ ...item }));
    }
  }

  let products = readProducts();

  function saveProducts() {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(products));
      return true;
    } catch {
      feedback.textContent = 'Could not save changes in this browser. Check its storage settings.';
      return false;
    }
  }

  function categoryOptions() {
    const selected = categoryFilter.value || 'all';
    const categories = [...new Set(products.map((item) => item.category).filter(Boolean))].sort((a, b) => a.localeCompare(b));
    categoryFilter.innerHTML = `<option value="all">All products</option>${categories.map((name) => `<option value="${escapeHtml(name)}">${escapeHtml(name)}</option>`).join('')}`;
    categoryFilter.value = categories.includes(selected) ? selected : 'all';
  }

  function renderRows() {
    const query = search.value.trim().toLowerCase();
    const chosenCategory = categoryFilter.value;
    const visibleProducts = products.filter((item) => {
      const matchesQuery = `${item.name} ${item.category} ${item.variant}`.toLowerCase().includes(query);
      return matchesQuery && (chosenCategory === 'all' || item.category === chosenCategory);
    });

    rows.innerHTML = visibleProducts.map((item) => {
      const stock = Number(item.stock) || 0;
      const initials = String(item.name).trim().split(/\s+/).slice(0, 2).map((part) => part[0]).join('').toUpperCase();
      const stockClass = stock <= 5 ? 'stock-low' : 'stock-healthy';
      return `<tr>
        <td><div class="product-cell"><span class="product-mark" aria-hidden="true">${escapeHtml(initials)}</span><span><strong>${escapeHtml(item.name)}</strong><small>${escapeHtml(item.variant || 'Standard product')}</small></span></div></td>
        <td>${escapeHtml(item.category)}</td><td class="money-cell">${money(item.price)}</td>
        <td><span class="stock-value ${stockClass}">${stock} <small>units</small></span></td>
        <td><span class="product-status ${stock > 0 ? 'status-live' : 'status-out'}"><i aria-hidden="true"></i>${stock > 0 ? 'Live' : 'Out of stock'}</span></td>
        <td><button class="remove-product" type="button" data-remove-product="${escapeHtml(item.id)}" aria-label="Remove ${escapeHtml(item.name)}">Remove</button></td>
      </tr>`;
    }).join('');

    empty.hidden = visibleProducts.length > 0;
    rows.closest('.inventory-table-wrap').hidden = visibleProducts.length === 0;
    count.textContent = `${visibleProducts.length} of ${products.length} ${products.length === 1 ? 'product' : 'products'}`;
    document.querySelector('#stat-products').textContent = products.length.toLocaleString('en-US');
    document.querySelector('#nav-product-count').textContent = products.length.toLocaleString('en-US');
    renderLowStock();
  }

  function renderLowStock() {
    const lowStock = products.filter((item) => Number(item.stock) <= 5).sort((a, b) => Number(a.stock) - Number(b.stock));
    document.querySelector('#stat-low-stock').textContent = lowStock.length.toLocaleString('en-US');
    document.querySelector('#attention-count').textContent = lowStock.length.toLocaleString('en-US');
    document.querySelector('#low-stock-list').innerHTML = lowStock.length ? lowStock.slice(0, 4).map((item) => `<div class="low-stock-item"><span class="stock-alert-icon" aria-hidden="true">!</span><span class="low-stock-name"><strong>${escapeHtml(item.name)}</strong><small>${Number(item.stock) === 0 ? 'Out of stock' : `${Number(item.stock)} units left`}</small></span><a href="#inventory" aria-label="Review ${escapeHtml(item.name)}">Review</a></div>`).join('') : '<p class="all-stock-ok">All products have more than five units.</p>';
  }

  function renderAnalytics(period = 'week') {
    const data = sampleAnalytics[period] || sampleAnalytics.week;
    const max = Math.max(...data.days.map(([, value]) => value));
    document.querySelector('#stat-revenue').textContent = money(data.revenue);
    document.querySelector('#stat-orders').textContent = data.orders.toLocaleString('en-US');
    document.querySelector('#chart-revenue').textContent = money(data.revenue);
    document.querySelector('#chart-period-label').textContent = data.label;
    document.querySelector('#chart-orders').textContent = `${data.orders.toLocaleString('en-US')} orders`;
    const chart = document.querySelector('#sales-chart');
    chart.setAttribute('aria-label', `Sample sales chart: ${data.days.map(([day, value]) => `${day}, ${value}%`).join('; ')}`);
    chart.innerHTML = data.days.map(([label, value]) => `<div class="chart-column"><div class="chart-bar-track"><span class="chart-bar" style="--bar-height:${Math.max(8, (value / max) * 100)}%"></span></div><span class="chart-day">${escapeHtml(label)}</span></div>`).join('');
  }

  search.addEventListener('input', renderRows);
  categoryFilter.addEventListener('change', renderRows);
  document.querySelector('#analytics-period').addEventListener('change', (event) => renderAnalytics(event.currentTarget.value));

  rows.addEventListener('click', (event) => {
    const button = event.target.closest('[data-remove-product]');
    if (!button) return;
    const item = products.find((product) => String(product.id) === button.dataset.removeProduct);
    if (!item) return;
    if (button.dataset.confirmRemove !== 'true') {
      button.dataset.confirmRemove = 'true';
      button.textContent = 'Confirm?';
      button.setAttribute('aria-label', `Confirm removing ${item.name}`);
      window.setTimeout(() => {
        if (button.isConnected) {
          delete button.dataset.confirmRemove;
          button.textContent = 'Remove';
          button.setAttribute('aria-label', `Remove ${item.name}`);
        }
      }, 3500);
      return;
    }
    products = products.filter((product) => String(product.id) !== button.dataset.removeProduct);
    saveProducts();
    categoryOptions();
    renderRows();
    feedback.textContent = `${item.name} removed from this demo inventory.`;
  });

  form.addEventListener('submit', (event) => {
    event.preventDefault();
    if (!form.reportValidity()) return;
    const data = new FormData(form);
    const item = {
      id: window.crypto?.randomUUID?.() || `demo-${Date.now()}`,
      name: String(data.get('name')).trim(),
      category: String(data.get('category')).trim(),
      variant: String(data.get('variant') || '').trim(),
      price: Math.max(0, Number(data.get('price')) || 0),
      stock: Math.max(0, Math.floor(Number(data.get('stock')) || 0)),
    };
    products.unshift(item);
    if (!saveProducts()) {
      products.shift();
      return;
    }
    categoryOptions();
    search.value = '';
    categoryFilter.value = 'all';
    renderRows();
    form.reset();
    feedback.textContent = `${item.name} added to this demo inventory.`;
    details.open = false;
    document.querySelector('#inventory-heading').scrollIntoView({ behavior: 'smooth', block: 'start' });
  });

  document.querySelector('#cancel-add').addEventListener('click', () => {
    form.reset();
    feedback.textContent = '';
    details.open = false;
  });
  document.querySelectorAll('a[href="#new-product"]').forEach((link) => {
    link.addEventListener('click', () => {
      details.open = true;
      window.requestAnimationFrame(() => form.querySelector('[name="name"]').focus());
    });
  });
  details.addEventListener('toggle', () => {
    if (details.open) form.querySelector('[name="name"]').focus();
  });

  categoryOptions();
  renderRows();
  renderAnalytics();
})();
