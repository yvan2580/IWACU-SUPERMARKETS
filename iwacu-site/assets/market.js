let PRODUCTS = [];
let BUSINESSES = [];
let catalogError = null;
const STORAGE_BASKET = 'iwacu_basket_v1';
const STORAGE_REQUESTS = 'iwacu_requests_v2';
const DEFAULT_REQUESTS = [];

function escapeHtml(value) {
  return String(value ?? '').replace(/[&<>"']/g, (ch) => ({
    '&': '&amp;',
    '<': '&lt;',
    '>': '&gt;',
    '"': '&quot;',
    "'": '&#39;',
  }[ch]));
}

function readJson(key, fallback) {
  try {
    const raw = window.localStorage.getItem(key);
    return raw ? JSON.parse(raw) : fallback;
  } catch {
    return fallback;
  }
}

function writeJson(key, value) {
  try {
    window.localStorage.setItem(key, JSON.stringify(value));
  } catch {
    /* ignore storage quota issues */
  }
}

function formatRwf(amount) {
  return `RWF ${Number(amount).toLocaleString('en-US')}`;
}

function stockBadge(stock) {
  if (stock <= 0) return { label: 'Out of Stock', cls: 'stock-out' };
  if (stock <= 10) return { label: `Low Stock (${stock})`, cls: 'stock-low' };
  return { label: `In Stock (${stock})`, cls: 'stock-in' };
}

function categoryIconSvg() {
  return `<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" focusable="false"><path d="M21 8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16Z"/><path d="m3.3 7 8.7 5 8.7-5"/><path d="M12 22V12"/></svg>`;
}

function safeImageUrl(url) {
  const value = String(url ?? '').trim();
  if (!value) return '';
  try {
    const parsed = new URL(value, window.location.origin);
    return parsed.protocol === 'https:' || parsed.protocol === 'http:' ? parsed.href : '';
  } catch {
    return '';
  }
}

function productVisualHtml(product, className) {
  const src = safeImageUrl(product?.image_url);
  if (src) {
    return `<div class="${className} has-photo"><img src="${escapeHtml(src)}" alt="${escapeHtml(product.name)}" loading="lazy" /></div>`;
  }
  return `<div class="${className}" aria-hidden="true">${categoryIconSvg()}</div>`;
}

function businessMatchesProduct(product, business) {
  if (!product || !business) return false;
  if (product.store_slug && business.slug) return product.store_slug === business.slug;
  if (product.store_id && business.id) return product.store_id === business.id;
  return product.store === business.name;
}

function getBasket() {
  return readJson(STORAGE_BASKET, []);
}

function saveBasket(items) {
  writeJson(STORAGE_BASKET, items);
  updateBasketBadges();
}

function addToBasket(productId, qty = 1) {
  const product = PRODUCTS.find((p) => p.id === productId);
  if (!product || product.stock <= 0) return false;
  const basket = getBasket();
  const existing = basket.find((item) => item.id === productId);
  if (existing) {
    existing.qty = Math.min(product.stock, existing.qty + qty);
  } else {
    basket.push({ id: productId, qty: Math.min(product.stock, qty) });
  }
  saveBasket(basket);
  return true;
}

function updateBasketBadges() {
  const total = getBasket().reduce((sum, item) => sum + item.qty, 0);
  document.querySelectorAll('[data-basket-count]').forEach((el) => {
    el.textContent = String(total);
  });
}

function setFieldError(noticeEl, message, field) {
  if (!noticeEl) return;
  const form = noticeEl.closest('form');
  form?.querySelectorAll('[aria-invalid]').forEach((el) => {
    el.removeAttribute('aria-invalid');
    el.removeAttribute('aria-describedby');
  });
  delete noticeEl.dataset.state;
  noticeEl.textContent = message;
  if (field && noticeEl.id) {
    field.setAttribute('aria-invalid', 'true');
    field.setAttribute('aria-describedby', noticeEl.id);
    field.focus();
  }
}

function clearFieldErrorOnInput(form) {
  if (!form) return;
  form.querySelectorAll('input, textarea, select').forEach((field) => {
    field.addEventListener('input', () => {
      if (field.hasAttribute('aria-invalid')) {
        field.removeAttribute('aria-invalid');
        field.removeAttribute('aria-describedby');
      }
    });
  });
}

/* Mobile menu toggle */
const menuToggle = document.querySelector('.menu-toggle');
const mobileNav = document.querySelector('#mobile-nav');
if (menuToggle && mobileNav) {
  menuToggle.addEventListener('click', () => {
    const expanded = menuToggle.getAttribute('aria-expanded') === 'true';
    menuToggle.setAttribute('aria-expanded', String(!expanded));
    mobileNav.hidden = expanded;
  });

  mobileNav.querySelectorAll('a').forEach((link) => {
    link.addEventListener('click', () => {
      menuToggle.setAttribute('aria-expanded', 'false');
      mobileNav.hidden = true;
    });
  });
}

async function syncSessionHeader() {
  const authLinks = document.querySelectorAll('a[href="auth.html"]');
  if (!authLinks.length) return;
  try {
    const data = await window.IwacuApi.get('/auth/me/');
    const label = data?.user?.name || data?.user?.email;
    if (!label) return;
    authLinks.forEach((link) => {
      if (!link.closest('.header-actions, .mobile-nav-actions')) return;
      link.textContent = 'Sign out';
      link.href = '#signout';
      link.title = `Signed in as ${label}`;
      link.addEventListener('click', async (event) => {
        event.preventDefault();
        try {
          await window.IwacuApi.post('/auth/logout/', {});
        } catch {
          /* ignore logout network errors and reload */
        }
        window.location.reload();
      });
    });
  } catch {
    /* not signed in or backend offline */
  }
}

/* Page 1: Business directory */
function initCatalogPage() {
  const grid = document.querySelector('#product-grid');
  if (!grid) return;

  const searchInput = document.querySelector('#search-input');
  const categoryBar = document.querySelector('#category-pills');
  const countLabel = document.querySelector('#directory-count');
  const stripCount = document.querySelector('[data-business-count]');

  if (stripCount) {
    stripCount.textContent = catalogError
      ? 'Directory offline'
      : `${BUSINESSES.length} ${BUSINESSES.length === 1 ? 'business' : 'businesses'}`;
  }

  let activeCategory = 'All';

  const categories = ['All', ...new Set(BUSINESSES.map((p) => p.category).filter(Boolean))];
  if (categoryBar) {
    categoryBar.innerHTML = categories
      .map(
        (cat) =>
          `<button class="pill-btn${cat === 'All' ? ' is-active' : ''}" type="button" data-category="${escapeHtml(cat)}">${escapeHtml(cat)}</button>`,
      )
      .join('');

    categoryBar.addEventListener('click', (event) => {
      const btn = event.target.closest('[data-category]');
      if (!btn) return;
      activeCategory = btn.dataset.category;
      categoryBar.querySelectorAll('.pill-btn').forEach((p) => p.classList.toggle('is-active', p === btn));
      render();
    });
  }

  function render() {
    const query = (searchInput?.value ?? '').trim().toLowerCase();
    const list = BUSINESSES.filter((item) => {
      if (activeCategory !== 'All' && item.category !== activeCategory) return false;
      if (query) {
        const hay = `${item.name} ${item.category} ${item.location} ${item.description}`.toLowerCase();
        if (!hay.includes(query)) return false;
      }
      return true;
    });

    if (countLabel) {
      countLabel.textContent = `${list.length} independent ${list.length === 1 ? 'business' : 'businesses'}`;
    }

    if (list.length === 0) {
      grid.innerHTML = `
        <div class="empty-state" style="grid-column: 1 / -1;">
          <p>${escapeHtml(catalogError || (BUSINESSES.length ? 'No businesses match that search yet.' : 'No businesses are listed yet.'))}</p>
        </div>
      `;
      if (countLabel && catalogError) countLabel.textContent = 'Directory unavailable';
      return;
    }

    grid.innerHTML = list
      .map((item) => {
        const products = PRODUCTS.filter((p) => businessMatchesProduct(p, item));
        const productCount = products.length || Number(item.product_count) || 0;
        const slugParam = encodeURIComponent(item.slug || item.id);
        return `<article class="business-card">
          <div class="business-mark" aria-hidden="true">${escapeHtml(item.mark)}</div>
          <span class="product-cat">${escapeHtml(item.category)}</span>
          <h2>${escapeHtml(item.name)}</h2>
          <p>${escapeHtml(item.description)}</p>
          <div class="business-meta">${escapeHtml(item.location)}<br>${productCount} ${productCount === 1 ? 'product' : 'products'} listed</div>
          <a class="btn btn-primary" href="store.html?id=${slugParam}">Open storefront</a>
        </article>`;
      })
      .join('');
  }

  searchInput?.addEventListener('input', render);
  render();
}

function initBusinessPage() {
  const host = document.querySelector('#business-host');
  const productsHost = document.querySelector('#business-products');
  if (!host || !productsHost) return;
  const id = new URLSearchParams(window.location.search).get('id');
  const business = BUSINESSES.find((item) => item.slug === id || item.id === id);
  if (!business) {
    host.innerHTML = `<div class="empty-state"><p>${escapeHtml(catalogError || 'This business storefront is not available.')}</p><a class="btn btn-primary" href="market.html">Browse businesses</a></div>`;
    return;
  }
  const products = PRODUCTS.filter((item) => businessMatchesProduct(item, business));
  document.title = `${business.name} · Iwacu`;
  const businessContacts = [business.location, business.phone, business.email, business.hours].filter(Boolean).join(' · ');
  host.innerHTML = `<div class="business-profile"><div class="business-mark" aria-hidden="true">${escapeHtml(business.mark)}</div><div><span class="product-cat">${escapeHtml(business.category)}</span><h1>${escapeHtml(business.name)}</h1><p>${escapeHtml(business.description)}</p><div class="business-meta">${escapeHtml(businessContacts)}</div></div></div>`;

  if (products.length === 0) {
    productsHost.innerHTML = `<div class="empty-state" style="grid-column: 1 / -1;"><p>No published products for this business yet.</p></div>`;
    return;
  }

  productsHost.innerHTML = products
    .map((item) => {
      const badge = stockBadge(item.stock);
      const idParam = encodeURIComponent(item.id);
      return `<article class="product-card"><div class="product-top">${productVisualHtml(item, 'product-thumb')}<span class="stock-badge ${badge.cls}">${escapeHtml(badge.label)}</span></div><div><div class="product-cat">${escapeHtml(item.category)}</div><h2 class="product-title"><a href="product.html?id=${idParam}">${escapeHtml(item.name)}</a></h2><p class="product-spec">${escapeHtml(item.unit)}</p></div><div class="product-footer"><div class="price-block"><strong>${escapeHtml(formatRwf(item.price))}</strong></div><div class="product-actions"><a class="btn btn-outline btn-sm" href="product.html?id=${idParam}">View product</a>${item.stock > 0 ? `<button class="btn btn-primary btn-sm" type="button" data-add="${escapeHtml(item.id)}">Add</button>` : ''}</div></div></article>`;
    })
    .join('');

  productsHost.addEventListener('click', (event) => {
    const button = event.target.closest('[data-add]');
    if (!button) return;
    if (addToBasket(button.dataset.add, 1)) {
      const original = button.textContent;
      button.textContent = 'Added';
      window.setTimeout(() => {
        button.textContent = original;
      }, 900);
    }
  });
}

/* Page 2: Product Detail */
function initProductPage() {
  const host = document.querySelector('#product-detail-host');
  if (!host) return;

  const id = new URLSearchParams(window.location.search).get('id') || PRODUCTS[0]?.id;
  const product = PRODUCTS.find((p) => p.id === id);
  if (!product) {
    host.innerHTML = `<div class="empty-state"><p>${escapeHtml(catalogError || 'This product is not available.')}</p><a class="btn btn-primary" href="market.html">Browse businesses</a></div>`;
    return;
  }
  const business = BUSINESSES.find((item) => businessMatchesProduct(product, item));
  const storeSlug = business?.slug || product.store_slug;
  const badge = stockBadge(product.stock);
  document.title = `${product.name} · Iwacu Market`;

  const crumb = document.querySelector('#breadcrumb-name');
  if (crumb) crumb.textContent = product.name;

  let qty = 1;

  host.innerHTML = `
    <div class="detail-visual">
      ${productVisualHtml(product, 'detail-icon-lg')}
      <div class="spec-grid">
        <div class="spec-box"><span>Category</span><strong>${escapeHtml(product.category)}</strong></div>
        <div class="spec-box"><span>Sold by</span><strong>${storeSlug ? `<a href="store.html?id=${encodeURIComponent(storeSlug)}">${escapeHtml(product.store)}</a>` : escapeHtml(product.store)}</strong></div>
        <div class="spec-box"><span>Measurement</span><strong>${escapeHtml(product.unit)}</strong></div>
        <div class="spec-box"><span>Store details</span><strong>${escapeHtml(product.telemetry)}</strong></div>
      </div>
    </div>

    <div class="panel-card detail-info">
      <span class="stock-badge ${badge.cls}">${escapeHtml(badge.label)}</span>
      <h1>${escapeHtml(product.name)}</h1>
      <p style="color: var(--text-secondary); margin: 0;">${escapeHtml(product.description)}</p>
      <div class="detail-price">${escapeHtml(formatRwf(product.price))} <span>/ ${escapeHtml(product.unit)}</span></div>
      ${
        product.stock > 0
          ? `
        <div class="qty-row">
          <div class="stepper" aria-label="Quantity">
            <button type="button" id="qty-minus" aria-label="Decrease quantity">−</button>
            <span id="qty-value">1</span>
            <button type="button" id="qty-plus" aria-label="Increase quantity">+</button>
          </div>
          <button class="btn btn-primary" type="button" id="detail-add">Add to basket</button>
          <a class="btn btn-outline" href="checkout.html">View basket</a>
        </div>
        <div class="notice" id="detail-notice" role="status" aria-live="polite"></div>
      `
          : `
        <div class="qty-row">
          <a class="btn btn-primary" href="request.html?item=${encodeURIComponent(product.name)}">Ask this business</a>
          <a class="btn btn-outline" href="market.html">Back to catalog</a>
        </div>
      `
      }
    </div>
  `;

  const qtyVal = document.querySelector('#qty-value');
  document.querySelector('#qty-minus')?.addEventListener('click', () => {
    qty = Math.max(1, qty - 1);
    if (qtyVal) qtyVal.textContent = String(qty);
  });
  document.querySelector('#qty-plus')?.addEventListener('click', () => {
    qty = Math.min(product.stock, qty + 1);
    if (qtyVal) qtyVal.textContent = String(qty);
  });
  document.querySelector('#detail-add')?.addEventListener('click', () => {
    addToBasket(product.id, qty);
    const notice = document.querySelector('#detail-notice');
    if (notice) {
      notice.dataset.state = 'success';
      notice.textContent = `Added ${qty} × ${product.name} to your basket.`;
    }
  });

  const relatedGrid = document.querySelector('#related-grid');
  if (relatedGrid) {
    const related = PRODUCTS.filter((p) => p.category === product.category && p.id !== product.id).slice(0, 3);
    relatedGrid.innerHTML = related
      .map((item) => {
        const b = stockBadge(item.stock);
        const idParam = encodeURIComponent(item.id);
        return `
          <article class="product-card">
            <div class="product-top">
              ${productVisualHtml(item, 'product-thumb')}
              <span class="stock-badge ${b.cls}">${escapeHtml(b.label)}</span>
            </div>
            <div>
              <div class="product-cat">${escapeHtml(item.category)}</div>
              <h3 class="product-title"><a href="product.html?id=${idParam}">${escapeHtml(item.name)}</a></h3>
              <p class="product-spec">${escapeHtml(item.unit)}</p>
            </div>
            <div class="product-footer">
              <div class="price-block"><strong>${escapeHtml(formatRwf(item.price))}</strong></div>
              <a class="btn btn-outline btn-sm" href="product.html?id=${idParam}">Inspect</a>
            </div>
          </article>
        `;
      })
      .join('');
  }
}

/* Page 3: Product Request & Delivery */
function initRequestPage() {
  const form = document.querySelector('#request-form');
  const queueEl = document.querySelector('#request-queue');
  if (!form || !queueEl) return;

  clearFieldErrorOnInput(form);

  const productInput = document.querySelector('#req-product');
  const prefillItem = new URLSearchParams(window.location.search).get('item');
  if (prefillItem && productInput) {
    productInput.value = prefillItem;
  }

  function renderQueue() {
    const requests = readJson(STORAGE_REQUESTS, DEFAULT_REQUESTS);
    if (requests.length === 0) {
      queueEl.innerHTML = `<div class="empty-state"><p>No online requests submitted yet.</p></div>`;
      return;
    }

    queueEl.innerHTML = requests
      .map(
        (req) => `
      <div class="queue-card">
        <div>
          <strong>${escapeHtml(req.product || req.product_name)}</strong>
          <small>${escapeHtml(req.quantity)} · ${escapeHtml(req.category)}</small>
          <small>${escapeHtml(req.fulfillment)}: ${escapeHtml(req.address || req.fulfillment_note)} (${escapeHtml(req.window || req.preferred_window)})</small>
        </div>
        <span class="stock-badge stock-in">${escapeHtml(req.status)}</span>
      </div>
    `,
      )
      .join('');
  }

  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    const notice = document.querySelector('#request-notice');
    const qtyInput = document.querySelector('#req-qty');
    const addressInput = document.querySelector('#req-address');
    const product = productInput.value.trim();
    const category = document.querySelector('#req-category').value;
    const quantity = qtyInput.value.trim();
    const fulfillment = document.querySelector('#req-fulfillment').value;
    const address = addressInput.value.trim();
    const windowVal = document.querySelector('#req-window').value;

    if (!product) {
      setFieldError(notice, 'Please enter a product name.', productInput);
      return;
    }
    if (!quantity) {
      setFieldError(notice, 'Please enter the quantity or weight.', qtyInput);
      return;
    }
    if (!address) {
      setFieldError(notice, 'Please provide a delivery address or pickup note.', addressInput);
      return;
    }

    const submit = form.querySelector('[type="submit"]');
    if (submit) submit.disabled = true;
    try {
      const saved = await window.IwacuApi.post('/requests/', {
        product_name: product,
        category,
        quantity,
        fulfillment,
        fulfillment_note: address,
        preferred_window: windowVal,
      });
      const current = readJson(STORAGE_REQUESTS, DEFAULT_REQUESTS);
      writeJson(STORAGE_REQUESTS, [saved, ...current]);
      form.reset();
      if (notice) {
        notice.dataset.state = 'success';
        notice.textContent = `Request ${saved.reference} sent to Iwacu.`;
      }
      renderQueue();
    } catch (error) {
      setFieldError(notice, error.message);
    } finally {
      if (submit) submit.disabled = false;
    }
  });

  renderQueue();
}

/* Page 4: Basket & Transaction Checkout */
function initCheckoutPage() {
  const itemsHost = document.querySelector('#basket-items');
  const form = document.querySelector('#checkout-form');
  if (!itemsHost || !form) return;

  clearFieldErrorOnInput(form);

  const subtotalEl = document.querySelector('#sum-subtotal');
  const deliveryEl = document.querySelector('#sum-delivery');
  const totalEl = document.querySelector('#sum-total');
  const notice = document.querySelector('#checkout-notice');

  function renderBasket() {
    const basket = getBasket();
    if (basket.length === 0) {
      itemsHost.innerHTML = `
        <div class="empty-state">
          <p>Your basket is currently empty.</p>
          <a class="btn btn-primary" href="market.html">Browse businesses</a>
        </div>
      `;
    } else {
      itemsHost.innerHTML = basket
        .map((entry) => {
          const prod = PRODUCTS.find((p) => p.id === entry.id);
          if (!prod) return '';
          return `
            <div class="basket-item">
              <div>
                <strong>${escapeHtml(prod.name)}</strong>
                <small>${escapeHtml(prod.store)} · ${escapeHtml(formatRwf(prod.price))} × ${entry.qty} · ${escapeHtml(prod.unit)}</small>
              </div>
              <div class="stepper">
                <button type="button" data-step="-1" data-id="${escapeHtml(prod.id)}" aria-label="Decrease ${escapeHtml(prod.name)}">−</button>
                <span>${entry.qty}</span>
                <button type="button" data-step="1" data-id="${escapeHtml(prod.id)}" aria-label="Increase ${escapeHtml(prod.name)}">+</button>
              </div>
            </div>
          `;
        })
        .join('');
    }

    const subtotal = basket.reduce((sum, entry) => {
      const prod = PRODUCTS.find((p) => p.id === entry.id);
      return sum + (prod ? prod.price * entry.qty : 0);
    }, 0);

    if (subtotalEl) subtotalEl.textContent = formatRwf(subtotal);
    if (deliveryEl) deliveryEl.textContent = 'Arranged with store';
    if (totalEl) totalEl.textContent = formatRwf(subtotal);
  }

  itemsHost.addEventListener('click', (event) => {
    const btn = event.target.closest('[data-step]');
    if (!btn) return;
    const delta = Number(btn.dataset.step);
    const id = btn.dataset.id;
    const prod = PRODUCTS.find((p) => p.id === id);
    const basket = getBasket();
    const item = basket.find((b) => b.id === id);
    if (!item || !prod) return;

    item.qty += delta;
    const updated = item.qty <= 0 ? basket.filter((b) => b.id !== id) : basket;
    if (item.qty > prod.stock) item.qty = prod.stock;
    saveBasket(updated);
    renderBasket();
  });

  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    const basket = getBasket();
    if (basket.length === 0) {
      setFieldError(notice, 'Add at least one item from the Market catalog before checking out.');
      return;
    }

    const customerInput = document.querySelector('#chk-name');
    const phoneInput = document.querySelector('#chk-phone');
    const customer = customerInput.value.trim();
    const phone = phoneInput.value.trim();
    const address = document.querySelector('#chk-address').value.trim();
    if (!customer) {
      setFieldError(notice, 'Please enter your full name.', customerInput);
      return;
    }
    if (!phone) {
      setFieldError(notice, 'Please enter your phone number.', phoneInput);
      return;
    }

    const method = document.querySelector('#chk-payment')?.value || 'mobile_money';
    const submit = form.querySelector('[type="submit"]');
    if (submit) submit.disabled = true;
    try {
      const order = await window.IwacuApi.post('/orders/', {
        customer_name: customer,
        customer_phone: phone,
        delivery_address: address,
        payment_method: method,
        items: basket.map((item) => ({ product_id: item.id, quantity: item.qty })),
      });
      saveBasket([]);
      form.reset();
      renderBasket();
      if (notice) {
        notice.dataset.state = 'success';
        notice.textContent = `Order ${order.reference} received. Payment is pending confirmation; each business will handle its own fulfillment.`;
      }
    } catch (error) {
      setFieldError(notice, error.message);
    } finally {
      if (submit) submit.disabled = false;
    }
  });

  renderBasket();
}

async function startMarketPages() {
  try {
    const [businessData, productData] = await Promise.all([
      window.IwacuApi.get('/businesses/'),
      window.IwacuApi.get('/products/'),
    ]);
    BUSINESSES = (businessData.results || []).map((business) => ({
      ...business,
      mark: (business.name || 'IW')
        .split(/\s+/)
        .filter(Boolean)
        .map((part) => part[0])
        .join('')
        .slice(0, 2)
        .toUpperCase() || 'IW',
    }));
    PRODUCTS = (productData.results || []).map((product) => ({
      ...product,
      price: Number(product.price),
      stock: Number(product.stock),
    }));
    const validIds = new Set(PRODUCTS.map((product) => product.id));
    saveBasket(getBasket().filter((item) => validIds.has(item.id) && Number(item.qty) > 0));
  } catch (error) {
    catalogError = error.message;
  }
  updateBasketBadges();
  initCatalogPage();
  initBusinessPage();
  initProductPage();
  initRequestPage();
  initCheckoutPage();
  syncSessionHeader();
}

startMarketPages();
