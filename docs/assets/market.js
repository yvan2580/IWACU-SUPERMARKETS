let LISTINGS = [];
let PRODUCTS = [];
let CATEGORIES = [];
let CURRENT_CART = null;
let CURRENT_USER = null;
let catalogError = null;
let checkoutIdempotencyKey = '';

function escapeHtml(value) {
  return String(value ?? '').replace(/[&<>"']/g, (ch) => ({
    '&': '&amp;',
    '<': '&lt;',
    '>': '&gt;',
    '"': '&quot;',
    "'": '&#39;',
  }[ch]));
}

function toCents(decimalValue) {
  const str = String(decimalValue ?? '0').trim();
  if (!str) return 0;
  const neg = str.startsWith('-');
  const abs = neg ? str.slice(1) : str;
  const [wholePart = '0', fracPart = ''] = abs.split('.');
  const cents = (parseInt(wholePart.replace(/\D/g, '') || '0', 10) * 100)
    + parseInt((fracPart + '00').slice(0, 2).replace(/\D/g, '0'), 10);
  return neg ? -cents : cents;
}

function formatMoney(decimalValue, currency = 'RWF') {
  const cents = toCents(decimalValue);
  const absCents = Math.abs(cents);
  const whole = Math.floor(absCents / 100);
  const rem = absCents % 100;
  const prefix = cents < 0 ? '-' : '';
  const wholeFormatted = whole.toLocaleString('en-US');
  return rem === 0
    ? `${prefix}${currency} ${wholeFormatted}`
    : `${prefix}${currency} ${wholeFormatted}.${String(rem).padStart(2, '0')}`;
}

function formatQty(qty) {
  const num = Number(qty);
  if (!Number.isFinite(num)) return String(qty ?? '1');
  return Number.isInteger(num) ? String(num) : String(parseFloat(num.toFixed(3)));
}

function categoryIconSvg() {
  return `<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" focusable="false"><path d="M21 8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16Z"/><path d="m3.3 7 8.7 5 8.7-5"/><path d="M12 22V12"/></svg>`;
}

function listingStatusBadge(listing) {
  if (!listing?.is_active || !listing?.online_available) {
    return { label: 'Unavailable online', cls: 'stock-out' };
  }
  return { label: 'Available online', cls: 'stock-in' };
}

function enrichListing(listing) {
  if (!listing) return null;
  const product = PRODUCTS.find((p) => p.name === listing.product_name);
  const variant = product?.variants?.find((v) => v.variant_name === listing.variant_name) || product?.variants?.[0];
  return {
    ...listing,
    category_name: product?.category_name || 'Marketplace',
    brand_name: product?.brand_name || '',
    description: product?.description || `${listing.supermarket_name} · ${listing.branch_name}`,
    unit_label: variant?.unit_abbreviation || listing.variant_name || 'unit',
  };
}

function totalCartCount(cart) {
  if (!cart?.items?.length) return 0;
  return cart.items.reduce((sum, item) => sum + Math.max(0, Math.round(Number(item.quantity) || 0)), 0);
}

function updateBasketBadges() {
  const count = totalCartCount(CURRENT_CART);
  document.querySelectorAll('[data-basket-count]').forEach((el) => {
    const nextText = String(count);
    const changed = el.textContent !== nextText;
    el.textContent = nextText;
    if (changed) {
      el.classList.remove('is-updated');
      void el.offsetWidth;
      el.classList.add('is-updated');
    }
  });
}

function newIdempotencyKey() {
  if (window.crypto?.randomUUID) return window.crypto.randomUUID();
  return `iw-${Date.now()}-${Math.random().toString(16).slice(2)}`;
}

function authRedirectUrl() {
  const target = `${window.location.pathname.split('/').pop() || 'market.html'}${window.location.search}`;
  return `auth.html?next=${encodeURIComponent(target)}`;
}

async function addListingToCart(listingId, quantity = '1') {
  if (!window.IwacuApi.getToken()) {
    window.location.href = authRedirectUrl();
    return null;
  }
  const cart = await window.IwacuApi.post('/cart/', {
    listing: listingId,
    quantity: String(quantity),
  });
  CURRENT_CART = cart;
  checkoutIdempotencyKey = '';
  updateBasketBadges();
  return cart;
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

/* Sticky header scroll elevation */
const marketHeader = document.querySelector('.site-header');
if (marketHeader) {
  const syncMarketHeader = () => {
    marketHeader.classList.toggle('is-scrolled', window.scrollY > 12);
  };
  syncMarketHeader();
  window.addEventListener('scroll', syncMarketHeader, { passive: true });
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

function syncSessionHeader() {
  const authLinks = document.querySelectorAll('a[href="auth.html"]');
  if (!window.IwacuApi.getToken() || !authLinks.length) return;
  authLinks.forEach((link) => {
    if (link.closest('.header-actions, .mobile-nav-actions')) link.remove();
  });
}

function findCartItem(listingId) {
  return (CURRENT_CART?.items || []).find((entry) => entry.listing === listingId) || null;
}

function renderListingCard(item) {
  const badge = listingStatusBadge(item);
  const idParam = encodeURIComponent(item.id);
  const branchParam = encodeURIComponent(item.branch);
  const branchLabel = [item.supermarket_name, item.branch_name].filter(Boolean).join(' · ');
  const variantLine = [item.variant_name, item.brand_name].filter(Boolean).join(' · ') || item.category_name;
  const cartEntry = findCartItem(item.id);
  const qtyNum = cartEntry ? Math.max(0, Number(cartEntry.quantity) || 0) : 0;

  let actionControl = '';
  if (item.is_active && item.online_available) {
    if (cartEntry && qtyNum > 0) {
      actionControl = `<div class="stepper stepper-sm" role="group" aria-label="Cart quantity for ${escapeHtml(item.product_name)}">
        <button type="button" data-card-item-id="${escapeHtml(cartEntry.id)}" data-card-next-qty="${escapeHtml(formatQty(qtyNum - 1))}" aria-label="Decrease ${escapeHtml(item.product_name)}">−</button>
        <span>${escapeHtml(formatQty(qtyNum))}</span>
        <button type="button" data-card-item-id="${escapeHtml(cartEntry.id)}" data-card-next-qty="${escapeHtml(formatQty(qtyNum + 1))}" aria-label="Increase ${escapeHtml(item.product_name)}">+</button>
      </div>`;
    } else {
      actionControl = `<button class="btn btn-primary btn-sm" type="button" data-add="${escapeHtml(item.id)}">Add</button>`;
    }
  }

  return `<article class="product-card">
    <div class="product-top">
      <div class="product-thumb" aria-hidden="true">${categoryIconSvg()}</div>
      <span class="stock-badge ${badge.cls}">${escapeHtml(badge.label)}</span>
    </div>
    <div>
      <div class="product-cat">${escapeHtml(item.category_name)}</div>
      <h2 class="product-title"><a href="product.html?id=${idParam}">${escapeHtml(item.product_name)}</a></h2>
      <p class="product-spec">${escapeHtml(variantLine)}</p>
      <p class="product-spec" style="margin-top:4px;"><a href="store.html?branch=${branchParam}" style="color:var(--primary);font-weight:600;">${escapeHtml(branchLabel)}</a></p>
    </div>
    <div class="product-footer">
      <div class="price-block"><strong>${escapeHtml(formatMoney(item.selling_price, item.currency))}</strong></div>
      <div class="product-actions">
        <a class="btn btn-outline btn-sm" href="product.html?id=${idParam}">View offer</a>
        ${actionControl}
      </div>
    </div>
  </article>`;
}

function wireQuickAdd(container, noticeEl, onCartChange) {
  container.addEventListener('click', async (event) => {
    const addButton = event.target.closest('[data-add]');
    const stepButton = event.target.closest('[data-card-item-id]');
    if (!addButton && !stepButton) return;

    if (stepButton) {
      const itemId = stepButton.dataset.cardItemId;
      const nextQty = Number(stepButton.dataset.cardNextQty);
      stepButton.disabled = true;
      try {
        if (nextQty <= 0) {
          CURRENT_CART = await window.IwacuApi.del(`/cart/items/${encodeURIComponent(itemId)}/`);
        } else {
          CURRENT_CART = await window.IwacuApi.patch(`/cart/items/${encodeURIComponent(itemId)}/`, {
            quantity: formatQty(nextQty),
          });
        }
        checkoutIdempotencyKey = '';
        updateBasketBadges();
        if (noticeEl) {
          noticeEl.dataset.state = 'success';
          noticeEl.textContent = nextQty <= 0 ? 'Removed from your cart.' : 'Cart updated.';
        }
        onCartChange?.();
      } catch (error) {
        if (noticeEl) {
          delete noticeEl.dataset.state;
          noticeEl.textContent = error.message;
        }
        stepButton.disabled = false;
      }
      return;
    }

    const original = addButton.textContent;
    addButton.disabled = true;
    addButton.textContent = 'Adding…';
    try {
      const cart = await addListingToCart(addButton.dataset.add, '1');
      if (!cart) return;
      if (noticeEl) {
        noticeEl.dataset.state = 'success';
        noticeEl.textContent = 'Added to your cart.';
      }
      onCartChange?.();
    } catch (error) {
      addButton.textContent = original;
      addButton.disabled = false;
      if (noticeEl) {
        delete noticeEl.dataset.state;
        noticeEl.textContent = error.message;
      }
    }
  });
}

/* Page 1: Marketplace Branch Listings Directory */
function initCatalogPage() {
  const grid = document.querySelector('#product-grid');
  if (!grid) return;

  const searchInput = document.querySelector('#search-input');
  const categoryBar = document.querySelector('#category-pills');
  const branchSelect = document.querySelector('#branch-filter');
  const priceMinInput = document.querySelector('#price-min');
  const priceMaxInput = document.querySelector('#price-max');
  const availabilitySelect = document.querySelector('#availability-filter');
  const sortSelect = document.querySelector('#sort-filter');
  const visitBranchLink = document.querySelector('#visit-branch-link');
  const countLabel = document.querySelector('#directory-count');
  const stripCount = document.querySelector('[data-business-count]');
  const catalogNotice = document.querySelector('#catalog-notice');

  const enriched = LISTINGS.map(enrichListing);
  const branchesMap = new Map();
  for (const item of enriched) {
    if (item.branch && !branchesMap.has(item.branch)) {
      branchesMap.set(item.branch, [item.supermarket_name, item.branch_name].filter(Boolean).join(' · ') || 'Branch');
    }
  }
  const branchCount = branchesMap.size;

  if (stripCount) {
    stripCount.textContent = catalogError
      ? 'Directory offline'
      : `${branchCount} active ${branchCount === 1 ? 'branch' : 'branches'}`;
  }

  let activeBranch = 'All';
  if (branchSelect) {
    const branchOptions = [...branchesMap.entries()]
      .sort((a, b) => a[1].localeCompare(b[1]))
      .map(([id, label]) => `<option value="${escapeHtml(id)}">${escapeHtml(label)}</option>`)
      .join('');
    branchSelect.innerHTML = `<option value="All">All branches (${branchCount})</option>${branchOptions}`;
    branchSelect.addEventListener('change', () => {
      activeBranch = branchSelect.value || 'All';
      if (visitBranchLink) {
        const showVisit = activeBranch !== 'All';
        visitBranchLink.hidden = !showVisit;
        if (showVisit) visitBranchLink.href = `store.html?branch=${encodeURIComponent(activeBranch)}`;
      }
      render();
    });
  }

  let activeCategory = 'All';
  const catNames = CATEGORIES.length
    ? CATEGORIES.map((c) => c.name)
    : [...new Set(enriched.map((item) => item.category_name).filter(Boolean))];
  const categories = ['All', ...new Set(catNames)];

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

  const initialQuery = new URLSearchParams(window.location.search).get('q');
  if (initialQuery && searchInput) searchInput.value = initialQuery;

  function render() {
    const query = (searchInput?.value ?? '').trim().toLowerCase();
    const minPrice = Number(priceMinInput?.value);
    const maxPrice = Number(priceMaxInput?.value);
    let list = enriched.filter((item) => {
      if (activeBranch !== 'All' && item.branch !== activeBranch) return false;
      if (activeCategory !== 'All' && item.category_name !== activeCategory) return false;
      const price = Number(item.selling_price);
      if (priceMinInput?.value && Number.isFinite(minPrice) && price < minPrice) return false;
      if (priceMaxInput?.value && Number.isFinite(maxPrice) && price > maxPrice) return false;
      const online = Boolean(item.is_active && item.online_available);
      if (availabilitySelect?.value === 'available' && !online) return false;
      if (availabilitySelect?.value === 'ask' && online) return false;
      if (query) {
        const hay = `${item.product_name} ${item.variant_name} ${item.supermarket_name} ${item.branch_name} ${item.category_name} ${item.brand_name}`.toLowerCase();
        if (!hay.includes(query)) return false;
      }
      return true;
    });

    switch (sortSelect?.value) {
      case 'price-asc':
        list = [...list].sort((a, b) => Number(a.selling_price) - Number(b.selling_price));
        break;
      case 'price-desc':
        list = [...list].sort((a, b) => Number(b.selling_price) - Number(a.selling_price));
        break;
      case 'name-asc':
        list = [...list].sort((a, b) => String(a.product_name || '').localeCompare(String(b.product_name || '')));
        break;
    }

    if (countLabel) {
      countLabel.textContent = `${list.length} matching ${list.length === 1 ? 'listing' : 'listings'}`;
    }

    if (list.length === 0) {
      grid.innerHTML = `
        <div class="empty-state" style="grid-column: 1 / -1;">
          <p>${escapeHtml(catalogError || (enriched.length ? 'No branch listings match that search yet.' : 'No branch listings are published yet.'))}</p>
        </div>
      `;
      if (countLabel && catalogError) countLabel.textContent = 'Directory unavailable';
      return;
    }

    grid.innerHTML = list.map(renderListingCard).join('');
  }

  searchInput?.addEventListener('input', render);
  priceMinInput?.addEventListener('input', render);
  priceMaxInput?.addEventListener('input', render);
  availabilitySelect?.addEventListener('change', render);
  sortSelect?.addEventListener('change', render);
  wireQuickAdd(grid, catalogNotice, render);
  render();
}

/* Branch Storefront Page */
async function initBusinessPage() {
  const host = document.querySelector('#business-host');
  const productsHost = document.querySelector('#business-products');
  if (!host || !productsHost) return;

  const params = new URLSearchParams(window.location.search);
  const branchId = params.get('branch') || params.get('id') || LISTINGS[0]?.branch;

  if (!branchId) {
    host.innerHTML = `<div class="empty-state"><p>${escapeHtml(catalogError || 'No branch storefront selected yet.')}</p><a class="btn btn-primary" href="market.html">Browse branch listings</a></div>`;
    return;
  }

  let branchListings = LISTINGS.filter((item) => item.branch === branchId);
  if (!branchListings.length) {
    try {
      branchListings = await window.IwacuApi.fetchAll(`/listings/?branch=${encodeURIComponent(branchId)}`);
    } catch (error) {
      catalogError = error.message;
    }
  }

  const enriched = branchListings.map(enrichListing);
  if (!enriched.length) {
    host.innerHTML = `<div class="empty-state"><p>${escapeHtml(catalogError || 'This branch currently has no active online listings.')}</p><a class="btn btn-primary" href="market.html">Browse branch listings</a></div>`;
    return;
  }

  const sample = enriched[0];
  const mark = (sample.supermarket_name || 'IW')
    .split(/\s+/)
    .filter(Boolean)
    .map((p) => p[0])
    .join('')
    .slice(0, 2)
    .toUpperCase() || 'IW';

  document.title = `${sample.supermarket_name} · ${sample.branch_name} · Iwacu`;
  host.innerHTML = `<div class="business-profile">
    <div class="business-mark" aria-hidden="true">${escapeHtml(mark)}</div>
    <div>
      <span class="product-cat">${escapeHtml(sample.branch_name)}</span>
      <h1>${escapeHtml(sample.supermarket_name)}</h1>
      <p>${enriched.length} active online ${enriched.length === 1 ? 'listing' : 'listings'} available from this branch.</p>
    </div>
  </div>`;

  function renderStoreProducts() {
    productsHost.innerHTML = enriched.map(renderListingCard).join('');
  }
  renderStoreProducts();
  wireQuickAdd(productsHost, document.querySelector('#store-notice'), renderStoreProducts);
}

/* Listing Detail Page */
async function initProductPage() {
  const host = document.querySelector('#product-detail-host');
  if (!host) return;

  const requestedId = new URLSearchParams(window.location.search).get('id');
  let raw = requestedId ? LISTINGS.find((l) => l.id === requestedId) : LISTINGS[0];
  if (!raw && requestedId) {
    try {
      raw = await window.IwacuApi.get(`/listings/${encodeURIComponent(requestedId)}/`);
    } catch (error) {
      catalogError = error.message;
    }
  }

  const listing = enrichListing(raw);
  if (!listing) {
    host.innerHTML = `<div class="empty-state"><p>${escapeHtml(catalogError || 'This branch listing is not available.')}</p><a class="btn btn-primary" href="market.html">Browse listings</a></div>`;
    return;
  }

  const badge = listingStatusBadge(listing);
  document.title = `${listing.product_name} · Iwacu`;
  const crumb = document.querySelector('#breadcrumb-name');
  if (crumb) crumb.textContent = listing.product_name;

  let qty = 1;
  const isAvailable = listing.is_active && listing.online_available;
  const signedIn = Boolean(window.IwacuApi.getToken());

  host.innerHTML = `
    <div class="detail-visual">
      <div class="detail-icon-lg" aria-hidden="true">${categoryIconSvg()}</div>
      <div class="spec-grid">
        <div class="spec-box"><span>Category</span><strong>${escapeHtml(listing.category_name)}</strong></div>
        <div class="spec-box"><span>Branch</span><strong><a href="store.html?branch=${encodeURIComponent(listing.branch)}">${escapeHtml(listing.supermarket_name)} · ${escapeHtml(listing.branch_name)}</a></strong></div>
        <div class="spec-box"><span>Variant</span><strong>${escapeHtml(listing.variant_name || listing.unit_label)}</strong></div>
        <div class="spec-box"><span>Brand</span><strong>${escapeHtml(listing.brand_name || 'Local store listing')}</strong></div>
      </div>
    </div>

    <div class="panel-card detail-info">
      <span class="stock-badge ${badge.cls}">${escapeHtml(badge.label)}</span>
      <h1>${escapeHtml(listing.product_name)}</h1>
      <p style="color: var(--text-secondary); margin: 0;">${escapeHtml(listing.description)}</p>
      <div class="detail-price">${escapeHtml(formatMoney(listing.selling_price, listing.currency))} <span>/ ${escapeHtml(listing.variant_name || listing.unit_label)}</span></div>
      ${
        isAvailable
          ? `
        <div class="qty-row">
          <div class="stepper" aria-label="Quantity">
            <button type="button" id="qty-minus" aria-label="Decrease quantity">−</button>
            <span id="qty-value">1</span>
            <button type="button" id="qty-plus" aria-label="Increase quantity">+</button>
          </div>
          ${
            signedIn
              ? `<button class="btn btn-primary" type="button" id="detail-add">Add to cart</button>`
              : `<a class="btn btn-primary" href="${escapeHtml(authRedirectUrl())}">Sign in to add to cart</a>`
          }
          <a class="btn btn-outline" href="checkout.html">View cart</a>
        </div>
        <div class="notice" id="detail-notice" role="alert" aria-live="polite"></div>
      `
          : `
        <div class="qty-row">
          <a class="btn btn-outline" href="market.html">Back to listings</a>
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
    qty = Math.min(99, qty + 1);
    if (qtyVal) qtyVal.textContent = String(qty);
  });
  document.querySelector('#detail-add')?.addEventListener('click', async (event) => {
    const btn = event.currentTarget;
    const notice = document.querySelector('#detail-notice');
    btn.disabled = true;
    btn.textContent = 'Adding…';
    try {
      await addListingToCart(listing.id, String(qty));
      if (notice) {
        notice.dataset.state = 'success';
        notice.textContent = `Added ${qty} × ${listing.product_name} to your cart.`;
      }
    } catch (error) {
      if (notice) {
        delete notice.dataset.state;
        notice.textContent = error.message;
      }
    } finally {
      btn.disabled = false;
      btn.textContent = 'Add to cart';
    }
  });

  const relatedGrid = document.querySelector('#related-grid');
  if (relatedGrid) {
    const related = LISTINGS.map(enrichListing)
      .filter((item) => item.id !== listing.id && item.category_name === listing.category_name)
      .slice(0, 3);
    relatedGrid.innerHTML = related.map(renderListingCard).join('');
    wireQuickAdd(relatedGrid, document.querySelector('#detail-notice'));
  }
}

/* Orders & Saved Addresses Page (request.html) */
async function initOrdersAndAddressesPage() {
  const form = document.querySelector('#address-form');
  const addressesEl = document.querySelector('#address-list');
  const ordersEl = document.querySelector('#orders-list');
  const activeOrdersEl = document.querySelector('#active-orders-list');
  if (!form || !addressesEl || !ordersEl) return;

  const profileNameEl = document.querySelector('#profile-name');
  const profileEmailEl = document.querySelector('#profile-email');
  const profileAvatarEl = document.querySelector('#profile-avatar');
  if (CURRENT_USER) {
    const displayName = [CURRENT_USER.first_name, CURRENT_USER.last_name].filter(Boolean).join(' ').trim();
    const name = displayName || CURRENT_USER.email || 'Iwacu customer';
    if (profileNameEl) profileNameEl.textContent = name;
    if (profileEmailEl) profileEmailEl.textContent = CURRENT_USER.email || 'Your Iwacu customer account';
    if (profileAvatarEl) profileAvatarEl.textContent = name.split(/\s+/).map(part => part[0]).join('').slice(0, 2).toUpperCase();
  }

  clearFieldErrorOnInput(form);

  function setAddressField(id, value) {
    const field = document.querySelector(`#${id}`);
    if (field && value && !field.value.trim()) field.value = value;
  }

  async function initAddressAutocomplete() {
    const key = window.IWACU_GOOGLE_MAPS_API_KEY;
    const host = document.querySelector('#address-place-search');
    const wrapper = document.querySelector('#address-place-field');
    if (!key || !host || !wrapper) return;
    wrapper.hidden = false;
    try {
      await new Promise((resolve, reject) => {
        if (window.google?.maps?.importLibrary) return resolve();
        window.__iwacuMapsReady = resolve;
        window.__iwacuMapsFailed = reject;
        const script = document.createElement('script');
        script.src = `https://maps.googleapis.com/maps/api/js?key=${encodeURIComponent(key)}&v=weekly&loading=async&callback=__iwacuMapsReady`;
        script.async = true;
        script.onerror = () => reject(new Error('Google Maps could not load. Enter your address manually.'));
        document.head.append(script);
      });
      const { PlaceAutocompleteElement } = await google.maps.importLibrary('places');
      const autocomplete = new PlaceAutocompleteElement({ includedRegionCodes: ['rw'] });
      autocomplete.setAttribute('aria-label', 'Search an address in Rwanda');
      host.replaceChildren(autocomplete);
      autocomplete.addEventListener('gmp-select', async ({ placePrediction }) => {
        const place = placePrediction.toPlace();
        await place.fetchFields({ fields: ['formattedAddress', 'addressComponents'] });
        const components = place.addressComponents || [];
        const component = (type) => components.find((item) => item.types.includes(type))?.longText || '';
        const streetNumber = component('street_number');
        const route = component('route');
        const premise = component('premise') || component('subpremise');
        const street = [streetNumber, route, premise].filter(Boolean).join(' ');
        setAddressField('addr-street', street || place.formattedAddress || '');
        setAddressField('addr-sector', component('sublocality_level_1') || component('sublocality') || component('neighborhood'));
        setAddressField('addr-district', component('administrative_area_level_2') || component('locality'));
      });
    } catch (error) {
      wrapper.hidden = true;
      console.warn(error.message || 'Address suggestions are unavailable.');
    }
  }

  if (!window.IwacuApi.getToken()) {
    const signInHtml = `<div class="empty-state"><p>Sign in to view your orders and manage delivery addresses.</p><a class="btn btn-primary" href="${escapeHtml(authRedirectUrl())}">Sign in</a></div>`;
    ordersEl.innerHTML = signInHtml;
    addressesEl.innerHTML = signInHtml;
    if (activeOrdersEl) activeOrdersEl.innerHTML = signInHtml;
    if (profileNameEl) profileNameEl.textContent = 'Sign in to your profile';
    if (profileEmailEl) profileEmailEl.textContent = 'Your account details, orders, and saved addresses will appear here.';
    if (profileAvatarEl) profileAvatarEl.textContent = 'IW';
    form.querySelectorAll('input, select, textarea, button').forEach((el) => {
      el.disabled = true;
    });
    return;
  }

  async function loadOrders() {
    try {
      const orders = await window.IwacuApi.fetchAll('/orders/');
      if (!orders.length) {
        if (activeOrdersEl) activeOrdersEl.innerHTML = `<div class="profile-empty"><span>Nothing on the way</span><p>Your active branch orders will appear here.</p></div>`;
        ordersEl.innerHTML = `<div class="empty-state"><p>No past orders yet.</p><a class="btn btn-outline" href="market.html">Browse listings</a></div>`;
        return;
      }
      const activeStatuses = new Set(['pending', 'confirmed', 'accepted', 'processing', 'preparing', 'in_transit', 'en_route', 'ready', 'out_for_delivery']);
      const isActive = order => activeStatuses.has(String(order.status || '').toLowerCase().replace(/[ -]+/g, '_'));
      const renderOrder = (order) => {
          const itemSummary = (order.items || [])
            .map((i) => `${formatQty(i.quantity)} × ${i.product_name_snapshot}`)
            .join(', ');
          return `<div class="queue-card">
            <div>
              <strong>${escapeHtml(order.order_number)} · ${escapeHtml(order.supermarket_name)}</strong>
              <small>${escapeHtml(order.branch_name)} · ${escapeHtml(formatMoney(order.total_amount, order.currency))}</small>
              ${itemSummary ? `<small>${escapeHtml(itemSummary)}</small>` : ''}
            </div>
            <span class="stock-badge ${isActive(order) ? 'stock-in' : 'stock-out'}">${escapeHtml(String(order.status || 'Unknown').replace(/_/g, ' '))}</span>
          </div>`;
        };
      const activeOrders = orders.filter(isActive);
      const pastOrders = orders.filter(order => !isActive(order));
      if (activeOrdersEl) activeOrdersEl.innerHTML = activeOrders.length ? activeOrders.map(renderOrder).join('') : `<div class="profile-empty"><span>Nothing on the way</span><p>When a branch accepts an order, it will show here.</p></div>`;
      ordersEl.innerHTML = pastOrders.length ? pastOrders.map(renderOrder).join('') : `<div class="profile-empty"><span>No past orders yet</span><p>Completed orders will be saved here.</p></div>`;
    } catch (error) {
      ordersEl.innerHTML = `<div class="empty-state"><p>${escapeHtml(error.message)}</p></div>`;
    }
  }

  async function loadAddresses() {
    try {
      const addresses = await window.IwacuApi.fetchAll('/addresses/');
      if (!addresses.length) {
        addressesEl.innerHTML = `<div class="empty-state"><p>No saved addresses yet.</p></div>`;
        return;
      }
      addressesEl.innerHTML = addresses
        .map((addr) => {
          const loc = [addr.street_address, addr.sector, addr.district, addr.province].filter(Boolean).join(', ');
          const meta = [addr.recipient_name, addr.phone_number, loc].filter(Boolean).join(' · ');
          const title = addr.label || addr.address_type;
          return `<div class="queue-card address-card">
            <div>
              <div class="address-card-head">
                <strong>${escapeHtml(title)}</strong>${addr.is_default ? '<span class="address-default-tag">Default</span>' : ''}
              </div>
              ${meta ? `<small>${escapeHtml(meta)}</small>` : ''}
            </div>
            <button class="btn btn-outline btn-compact" type="button" data-delete-address="${escapeHtml(addr.id)}">Remove</button>
          </div>`;
        })
        .join('');
    } catch (error) {
      addressesEl.innerHTML = `<div class="empty-state"><p>${escapeHtml(error.message)}</p></div>`;
    }
  }

  addressesEl.addEventListener('click', async (event) => {
    const btn = event.target.closest('[data-delete-address]');
    if (!btn) return;
    btn.disabled = true;
    try {
      await window.IwacuApi.del(`/addresses/${encodeURIComponent(btn.dataset.deleteAddress)}/`);
      await loadAddresses();
    } catch (error) {
      const notice = document.querySelector('#address-notice');
      if (notice) setFieldError(notice, error.message);
      btn.disabled = false;
    }
  });

  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    const notice = document.querySelector('#address-notice');
    const recipientInput = document.querySelector('#addr-recipient');
    const phoneInput = document.querySelector('#addr-phone');
    const recipient = recipientInput.value.trim();
    const phone = phoneInput.value.trim();

    if (!recipient) {
      setFieldError(notice, 'Enter a recipient name.', recipientInput);
      return;
    }
    if (!phone) {
      setFieldError(notice, 'Enter a phone number.', phoneInput);
      return;
    }

    const submit = form.querySelector('[type="submit"]');
    if (submit) {
      submit.disabled = true;
      submit.textContent = 'Saving…';
    }
    try {
      await window.IwacuApi.post('/addresses/', {
        label: document.querySelector('#addr-label')?.value.trim() || 'Home',
        recipient_name: recipient,
        phone_number: phone,
        address_type: document.querySelector('#addr-type')?.value || 'delivery',
        country: 'Rwanda',
        district: document.querySelector('#addr-district')?.value.trim() || '',
        sector: document.querySelector('#addr-sector')?.value.trim() || '',
        street_address: document.querySelector('#addr-street')?.value.trim() || '',
        delivery_instructions: document.querySelector('#addr-notes')?.value.trim() || '',
        is_default: Boolean(document.querySelector('#addr-default')?.checked),
      });
      form.reset();
      if (notice) {
        notice.dataset.state = 'success';
        notice.textContent = 'Address saved.';
      }
      await loadAddresses();
    } catch (error) {
      setFieldError(notice, error.message);
    } finally {
      if (submit) {
        submit.disabled = false;
        submit.textContent = 'Save address';
      }
    }
  });

  await Promise.all([loadOrders(), loadAddresses()]);
  initAddressAutocomplete();
}

/* Server-Side Cart & Combined Multi-Branch Checkout */
async function initCheckoutPage() {
  const itemsHost = document.querySelector('#basket-items');
  const form = document.querySelector('#checkout-form');
  if (!itemsHost || !form) return;

  clearFieldErrorOnInput(form);

  const subtotalEl = document.querySelector('#sum-subtotal');
  const deliveryEl = document.querySelector('#sum-delivery');
  const totalEl = document.querySelector('#sum-total');
  const notice = document.querySelector('#checkout-notice');
  const ordersWrap = document.querySelector('#checkout-orders');
  const addressHintEl = document.querySelector('#saved-address-hint');

  if (!window.IwacuApi.getToken()) {
    itemsHost.innerHTML = `<div class="empty-state"><p>Sign in to view your shopping cart and check out.</p><a class="btn btn-primary" href="${escapeHtml(authRedirectUrl())}">Sign in</a></div>`;
    form.querySelectorAll('input, textarea, button').forEach((el) => {
      el.disabled = true;
    });
    return;
  }

  const listingCache = new Map(LISTINGS.map((l) => [l.id, l]));

  async function resolveListing(listingId) {
    if (listingCache.has(listingId)) return listingCache.get(listingId);
    try {
      const fetched = await window.IwacuApi.get(`/listings/${encodeURIComponent(listingId)}/`);
      listingCache.set(listingId, fetched);
      return fetched;
    } catch {
      return null;
    }
  }

  async function loadDefaultAddressHint() {
    if (!addressHintEl) return;
    try {
      const addresses = await window.IwacuApi.fetchAll('/addresses/');
      const def = addresses.find((a) => a.is_default) || addresses[0];
      if (def) {
        const parts = [def.label, def.recipient_name, def.district, def.street_address].filter(Boolean).join(' · ');
        addressHintEl.textContent = `Default address on file: ${parts}.`;
      } else {
        addressHintEl.innerHTML = `No saved address yet. <a href="request.html" style="color:var(--primary);font-weight:600;">Add an address</a>`;
      }
    } catch {
      /* ignore */
    }
  }

  async function renderBasket() {
    const items = CURRENT_CART?.items || [];
    if (!items.length) {
      itemsHost.innerHTML = `
        <div class="empty-state">
          <p>Your cart is currently empty.</p>
          <a class="btn btn-primary" href="market.html">Browse branch listings</a>
        </div>
      `;
      if (subtotalEl) subtotalEl.textContent = 'RWF 0';
      if (deliveryEl) deliveryEl.textContent = 'Calculated at confirmation';
      if (totalEl) totalEl.textContent = 'RWF 0';
      return;
    }

    const resolved = await Promise.all(
      items.map(async (entry) => ({
        entry,
        listing: await resolveListing(entry.listing),
      })),
    );

    const groups = new Map();
    let subtotalCents = 0;
    const currency = CURRENT_CART?.currency || 'RWF';

    for (const row of resolved) {
      const listing = row.listing;
      const groupKey = listing?.branch || 'unknown';
      if (!groups.has(groupKey)) {
        groups.set(groupKey, {
          supermarket: listing?.supermarket_name || 'Supermarket',
          branch: listing?.branch_name || 'Branch',
          rows: [],
        });
      }
      groups.get(groupKey).rows.push(row);
      if (listing) {
        const unitCents = toCents(listing.selling_price);
        const qty = Number(row.entry.quantity) || 0;
        subtotalCents += Math.round(unitCents * qty);
      }
    }

    const sections = [];
    for (const group of groups.values()) {
      const rowsHtml = group.rows
        .map(({ entry, listing }) => {
          const name = listing ? listing.product_name : `Listing ${entry.listing}`;
          const meta = listing
            ? `${listing.variant_name || 'Standard'} · ${formatMoney(listing.selling_price, listing.currency)}`
            : 'Branch listing';
          const qtyNum = Number(entry.quantity) || 1;
          return `
            <div class="basket-item">
              <div>
                <strong>${escapeHtml(name)}</strong>
                <small>${escapeHtml(meta)}</small>
              </div>
              <div style="display:flex;align-items:center;gap:8px;">
                <div class="stepper">
                  <button type="button" data-item-id="${escapeHtml(entry.id)}" data-next-qty="${escapeHtml(formatQty(qtyNum - 1))}" aria-label="Decrease ${escapeHtml(name)}">−</button>
                  <span>${escapeHtml(formatQty(qtyNum))}</span>
                  <button type="button" data-item-id="${escapeHtml(entry.id)}" data-next-qty="${escapeHtml(formatQty(qtyNum + 1))}" aria-label="Increase ${escapeHtml(name)}">+</button>
                </div>
                <button class="btn btn-outline btn-sm" type="button" data-remove-item="${escapeHtml(entry.id)}" aria-label="Remove ${escapeHtml(name)}">Remove</button>
              </div>
            </div>
          `;
        })
        .join('');

      sections.push(`
        <div style="padding-top:8px;">
          <div style="font:700 13px var(--display);color:var(--text-secondary);margin-bottom:4px;">${escapeHtml(group.supermarket)} · ${escapeHtml(group.branch)}</div>
          ${rowsHtml}
        </div>
      `);
    }

    itemsHost.innerHTML = sections.join('');
    const formattedTotal = formatMoney((subtotalCents / 100).toFixed(2), currency);
    if (subtotalEl) subtotalEl.textContent = formattedTotal;
    if (deliveryEl) deliveryEl.textContent = 'Pending branch review';
    if (totalEl) totalEl.textContent = formattedTotal;
  }

  itemsHost.addEventListener('click', async (event) => {
    const removeBtn = event.target.closest('[data-remove-item]');
    const stepBtn = event.target.closest('[data-item-id]');
    if (!removeBtn && !stepBtn) return;

    const btn = removeBtn || stepBtn;
    btn.disabled = true;
    try {
      if (removeBtn || Number(stepBtn.dataset.nextQty) <= 0) {
        const id = removeBtn ? removeBtn.dataset.removeItem : stepBtn.dataset.itemId;
        CURRENT_CART = await window.IwacuApi.del(`/cart/items/${encodeURIComponent(id)}/`);
      } else {
        CURRENT_CART = await window.IwacuApi.patch(
          `/cart/items/${encodeURIComponent(stepBtn.dataset.itemId)}/`,
          { quantity: String(stepBtn.dataset.nextQty) },
        );
      }
      checkoutIdempotencyKey = '';
      updateBasketBadges();
      await renderBasket();
    } catch (error) {
      setFieldError(notice, error.message);
      btn.disabled = false;
    }
  });

  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    if (!CURRENT_CART?.items?.length) {
      setFieldError(notice, 'Add at least one branch listing to your cart before checking out.');
      return;
    }

    if (!checkoutIdempotencyKey) {
      checkoutIdempotencyKey = newIdempotencyKey();
    }

    const customerNote = document.querySelector('#chk-note')?.value.trim() || '';
    const submit = form.querySelector('[type="submit"]');
    if (submit) {
      submit.disabled = true;
      submit.textContent = 'Submitting checkout…';
    }
    try {
      const checkout = await window.IwacuApi.post(
        '/checkout/',
        { customer_note: customerNote },
        { headers: { 'Idempotency-Key': checkoutIdempotencyKey } },
      );
      checkoutIdempotencyKey = '';
      CURRENT_CART = await window.IwacuApi.get('/cart/');
      updateBasketBadges();
      form.reset();
      await renderBasket();
      if (notice) {
        notice.dataset.state = 'success';
        notice.textContent = `Checkout ${checkout.checkout_number} created (${checkout.status.replace(/_/g, ' ')}). Total: ${formatMoney(checkout.total_amount, checkout.currency)}. Payment is not yet collected online.`;
      }
      if (ordersWrap && Array.isArray(checkout.orders)) {
        ordersWrap.hidden = false;
        ordersWrap.innerHTML = checkout.orders
          .map(
            (o) => `<div class="queue-card">
              <div>
                <strong>${escapeHtml(o.order_number)} · ${escapeHtml(o.supermarket_name)}</strong>
                <small>${escapeHtml(o.branch_name)} · ${escapeHtml(formatMoney(o.total_amount, o.currency))}</small>
              </div>
              <span class="stock-badge stock-in">${escapeHtml(o.status)}</span>
            </div>`,
          )
          .join('');
      }
    } catch (error) {
      setFieldError(notice, error.message);
    } finally {
      if (submit) {
        submit.disabled = false;
        submit.textContent = 'Create checkout';
      }
    }
  });

  await Promise.all([renderBasket(), loadDefaultAddressHint()]);
}

function initProfilePopover() {
  document.querySelectorAll('.profile-icon-link').forEach((trigger, index) => {
    const card = document.createElement('section');
    card.className = 'profile-popover';
    card.hidden = true;
    card.setAttribute('aria-label', 'Profile summary');
    card.innerHTML = `<div class="profile-popover-head"><span class="profile-popover-avatar">IW</span><div><strong>Iwacu profile</strong><small>Account summary</small></div><button type="button" class="profile-popover-close" aria-label="Close profile">×</button></div><div class="profile-popover-body"><p>Sign in to view account details, orders, and saved addresses.</p><a class="btn btn-primary btn-sm" href="${escapeHtml(authRedirectUrl())}">Sign in</a></div>`;
    card.id = `profile-popover-${index}`;
    trigger.setAttribute('aria-haspopup', 'dialog');
    trigger.setAttribute('aria-expanded', 'false');
    trigger.setAttribute('aria-controls', card.id);
    trigger.insertAdjacentElement('afterend', card);

    const close = () => { card.hidden = true; trigger.setAttribute('aria-expanded', 'false'); };
    trigger.addEventListener('click', async (event) => {
      event.preventDefault();
      const opening = card.hidden;
      document.querySelectorAll('.profile-popover').forEach(el => { el.hidden = true; });
      if (!opening) { trigger.setAttribute('aria-expanded', 'false'); return; }
      card.hidden = false;
      trigger.setAttribute('aria-expanded', 'true');
      const body = card.querySelector('.profile-popover-body');
      if (window.IwacuApi.getToken()) {
        body.innerHTML = '<p>Loading your account…</p>';
        try {
          const [me, orders, addresses] = await Promise.all([
            window.IwacuApi.get('/auth/me/'),
            window.IwacuApi.fetchAll('/orders/'),
            window.IwacuApi.fetchAll('/addresses/'),
          ]);
          const user = me?.user || {};
          const name = [user.first_name, user.last_name].filter(Boolean).join(' ').trim() || user.email || 'Iwacu customer';
          const activeStatuses = new Set(['pending','confirmed','accepted','processing','preparing','in_transit','en_route','ready','out_for_delivery']);
          const active = orders.filter(order => activeStatuses.has(String(order.status || '').toLowerCase().replace(/[ -]+/g,'_')));
          const addr = addresses.find(item => item.is_default) || addresses[0];
          const addressText = addr ? [addr.street_address, addr.sector, addr.district].filter(Boolean).join(', ') : 'No saved address';
          const recent = orders[0];
          card.querySelector('.profile-popover-avatar').textContent = name.split(/\s+/).map(part => part[0]).join('').slice(0,2).toUpperCase();
          card.querySelector('.profile-popover-head strong').textContent = name;
          card.querySelector('.profile-popover-head small').textContent = user.email || 'Customer account';
          body.innerHTML = `<div class="profile-popover-stat"><span>Orders on the way</span><strong>${active.length}</strong></div><div class="profile-popover-row"><span>Latest order</span><strong>${recent ? escapeHtml(recent.order_number || recent.status || 'Order') : 'No orders yet'}</strong></div><div class="profile-popover-row"><span>Saved address</span><strong>${escapeHtml(addressText)}</strong></div><a class="btn btn-primary btn-sm" href="request.html">Open profile</a><button type="button" class="btn btn-outline btn-sm profile-signout">Sign out</button>`;
        } catch (error) { body.innerHTML = `<p>${escapeHtml(error.message || 'Could not load your profile.')}</p><a class="btn btn-outline btn-sm" href="request.html">Open profile</a><button type="button" class="btn btn-outline btn-sm profile-signout">Sign out</button>`; }
      }
    });
    card.addEventListener('click', async (event) => {
      if (!event.target.closest('.profile-signout')) return;
      const button = card.querySelector('.profile-signout');
      if (button) button.disabled = true;
      try {
        await window.IwacuApi.post('/auth/logout/', {});
      } catch {
        /* clear the local session even if the mock or backend has expired */
      }
      window.IwacuApi.clearToken();
      window.location.assign('auth.html');
    });
    card.querySelector('.profile-popover-close').addEventListener('click', close);
    document.addEventListener('click', event => { if (!card.hidden && !card.contains(event.target) && !trigger.contains(event.target)) close(); });
    document.addEventListener('keydown', event => { if (event.key === 'Escape' && !card.hidden) { close(); trigger.focus(); } });
  });
}

async function startMarketPages() {
  const catalogTasks = [
    window.IwacuApi.fetchAll('/listings/'),
    window.IwacuApi.fetchAll('/products/'),
    window.IwacuApi.fetchAll('/categories/'),
  ];

  const [listingsRes, productsRes, categoriesRes] = await Promise.allSettled(catalogTasks);
  if (listingsRes.status === 'fulfilled') LISTINGS = listingsRes.value;
  else catalogError = listingsRes.reason?.message || 'Unable to load branch listings.';

  if (productsRes.status === 'fulfilled') PRODUCTS = productsRes.value;
  if (categoriesRes.status === 'fulfilled') CATEGORIES = categoriesRes.value;

  if (window.IwacuApi.getToken()) {
    const [meRes, cartRes] = await Promise.allSettled([
      window.IwacuApi.get('/auth/me/'),
      window.IwacuApi.get('/cart/'),
    ]);
    if (meRes.status === 'fulfilled') CURRENT_USER = meRes.value?.user || null;
    if (cartRes.status === 'fulfilled') CURRENT_CART = cartRes.value;
  }

  updateBasketBadges();
  syncSessionHeader();
  initProfilePopover();
  initCatalogPage();
  await initBusinessPage();
  await initProductPage();
  await initOrdersAndAddressesPage();
  await initCheckoutPage();
}

startMarketPages();
