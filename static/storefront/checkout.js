let appliedDiscount = null;
let checkoutQuote = null;
let quoteRequest = 0;
const discountCartKey = () => JSON.stringify(bag.map(item => [item.product_id, item.qty]));
const checkoutDetails = () => ({
  include_delivery: true,
  address_id: Number(sessionStorage.getItem('selected_address_id')),
  discount_code: appliedDiscount?.cartKey === discountCartKey() ? appliedDiscount.code : null,
  items: bag.map(item => ({product_id: item.product_id, qty: item.qty}))
});
function showDiscountTotal() {
  const removeButton = document.getElementById('remove-discount');
  if (!removeButton) return;
  const summary = document.getElementById('checkout-discount-summary');
  if (appliedDiscount && appliedDiscount.cartKey !== discountCartKey()) {
    appliedDiscount = null;
    document.getElementById('checkout-discount-message').textContent = 'Your bag changed. Please apply your code again.';
  }
  summary.hidden = !appliedDiscount;
  removeButton.hidden = !appliedDiscount;
  if (appliedDiscount) {
    summary.textContent = `${appliedDiscount.code}: 10% off — you save ${rupees(appliedDiscount.discount)}`;
  }
}
document.getElementById('checkout-discount-form')?.addEventListener('submit', async event => {
  event.preventDefault();
  if (paymentInProgress) return;
  const button = event.currentTarget.querySelector('button[type="submit"]');
  const message = document.getElementById('checkout-discount-message');
  button.disabled = true;
  ++quoteRequest;
  checkoutQuote = null;
  document.getElementById('place-order-btn').disabled = true;
  appliedDiscount = null;
  const cartKey = discountCartKey();
  try {
    const response = await fetch('/api/store/discount/validate', {
      method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({code: document.getElementById('checkout-discount-code').value.trim(), items: bag.map(item => ({product_id: item.product_id, qty: item.qty}))})
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || 'Could not apply this code.');
    if (cartKey !== discountCartKey()) throw new Error('Your bag changed. Please apply your code again.');
    appliedDiscount = {...data, cartKey};
    message.textContent = 'Your first-order discount has been applied.';
  } catch (error) { message.textContent = error.message; }
  finally { button.disabled = false; renderCheckout(false); }
});
document.getElementById('remove-discount')?.addEventListener('click', () => {
  if (paymentInProgress) return;
  appliedDiscount = null;
  document.getElementById('checkout-discount-message').textContent = '';
  renderCheckout(false);
});

async function renderSelectedAddress() {
  const displayEl = document.getElementById('selected-address-display');
  if (!displayEl) return;

  const selectedAddressId = sessionStorage.getItem('selected_address_id');
  if (!selectedAddressId) {
    window.location.replace('/shop/shipping');
    return;
  }

  displayEl.innerHTML = '<span>Loading selected address...</span>';

  try {
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 5000);
    const res = await fetch('/api/user/addresses', {
      credentials: 'same-origin',
      signal: controller.signal
    });
    clearTimeout(timeout);
    const data = await res.json();
    const selectedAddr = (data.addresses || []).find(address =>
      String(address.id) === String(selectedAddressId)
    );
    if (res.ok && selectedAddr) {
      displayEl.innerHTML = `
        <strong>Selected address</strong>
        <span>${escapeHtml(selectedAddr.name)}</span>
        <span>${escapeHtml(selectedAddr.phone)}</span>
        <span>${escapeHtml(selectedAddr.address)}${selectedAddr.address_line_2 ? `<br>${escapeHtml(selectedAddr.address_line_2)}` : ''}</span>
        <span>${escapeHtml(selectedAddr.city)} - ${escapeHtml(selectedAddr.pincode)}</span>
      `;
      return;
    }
    throw new Error(data.error || 'Selected address was not found');
  } catch (error) {
    console.error('Failed to load selected shipping address:', error);
    displayEl.innerHTML = '<span class="address-load-error">We could not load this address. Please choose it again.</span>';
    sessionStorage.removeItem('selected_address_id');
    setTimeout(() => window.location.replace('/shop/shipping'), 800);
  }
}

async function renderCheckout(refreshAddress = true) {
  const request = ++quoteRequest;
  checkoutQuote = null;
  const shippingEl = document.getElementById('checkout-shipping');
  const quoteError = document.getElementById('checkout-quote-error');
  const placeBtn = document.getElementById('place-order-btn');
  placeBtn.disabled = true;
  shippingEl.textContent = '—';
  document.getElementById('checkout-delivery').textContent = '';
  document.getElementById('checkout-discount-summary').hidden = true;
  quoteError.textContent = '';
  document.getElementById('checkout-total').textContent = '—';
  if (refreshAddress) await renderSelectedAddress();
  if (request !== quoteRequest) return;
  loadCart();
  const itemsEl = document.getElementById('checkout-items');
  const totalEl = document.getElementById('checkout-total');
  const countEl = document.getElementById('bag-count');

  const totalItems = bag.reduce((s, i) => s + i.qty, 0);
  if (countEl) countEl.textContent = totalItems;

  if (!bag.length) {
    itemsEl.innerHTML = '<p class="cart-empty">please checkout your cart to see the items here.</p>';
    totalEl.textContent = '₹ 0';
    appliedDiscount = null;
    showDiscountTotal();
    placeBtn.disabled = true;
    return;
  }
  showDiscountTotal();
  itemsEl.innerHTML = bag.map((item, idx) => `
    <div class="cart-item">
      <img src="${escapeHtml(imageFor(item.image_url, idx, item.name))}" alt="${escapeHtml(item.name)}" class="cart-item-image">
      <div class="cart-item-info">
        <p class="cart-item-name">${escapeHtml(item.name)}</p>
        <p class="cart-item-meta">Size: ${escapeHtml(item.size || 'M')} · ${rupees(item.price)} each</p>
        ${cartQuantityControls(item, idx)}
        <button class="cart-item-remove" data-idx="${idx}">Remove</button>
      </div>
      <strong>${rupees(item.price * item.qty)}</strong>
    </div>
  `).join('');
  const body = JSON.stringify(checkoutDetails());
  if (!sessionStorage.getItem('selected_address_id')) return;
  shippingEl.textContent = 'Calculating…';
  try {
    const response = await fetch('/api/store/checkout/quote', {
      method: 'POST', headers: {'Content-Type': 'application/json'}, body
    });
    const quote = await response.json();
    if (request !== quoteRequest || body !== JSON.stringify(checkoutDetails())) return;
    if (!response.ok) throw new Error(quote.error || 'Could not calculate shipping.');
    checkoutQuote = {body, total: quote.total};
    shippingEl.textContent = quote.shipping === 0 ? 'Free' : rupees(quote.shipping);
    document.getElementById('checkout-delivery').textContent = `Estimated arrival ${quote.delivery} · Postal holidays may affect delivery.`;
    const summary = document.getElementById('checkout-discount-summary');
    summary.hidden = !quote.discount && totalItems <= 10;
    summary.textContent = totalItems > 10 ? 'Pack savings end at 10 dresses.' :
      `${quote.pack_rate ? quote.pack_rate+'% pack savings' : 'Discount'} · −${rupees(quote.discount)}`;
    totalEl.textContent = rupees(quote.total);
    placeBtn.disabled = paymentInProgress;
  } catch (error) {
    if (request !== quoteRequest) return;
    shippingEl.textContent = '—';
    quoteError.textContent = error.message || 'Could not calculate shipping.';
  }
}

let paymentInProgress = false;

async function placeOrder() {
  if (paymentInProgress || !checkoutQuote) return;
  const details = checkoutDetails();
  if (checkoutQuote.body !== JSON.stringify(details)) {
    renderCheckout(false);
    return;
  }
  const addressId = sessionStorage.getItem('selected_address_id');
  if (!addressId) {
    window.location.href = '/shop/shipping';
    return;
  }

  const placeBtn = document.getElementById('place-order-btn');
  const message = document.getElementById('payment-message');
  paymentInProgress = true;
  placeBtn.disabled = true;
  message.textContent = 'Starting secure Cashfree checkout...';

  try {
    const response = await fetch('/api/payments/cashfree', {
      method: 'POST',
      credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({...details, quoted_total: checkoutQuote.total})
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || 'Unable to start payment.');

    if (typeof window.Cashfree !== 'function') {
      throw new Error('Cashfree checkout could not be loaded. Please try again.');
    }
    const cashfree = window.Cashfree({ mode: data.cashfree_mode });
    await cashfree.checkout({
      paymentSessionId: data.payment_session_id,
      redirectTarget: '_self'
    });
  } catch (error) {
    message.textContent = error.message || 'Unable to start Cashfree checkout. Please try again.';
    paymentInProgress = false;
    renderCheckout(false);
  }
}
document.getElementById('place-order-btn').addEventListener('click', placeOrder);
renderCheckout();
