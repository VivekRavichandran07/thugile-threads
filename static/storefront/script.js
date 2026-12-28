let unresolvedSavedCartCount = 0;
async function requestAvailability(productId, button) {
  const showMessage = (message) => {
    toast.textContent = message;
    toast.classList.add('show');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => toast.classList.remove('show'), 5000);
  };
  if (!currentUser) {
    openAuthModal();
    showMessage('Please log in, then click Notify when available to send your request.');
    return;
  }
  button.disabled = true;
  try {
    const response = await fetch('/api/store/restock', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ product_id: productId })
    });
    const data = await response.json();
    if (response.status === 401) {
      currentUser = null;
      openAuthModal();
    }
    if (!response.ok) throw new Error(data.error || 'Please try again later.');
    button.textContent = 'Request sent';
    showMessage(data.message);
  } catch (error) {
    button.disabled = false;
    showMessage(error.message || 'Your request could not be sent. Please try again.');
  }
}
let currentCsrfToken = document.querySelector('meta[name="csrf-token"]')?.content || '';
const nativeFetch = window.fetch.bind(window);
window.fetch = async (input, init = {}) => {
  const inputUrl = input instanceof Request ? input.url : input;
  const requestUrl = new URL(inputUrl, window.location.href);
  const method = (init.method || (input instanceof Request ? input.method : 'GET')).toUpperCase();
  const headers = new Headers(init.headers || (input instanceof Request ? input.headers : undefined));
  if (requestUrl.origin === window.location.origin &&
      !['GET', 'HEAD', 'OPTIONS', 'TRACE'].includes(method) &&
      currentCsrfToken) {
    headers.set('X-CSRFToken', currentCsrfToken);
  }
  const response = await nativeFetch(input, { ...init, headers });
  currentCsrfToken = response.headers.get('X-CSRF-Token') || currentCsrfToken;
  return response;
};

if (document.querySelector('.site-header')) {
  const headerActions = document.querySelector('.site-header .header-actions');
  const searchButton = headerActions?.querySelector('.search-btn');
  if (headerActions && searchButton && !headerActions.querySelector('.whatsapp-order-link')) {
    const orderLink = document.createElement('a');
    orderLink.className = 'whatsapp-order-link';
    orderLink.href = 'https://wa.me/919789726376';
    orderLink.setAttribute('aria-label', 'WhatsApp Orders');
    orderLink.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M20.2 11.8a8.1 8.1 0 0 1-12 7.1L4 20l1.1-4a8.1 8.1 0 1 1 15.1-4.2Z" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round"/><path d="M9 8.5c.2-.4.4-.4.7-.4h.4c.2 0 .3.1.4.4l.7 1.6c.1.2 0 .4-.1.6l-.5.6c-.2.2-.2.3 0 .6.5.8 1.1 1.4 1.9 1.8.3.2.4.2.6-.1l.7-.8c.2-.2.4-.2.6-.1l1.5.7c.2.1.3.2.3.4 0 .3-.2 1.1-.7 1.5-.4.4-1 .6-1.6.5-1-.2-2.2-.7-3.4-1.8-1-.9-1.7-2.1-1.9-3.1-.2-.7 0-1.4.4-1.9Z" fill="currentColor"/></svg><span>WhatsApp Orders</span>';
    searchButton.before(orderLink);
  }
  const wishlistButton = headerActions?.querySelector('.wishlist-btn-header');
  const wishlistIcon = wishlistButton?.querySelector('svg');
  headerActions?.querySelectorAll('#wishlist-count, #bag-count').forEach(badge => badge.classList.add('header-count-badge'));
  if (wishlistButton && wishlistIcon && !wishlistButton.querySelector('.wishlist-icon-wrap')) {
    const iconWrap = document.createElement('span');
    iconWrap.className = 'wishlist-icon-wrap';
    wishlistIcon.replaceWith(iconWrap);
    iconWrap.appendChild(wishlistIcon);
  }
  const socialLinks = [
    {
      label: 'Instagram',
      href: 'https://www.instagram.com/thugile_and_threads/',
      icon: '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="3" y="3" width="18" height="18" rx="5" fill="none" stroke="currentColor" stroke-width="1.8"/><circle cx="12" cy="12" r="4" fill="none" stroke="currentColor" stroke-width="1.8"/><circle cx="17.6" cy="6.6" r="1.1" fill="currentColor"/></svg>',
      external: true
    },
    {
      label: 'Facebook',
      href: 'https://www.facebook.com/thugileandthreads',
      icon: '<svg viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M13.5 21v-8h2.7l.4-3.1h-3.1v-2c0-.9.3-1.5 1.6-1.5h1.7V3.6c-.3 0-1.3-.1-2.5-.1-2.5 0-4.2 1.5-4.2 4.3v2.1H7.3V13h2.8v8z"/></svg>',
      external: true
    },
    {
      label: 'WhatsApp',
      href: 'https://wa.me/919789726376',
      icon: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M20.2 11.8a8.1 8.1 0 0 1-12 7.1L4 20l1.1-4a8.1 8.1 0 1 1 15.1-4.2Z" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round"/><path d="M9 8.5c.2-.4.4-.4.7-.4h.4c.2 0 .3.1.4.4l.7 1.6c.1.2 0 .4-.1.6l-.5.6c-.2.2-.2.3 0 .6.5.8 1.1 1.4 1.9 1.8.3.2.4.2.6-.1l.7-.8c.2-.2.4-.2.6-.1l1.5.7c.2.1.3.2.3.4 0 .3-.2 1.1-.7 1.5-.4.4-1 .6-1.6.5-1-.2-2.2-.7-3.4-1.8-1-.9-1.7-2.1-1.9-3.1-.2-.7 0-1.4.4-1.9Z" fill="currentColor"/></svg>',
      external: true
    },
    {
      label: 'Email',
      href: 'mailto:thugile.official@gmail.com',
      icon: '<svg viewBox="0 0 24 24" aria-hidden="true"><defs><linearGradient id="email-mark-red" x1="4" y1="6" x2="14" y2="13" gradientUnits="userSpaceOnUse"><stop stop-color="#ea4335"/><stop offset="1" stop-color="#c5221f"/></linearGradient><linearGradient id="email-mark-blue" x1="4" y1="7" x2="4" y2="19" gradientUnits="userSpaceOnUse"><stop stop-color="#4285f4"/><stop offset="1" stop-color="#1967d2"/></linearGradient><linearGradient id="email-mark-green" x1="20" y1="7" x2="20" y2="19" gradientUnits="userSpaceOnUse"><stop stop-color="#34a853"/><stop offset="1" stop-color="#188038"/></linearGradient><linearGradient id="email-mark-yellow" x1="16" y1="10" x2="20" y2="17" gradientUnits="userSpaceOnUse"><stop stop-color="#fbbc04"/><stop offset="1" stop-color="#f9ab00"/></linearGradient></defs><path d="M4 7.5v10.8" fill="none" stroke="url(#email-mark-blue)" stroke-width="3" stroke-linecap="round"/><path d="m4 7.5 8 6 8-6" fill="none" stroke="url(#email-mark-red)" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/><path d="M20 7.5v3" fill="none" stroke="url(#email-mark-green)" stroke-width="3" stroke-linecap="round"/><path d="M20 10.5v7.8" fill="none" stroke="url(#email-mark-yellow)" stroke-width="3" stroke-linecap="round"/></svg>',
      external: false
    }
  ];
  const socialRail = document.createElement('nav');
  socialRail.className = 'social-rail';
  socialRail.setAttribute('aria-label', 'Reach us');
  socialRail.innerHTML = socialLinks.map(({label, href, icon, external}) =>
    `<a class="social-rail-link social-rail-${label.toLowerCase()}" href="${href}" aria-label="${label}" title="${label}"${external ? ' target="_blank" rel="noopener noreferrer"' : ''}>${icon}</a>`
  ).join('');
  document.body.append(socialRail);
}

// Mobile: collapse the main navigation behind a menu button so the header stays one row.
(function initMobileNav() {
  const header = document.querySelector('.site-header');
  const inner = header?.querySelector('.header-inner');
  const nav = inner?.querySelector('.main-nav');
  if (!inner || !nav || inner.querySelector('.menu-toggle')) return;
  if (!nav.id) nav.id = 'main-nav';
  const toggle = document.createElement('button');
  toggle.type = 'button';
  toggle.className = 'menu-toggle';
  toggle.setAttribute('aria-label', 'Open menu');
  toggle.setAttribute('aria-expanded', 'false');
  toggle.setAttribute('aria-controls', nav.id);
  toggle.innerHTML = '<span></span><span></span><span></span>';
  inner.prepend(toggle);
  const setOpen = open => {
    header.classList.toggle('nav-open', open);
    toggle.setAttribute('aria-expanded', String(open));
    toggle.setAttribute('aria-label', open ? 'Close menu' : 'Open menu');
  };
  toggle.addEventListener('click', () => setOpen(!header.classList.contains('nav-open')));
  nav.addEventListener('click', event => { if (event.target.closest('a')) setOpen(false); });
  document.addEventListener('keydown', event => { if (event.key === 'Escape') setOpen(false); });
  document.addEventListener('click', event => { if (!header.contains(event.target)) setOpen(false); });
})();

const count = document.querySelector('#bag-count');
const wishlistCount = document.querySelector('#wishlist-count');
const toast = document.querySelector('#toast');
const grid = document.querySelector('.collection-section .products');
const productSort = document.getElementById('product-sort');
const newLaunchesTrack = document.getElementById('new-launches-track');
const bagBtn = document.querySelector('#bag-btn');
const cartSidebar = document.querySelector('#cart-sidebar');
const cartOverlay = document.querySelector('#cart-overlay');
const cartClose = document.querySelector('#cart-close');
const cartItems = document.querySelector('#cart-items');
const cartTotal = document.querySelector('#cart-total');
const checkoutBtn = document.querySelector('#checkout-btn');
const wishlistSidebar = document.querySelector('#wishlist-sidebar');
const wishlistOverlay = document.querySelector('#wishlist-overlay');
const wishlistClose = document.querySelector('#wishlist-close');
const wishlistItems = document.querySelector('#wishlist-items');
const productOverlay = document.getElementById('product-overlay');
const productPopup = document.getElementById('product-popup');
const productPopupClose = document.getElementById('product-popup-close');
const productMainImage = document.getElementById('product-main-image');
const productThumbnails = document.getElementById('product-thumbnails');
const productImageStack = document.getElementById('product-image-stack');
const productName = document.getElementById('product-popup-name');
const productPrice = document.getElementById('product-popup-price');
const productDesc = document.getElementById('product-popup-desc');
const productSizes = document.getElementById('product-popup-sizes');
const productAddToBag = document.getElementById('product-add-to-bag');
const productWishlistBtn = document.getElementById('product-wishlist-btn');
const searchBtn = document.querySelector('.search-btn');
const searchOverlay = document.getElementById('search-overlay');
const searchInput = document.getElementById('search-input');
const searchResults = document.getElementById('search-results');
const fallbackImages = [
  '/static/storefront/assets/Chudidar/image-1.webp',
  '/static/storefront/assets/Chudidar/image-2.webp',
  '/static/storefront/assets/Chudidar/image-3.webp',
  '/static/storefront/assets/Chudidar/image-4.webp'
];
var bag = [], toastTimer, currentProduct = null, currentImageIndex = 0, pendingCartItem = null, pendingWishlistItem = null, searchProducts = [];
const escapeHtml = value => String(value || '').replace(/[&<>'"]/g, char => ({'&':'&amp;','<':'&lt;','>':'&gt;',"'":'&#39;','"':'&quot;'}[char]));
const imageFor = (url, index, name) => {
  const imageMap = {
    'Sanganeri Block Print Kurta': '/static/storefront/assets/Chudidar/SanganeriBlockPrintKurta.webp',
    'Ajrakh Co-ord Set': '/static/storefront/assets/Chudidar/AjrakhCoordSet.webp',
    'Kalamkari Print Set': '/static/storefront/assets/Chudidar/KalamkariPrintSet.webp',
    'Acharam Block Print Kurta': '/static/storefront/assets/Chudidar/AcharamBlockPrintKurta.webp',
    'Vasantha Embroidery Set': '/static/storefront/assets/Chudidar/VasanthaEmbroiderySet.webp',
    'Thalaikku Workwear': '/static/storefront/assets/Chudidar/ThalaikkuWorkwear.webp',
    'Meenakari Embroidered Set': '/static/storefront/assets/Chudidar/MeenakariEmbroideredSet.webp',
    'Thenral Cotton Co-ord': '/static/storefront/assets/Chudidar/ThenralCottonCoord.webp',
    'Pavai Handloom Set': '/static/storefront/assets/Chudidar/PavaiHandloomSet.webp',
    'Kongu Cotton Coord': '/static/storefront/assets/Chudidar/KonguCottonCoord.webp',
    'Kanakavalli Silk Co-ord': '/static/storefront/assets/Chudidar/KanakavalliSilkCoord.webp',
    'Thaai Silk Set': '/static/storefront/assets/Chudidar/ThaaiSilkSet.webp',
    'Kongu Cotton Coord': '/static/storefront/assets/Chudidar/KonguCottonCoord.webp',
    'Mayil Set': '/static/storefront/assets/Chudidar/ThaaiSilkSet.webp',
    'Thamarai Set': '/static/storefront/assets/Chudidar/KalamkariPrintSet.webp',
    'Vennila Set': '/static/storefront/assets/Chudidar/PavaiHandloomSet.webp',
    'Manjal Set': '/static/storefront/assets/Chudidar/image-1.webp',
    'Maragatham Set': '/static/storefront/assets/Chudidar/image-2.webp',
    'Rosa Set': '/static/storefront/assets/Chudidar/Rosaset.webp',
    'Neelam Set': '/static/storefront/assets/Chudidar/image-3.webp',
    'KotaSet': '/static/storefront/assets/Chudidar/Kotaset1.webp',
    'Mul Chanderi': '/static/storefront/assets/Chudidar/mul chanderi.webp',
    'Sundown Olive': '/static/storefront/assets/Chudidar/SundownOlive1.webp',
    'Indigo Arrows': '/static/storefront/assets/Chudidar/IndigoArrows1.webp',
    'Pista Aura': '/static/storefront/assets/Chudidar/PistaAura1.webp',
    'Pista royale': '/static/storefront/assets/Chudidar/PistaRoyale1.webp',
    'Pista Royale': '/static/storefront/assets/Chudidar/PistaRoyale1.webp',
    'Orchid Mist': '/static/storefront/assets/Chudidar/OrchidMist1.webp',
    'PonMayil': '/static/storefront/assets/Chudidar/MeenakariEmbroideredSet.webp',
    'Purple Peacock': '/static/storefront/assets/Chudidar/PurplePeacock1.webp',
    'Thalir': '/static/storefront/assets/Chudidar/Thalir1.webp',
    'Royal Teal': '/static/storefront/assets/Chudidar/RoyalTeal1.webp',
    'Citrus Charm': '/static/storefront/assets/Chudidar/CitrusCharm1.webp',
    'Kungumam': '/static/storefront/assets/Chudidar/Kungumam1.webp',
    'Karmughil': '/static/storefront/assets/Chudidar/Karmughil1.webp'
  };
  return imageMap[name] || (url && /^(?:https?:\/\/|\/)/i.test(url) ? url : fallbackImages[index % fallbackImages.length]);
};
const productImageVariants = image => {
  if (/\/(?:SundownOlive|IndigoArrows|PistaAura|PistaRoyale|OrchidMist|PurplePeacock|Thalir|RoyalTeal|CitrusCharm|Kungumam|Karmughil|TwilightLilac)[1-5]\.webp$/i.test(String(image))) {
    const base = String(image).replace(/[1-5]\.webp$/i, '');
    return [1, 2, 3, 4, 5].map(number => `${base}${number}.webp`);
  }
  return [image];
};
const knownImageVariants = image => productImageVariants(image);
const rupees = value => `₹ ${Number(value).toLocaleString('en-IN', {minimumFractionDigits: 0, maximumFractionDigits: 2})}`;
const discountedPrice = (value, discounted) => Number(discounted || value || 0);
const priceMarkup = (value, discounted) => {
  const original = Number(value || 0);
  const sale = discountedPrice(original, discounted);
  return sale < original
    ? `<del>${rupees(original)}</del><strong>${rupees(sale)}</strong>`
    : `<strong>${rupees(original)}</strong>`;
};
// Every product has its own shareable page, e.g. /shop/p/karmughil.
const productSlug = value => String(value || '').toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '') || 'product';
const productUrl = product => product?.url || `/shop/p/${productSlug(product?.name)}`;
const isProductPage = Boolean(document.querySelector('.product-page[data-product-slug]'));
const viewCounts = () => {
  try { return JSON.parse(localStorage.getItem('tnt_product_views') || '{}'); } catch { return {}; }
};
const trackProductView = name => {
  const counts = viewCounts();
  counts[name] = (Number(counts[name]) || 0) + 1;
  localStorage.setItem('tnt_product_views', JSON.stringify(counts));
};

function loadCart() {
  try {
    const saved = localStorage.getItem('tnt_cart');
    bag = mergeCartItems(saved ? JSON.parse(saved) : []);
  } catch {
    bag = [];
  }
  updateCartUI();
}

function mergeCartItems(items) {
  return items.reduce((merged, item) => {
    const size = item.size || 'M';
    const existing = merged.find(cartItem => item.product_id
      ? Number(cartItem.product_id) === Number(item.product_id)
      : !cartItem.product_id && cartItem.name === item.name && (cartItem.size || 'M') === size);
    if (existing) {
      existing.qty += Number(item.qty) || 0;
    } else {
      merged.push({
        ...item,
        size,
        product_id: Number(item.product_id) || null,
        price: Number(item.price) || 0,
        qty: Number(item.qty) || 1,
      });
    }
    return merged;
  }, []);
}

function saveCart() {
  bag = mergeCartItems(bag);
  localStorage.setItem('tnt_cart', JSON.stringify(bag));
  updateCartUI();
  syncCartToServer();
}

function updateCartUI() {
  bag = mergeCartItems(bag);
  const totalItems = bag.reduce((sum, item) => sum + item.qty, 0);
  if (count) count.textContent = totalItems;
  renderCartItems();
}

function cartQuantityControls(item, index) {
  return `<div class="cart-quantity" role="group" aria-label="Quantity for ${escapeHtml(item.name)}">
    <button type="button" data-cart-quantity="-1" data-idx="${index}" aria-label="${item.qty <= 1 ? 'Remove item' : 'Decrease quantity'}">−</button>
    <output aria-label="Quantity" aria-live="polite">${item.qty}</output>
    <button type="button" data-cart-quantity="1" data-idx="${index}" aria-label="Increase quantity" ${item.qty >= 100 ? 'disabled' : ''}>+</button>
  </div>`;
}

function changeCartQuantity(index, delta) {
  if (!Number.isInteger(index) || !bag[index] || ![-1, 1].includes(delta)) return;
  if (delta > 0 && !currentUser) {
    openAuthModal();
    return;
  }
  const previous = Number(bag[index].qty);
  const quantity = Math.min(100, previous + delta);
  if (quantity === previous) return;
  if (quantity <= 0) {
    removeFromBag(index);
  } else {
    bag[index].qty = quantity;
    saveCart();
  }
  if (document.getElementById('checkout-items')) renderCheckout(false);
}

document.addEventListener('click', event => {
  const button = event.target.closest('button[data-cart-quantity]');
  if (!button || button.disabled) return;
  changeCartQuantity(Number(button.dataset.idx), Number(button.dataset.cartQuantity));
});

function packRate(qty) {
  return qty === 3 ? 10 : qty === 4 || qty === 5 ? 15 : qty >= 6 && qty <= 10 ? 20 : 0;
}
function packTotal(amount, qty) {
  return Math.round(Math.round(amount * 100) * (100 - packRate(qty)) / 100) / 100;
}
function renderCartItems() {
  if (!cartItems) return;
  if (!checkoutBtn) return;
  const savedNotice = unresolvedSavedCartCount
    ? '<p class="cart-empty">Some older saved items are no longer available. Please choose them again from the catalog.</p>' : '';
  if (!bag.length) {
    cartItems.innerHTML = savedNotice + '<p class="cart-empty">Your bag is empty.</p>';
    if (cartTotal) cartTotal.textContent = '₹ 0';
    checkoutBtn.disabled = true;
    return;
  }
  checkoutBtn.disabled = false;
  const total = bag.reduce((sum, item) => sum + (item.price * item.qty), 0);
  const qty = bag.reduce((sum, item) => sum + item.qty, 0);
  const payable = packTotal(total, qty);
  if (cartTotal) cartTotal.textContent = rupees(payable);
  const savings = packRate(qty) ? `${packRate(qty)}% off · You save ${rupees(total-payable)}` :
    qty > 10 ? 'Pack savings apply only to bags of 3–10 dresses.' : 'Choose 3 dresses for 10% off.';
  cartItems.innerHTML = savedNotice + `<p class="pack-saving">${savings}${qty === 10 ? ' Adding another dress ends this discount.' : ''}</p>` + bag.map((item, idx) => `
    <div class="cart-item">
      <img src="${escapeHtml(imageFor(item.image_url, idx, item.name))}" alt="${escapeHtml(item.name)}" class="cart-item-image">
      <div class="cart-item-info">
        <p class="cart-item-name">${escapeHtml(item.name)}</p>
        <p class="cart-item-meta">Size: ${item.size || 'M'} · ${rupees(item.price)} each</p>
        ${cartQuantityControls(item, idx)}
        <button class="cart-item-remove" data-idx="${idx}">Remove</button>
      </div>
      <strong>${rupees(item.price * item.qty)}</strong>
    </div>
  `).join('');
}

function addToBag(name, price, size, image_url, quantity = 1, product_id = null) {
  if (!currentUser) {
    pendingCartItem = { name, price: Number(price), size: size || null, image_url: image_url || null, quantity, product_id };
    openAuthModal();
    return;
  }
  if (!Number.isInteger(Number(product_id)) || Number(product_id) < 1) {
    toast.textContent = 'Please choose an available product size again.';
    toast.classList.add('show');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => toast.classList.remove('show'), 2600);
    return;
  }
  const existing = bag.find(item => Number(item.product_id) === Number(product_id));
  if (existing) {
    existing.qty += quantity;
  } else {
    bag.push({ product_id: Number(product_id), name, price: Number(price), qty: quantity, size: size || null, image_url: image_url || null });
  }
  saveCart();
  toast.textContent = `${name} added to your bag`;
  toast.classList.add('show');
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => toast.classList.remove('show'), 2600);
}

document.getElementById('checkout-items')?.addEventListener('click', event => {
  const button = event.target.closest('.cart-item-remove');
  if (!button) return;
  removeFromBag(Number(button.dataset.idx));
  renderCheckout();
});

function removeFromBag(index) {
  bag.splice(index, 1);
  saveCart();
}

function openCart() {
  if (cartSidebar) cartSidebar.classList.add('open');
  if (cartOverlay) cartOverlay.classList.add('open');
  document.body.style.overflow = 'hidden';
}

function closeCart() {
  if (cartSidebar) cartSidebar.classList.remove('open');
  if (cartOverlay) cartOverlay.classList.remove('open');
  document.body.style.overflow = '';
}

function openWishlist() {
  if (wishlistSidebar) wishlistSidebar.classList.add('open');
  if (wishlistOverlay) wishlistOverlay.classList.add('open');
  document.body.style.overflow = 'hidden';
  renderWishlistItems();
}

function closeWishlist() {
  if (wishlistSidebar) wishlistSidebar.classList.remove('open');
  if (wishlistOverlay) wishlistOverlay.classList.remove('open');
  document.body.style.overflow = '';
}

function renderWishlistItems() {
  if (!wishlistItems) return;
  const items = getWishlist();
  if (!items.length) {
    wishlistItems.innerHTML = '<p class="wishlist-empty">Your wishlist is empty.</p>';
    return;
  }
  wishlistItems.innerHTML = items.map(item => `
    <div class="wishlist-item">
      <img src="${escapeHtml(imageFor(item.image_url, 0, item.name))}" alt="${escapeHtml(item.name)}" class="wishlist-item-image">
      <div class="wishlist-item-info">
        <p class="wishlist-item-name">${escapeHtml(item.name)}</p>
        <p class="wishlist-item-meta">${rupees(item.price)}</p>
        <button class="move-to-cart-btn" data-name="${escapeHtml(item.name)}" data-price="${item.price}" data-image="${escapeHtml(item.image_url)}">Move to cart</button>
      </div>
    </div>
  `).join('');

  wishlistItems.querySelectorAll('.move-to-cart-btn').forEach(btn => {
    btn.addEventListener('click', async () => {
      const name = btn.dataset.name;
      const price = Number(btn.dataset.price);
      const image_url = btn.dataset.image || null;
      try {
        if (!searchProducts.length) {
          const response = await fetch('/api/store/products');
          if (!response.ok) throw new Error('The catalog is unavailable.');
          searchProducts = (await response.json()).products || [];
        }
        const namedProducts = searchProducts.filter(product => product.name === name);
        const product = namedProducts.find(item => item.image_url === image_url)
          || (namedProducts.length === 1 ? namedProducts[0] : null);
        const variant = product?.variants?.find(item => item.size === 'M') || product?.variants?.[0];
        if (!variant) {
          toast.textContent = 'Please choose this item and its size from the catalog.';
          toast.classList.add('show');
          clearTimeout(toastTimer);
          toastTimer = setTimeout(() => toast.classList.remove('show'), 2600);
          return;
        }
        addToBag(name, Number(variant.discounted_price || variant.price || price), variant.size, image_url, 1, variant.id);
        const items = getWishlist();
        const idx = items.findIndex(i => i.name === name);
        if (idx >= 0) {
          items.splice(idx, 1);
          saveWishlist(items);
          renderWishlistItems();
        }
        toast.textContent = `${name} moved to your bag`;
        toast.classList.add('show');
        clearTimeout(toastTimer);
        toastTimer = setTimeout(() => toast.classList.remove('show'), 2600);
      } catch (error) {
        console.error('Failed to move wishlist item to cart:', error);
        toast.textContent = 'This item could not be added right now.';
        toast.classList.add('show');
        clearTimeout(toastTimer);
        toastTimer = setTimeout(() => toast.classList.remove('show'), 2600);
      }
    });
  });
}

function getWishlist() {
  try {
    const saved = localStorage.getItem('tnt_wishlist');
    return saved ? JSON.parse(saved) : [];
  } catch {
    return [];
  }
}

function saveWishlist(items) {
  localStorage.setItem('tnt_wishlist', JSON.stringify(items));
  updateWishlistUI();
  syncWishlistToServer();
}

function updateWishlistUI() {
  const items = getWishlist();
  if (wishlistCount) {
    wishlistCount.textContent = items.length;
  }
  if (currentProduct && productWishlistBtn) {
    const isWished = items.some(i => i.name === currentProduct.name);
    productWishlistBtn.classList.toggle('wishlisted', isWished);
    productWishlistBtn.querySelector('.wishlist-icon').textContent = isWished ? '♥' : '♡';
    productWishlistBtn.querySelector('.wishlist-text').textContent = isWished ? 'Wishlisted' : 'Add to wishlist';
  }
}

function toggleWishlist(product) {
  if (!currentUser) {
    pendingWishlistItem = product;
    openAuthModal();
    return;
  }
  const items = getWishlist();
  const idx = items.findIndex(i => i.name === product.name);
  if (idx >= 0) {
    items.splice(idx, 1);
  } else {
    items.push({ name: product.name, price: product.price, image_url: product.image_url });
  }
  saveWishlist(items);
  toast.textContent = idx >= 0 ? `${product.name} removed from wishlist` : `${product.name} added to wishlist`;
  toast.classList.add('show');
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => toast.classList.remove('show'), 2600);
}

// A separate image viewer keeps tap-to-zoom usable on touch screens.
const productZoom = document.createElement('dialog');
productZoom.className = 'product-photo-zoom';
productZoom.setAttribute('aria-label', 'Enlarged product photo');
productZoom.innerHTML = '<button type="button" class="product-photo-zoom-close" aria-label="Close enlarged photo">×</button><div class="product-photo-zoom-scroll"><img alt=""></div>';
document.body.appendChild(productZoom);
const closeProductZoom = () => productZoom.close();
productZoom.querySelector('button').addEventListener('click', closeProductZoom);
productZoom.addEventListener('click', event => { if (event.target === productZoom) closeProductZoom(); });
productZoom.addEventListener('keydown', event => {
  if (event.key === 'Escape') { event.stopPropagation(); event.preventDefault(); closeProductZoom(); }
});
function openProductZoom(image) {
  const enlarged = productZoom.querySelector('img');
  enlarged.style.width = `${Math.round(image.getBoundingClientRect().width * 2)}px`;
  enlarged.src = image.src;
  enlarged.alt = image.alt;
  productZoom.showModal();
  const scroller = productZoom.querySelector('.product-photo-zoom-scroll');
  scroller.scrollTop = 0;
  scroller.scrollLeft = 0;
}
[productMainImage, productImageStack].filter(Boolean).forEach(gallery => {
  gallery.addEventListener('click', event => {
    if (event.target.tagName === 'IMG') openProductZoom(event.target);
  });
  gallery.addEventListener('keydown', event => {
    if (event.target.tagName === 'IMG' && (event.key === 'Enter' || event.key === ' ')) {
      event.preventDefault(); openProductZoom(event.target);
    }
  });
});

async function loadProductReviews(product) {
  const section = document.getElementById('product-reviews');
  if (!section || !product?.slug) return;
  const slug = product.slug;
  section.innerHTML = '<p class="reviews-loading">Loading customer ratings…</p>';
  try {
    const response = await fetch(`/api/store/products/${encodeURIComponent(slug)}/reviews`);
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || 'Ratings could not be loaded.');
    if (currentProduct?.slug !== slug) return;
    const stars = value => '★'.repeat(Number(value) || 0) + '☆'.repeat(5 - (Number(value) || 0));
    const reviewCards = (data.reviews || []).map(review => `
      <article class="customer-review">
        <div class="customer-review-stars" aria-label="${escapeHtml(review.rating)} out of 5 stars">${stars(review.rating)}</div>
        ${review.review_text ? `<p>${escapeHtml(review.review_text)}</p>` : ''}
        <small>${escapeHtml(review.customer_name)} · ${new Date(review.created_at).toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' })}</small>
      </article>`).join('');
    let form = '';
    if (data.logged_in && (data.can_review || data.my_review)) {
      form = `<form class="product-review-form" id="product-review-form">
        <p class="review-invitation">Liked our product? Care to review? It will just take a few seconds.</p>
        <label for="review-rating">Your rating</label>
        <select id="review-rating" name="rating" required>
          <option value="">Choose stars</option>
          ${[5, 4, 3, 2, 1].map(value => `<option value="${value}" ${Number(data.my_review?.rating) === value ? 'selected' : ''}>${value} star${value === 1 ? '' : 's'}</option>`).join('')}
        </select>
        <label for="review-text">Review (optional)</label>
        <textarea id="review-text" name="review" maxlength="800" rows="3" placeholder="Share a few words about your purchase">${escapeHtml(data.my_review?.review_text || '')}</textarea>
        <button type="submit">${data.my_review ? 'Update your rating' : 'Submit rating'}</button>
        <p class="review-form-message" aria-live="polite"></p>
      </form>`;
    }
    const summary = data.count
      ? `<div class="product-reviews-heading"><h2>Customer ratings</h2><p><strong>${data.average} / 5</strong> <span class="customer-review-stars" aria-hidden="true">${stars(Math.round(data.average))}</span> <small>(${data.count})</small></p></div>`
      : '';
    section.innerHTML = `${summary}${form}${reviewCards ? `<div class="customer-reviews-list">${reviewCards}</div>` : ''}`;
    if (!section.dataset.bound) {
      section.addEventListener('submit', async event => {
        if (event.target.id !== 'product-review-form') return;
        event.preventDefault();
        const formElement = event.target;
        const message = formElement.querySelector('.review-form-message');
        const submitButton = formElement.querySelector('button[type="submit"]');
        submitButton.disabled = true;
        message.textContent = 'Submitting…';
        try {
          const result = await fetch(`/api/store/products/${encodeURIComponent(currentProduct.slug)}/reviews`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
              rating: Number(formElement.elements.rating.value),
              review: formElement.elements.review.value,
            }),
          });
          const resultData = await result.json();
          if (!result.ok) throw new Error(resultData.error || 'Your rating could not be submitted.');
          await loadProductReviews(currentProduct);
        } catch (error) {
          message.textContent = error.message;
          submitButton.disabled = false;
        }
      });
      section.dataset.bound = 'true';
    }
  } catch (error) {
    if (currentProduct?.slug === slug) section.innerHTML = '<p class="reviews-empty">Customer ratings are temporarily unavailable.</p>';
  }
}

let pendingDressSelection = null;
function addDressSelection(items) {
  if (!currentUser) {
    pendingDressSelection = items;
    openAuthModal();
    return;
  }
  const combined = mergeCartItems([...bag,...items]);
  const unavailable = items.find(i => combined.find(c => Number(c.product_id) === i.product_id)?.qty > i.stock);
  if (unavailable || !items[0]?.qty) {
    document.querySelector('.pack-preview').textContent = unavailable
      ? `Check your bag or choose another size for ${unavailable.name}. Only ${unavailable.stock} available in ${unavailable.size}.`
      : 'Choose a size and quantity.';
    return;
  }
  bag = combined;
  saveCart();
  toast.textContent = 'Added to your bag';
  toast.classList.add('show');
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => toast.classList.remove('show'), 2600);
  closeProductPopup();
}

function setupDressPacks(product, refreshing) {
  if (!document.getElementById('dress-benefits')) {
    productPrice.insertAdjacentHTML('afterend', `<ul id="dress-benefits">
      <li>Kurti, pants &amp; dupatta</li><li>Lining included</li>
      <li>Elastic waistband</li><li>Right-side pocket</li></ul>`);
    productAddToBag.insertAdjacentHTML('afterend', `<div class="buy-assurances">
      <span><svg viewBox="0 0 32 24" fill="none" stroke="currentColor" stroke-width="1.7" aria-hidden="true"><rect x="2" y="3" width="19" height="14" rx="1"/><path d="M21 9h5l4 5v3h-9zM6 6v8m5-8v8m5-8v8"/><circle cx="8" cy="19" r="3" fill="#fafaf6"/><circle cx="25" cy="19" r="3" fill="#fafaf6"/></svg>Fast shipping</span>
      <span><svg viewBox="0 0 42 26" aria-hidden="true"><path fill="#f58220" d="M4 4h15l-5 8H0z"/><path fill="#159447" d="M4 14h15l-5 8H0z"/><text x="17" y="18" fill="#304438" font-size="11" font-weight="bold">UPI</text></svg>BHIM UPI</span>
      <span><svg viewBox="0 0 32 24" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true"><rect x="2" y="3" width="28" height="18" rx="3"/><path d="M2 9h28M7 16h7"/></svg>Credit/debit cards</span></div>`);
  }
  const old = document.getElementById('dress-packs');
  const signature = JSON.stringify([product.variants,searchProducts.map(p => [p.id,p.variants])]);
  if (refreshing && old?.catalogSignature === signature) {
    old.updateSelection(false);
    return old.addSelection;
  }
  const previous = refreshing && old ? [...old.querySelectorAll('select')].map(s => s.value) : [];
  const selectedPack = refreshing && old ? Number(old.dataset.count) : 1;
  const pin = refreshing && old ? old.querySelector('input').value : '';
  old?.remove();
  const related = searchProducts.filter(p => p.in_stock && p.name !== product.name && p.variants?.length)
    .sort((a,b) => Number(b.category === product.category) - Number(a.category === product.category)
      || Number(b.office_wear === product.office_wear) - Number(a.office_wear === product.office_wear)
      || Math.abs(a.discounted_price-product.discounted_price) - Math.abs(b.discounted_price-product.discounted_price));
  const panel = document.createElement('section');
  panel.id = 'dress-packs';
  panel.innerHTML = `<h3>Build your set</h3>
    <div class="pack-tabs" role="group" aria-label="Number of dresses">
      <button type="button" data-count="1">1 dress<small>Single</small></button>
      <button type="button" data-count="2">2 dresses<small>Mix &amp; match</small></button>
      <button type="button" data-count="3">3 dresses<small>10% off</small><em>Most Popular</em></button>
    </div>
    <div class="pack-extras"></div>
    <p class="pack-preview" aria-live="polite"></p>
    <p>Bag savings · 3 items 10% · 4–5 items 15% · 6–10 items 20%. Shipping excluded.</p>
    <form class="pin-check"><label for="delivery-pin">India Post · Standard delivery</label>
      <div><input id="delivery-pin" inputmode="numeric" autocomplete="postal-code" placeholder="6-digit PIN" pattern="[1-9][0-9]{5}" maxlength="6" required>
      <button>Check delivery</button></div><output aria-live="polite"></output></form>`;
  productAddToBag.closest('.product-popup-actions').before(panel);
  const buttons = [...panel.querySelectorAll('[data-count]')];
  const extras = panel.querySelector('.pack-extras');
  const output = panel.querySelector('output');
  const preview = panel.querySelector('.pack-preview');
  const variants = new Map();
  const entry = (p,v) => ({product_id:v.id, name:p.name, size:v.size, image_url:p.image_url,
    price:Number(v.discounted_price || v.price), qty:1, stock:v.stock});
  for (const p of related) for (const v of p.variants) variants.set(String(v.id), entry(p,v));
  const selected = () => {
    const id = productSizes.querySelector('.selected')?.dataset.productId;
    const main = product.variants.find(v => String(v.id) === id);
    if (!main) return [];
    const qty = Number(panel.dataset.count) === 1 ? Number(productQuantity?.value ?? 1) : 1;
    return [{...entry(product,main),qty}, ...[...extras.querySelectorAll('select')].map(s => variants.get(s.value))];
  };
  let revision = 0;
  function update(clearEstimate = true) {
    if (clearEstimate) {
      revision++;
      output.textContent = '';
    }
    const items = selected();
    const qty = items.reduce((sum,i) => sum+i.qty,0);
    const amount = items.reduce((sum,i) => sum+i.price*i.qty,0);
    const total = packTotal(amount,qty);
    preview.textContent = qty ? `${rupees(total)} for this selection${total < amount ? ' · Save '+rupees(amount-total) : ''}` : '';
    productAddToBag.textContent = !product.in_stock ? 'Sold out' : panel.dataset.count === '1' ? 'Add to bag' : `Add ${qty} dresses to bag`;
    for (const select of extras.querySelectorAll('select')) {
      const item = variants.get(select.value);
      select.previousElementSibling.src = item.image_url;
    }
  }
  function choose(count, restore = []) {
    panel.dataset.count = count;
    buttons.forEach(b => b.setAttribute('aria-pressed', String(Number(b.dataset.count) === count)));
    const quantityRow = productQuantity?.closest('.product-popup-quantity');
    if (quantityRow) quantityRow.style.display = count > 1 ? 'none' : '';
    if (count > 1) setProductQuantity(1,true);
    extras.replaceChildren();
    for (let index=0; index<count-1; index++) {
      const row = document.createElement('div');
      const select = document.createElement('select');
      select.setAttribute('aria-label', `Dress ${index+2} and size`);
      for (const [id,item] of variants) select.add(new Option(`${item.name} · ${item.size} · ${rupees(item.price)}`,id));
      const p = related[index];
      const size = productSizes.querySelector('.selected')?.dataset.size;
      select.value = variants.has(restore[index]) ? restore[index] : String((p.variants.find(v => v.size===size) || p.variants[0]).id);
      const photo = new Image();
      photo.alt = '';
      row.append(photo,select);
      extras.append(row);
    }
    update();
  }
  buttons.forEach((b,i) => {
    b.disabled = !product.in_stock || related.length < i;
    b.onclick = () => choose(i+1);
  });
  extras.onchange = update;
  productSizes.onclick = update;
  if (productQuantityIncrease) productQuantityIncrease.onclick = productQuantityDecrease.onclick = update;
  choose(buttons[selectedPack-1]?.disabled ? 1 : selectedPack, previous);
  panel.querySelector('input').value = pin;
  panel.querySelector('input').oninput = () => { revision++; output.textContent=''; };
  panel.querySelector('form').onsubmit = async event => {
    event.preventDefault();
    const request = ++revision;
    output.textContent = 'Checking…';
    try {
      const response = await fetch('/api/store/delivery',{method:'POST',headers:{'Content-Type':'application/json'},
        body:JSON.stringify({pincode:panel.querySelector('input').value,items:selected().map(({product_id,qty})=>({product_id,qty}))})});
      const data = await response.json();
      if (request === revision) output.textContent = response.ok ?
        `${data.region ? [data.region.district,data.region.state].filter(Boolean).join(', ')+' · ' : ''}Estimated arrival ${data.delivery} · ${data.shipping ? rupees(data.shipping) : 'Free shipping'} for this selection. Holidays may affect delivery.` : data.error;
    } catch { if (request === revision) output.textContent = 'Delivery estimate unavailable. Try again.'; }
  };
  panel.catalogSignature = signature;
  panel.updateSelection = update;
  panel.addSelection = () => addDressSelection(selected());
  return panel.addSelection;
}

function openProductPopup(product, recordView = true) {
  const refreshing = !recordView && currentProduct?.id === product.id;
  const previousSize = refreshing ? productSizes.querySelector('.size-option.selected')?.dataset.productId : null;
  currentProduct = product;
  if (recordView) trackProductView(product.name);
  productName.textContent = product.name;
  const fabricColor = document.getElementById('product-fabric-color');
  if (fabricColor) {
    fabricColor.textContent = product.color_note
      || (product.name === 'Indigo Arrows' ? 'Royal Navy Blue with champagne pant with blue gold zari' : '')
      || product.color || 'As shown in product images';
  }
  productPrice.innerHTML = `${priceMarkup(product.price, product.discounted_price)}${Number(product.discounted_price) < Number(product.price) ? '<span class="discount-label">Discounted</span>' : ''}`;
  productDesc.textContent = product.details || `${product.name} – a ${product.color ? String(product.color).toLowerCase() + ' ' : ''}kurta set from Thugile & Threads, tailored with care.`;
  loadProductReviews(product);

  const availableSizes = product.available_sizes || [];
  const sizes = [...new Set(['S', 'M', 'L', 'XL', '2XL', '3XL', '4XL', ...availableSizes, ...(product.sold_out_sizes || [])].map(normalizeCatalogSize))];
  productSizes.innerHTML = sizes.map(s => {
    const variant = (product.variants || []).find(item => normalizeCatalogSize(item.size) === s);
    return `<button class="size-option${variant ? '' : ' unavailable'}" data-size="${escapeHtml(s)}" data-product-id="${variant ? variant.id : ''}" ${variant ? '' : 'disabled'}>${escapeHtml(s)}</button>`;
  }).join('');
  const availableButtons = [...productSizes.querySelectorAll('.size-option:not(:disabled)')];
  const initialSize = availableButtons.find(button => button.dataset.productId === previousSize) || availableButtons[0];
  initialSize?.classList.add('selected');
  productSizes.querySelectorAll('.size-option').forEach(button => {
    button.setAttribute('aria-label', `${product.name}, size ${button.dataset.size}`);
    button.setAttribute('aria-pressed', String(button === initialSize));
  });
  if (productQuantity) {
    const quantity = initialSize
      ? (initialSize.dataset.productId === previousSize ? Number(productQuantity.value) : 1)
      : 0;
    setProductQuantity(quantity, Boolean(initialSize));
  }
  productSizes.querySelectorAll('.size-option').forEach(btn => {
    btn.addEventListener('click', () => {
      productSizes.querySelectorAll('.size-option').forEach(b => {
        b.classList.remove('selected');
        b.setAttribute('aria-pressed', 'false');
      });
      btn.classList.add('selected');
      btn.setAttribute('aria-pressed', 'true');
    });
  });

  const productImage = imageFor(product.image_url, 0, product.name);
  const images = [...new Set(product.image_variants?.length ? product.image_variants : productImageVariants(productImage))];
  if (!refreshing || currentImageIndex >= images.length) currentImageIndex = 0;
  const renderPhotos = () => {
    const main = images[currentImageIndex];
    productMainImage.innerHTML = `<img src="${main}" alt="${escapeHtml(productImageAlt(product, main))}" tabindex="0" role="button" aria-label="Enlarge product photo">`;
    productImageStack.innerHTML = images.filter(img => img !== main).map(img => `
      <img class="product-stack-image" tabindex="0" role="button" aria-label="Enlarge product photo" src="${img}" alt="${escapeHtml(productImageAlt(product, img))}" loading="lazy">
    `).join('');
  };
  renderPhotos();
  productThumbnails.innerHTML = images.map((img, i) => `
    <button class="thumb ${i === currentImageIndex ? 'active' : ''}" type="button" data-index="${i}" aria-label="Show ${escapeHtml(product.name)} photo ${i + 1}" aria-pressed="${i === currentImageIndex}">
      <img src="${img}" alt="" loading="lazy">
    </button>
  `).join('');

  const selectProductImage = (imageControl) => {
      currentImageIndex = Number(imageControl.dataset.index);
      renderPhotos();
      productThumbnails.querySelectorAll('.thumb').forEach(t => {
        t.classList.remove('active');
        t.setAttribute('aria-pressed', 'false');
      });
      const activeThumb = productThumbnails.querySelector(`.thumb[data-index="${currentImageIndex}"]`);
      activeThumb?.classList.add('active');
      activeThumb?.setAttribute('aria-pressed', 'true');
      imageControl.scrollIntoView({ behavior: 'smooth', block: 'nearest', inline: 'center' });
  };
  productThumbnails.querySelectorAll('.thumb').forEach(thumb => thumb.addEventListener('click', () => selectProductImage(thumb)));

  productAddToBag.disabled = product.in_stock === false;
  productAddToBag.textContent = product.in_stock === false ? 'Sold out' : 'Add to bag';
  let notifyButton = document.getElementById('product-notify-available');
  if (!notifyButton) {
    notifyButton = document.createElement('button');
    notifyButton.id = 'product-notify-available';
    notifyButton.className = 'notify-available-btn';
    notifyButton.textContent = 'Notify when available';
    productAddToBag.after(notifyButton);
  }
  notifyButton.hidden = product.in_stock !== false;
  notifyButton.onclick = () => requestAvailability(product.id, notifyButton);
  productAddToBag.onclick = setupDressPacks(product, refreshing);

  productWishlistBtn.onclick = () => toggleWishlist(product);
  updateWishlistUI();

  if (isProductPage) return;
  productOverlay.classList.add('open');
  document.body.style.overflow = 'hidden';
}

document.addEventListener('account-updated', () => {
  if (currentProduct) loadProductReviews(currentProduct);
});

const productQuantity = document.getElementById('product-quantity');
const productQuantityDecrease = document.getElementById('product-quantity-decrease');
const productQuantityIncrease = document.getElementById('product-quantity-increase');
function selectedProductSize() {
  const size = productSizes.querySelector('.size-option.selected:not(:disabled)');
  if (!size) {
    toast.textContent = 'Please select a size';
    toast.classList.add('show');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => toast.classList.remove('show'), 2600);
  }
  return size;
}

function updateProductQuantity(delta) {
  if (!productQuantity) return;
  if (delta > 0) {
    if (!selectedProductSize()) return;
    if (!currentUser) {
      openAuthModal();
      return;
    }
  }
  const next = Math.max(0, Math.min(100, Number(productQuantity.value) + delta));
  setProductQuantity(next, true);
}

function setProductQuantity(quantity, sizeAvailable) {
  productQuantity.value = String(quantity);
  productQuantityDecrease.disabled = quantity === 0;
  productQuantityIncrease.disabled = !sizeAvailable || quantity === 100;
  productAddToBag.setAttribute('aria-disabled', String(!sizeAvailable || quantity === 0));
}
if (productQuantityDecrease) productQuantityDecrease.addEventListener('click', () => updateProductQuantity(-1));
if (productQuantityIncrease) productQuantityIncrease.addEventListener('click', () => updateProductQuantity(1));

function closeProductPopup() {
  if (isProductPage) return;
  if (productOverlay) productOverlay.classList.remove('open');
  document.body.style.overflow = '';
  currentProduct = null;
}

let selectedCatalogSize = '';
let selectedCatalogColor = '';
let catalogPriceMin = 0;
let catalogPriceMax = Infinity;
let catalogFilterProducts = [];
let lastCatalogSignature = null;
const normalizeCatalogSize = size => String(size).trim().toUpperCase().replace(/^XXL$/, '2XL').replace(/^XXXL$/, '3XL').replace(/^XXXXL$/, '4XL');
const catalogPrice = product => Number(product.discounted_price || product.price) || 0;
function hasCatalogFilters() {
  return Boolean(selectedCatalogSize || selectedCatalogColor || catalogPriceMin > 0 || Number.isFinite(catalogPriceMax));
}
function filterCatalogBySize(products) {
  return products.filter(product =>
    (!selectedCatalogSize || (product.available_sizes || []).some(size => normalizeCatalogSize(size) === selectedCatalogSize)) &&
    (!selectedCatalogColor || (product.color || '').trim().toLowerCase() === selectedCatalogColor) &&
    catalogPrice(product) >= catalogPriceMin && catalogPrice(product) <= catalogPriceMax
  );
}
function mountSizeFilters(anchor, products, onChange, extraContent = []) {
  if (!anchor || anchor.closest('.catalog-layout')) return;
  const layout = document.createElement('div');
  layout.className = 'catalog-layout';
  const sidebar = document.createElement('aside');
  sidebar.className = 'catalog-size-filter';
  sidebar.setAttribute('aria-label', 'Filter products by size, color and price');
  const sizes = ['XS', 'S', 'M', 'L', 'XL', 'XXL', '3XL', '4XL'];
  const ceiling = Math.max(1, ...products.map(catalogPrice).map(Math.ceil));
  const colors = [...new Map(products.filter(p => p.color?.trim()).map(p => [p.color.trim().toLowerCase(), p.color.trim()])).entries()].sort((a,b) => a[1].localeCompare(b[1]));
  const option = (group, value, label, count) => `<label class="catalog-size-option"><input type="radio" name="catalog-${group}" value="${escapeHtml(value)}" ${value === '' ? 'checked' : ''}><span>${escapeHtml(label)}</span><small>(${count})</small></label>`;
  sidebar.innerHTML = `<div class="catalog-filter-heading"><strong>Filters</strong><button type="button" class="catalog-filter-reset">Reset</button></div>
    <fieldset><legend>Price</legend><input class="catalog-price-slider" type="range" aria-label="Maximum price" min="0" max="${ceiling}" value="${ceiling}" step="1"><div class="catalog-price-inputs"><label>From ₹<input name="catalog-min-price" type="number" aria-label="Minimum price" min="0" max="${ceiling}" value="0" step="1"></label><label>To ₹<input name="catalog-max-price" type="number" aria-label="Maximum price" min="0" max="${ceiling}" value="${ceiling}" step="1"></label></div></fieldset>
    <fieldset><legend>Size</legend>${option('size', '', 'All sizes', products.length)}${sizes.map(size => option('size', size, size, products.filter(product => (product.available_sizes || []).some(value => normalizeCatalogSize(value) === size)).length)).join('')}</fieldset>
    <fieldset><legend>Color</legend>${option('color', '', 'All colors', products.length)}${colors.map(([value,label]) => option('color', value, label, products.filter(p => (p.color || '').trim().toLowerCase() === value).length)).join('')}</fieldset>`;
  const content = document.createElement('div');
  content.className = 'catalog-content';
  anchor.before(layout);
  layout.append(sidebar, content);
  content.append(anchor, ...extraContent);
  const slider = sidebar.querySelector('.catalog-price-slider');
  const minInput = sidebar.querySelector('[name="catalog-min-price"]');
  const maxInput = sidebar.querySelector('[name="catalog-max-price"]');
  sidebar.addEventListener('change', event => {
    if (event.target.name === 'catalog-size') selectedCatalogSize = event.target.value;
    else if (event.target.name === 'catalog-color') selectedCatalogColor = event.target.value;
    else if (event.target === minInput || event.target === maxInput || event.target === slider) {
      if (event.target === slider) maxInput.value = slider.value;
      let low = Math.max(0, Math.min(ceiling, Number(minInput.value) || 0));
      let high = Math.max(0, Math.min(ceiling, Number(maxInput.value) || 0));
      if (low > high) { if (event.target === minInput) high = low; else low = high; }
      minInput.value = low; maxInput.value = high; slider.value = high;
      catalogPriceMin = low; catalogPriceMax = high === ceiling ? Infinity : high;
    } else return;
    onChange();
  });
  sidebar.querySelector('.catalog-filter-reset').addEventListener('click', () => {
    selectedCatalogSize = ''; selectedCatalogColor = ''; catalogPriceMin = 0; catalogPriceMax = Infinity;
    sidebar.querySelectorAll('input[type="radio"]').forEach(input => { input.checked = input.value === ''; });
    minInput.value = 0; maxInput.value = ceiling; slider.value = ceiling;
    onChange();
  });
}

function productImageAlt(product, src) {
  return product.image_alt?.[src] || product.name;
}

function catalogCardImages(product, index) {
  const images = Array.isArray(product.image_variants) ? product.image_variants.filter(Boolean) : [];
  if (!images.length) return [imageFor(product.image_url, index, product.name)];
  const coverIndex = index % images.length;
  return [...images.slice(coverIndex), ...images.slice(0, coverIndex)];
}

function recentCatalogIds(products) {
  const now = Date.now();
  return new Set([...products]
    .filter(product => {
      const age = now - Date.parse(product.created_at);
      return Number.isFinite(age) && age >= 0 && age <= 30 * 24 * 60 * 60 * 1000 && product.in_stock;
    })
    .sort((a, b) => Date.parse(b.created_at) - Date.parse(a.created_at) || b.id - a.id)
    .slice(0, 3).map(product => product.id));
}

function renderCatalogCard(product, index, recentIds) {
    const colorDescription = (product.color || '').toLowerCase();
    const badgeTone = /pink|rose|red|peach|coral|mauve/.test(colorDescription) ? 'slate'
      : /blue|teal|turquoise|green|aqua|navy/.test(colorDescription) ? 'red' : 'blue';
    const details = [product.color, product.category].filter(Boolean).join(' · ') || 'Made with care';
    const action = product.in_stock
      ? `<button data-item="${escapeHtml(product.name)}" data-price="${discountedPrice(product.price, product.discounted_price)}">Add to bag</button>`
      : '<button class="sold-out-button" disabled>Sold out</button>';
    const tag = product.in_stock ? '' : '<span class="sold-out-overlay">Sold out</span>';
    const availableSizes = product.available_sizes || [];
    const sizeOptions = [...new Set(['S', 'M', 'L', 'XL', '2XL', '3XL', '4XL', ...availableSizes, ...(product.sold_out_sizes || [])].map(normalizeCatalogSize))].map(s => {
      const variant = (product.variants || []).find(item => normalizeCatalogSize(item.size) === s);
      return `<button type="button" class="size-option${variant ? '' : ' unavailable'}" aria-label="${escapeHtml(product.name)}, size ${escapeHtml(s)}" aria-pressed="false" data-size="${escapeHtml(s)}" data-product-id="${variant ? variant.id : ''}" data-price="${variant ? discountedPrice(variant.price, variant.discounted_price) : ''}" ${variant ? '' : 'disabled'}>${escapeHtml(s)}</button>`;
    }).join('');
    const [cover, ...otherImages] = catalogCardImages(product, index);
    const hoverImages = [cover, ...otherImages].join(',');
    const hoverAlt = JSON.stringify([cover, ...otherImages].map(src => productImageAlt(product, src)));
    return `<article class="product${product.in_stock === false ? ' sold-out' : ''}">
      <div class="product-image">
        <img src="${escapeHtml(cover)}" data-hover-images="${escapeHtml(hoverImages)}" data-hover-alt="${escapeHtml(hoverAlt)}" alt="${escapeHtml(productImageAlt(product, cover))}" loading="lazy">
        ${recentIds.has(product.id) ? `<span class="product-new-badge" data-tone="${badgeTone}">New arrival</span>` : ''}${tag}
      </div>
      <div class="product-info">
        <div class="product-card-copy">
          <h3><a class="product-link" href="${escapeHtml(productUrl(product))}" title="${escapeHtml(product.name)}">${escapeHtml(product.name)}</a></h3>
          <span class="product-card-price">${priceMarkup(product.price, product.discounted_price)}</span>
          <p>${escapeHtml(details)}</p>
        </div>
        <div class="product-card-sizes">${sizeOptions}</div>
        <div class="product-card-actions">
          <button class="size-guide-btn" data-item="${escapeHtml(product.name)}">Size Guide</button>
          <div class="buy">${action}</div>
        </div>
        ${product.in_stock === false ? `<button class="notify-available-btn" data-product-id="${product.id}">Notify when available</button>` : ''}
      </div>
    </article>`;
}

function renderProducts(products) {
  if (!grid) return;
  if (!products.length) {
    grid.innerHTML = '<p class="empty-shop">No products are available in this size.</p>';
    return;
  }
  const recentIds = recentCatalogIds(catalogFilterProducts);
  grid.innerHTML = products.map((product, index) => renderCatalogCard(product, index, recentIds)).join('');
  observeReveals();
  setupImageHoverSlides();
}

function setupImageHoverSlides() {
  document.querySelectorAll('.collection-card img, .product-image img').forEach(image => {
    if (image.dataset.hoverSlidesReady === 'true') return;
    const customHoverImages = (image.dataset.hoverImages || '').split(',').map(src => src.trim()).filter(Boolean);
    const variantsPromise = customHoverImages.length
      ? Promise.resolve(customHoverImages)
      : Promise.resolve(knownImageVariants(image.currentSrc || image.src));
    variantsPromise.then(variants => {
      if (variants.length < 2) return;
      image.dataset.hoverSlidesReady = 'true';
      const altTexts = JSON.parse(image.dataset.hoverAlt || '[]');
      let index = 0;
      let timer = null;
      const stop = () => {
        clearInterval(timer);
        timer = null;
        index = 0;
        image.src = variants[0];
        if (altTexts.length) image.alt = altTexts[0];
      };
      const start = () => {
        if (timer || document.hidden || !image.isConnected) return;
        timer = setInterval(() => {
          if (!image.isConnected) { stop(); return; }
          index = (index + 1) % variants.length;
          image.src = variants[index];
          if (altTexts.length) image.alt = altTexts[index];
        }, 1800);
      };
      const touch = window.matchMedia('(hover: none), (pointer: coarse)');
      const card = image.closest('.collection-card, .product-image');
      card?.addEventListener('mouseenter', () => { if (!touch.matches) start(); });
      card?.addEventListener('mouseleave', () => { if (!touch.matches) stop(); });
      let visible = false;
      const sync = () => { if (touch.matches && visible && !document.hidden) start(); else stop(); };
      const observer = new IntersectionObserver(entries => {
        visible = entries[0].isIntersecting;
        sync();
      }, { threshold: 0.25 });
      observer.observe(image);
      document.addEventListener('visibilitychange', sync);
      touch.addEventListener('change', sync);
    });
  });
}
window.setupImageHoverSlides = setupImageHoverSlides;

function sortProducts(products, sort) {
  const sorted = [...products];
  const views = viewCounts();
  if (sort === 'price-low') return sorted.sort((a, b) => Number(a.price) - Number(b.price));
  if (sort === 'price-high') return sorted.sort((a, b) => Number(b.price) - Number(a.price));
  if (sort === 'views') return sorted.sort((a, b) => (Number(views[b.name]) || 0) - (Number(views[a.name]) || 0));
  if (sort === 'discounts') return sorted.sort((a, b) => Number(b.price) - Number(a.price));
  return sorted;
}

function renderNewLaunches(products) {
  if (!newLaunchesTrack) return;

  const launches = Array.isArray(products) ? products : [];
  const section = newLaunchesTrack.closest('.new-launches-section');
  if (!launches.length) {
    newLaunchesTrack.replaceChildren();
    if (section) {
      section.hidden = false;
      section.classList.add('visible');
    }
    return;
  }
  if (section) {
    section.hidden = false;
    section.classList.add('visible');
  }

  const renderLaunchSet = (setIndex) => `
    <div class="new-launch-set" ${setIndex ? 'aria-hidden="true"' : ''}>
      ${launches.map((product, index) => `
        <button class="new-launch-card" type="button" data-product-index="${index}" data-set-index="${setIndex}" aria-label="View ${escapeHtml(product.name)}" ${setIndex ? 'tabindex="-1"' : ''}>
          <span class="new-launch-image"><img src="${escapeHtml(catalogCardImages(product, index + 1)[0])}" alt="" loading="lazy"></span>
          <span class="new-launch-copy"><strong>${escapeHtml(product.name)}</strong><small class="new-launch-price">${priceMarkup(product.price, product.discounted_price)}</small></span>
        </button>
      `).join('')}
    </div>
  `;

  newLaunchesTrack.innerHTML = `${renderLaunchSet(0)}${renderLaunchSet(1)}`;
  const firstSet = newLaunchesTrack.querySelector('.new-launch-set');
  if (firstSet) {
    // Keep the marquee speed consistent as catalog items are archived or restored.
    newLaunchesTrack.style.setProperty('--new-launch-duration', `${Math.max(18, firstSet.scrollWidth / 90)}s`);
  }

  newLaunchesTrack.querySelectorAll('.new-launch-card').forEach(card => {
    card.addEventListener('click', () => {
      const product = launches[Number(card.dataset.productIndex)];
      if (product) window.location.href = productUrl(product);
    });
  });
}

async function loadCatalog(retries = 3) {
  if (!grid) return;
  try {
    const response = await fetch('/api/store/products', { cache: 'no-store' });
    if (!response.ok) throw new Error('Catalog unavailable');
    const { products } = await response.json();
    const latestProducts = products || [];
    const catalogSignature = JSON.stringify(latestProducts);
    const catalogChanged = catalogSignature !== lastCatalogSignature;
    searchProducts = latestProducts;
    catalogFilterProducts = latestProducts;
    if (currentProduct && productOverlay?.classList.contains('open')) {
      const refreshedProduct = searchProducts.find(item => item.name === currentProduct.name && item.color === currentProduct.color);
      if (refreshedProduct) openProductPopup(refreshedProduct, false);
    }
    if (catalogChanged) {
      lastCatalogSignature = catalogSignature;
      const refreshProducts = () => renderProducts(sortProducts(filterCatalogBySize(catalogFilterProducts), productSort?.value || 'newest'));
      if (productSort) productSort.onchange = refreshProducts;
      refreshProducts();
      renderNewLaunches(latestProducts);
    }
  } catch (error) {
    if (retries > 0) {
      await new Promise(r => setTimeout(r, 1000));
      return loadCatalog(retries - 1);
    }
    console.error('Failed to load catalog after retries:', error);
    if (!lastCatalogSignature) {
      grid.innerHTML = '<p class="empty-shop">Collections could not be loaded. <button type="button" class="catalog-retry">Try again</button></p>';
      grid.querySelector('.catalog-retry').addEventListener('click', () => {
        grid.innerHTML = '<p class="catalog-loading">Loading collections…</p>';
        loadCatalog();
      });
    }
  }
}

function handleProductCardClick(event) {
    const notifyButton = event.target.closest('.notify-available-btn');
    if (notifyButton) {
      requestAvailability(Number(notifyButton.dataset.productId), notifyButton);
      return;
    }
    const productImage = event.target.closest('.product-image');
    const productName = event.target.closest('.product-info h3');
    const sizeBtn = event.target.closest('.size-guide-btn');
    const addBtn = event.target.closest('.buy button[data-item]');
    const sizeOption = event.target.closest('.product-card-sizes .size-option');

    if (sizeOption) {
      const card = sizeOption.closest('.product');
      card.querySelectorAll('.product-card-sizes .size-option').forEach(b => {
        b.classList.remove('selected');
        b.setAttribute('aria-pressed', 'false');
      });
      sizeOption.classList.add('selected');
      sizeOption.setAttribute('aria-pressed', 'true');
      return;
    }
    if (sizeBtn) {
      const sizeGuideOverlay = document.getElementById('size-guide-overlay');
      if (sizeGuideOverlay) {
        sizeGuideOverlay.classList.add('open');
        document.body.style.overflow = 'hidden';
      }
      return;
    }
    if (addBtn) {
      const card = addBtn.closest('.product');
      const selectedSize = card.querySelector('.product-card-sizes .size-option.selected');
      if (!selectedSize) {
        toast.textContent = 'Please select a size';
        toast.classList.add('show');
        clearTimeout(toastTimer);
        toastTimer = setTimeout(() => toast.classList.remove('show'), 2600);
        return;
      }
      const price = selectedSize.dataset.price || addBtn.dataset.price || 0;
      const cardImg = card.querySelector('.product-image img');
      const image_url = cardImg ? cardImg.src : '';
      addToBag(addBtn.dataset.item, price, selectedSize.dataset.size, image_url, 1, Number(selectedSize.dataset.productId));
      return;
    }

    if (productImage || productName) {
      if (event.target.closest('a.product-link')) return;
      const link = (productImage || productName).closest('.product')?.querySelector('a.product-link');
      if (link) { window.location.href = link.href; return; }
    }
    let product = null;
    if (productImage || productName) {
      const article = (productImage || productName).closest('.product');
      if (article) {
        const nameEl = article.querySelector('.product-info h3');
        const priceEl = article.querySelector('.buy strong');
        const imgEl = article.querySelector('.product-image img');
        const detailsEl = article.querySelector('.product-info p');
        const sizeButtons = article.querySelectorAll('.product-card-sizes .size-option:not(.unavailable)');
        const name = nameEl?.textContent?.trim() || '';
        const priceText = priceEl?.textContent?.trim() || '';
        const displayedPrice = parseFloat(priceText.replace(/[^0-9.]/g, '')) || 0;
        const image_url = imgEl?.src || '';
        const details = detailsEl?.textContent?.trim() || '';
        const availableSizes = Array.from(sizeButtons).map(btn => btn.dataset.size).filter(Boolean);
        product = searchProducts.find(item => item.name === name) || {
          name,
          price: Math.round(displayedPrice / 0.9),
          image_url,
          details,
          available_sizes: availableSizes
        };
      }
    }
    if (product) {
      openProductPopup(product);
    }
}

document.addEventListener('click', event => {
  if (!event.target.closest('.product')) return;
  handleProductCardClick(event);
});

if (cartItems) {
  cartItems.addEventListener('click', event => {
    const btn = event.target.closest('.cart-item-remove');
    if (!btn) return;
    removeFromBag(Number(btn.dataset.idx));
  });
}

if (checkoutBtn) {
  checkoutBtn.addEventListener('click', () => {
    if (bag.length) {
      closeCart();
      sessionStorage.removeItem('selected_address_id');
      setTimeout(() => { window.location.href = '/shop/shipping'; }, 350);
    }
  });
}
if (bagBtn) bagBtn.addEventListener('click', openCart);
if (cartClose) cartClose.addEventListener('click', closeCart);
if (cartOverlay) cartOverlay.addEventListener('click', closeCart);

const wishlistBtnHeader = document.querySelector('.wishlist-btn-header');
if (wishlistBtnHeader) wishlistBtnHeader.addEventListener('click', () => {
  if (!currentUser) {
    openAuthModal();
    return;
  }
  openWishlist();
});
if (wishlistClose) wishlistClose.addEventListener('click', closeWishlist);
if (wishlistOverlay) wishlistOverlay.addEventListener('click', closeWishlist);

document.addEventListener('keydown', event => {
  if (event.key === 'Escape') {
    if (cartSidebar && cartSidebar.classList.contains('open')) closeCart();
    if (productOverlay && productOverlay.classList.contains('open')) closeProductPopup();
    if (sizeGuideOverlay && sizeGuideOverlay.classList.contains('open')) closeSizeGuide();
    if (authOverlay && authOverlay.classList.contains('open')) closeAuthModal();
    if (wishlistSidebar && wishlistSidebar.classList.contains('open')) closeWishlist();
  }
});

const newsletterForm = document.querySelector('.newsletter form');
if (newsletterForm) {
  newsletterForm.addEventListener('submit', async event => {
    event.preventDefault();
    const emailInput = newsletterForm.querySelector('input[type="email"]');
    const email = emailInput.value.trim();
    if (!email) return;
    try {
      const res = await fetch('/api/newsletter/subscribe', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email })
      });
      const data = await res.json();
      if (res.ok) {
        toast.textContent = 'You\'re on the list — thank you.';
      } else {
        toast.textContent = data.error || 'Subscription failed';
      }
    } catch {
      toast.textContent = 'Network error — please try again';
    }
    toast.classList.add('show');
    clearTimeout(toastTimer); toastTimer = setTimeout(() => toast.classList.remove('show'), 2600);
    newsletterForm.reset();
  });
}

const contactForm = document.getElementById('contact-form');
const contactLogin = document.getElementById('contact-login');
contactLogin?.addEventListener('click', openAuthModal);
if (contactForm) {
  const topics = JSON.parse(document.getElementById('contact-subtopics').textContent);
  const options = document.getElementById('contact-options');
  const choice = document.getElementById('contact-choice');
  const compose = document.getElementById('contact-compose');
  const message = document.getElementById('contact-message');
  const status = document.getElementById('contact-form-status');
  const submitButton = contactForm.querySelector('button[type="submit"]');
  let orderRequest;

  function showMessage(visible) {
    compose.hidden = message.disabled = !visible;
    submitButton.disabled = !visible || !message.value.trim();
  }
  message.addEventListener('input', () => showMessage(true));
  choice.addEventListener('change', () => showMessage(Boolean(choice.value)));

  async function selectTopic() {
    orderRequest?.abort();
    const topic = contactForm.elements.topic.value;
    status.textContent = '';
    status.classList.remove('is-error');
    options.hidden = choice.disabled = true;
    choice.replaceChildren(new Option('Select…', ''));
    showMessage(false);
    const isOrder = topic === 'Order or delivery';
    if (!isOrder && !topics[topic].length) {
      showMessage(true);
      return;
    }
    choice.name = isOrder ? 'order_number' : 'detail';
    document.getElementById('contact-choice-label').textContent =
      isOrder ? 'Choose your order' : 'What do you need help with?';
    if (isOrder) {
      const controller = new AbortController();
      orderRequest = controller;
      status.textContent = 'Loading your orders…';
      try {
        const response = await fetch('/api/orders', { signal: controller.signal });
        if (!response.ok) throw new Error();
        const { orders } = await response.json();
        if (controller.signal.aborted) return;
        if (!orders.length) {
          status.textContent = 'No orders found. Choose “Something else” if you need help finding an order.';
          return;
        }
        for (const order of orders) {
          const date = new Date(order.created_at).toLocaleDateString('en-IN');
          choice.add(new Option(`${order.order_number} · ${date} · ₹${order.total_amount}`, order.order_number));
        }
        status.textContent = '';
      } catch {
        if (controller.signal.aborted) return;
        status.textContent = 'Unable to load orders. ';
        const retry = document.createElement('button');
        retry.type = 'button';
        retry.textContent = 'Try again';
        retry.onclick = selectTopic;
        status.append(retry);
        return;
      }
    } else {
      for (const detail of topics[topic]) choice.add(new Option(detail, detail));
    }
    options.hidden = choice.disabled = false;
  }
  contactForm.querySelectorAll('[name="topic"]').forEach(input => input.addEventListener('change', selectTopic));
  if (contactForm.elements.topic.value) selectTopic();

  contactForm.addEventListener('submit', async event => {
    event.preventDefault();
    if (compose.hidden || submitButton.disabled) return;
    const formData = new FormData(contactForm);
    const payload = Object.fromEntries(formData.entries());
    const controls = Array.from(contactForm.elements).filter(control => !control.disabled);
    controls.forEach(control => control.disabled = true);
    status.textContent = 'Sending your note…';
    status.classList.remove('is-error');

    try {
      const response = await fetch('/api/contact', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      });
      const data = await response.json();
      if (response.status === 401) {
        location.reload();
        return;
      }
      if (!response.ok) {
        status.textContent = data.error || 'We couldn’t send your note. Please try again.';
        status.classList.add('is-error');
        return;
      }
      status.textContent = data.message || 'Thank you — your message is on its way.';
      contactForm.reset();
      options.hidden = true;
      compose.hidden = true;
    } catch {
      status.textContent = 'Network error — please try again or email us directly.';
      status.classList.add('is-error');
    } finally {
      controls.forEach(control => control.disabled = false);
      choice.disabled = options.hidden;
      showMessage(!compose.hidden);
    }
  });
}

if (productPopupClose) {
  productPopupClose.addEventListener('click', closeProductPopup);
}
if (productOverlay) {
  productOverlay.addEventListener('click', (e) => {
    if (e.target === productOverlay) closeProductPopup();
  });
}

const sizeGuideOverlay = document.getElementById('size-guide-overlay');
const sizeGuidePopup = document.getElementById('size-guide-popup');
const sizeGuideClose = document.getElementById('size-guide-close');
const sizeGuideLink = document.getElementById('size-guide-link');

function openSizeGuide() {
  if (sizeGuideOverlay) {
    sizeGuideOverlay.classList.add('open');
    document.body.style.overflow = 'hidden';
  }
}
function closeSizeGuide() {
  if (sizeGuideOverlay) {
    sizeGuideOverlay.classList.remove('open');
    document.body.style.overflow = '';
  }
}
if (sizeGuideLink) {
  sizeGuideLink.addEventListener('click', (e) => {
    e.preventDefault();
    openSizeGuide();
  });
}
if (sizeGuideClose) {
  sizeGuideClose.addEventListener('click', closeSizeGuide);
}
if (sizeGuideOverlay) {
  sizeGuideOverlay.addEventListener('click', (e) => {
    if (e.target === sizeGuideOverlay) closeSizeGuide();
  });
}

const parallax = document.querySelectorAll('.parallax');
const prefersReducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)');
function moveParallax(){ parallax.forEach(el => {
  const isHero = el.classList.contains('hero-image');
  if (prefersReducedMotion.matches || (el.classList.contains('quote-image') && window.matchMedia('(max-width:640px)').matches)) {
    el.style.transform = 'none';
    return;
  }
  const rect = el.parentElement.getBoundingClientRect();
  const speed = Number(el.dataset.speed);
  const translateY = (rect.top + rect.height / 2) * speed;
  if (isHero) {
    const progress = Math.min(1, Math.max(0, -rect.top / Math.max(rect.height, 1)));
    const rotateX = 1.2 - progress * 2.4;
    const rotateY = -3 + progress * 6;
    const zoom = 1.06 + progress * 0.1;
    el.style.transform = `translate3d(0, ${translateY}px, 0) rotateX(${rotateX}deg) rotateY(${rotateY}deg) scale(${zoom})`;
    return;
  }
  el.style.transform = `translateY(${translateY}px)`;
}); }
let parallaxFrame = 0;
function scheduleParallax(){
  if (parallaxFrame) return;
  parallaxFrame = requestAnimationFrame(() => {
    parallaxFrame = 0;
    moveParallax();
  });
}
moveParallax(); window.addEventListener('scroll', scheduleParallax, {passive:true});
window.addEventListener('resize', scheduleParallax, {passive:true});
prefersReducedMotion.addEventListener('change', scheduleParallax);

document.querySelectorAll('[data-before-after]').forEach(compare => {
  const range = compare.querySelector('.before-after-range');
  if (!range) return;
  const updateCompare = () => {
    compare.style.setProperty('--before-after-position', `${range.value}%`);
  };
  range.addEventListener('input', updateCompare);
  updateCompare();
  const mobile = window.matchMedia('(hover: none), (pointer: coarse)');
  const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)');
  let timer = null, visible = false, direction = 1, interacting = false;
  const stop = () => { clearInterval(timer); timer = null; };
  const sync = () => {
    stop();
    if (!mobile.matches || reducedMotion.matches || !visible || document.hidden || interacting) return;
    timer = setInterval(() => {
      let value = Number(range.value) + direction * 2;
      if (value >= 90 || value <= 10) direction *= -1;
      range.value = String(Math.max(10, Math.min(90, value)));
      updateCompare();
    }, 100);
  };
  new IntersectionObserver(entries => { visible = entries[0].isIntersecting; sync(); }, {threshold: 0.25}).observe(compare);
  range.addEventListener('pointerdown', () => { interacting = true; stop(); });
  range.addEventListener('focus', () => { interacting = true; stop(); });
  range.addEventListener('blur', () => { interacting = false; sync(); });
  range.addEventListener('pointerup', () => { interacting = false; sync(); });
  range.addEventListener('pointercancel', () => { interacting = false; sync(); });
  document.addEventListener('visibilitychange', sync);
  mobile.addEventListener('change', sync);
  reducedMotion.addEventListener('change', sync);
});


function observeReveals() {
  const revealElements = document.querySelectorAll('.reveal:not(.visible)');
  const observer = new IntersectionObserver((entries) => {
    entries.forEach(entry => {
      if (entry.isIntersecting) {
        entry.target.classList.add('visible');
        observer.unobserve(entry.target);
      }
    });
  }, { threshold: 0.1, rootMargin: '0px 0px -30px 0px' });
  document.querySelectorAll('.reveal:not(.visible)').forEach(el => {
    const rect = el.getBoundingClientRect();
    const inView = rect.top < window.innerHeight && rect.bottom > 0;
    if (inView) {
      el.classList.add('visible');
    } else {
      observer.observe(el);
    }
  });
}
observeReveals();
loadCart();

// Google Identity Services (GIS) Sign in with Google
// See: https://codelabs.developers.google.com/codelabs/sign-in-with-google-button
function handleGoogleCredentialResponse(response) {
  const credential = response.credential;
  fetch('/api/auth/google', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ credential }),
  })
    .then(res => res.json())
    .then(async data => {
      if (data.user) {
        currentUser = data.user;
        updateAuthUI();
        await loadCartFromServer();
        await loadWishlistFromServer();
        closeAuthModal();
        if (pendingCartItem) {
          addToBag(
            pendingCartItem.name,
            pendingCartItem.price,
            pendingCartItem.size,
            pendingCartItem.image_url,
            pendingCartItem.quantity,
            pendingCartItem.product_id
          );
          pendingCartItem = null;
        } else if (pendingWishlistItem) {
          toggleWishlist(pendingWishlistItem);
          pendingWishlistItem = null;
        }
        toast.textContent = `Welcome, ${data.user.name}!`;
        toast.classList.add('show');
        clearTimeout(toastTimer);
        toastTimer = setTimeout(() => toast.classList.remove('show'), 2600);
      } else if (data.error) {
        toast.textContent = data.error || 'Google sign-in failed';
        toast.classList.add('show');
        clearTimeout(toastTimer);
        toastTimer = setTimeout(() => toast.classList.remove('show'), 2600);
      }
    })
    .catch(() => {
      toast.textContent = 'Network error during Google sign-in';
      toast.classList.add('show');
      clearTimeout(toastTimer);
      toastTimer = setTimeout(() => toast.classList.remove('show'), 2600);
    });
}

let googleSignInInitialized = false;
let googleButtonWidth = 0;
let googleButtonObserver = null;

function initGoogleSignIn() {
  const gIdOnload = document.getElementById('google-signin-config');
  const gIdSignin = document.getElementById('google-button-container');
  if (!gIdOnload || !gIdSignin || !window.google?.accounts?.id) return;

  if (!googleSignInInitialized) {
    google.accounts.id.initialize({
    client_id: gIdOnload.getAttribute('data-client_id'),
    callback: handleGoogleCredentialResponse,
    auto_select: false,
    cancel_on_tap_outside: false,
    });
    googleSignInInitialized = true;
  }

  const renderGoogleButton = () => {
    const width = Math.min(400, Math.floor(gIdSignin.getBoundingClientRect().width));
    if (!width || width === googleButtonWidth) return;
    googleButtonWidth = width;
    google.accounts.id.renderButton(gIdSignin, {
      type: 'standard', theme: 'outline', size: 'large',
      width: String(width), text: 'signin_with', shape: 'rectangular',
      logo_alignment: 'left',
    });
  };
  renderGoogleButton();
  if (!googleButtonObserver) {
    googleButtonObserver = new ResizeObserver(renderGoogleButton);
    googleButtonObserver.observe(gIdSignin);
  }
}

// Initialize Google sign-in when the GIS library loads
if (typeof google !== 'undefined') {
  initGoogleSignIn();
} else {
  window.addEventListener('load', () => {
    const checkGoogle = setInterval(() => {
      if (typeof google !== 'undefined') {
        clearInterval(checkGoogle);
        initGoogleSignIn();
      }
    }, 100);
  });
}


// ---------------------------------------------------------------
// AUTHENTICATION
// ---------------------------------------------------------------
let currentUser = null;
const authBtn = document.getElementById('auth-btn');
const profileDropdown = document.getElementById('profile-dropdown');

const authOverlay = document.getElementById('auth-overlay');
const authClose = document.getElementById('auth-close');
const loginForm = document.getElementById('login-form');
const signupForm = document.getElementById('signup-form');
const loginError = document.getElementById('login-error');
const signupError = document.getElementById('signup-error');
const authIdentifierForm = document.getElementById('auth-identifier-form');
const authIdentifierInput = document.getElementById('auth-identifier');
const authStep1 = document.getElementById('auth-step-1');
const authStepSignup = document.getElementById('auth-step-signup');
const authStepLogin = document.getElementById('auth-step-login');
const authStepForgot = document.getElementById('auth-step-forgot');
const forgotPasswordLink = document.getElementById('forgot-password-link');
const forgotPasswordForm = document.getElementById('forgot-password-form');
const forgotError = document.getElementById('forgot-error');
let pendingIdentifier = '';

function showAuthStep(step) {
  [authStep1, authStepSignup, authStepLogin, authStepForgot].forEach(el => { if (el) el.style.display = 'none'; });
  if (step === 'identifier' && authStep1) authStep1.style.display = 'block';
  if (step === 'signup' && authStepSignup) authStepSignup.style.display = 'block';
  if (step === 'login' && authStepLogin) authStepLogin.style.display = 'block';
  if (step === 'forgot' && authStepForgot) authStepForgot.style.display = 'block';
}


async function updateAuthUI() {
  if (contactLogin && currentUser) location.reload();
  if (!authBtn) return;
  if (currentUser) {
    authBtn.textContent = currentUser.name.charAt(0).toUpperCase();
    authBtn.classList.add('logged-in');
    if (profileDropdown) {
      profileDropdown.innerHTML = `
        <div class="profile-header">
          <span class="profile-name">${escapeHtml(currentUser.name)}</span>
          <span class="profile-email">${escapeHtml(currentUser.email)}</span>
        </div>
        <div class="profile-links">
          <a href="/shop/shipping" class="profile-link">Shipping Address</a>
          <a href="/shop/shipping" class="profile-link">My Orders</a>
          <button class="profile-link" id="logout-btn">Logout</button>
        </div>
      `;
      const logoutBtn = document.getElementById('logout-btn');
      if (logoutBtn) logoutBtn.addEventListener('click', logout);
    }
  } else {
    authBtn.innerHTML = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="6" r="4"></circle><path d="M4 21v-2a8 8 0 0 1 16 0v2"></path></svg>';
    authBtn.title = 'Account';
    authBtn.classList.remove('logged-in');
    if (profileDropdown) profileDropdown.classList.remove('open');
  }
  document.dispatchEvent(new Event('account-updated'));
}

async function checkAuth() {
  try {
    const res = await fetch('/api/auth/me');
    const data = await res.json();
    if (data.user) {
      currentUser = data.user;
      updateAuthUI();
      await loadCartFromServer();
      await loadWishlistFromServer();
    } else {
      currentUser = null;
      updateAuthUI();
    }
  } catch {
    currentUser = null;
    updateAuthUI();
  }
}

if (authBtn) {
  authBtn.addEventListener('click', () => {
    if (currentUser) {
      profileDropdown.classList.toggle('open');
    } else {
      openAuthModal();
    }
  });
}
if (authClose) {
  authClose.addEventListener('click', closeAuthModal);
}
document.addEventListener('click', e => {
  if (!e.target.closest('.auth-menu')) {
    if (profileDropdown) profileDropdown.classList.remove('open');
  }
});

// ✅ FIXED: Check if elements exist before using them
function renderCheckout() {
  // Only run if we're on the checkout page (elements exist)
  const itemsEl = document.getElementById('checkout-items');
  const totalEl = document.getElementById('checkout-total');
  const placeBtn = document.getElementById('place-order-btn');

  if (!itemsEl || !totalEl || !placeBtn) {
    return; // Not on checkout page, exit early
  }

  loadCart();
  const countEl = document.getElementById('bag-count');

  const totalItems = bag.reduce((s, i) => s + i.qty, 0);
  if (countEl) countEl.textContent = totalItems;

  if (!bag.length) {
    itemsEl.innerHTML = '<p class="cart-empty" style="padding:40px 0;color:#7a6e62;font-family:var(--google-sans);font-size:13px">Your bag is empty.</p>';
    totalEl.textContent = '₹ 0';
    placeBtn.disabled = true;
    return;
  }

  placeBtn.disabled = false;
  const total = bag.reduce((s, i) => s + (i.price * i.qty), 0);
  totalEl.textContent = rupees(packTotal(total,totalItems));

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
}

async function loadCartFromServer() {
  if (!currentUser) return;
  try {
    const res = await fetch('/api/user/cart');
    if (!res.ok) throw new Error('Unable to load saved cart.');
    const data = await res.json();
    bag = mergeCartItems((data.cart || []).map(item => ({
      product_id: item.product_id,
      name: item.name,
      price: item.price,
      qty: item.qty,
      size: item.size || null,
      image_url: item.image_url || null,
    })));
    unresolvedSavedCartCount = Number(data.unresolved_count) || 0;
    updateCartUI();
    localStorage.setItem('tnt_cart', JSON.stringify(bag));
    if (typeof renderCheckout === 'function') renderCheckout();
  } catch (error) {
    console.error('Failed to load saved cart:', error);
  }
}

async function loadWishlistFromServer() {
  if (!currentUser) return;
  try {
    const res = await fetch('/api/user/wishlist');
    const data = await res.json();
    if (data.wishlist && data.wishlist.length) {
      const wishlist = data.wishlist.map(item => ({ name: item.product_name, price: item.price, image_url: item.image_url }));
      localStorage.setItem('tnt_wishlist', JSON.stringify(wishlist));
      updateWishlistUI();
    }
  } catch {}
}

function openAuthModal() {
  if (currentUser) {
    if (confirm(`Logout from ${currentUser.name}?`)) logout();
    return;
  }
  if (authOverlay) {
    authOverlay.classList.add('open');
    document.body.style.overflow = 'hidden';
  }
}

function closeAuthModal() {
  if (pendingDressSelection && currentUser) addDressSelection(pendingDressSelection);
  pendingDressSelection = null;
  if (authOverlay) {
    authOverlay.classList.remove('open');
    document.body.style.overflow = '';
  }
}



// ---------------------------------------------------------------
// ORDERS
// ---------------------------------------------------------------
function openOrders() {
  ordersOverlay.classList.add('open');
  document.body.style.overflow = 'hidden';
  loadOrders();
}

function closeOrders() {
  ordersOverlay.classList.remove('open');
  document.body.style.overflow = '';
}

// Orders functionality - requires orders modal HTML
// ordersClose.addEventListener('click', closeOrders);
// ordersOverlay.addEventListener('click', e => { if (e.target === ordersOverlay) closeOrders(); });

function orderFulfillmentMarkup(order) {
  const paid = order.payment_state === 'COMPLETED';
  const status = paid ? (order.fulfillment_status || 'Ordered') :
    order.payment_state === 'FAILED' ? 'Payment failed' : 'Payment pending';
  const tracking = paid && ['Shipped', 'Delivered'].includes(status) ? order.tracking_details : '';
  return {
    badge: `<span class="order-status ${paid ? 'completed' : 'pending'}">${escapeHtml(status)}</span>`,
    tracking: tracking ? `<p class="order-tracking"><strong>Postal tracking:</strong> ${escapeHtml(tracking)}</p>` : ''
  };
}

async function loadOrders() {
  if (!currentUser) {
    ordersList.innerHTML = '<p class="no-orders">Please login to view orders.</p>';
    return;
  }
  try {
    const res = await fetch('/api/orders');
    const data = await res.json();
    if (!data.orders || !data.orders.length) {
      ordersList.innerHTML = '<p class="no-orders">No orders yet.</p>';
      return;
    }
    const rupees = value => `₹ ${Number(value).toLocaleString('en-IN', {minimumFractionDigits: 0, maximumFractionDigits: 2})}`;
    ordersList.innerHTML = data.orders.map(order => {
      let items = [];
      try { items = JSON.parse(order.items); } catch {}
      const date = new Date(order.created_at).toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' });
      const itemsList = items.map(i => `${i.name} × ${i.qty}`).join(', ');
      const fulfillment = orderFulfillmentMarkup(order);
      return `<div class="order-item">
        <div class="order-header">
          <span class="order-number">${order.order_number}</span>
          ${fulfillment.badge}
        </div>
        <p class="order-date">${date}</p>
        <p class="order-items">${itemsList}</p>
        <p class="order-total">Total: ${rupees(order.total_amount)}</p>
        ${fulfillment.tracking}
      </div>`;
    }).join('');
  } catch {
    ordersList.innerHTML = '<p class="no-orders">Failed to load orders.</p>';
  }
}



if (authIdentifierForm) {
  authIdentifierForm.addEventListener('submit', async e => {
    e.preventDefault();
    const identifier = authIdentifierInput.value.trim();
    if (!identifier) return;
    try {
      const res = await fetch('/api/auth/check-user', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ identifier })
      });
      const data = await res.json();
      if (data.exists) {
        pendingIdentifier = identifier;
        showAuthStep('login');
        const loginPwd = document.getElementById('login-password');
        if (loginPwd) loginPwd.value = '';
        const loginErr = document.getElementById('login-error');
        if (loginErr) loginErr.textContent = '';
      } else {
        pendingIdentifier = identifier;
        const signupEmail = document.getElementById('signup-email');
        const signupPhone = document.getElementById('signup-phone');
        if (signupEmail) signupEmail.value = identifier.includes('@') ? identifier : '';
        if (signupPhone) signupPhone.value = identifier.includes('@') ? '' : identifier;
        showAuthStep('signup');
        const signupErr = document.getElementById('signup-error');
        if (signupErr) signupErr.textContent = '';
      }
    } catch {
      const errEl = document.getElementById('login-error');
      if (errEl) errEl.textContent = 'Network error. Try again.';
    }
  });
}

if (loginForm) {
  loginForm.addEventListener('submit', async e => {
    e.preventDefault();
    loginError.textContent = '';
    const password = document.getElementById('login-password').value;
    if (!pendingIdentifier || !password) return;
    try {
      const body = { password };
      if (pendingIdentifier.includes('@')) body.email = pendingIdentifier;
      else body.phone = pendingIdentifier;
      const res = await fetch('/api/auth/login', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      });
      const data = await res.json();
      if (!res.ok) {
        loginError.textContent = data.error || 'Login failed';
        return;
      }
      currentUser = data.user;
      updateAuthUI();
      await loadCartFromServer();
      await loadWishlistFromServer();
      closeAuthModal();
      loginForm.reset();
      if (!pendingCartItem && !pendingWishlistItem && window.location.pathname.startsWith('/admin')) {
        window.location.reload();
        return;
      }
      if (pendingCartItem) {
        addToBag(pendingCartItem.name, pendingCartItem.price, pendingCartItem.size, pendingCartItem.image_url, pendingCartItem.quantity, pendingCartItem.product_id);
        pendingCartItem = null;
      } else if (pendingWishlistItem) {
        toggleWishlist(pendingWishlistItem);
        pendingWishlistItem = null;
      }
      toast.textContent = `Welcome back, ${currentUser.name}!`;
      toast.classList.add('show');
      clearTimeout(toastTimer);
      toastTimer = setTimeout(() => toast.classList.remove('show'), 2600);
    } catch {
      loginError.textContent = 'Network error. Try again.';
    }
  });
}

if (signupForm) {
  signupForm.addEventListener('submit', async e => {
    e.preventDefault();
    signupError.textContent = '';
    const name = document.getElementById('signup-name').value.trim();
    const email = document.getElementById('signup-email').value.trim();
    const phone = document.getElementById('signup-phone').value.trim();
    const password = document.getElementById('signup-password').value;
    if (!name || !email || !phone || !password) {
      signupError.textContent = 'All fields are required.';
      return;
    }
    try {
      const res = await fetch('/api/auth/register', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ name, email, phone, password }),
      });
      const data = await res.json();
      if (!res.ok) {
        signupError.textContent = data.error || 'Signup failed';
        return;
      }
      currentUser = data.user;
      updateAuthUI();
      closeAuthModal();
      signupForm.reset();
      if (!pendingCartItem && !pendingWishlistItem && window.location.pathname.startsWith('/admin')) {
        window.location.reload();
        return;
      }
      if (pendingCartItem) {
        addToBag(pendingCartItem.name, pendingCartItem.price, pendingCartItem.size, pendingCartItem.image_url, pendingCartItem.quantity, pendingCartItem.product_id);
        pendingCartItem = null;
      } else if (pendingWishlistItem) {
        toggleWishlist(pendingWishlistItem);
        pendingWishlistItem = null;
      }
      syncCartToServer();
      syncWishlistToServer();
      toast.textContent = `Welcome, ${currentUser.name}!`;
      toast.classList.add('show');
      clearTimeout(toastTimer);
      toastTimer = setTimeout(() => toast.classList.remove('show'), 2600);
    } catch {
      signupError.textContent = 'Network error. Try again.';
    }
  });
}

if (forgotPasswordLink) {
  forgotPasswordLink.addEventListener('click', e => {
    e.preventDefault();
    showAuthStep('forgot');
  });
}

if (forgotPasswordForm) {
  forgotPasswordForm.addEventListener('submit', async e => {
    e.preventDefault();
    forgotError.textContent = '';
    const email = document.getElementById('forgot-email').value.trim();
    if (!email) return;
    try {
      const res = await fetch('/api/auth/forgot-password', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email }),
      });
      const data = await res.json();
      if (!res.ok) {
        forgotError.textContent = data.error || 'Failed to send reset link';
        return;
      }
      forgotError.style.color = 'green';
      forgotError.textContent = 'If an account exists for that email, a reset link will arrive shortly.';
      setTimeout(() => { showAuthStep('identifier'); forgotError.style.color = ''; }, 2000);
    } catch {
      forgotError.textContent = 'Network error. Try again.';
    }
  });
}

async function logout() {
  await fetch('/api/auth/logout', { method: 'POST' });
  if (contactForm) location.reload();
  currentUser = null;
  document.dispatchEvent(new Event('account-updated'));
  bag = [];
  localStorage.removeItem('tnt_cart');
  localStorage.removeItem('tnt_wishlist');
  if (count) count.textContent = '0';
  if (wishlistCount) wishlistCount.textContent = '0';
  if (cartItems) cartItems.innerHTML = '<p class="cart-empty">Your bag is empty.</p>';
  if (cartTotal) cartTotal.textContent = '₹ 0';
  if (checkoutBtn) checkoutBtn.disabled = true;
  const checkoutItems = document.getElementById('checkout-items');
  if (checkoutItems) {
    checkoutItems.innerHTML = '<p class="cart-empty">Please login to add items in cart.</p>';
    const checkoutTotal = document.getElementById('checkout-total');
    const placeOrderBtn = document.getElementById('place-order-btn');
    if (checkoutTotal) checkoutTotal.textContent = '₹ 0';
    if (placeOrderBtn) placeOrderBtn.disabled = true;
  }
  if (authBtn) {
    authBtn.innerHTML = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="6" r="4"></circle><path d="M4 21v-2a8 8 0 0 1 16 0v2"></path></svg>';
    authBtn.title = 'Account';
    authBtn.classList.remove('logged-in');
  }
  if (profileDropdown) profileDropdown.classList.remove('open');
  toast.textContent = 'Logged out';
  toast.classList.add('show');
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => toast.classList.remove('show'), 2600);
}

let cartSyncQueue = Promise.resolve();
function syncCartToServer() {
  if (!currentUser) return;
  const body = JSON.stringify({
    cart: bag.map(item => ({ product_id: item.product_id, qty: item.qty })),
  });
  cartSyncQueue = cartSyncQueue.catch(() => {}).then(() => fetch('/api/user/cart', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body,
    })).then(async response => {
      if (!response.ok) {
        const data = await response.json();
        throw new Error(data.error || 'Unable to save your cart.');
      }
    }).catch(error => {
      console.error('Failed to save cart:', error);
    });
  return cartSyncQueue;
}

async function syncWishlistToServer() {
  if (!currentUser) return;
  const wishlist = getWishlist();
  try {
    await fetch('/api/user/wishlist', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ wishlist }),
    });
  } catch {}
}

function setupTestimonialCarousels() {
  document.querySelectorAll('[data-testimonial-carousel]').forEach(carousel => {
    const track = carousel.querySelector('.testimonial-grid');
    const previous = carousel.querySelector('.testimonial-carousel-prev');
    const next = carousel.querySelector('.testimonial-carousel-next');
    if (!track || !previous || !next) return;
    const updateControls = () => {
      const maxScroll = track.scrollWidth - track.clientWidth;
      previous.disabled = track.scrollLeft <= 2;
      next.disabled = maxScroll <= 2 || track.scrollLeft >= maxScroll - 2;
    };
    previous.addEventListener('click', () => {
      track.scrollBy({ left: -track.clientWidth * 0.85, behavior: 'smooth' });
    });
    next.addEventListener('click', () => {
      track.scrollBy({ left: track.clientWidth * 0.85, behavior: 'smooth' });
    });
    track.addEventListener('scroll', () => window.requestAnimationFrame(updateControls), { passive: true });
    window.addEventListener('resize', updateControls);
    updateControls();
  });
}

async function init() {
  document.querySelectorAll('img:not([loading])').forEach(image => {
    if (!image.closest('.site-header')) image.loading = 'lazy';
    image.decoding = 'async';
  });
  if (grid) {
    loadCatalog();
    window.setInterval(() => {
      if (document.visibilityState === 'visible') loadCatalog(0);
    }, 30000);
  }
  await checkAuth();
  updateWishlistUI();
  if (!document.querySelector('.account-page') && typeof loadOrdersPage === 'function') {
    loadOrdersPage();
  }
  if (typeof renderCheckout === 'function') {
    renderCheckout();
  }
  if (document.body.dataset.showLogin === 'true' && !currentUser) {
    openAuthModal();
  }
  setupSearch();
  setupImageHoverSlides();
  setupTestimonialCarousels();
}

function setupSearch() {
  if (!searchBtn || !searchOverlay || !searchInput || !searchResults) return;

  const closeSearch = () => {
    searchOverlay.classList.remove('open');
    searchInput.value = '';
    searchResults.innerHTML = '';
  };

  searchBtn.addEventListener('click', () => {
    searchOverlay.classList.add('open');
    searchInput.focus();
  });

  searchInput.addEventListener('input', async (e) => {
    const query = e.target.value.trim().toLowerCase();
    if (!query) {
      searchResults.innerHTML = '';
      return;
    }

    try {
      if (!searchProducts.length) {
        const res = await fetch('/api/store/products');
        if (!res.ok) throw new Error('Catalog unavailable');
        const data = await res.json();
        searchProducts = data.products || [];
      }
      const products = searchProducts;

      const filtered = products.filter(p =>
        p.name.toLowerCase().includes(query) ||
        (p.category && p.category.toLowerCase().includes(query))
      );

      if (filtered.length === 0) {
        searchResults.innerHTML = '<p class="search-state">No products found</p>';
        return;
      }

      searchResults.innerHTML = filtered.slice(0, 8).map((p, index) => `
        <button class="search-result" type="button" data-product-index="${products.indexOf(p)}">
          <span class="search-result-image"><img src="${escapeHtml(imageFor(p.image_url, index, p.name))}" alt="${escapeHtml(p.name)}"></span>
          <span class="search-result-copy">
            <strong>${escapeHtml(p.name)}</strong>
            <small>${escapeHtml([p.category, p.color].filter(Boolean).join(' · ') || 'Thugile & Threads')}</small>
          </span>
          <span class="search-result-arrow">↗</span>
        </button>
      `).join('');
    } catch {
      searchResults.innerHTML = '<p class="search-state">Search is unavailable right now.</p>';
    }
  });

  searchResults.addEventListener('click', event => {
    const result = event.target.closest('.search-result');
    if (!result) return;
    const product = searchProducts[Number(result.dataset.productIndex)];
    if (!product) return;
    closeSearch();
    window.location.href = productUrl(product);
  });

  document.addEventListener('click', event => {
    const target = event.target;
    if (!searchOverlay.classList.contains('open') || !(target instanceof Element)) return;
    if (target.closest('.search-input, .search-results, .search-btn')) return;
    closeSearch();
  });

  // Close search when clicking outside
  searchOverlay.addEventListener('click', (e) => {
    if (e.target === searchOverlay) {
      searchOverlay.classList.remove('open');
      closeSearch();
    }
  });

  // Close on escape
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && searchOverlay.classList.contains('open')) {
      searchOverlay.classList.remove('open');
      closeSearch();
    }
  });
}
if (document.readyState === 'loading') {
  document.addEventListener('DOMContentLoaded', init);
} else {
  init();
}

window.addEventListener('pageshow', () => {
  loadCart();
  updateWishlistUI();
  if (typeof renderCheckout === 'function') {
    renderCheckout();
  }
});

// Product-name suggestions live as a section on the Contact page.
function initNameSuggestionPopup() {
  const popup = document.querySelector('.name-suggestion-section');
  if (!popup || popup.dataset.ready) return;
  popup.dataset.ready = 'true';
  popup.querySelector('form').addEventListener('submit', async event => {
    event.preventDefault();
    const input = popup.querySelector('input');
    const button = popup.querySelector('button[type="submit"]');
    const status = popup.querySelector('.name-suggestion-status');
    const name = input.value.trim();
    if (!name) { status.textContent = 'Please enter a product name.'; input.focus(); return; }
    button.disabled = true;
    status.textContent = 'Sending your suggestion…';
    try {
      const response = await fetch('/api/store/name-suggestions', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ name })
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || 'Please try again later.');
      status.textContent = data.message;
      input.disabled = true;
      button.textContent = 'Sent';

    } catch (error) {
      status.textContent = error.message || 'Your suggestion could not be sent. Please try again.';
      button.disabled = false;
    }
  });

}
if (document.readyState === 'complete') initNameSuggestionPopup();
else window.addEventListener('load', initNameSuggestionPopup, { once: true });

// Reveal the server's current monthly first-order offer.
let offerDelayElapsed = false;
let offerClosed = false;
let offerRequest = 0;
let dismissFirstOrderOffer = null;

async function initFirstOrderOffer() {
  const request = ++offerRequest;
  dismissFirstOrderOffer?.();
  if (!offerDelayElapsed || offerClosed || window.location.pathname.startsWith('/admin')) return;
  try {
    const response = await fetch('/api/store/discount-offer', {cache: 'no-store'});
    if (!response.ok) return;
    const eligibility = await response.json();
    if (request !== offerRequest || !eligibility.eligible) return;
  } catch { return; }
  const offer = document.createElement('section');
  offer.className = 'first-order-offer';
  offer.setAttribute('role', 'region');
  offer.setAttribute('aria-labelledby', 'first-order-offer-heading');
  offer.innerHTML = `<button type="button" class="first-order-offer-close" aria-label="Close discount offer"><svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg></button>
    <div class="first-order-eyebrow">First Order Privilege</div>
    <h2 id="first-order-offer-heading">Enjoy <em>10% off</em> your first order</h2>
    <p>Tailored silhouettes designed for comfort. Unlock your exclusive inaugural discount code.</p>
    <button type="button" class="unlock-discount"><span>Claim 10% Off</span><svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 12h14M12 5l7 7-7 7"/></svg></button>
    <div class="first-order-code" hidden><code></code><button type="button" class="copy-discount" aria-label="Copy discount code"><svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="8" y="8" width="12" height="13" rx="2"/><path d="M16 8V5a2 2 0 0 0-2-2H5a2 2 0 0 0-2 2v9a2 2 0 0 0 2 2h3"/></svg><span>Copy</span></button></div>
    <p class="discount-offer-status" role="status" aria-live="polite"></p>`;
  document.body.appendChild(offer);
  const events = new AbortController();
  const dismiss = () => { events.abort(); offer.remove(); dismissFirstOrderOffer = null; };
  dismissFirstOrderOffer = dismiss;
  const close = () => { offerClosed = true; dismiss(); };
  offer.querySelector('.first-order-offer-close').addEventListener('click', close);
  offer.addEventListener('keydown', event => {
    if (event.key === 'Escape') { event.stopPropagation(); close(); }
  });
  const positionOffer = () => {
    const base = window.matchMedia('(max-width:640px)').matches ? 80 : 24;
    const footer = document.querySelector('.site-footer');
    const bottom = footer ? Math.max(base, window.innerHeight - footer.getBoundingClientRect().top + 20) : base;
    offer.style.bottom = `${bottom}px`;
    offer.style.visibility = window.innerHeight - bottom - offer.offsetHeight < 80 ? 'hidden' : 'visible';
  };
  let frame = null;
  const schedulePosition = () => {
    if (frame !== null) return;
    frame = requestAnimationFrame(() => { frame = null; positionOffer(); });
  };
  window.addEventListener('scroll', schedulePosition, {passive: true, signal: events.signal});
  window.addEventListener('resize', schedulePosition, {signal: events.signal});
  positionOffer();
  const unlock = offer.querySelector('.unlock-discount');
  if (!currentUser) unlock.querySelector('span').textContent = 'Sign in to claim 10% off';
  unlock.addEventListener('click', async () => {
    if (!currentUser) {
      openAuthModal();
      return;
    }
    unlock.disabled = true;
    try {
      const response = await fetch('/api/store/discount-offer', {cache: 'no-store'});
      if (!response.ok) throw new Error();
      const data = await response.json();
      if (events.signal.aborted) return;
      if (!data.eligible) { dismiss(); return; }
      if (!data.code) {
        openAuthModal();
        return;
      }
      offer.querySelector('code').textContent = data.code;
      offer.querySelector('.first-order-code').hidden = false;
      offer.querySelector('.discount-offer-status').textContent = 'Use this month’s code at checkout. First orders only.';
      unlock.hidden = true;
      positionOffer();
    } catch { offer.querySelector('.discount-offer-status').textContent = 'Could not load your code. Please try again.'; }
    finally { unlock.disabled = false; }
  });
  offer.querySelector('.copy-discount').addEventListener('click', async () => {
    try {
      await navigator.clipboard.writeText(offer.querySelector('code').textContent);
      offer.querySelector('.discount-offer-status').textContent = 'Code copied! Apply it at checkout.';
    } catch { offer.querySelector('.discount-offer-status').textContent = 'Select the code and copy it to use at checkout.'; }
  });
}
const offerDelay = Math.max(0, 10000 - performance.now());
document.addEventListener('account-updated', initFirstOrderOffer);
window.addEventListener('pageshow', event => {
  if (event.persisted) initFirstOrderOffer();
});
setTimeout(() => {
  offerDelayElapsed = true;
  initFirstOrderOffer();
}, offerDelay);

// Hero (Timeless Classic): layered scroll parallax with a light pointer tilt on desktop.
(function setupLookbook3d() {
  const stage = document.querySelector('[data-lookbook3d]');
  if (!stage) return;
  const layers = {};
  stage.querySelectorAll('[data-depth]').forEach(layer => { layers[layer.dataset.depth] = layer; });
  const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)');
  const host = stage.closest('.hero') || stage.parentElement;
  const finePointer = window.matchMedia('(hover: hover) and (pointer: fine)');
  const pointer = { x: 0, y: 0, targetX: 0, targetY: 0 };
  let visible = false;
  let frame = 0;

  const reset = () => {
    stage.style.transform = '';
    Object.values(layers).forEach(layer => { layer.style.transform = ''; layer.style.opacity = ''; });
  };

  const render = () => {
    frame = 0;
    if (reducedMotion.matches) { reset(); return; }
    const rect = stage.getBoundingClientRect();
    const viewport = window.innerHeight || 1;
    // -1 when the section is leaving at the top, 0 when centred, 1 when entering from the bottom.
    const progress = Math.max(-1, Math.min(1, ((rect.top + rect.height / 2) - viewport / 2) / (viewport / 2 + rect.height / 2)));
    const h = rect.height;
    pointer.x += (pointer.targetX - pointer.x) * 0.12;
    pointer.y += (pointer.targetY - pointer.y) * 0.12;
    const px = pointer.x, py = pointer.y;

    stage.style.transform = `perspective(1400px) rotateX(${(progress * 2 - py * 1.2).toFixed(3)}deg) rotateY(${(px * 1.6).toFixed(3)}deg) scale(1.04)`;
    if (layers.garden) layers.garden.style.transform = `translate3d(${(px * -8).toFixed(2)}px, ${(-progress * h * 0.1 - py * 5).toFixed(2)}px, 0) scale(1.18)`;
    if (layers.title) {
      layers.title.style.transform = `translate3d(${(px * -4).toFixed(2)}px, ${(-progress * h * 0.16).toFixed(2)}px, 0)`;
      layers.title.style.opacity = String(Math.max(0.2, 1 - Math.abs(progress) * 1.1).toFixed(3));
    }
    if (layers.models) layers.models.style.transform = `translate3d(${(px * 6).toFixed(2)}px, ${(progress * h * 0.02).toFixed(2)}px, 0) scale(1.02)`;
    if (layers.flowers) layers.flowers.style.transform = `translate3d(${(px * 16).toFixed(2)}px, ${(progress * h * 0.08 + py * 6).toFixed(2)}px, 0)`;

    if (Math.abs(pointer.targetX - pointer.x) > 0.002 || Math.abs(pointer.targetY - pointer.y) > 0.002) schedule();
  };

  function schedule() {
    if (!visible || frame) return;
    frame = requestAnimationFrame(render);
  }

  new IntersectionObserver(entries => {
    visible = entries[0].isIntersecting;
    if (visible) schedule();
  }, { rootMargin: '120px 0px' }).observe(stage);

  window.addEventListener('scroll', schedule, { passive: true });
  window.addEventListener('resize', schedule, { passive: true });
  reducedMotion.addEventListener('change', () => { reset(); schedule(); });

  host.addEventListener('pointermove', event => {
    if (!finePointer.matches || reducedMotion.matches) return;
    const rect = stage.getBoundingClientRect();
    pointer.targetX = Math.max(-1, Math.min(1, ((event.clientX - rect.left) / rect.width) * 2 - 1));
    pointer.targetY = Math.max(-1, Math.min(1, ((event.clientY - rect.top) / rect.height) * 2 - 1));
    schedule();
  });
  host.addEventListener('pointerleave', () => {
    pointer.targetX = 0;
    pointer.targetY = 0;
    schedule();
  });
})();

// Product page: load the live product (sizes, stock, price) into the page.
(async function initProductPage() {
  const page = document.querySelector('.product-page[data-product-slug]');
  if (!page) return;
  try {
    const response = await fetch('/api/store/products');
    if (!response.ok) throw new Error('Catalog unavailable');
    const products = (await response.json()).products || [];
    if (!searchProducts.length) searchProducts = products;
    const product = products.find(item => item.slug === page.dataset.productSlug);
    if (product) openProductPopup(product);
    window.setInterval(async () => {
      if (document.visibilityState !== 'visible') return;
      try {
        const refresh = await fetch('/api/store/products', { cache: 'no-store' });
        if (!refresh.ok) return;
        const latestProducts = (await refresh.json()).products || [];
        searchProducts = latestProducts;
        const latestProduct = latestProducts.find(item => item.slug === page.dataset.productSlug);
        if (latestProduct) openProductPopup(latestProduct, false);
      } catch {}
    }, 30000);
  } catch (error) {
    console.error('Could not load this product', error);
  }
})();
