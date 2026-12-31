(() => {
  const products = {
    basket: { name: 'Nyota woven basket', spec: 'Handwoven sisal · Medium', price: 18500, mark: 'NB' },
    lamp: { name: 'Imena ceramic lamp', spec: 'Glazed clay · Warm white', price: 42000, mark: 'IL' },
    table: { name: 'Akagera side table', spec: 'Solid eucalyptus · Natural finish', price: 76000, mark: 'AT' },
    linen: { name: 'Inzira cotton throw', spec: 'Woven cotton · 130 × 180 cm', price: 29500, mark: 'IC' },
  };
  const cart = new Map();
  const panel = document.querySelector('.demo-cart');
  const scrim = document.querySelector('.demo-cart-scrim');
  const lines = document.querySelector('.demo-cart-items');
  const empty = document.querySelector('.demo-cart-empty');
  const subtotal = document.querySelector('[data-demo-cart-subtotal]');
  const checkout = document.querySelector('.demo-checkout');
  const filterButtons = [...document.querySelectorAll('[data-demo-filter]')];
  const productCards = [...document.querySelectorAll('.demo-product-card')];
  const resultCount = document.querySelector('[data-demo-result-count]');
  const money = value => `RWF ${Math.round(value).toLocaleString('en-US')}`;
  const count = () => [...cart.values()].reduce((sum, item) => sum + item.quantity, 0);

  filterButtons.forEach(button => button.addEventListener('click', () => {
    const category = button.dataset.demoFilter;
    let visible = 0;
    filterButtons.forEach(option => {
      const selected = option === button;
      option.classList.toggle('is-active', selected);
      option.setAttribute('aria-pressed', String(selected));
    });
    productCards.forEach(card => {
      const show = category === 'all' || card.dataset.category === category;
      card.hidden = !show;
      if (show) visible += 1;
    });
    if (resultCount) resultCount.textContent = `Showing ${visible} of ${productCards.length}`;
  }));

  function render() {
    const items = [...cart.entries()];
    lines.innerHTML = items.map(([id, item]) => `<article class="demo-cart-item">
      <div class="demo-cart-thumb" aria-hidden="true">${item.mark}</div>
      <div><strong class="demo-cart-line-name">${item.name}</strong><small class="demo-cart-line-spec">${item.spec}</small><strong class="demo-cart-line-price">${money(item.price * item.quantity)}</strong>
        <div class="demo-quantity" aria-label="Quantity for ${item.name}"><button type="button" data-qty="${id}" data-delta="-1" aria-label="Decrease ${item.name}">−</button><span>${item.quantity}</span><button type="button" data-qty="${id}" data-delta="1" aria-label="Increase ${item.name}">+</button></div>
      </div><button class="demo-cart-remove" type="button" data-remove="${id}">Remove</button>
    </article>`).join('');
    const n = count();
    document.querySelectorAll('[data-demo-cart-count]').forEach(el => el.textContent = n);
    document.querySelectorAll('.demo-add').forEach(button => {
      const inCart = cart.get(button.dataset.demoAdd)?.quantity || 0;
      button.textContent = inCart ? `Added · ${inCart}` : 'Add to cart';
      button.classList.toggle('is-added', inCart > 0);
    });
    document.querySelector('[data-demo-cart-total-count]').textContent = `(${n})`;
    document.querySelector('.demo-cart-open').setAttribute('aria-label', `Open cart, ${n} ${n === 1 ? 'item' : 'items'}`);
    empty.hidden = n > 0;
    subtotal.textContent = money(items.reduce((sum, [, item]) => sum + item.price * item.quantity, 0));
    checkout.disabled = n === 0;
  }
  function open() { panel.hidden = false; scrim.hidden = false; document.body.style.overflow = 'hidden'; panel.querySelector('.demo-cart-close').focus(); }
  function close() { panel.hidden = true; scrim.hidden = true; document.body.style.overflow = ''; document.querySelector('.demo-cart-open').focus(); }
  document.querySelectorAll('[data-demo-add]').forEach(button => button.addEventListener('click', () => {
    const id = button.dataset.demoAdd;
    const item = cart.get(id) || { ...products[id], quantity: 0 };
    item.quantity += 1;
    cart.set(id, item);
    render();
    button.textContent = `Added · ${item.quantity}`;
    button.classList.add('is-added');
    window.setTimeout(() => {
      if (button.isConnected && (cart.get(id)?.quantity || 0) > 0) {
        button.textContent = `Added · ${cart.get(id).quantity}`;
      } else if (button.isConnected) {
        button.textContent = 'Add to cart';
        button.classList.remove('is-added');
      }
    }, 1400);
  }));
  document.querySelector('.demo-cart-open').addEventListener('click', open);
  document.querySelector('.demo-cart-close').addEventListener('click', close);
  document.querySelector('.demo-empty-continue').addEventListener('click', close);
  scrim.addEventListener('click', close);
  document.addEventListener('keydown', event => { if (event.key === 'Escape' && !panel.hidden) close(); });
  lines.addEventListener('click', event => {
    const remove = event.target.closest('[data-remove]');
    const qty = event.target.closest('[data-qty]');
    if (remove) cart.delete(remove.dataset.remove);
    if (qty) {
      const item = cart.get(qty.dataset.qty);
      item.quantity += Number(qty.dataset.delta);
      if (item.quantity < 1) cart.delete(qty.dataset.qty);
    }
    render();
  });
  checkout.addEventListener('click', () => {
    if (cart.size) window.location.href = 'checkout.html?demo=1';
  });
  render();
})();
