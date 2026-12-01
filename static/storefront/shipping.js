// Define escapeHtml function if not already defined
if (typeof escapeHtml === 'undefined') {
  window.escapeHtml = value => String(value || '').replace(/[&<>'"]/g, char => ({'&':'&amp;','<':'&lt;','>':'&gt;',"'":'&#39;','"':'&quot;'}[char]));
}

const shippingForm = document.getElementById('shipping-form');
const addressesList = document.getElementById('addresses-list');
const addAddressWrapper = document.getElementById('add-address-wrapper');
const shippingError = document.getElementById('shipping-error');
const addressSelectionError = document.getElementById('address-selection-error');
let selectedAddressId = null;
let editingAddressId = null;
let savedAddresses = [];
const saveButton = document.getElementById('save-address-btn');
const deleteButton = document.getElementById('delete-address-btn');
const cancelButton = document.getElementById('cancel-form-btn');

function setAddressBusy(busy) {
  saveButton.disabled = deleteButton.disabled = cancelButton.disabled = busy;
}

function showAddressForm(address = null) {
  if (saveButton.disabled) return;
  editingAddressId = address?.id ?? null;
  shippingError.textContent = '';
  addressSelectionError.textContent = '';
  shippingForm.reset();
  for (const field of ['name', 'email', 'phone', 'address', 'address_line_2', 'city', 'pincode']) {
    document.getElementById('shipping-' + field.replaceAll('_', '-')).value = address?.[field] ?? '';
  }
  saveButton.textContent = address ? 'Save changes' : 'Add to address';
  deleteButton.hidden = !address;
  shippingForm.style.display = 'flex';
  addAddressWrapper.style.display = 'none';
  document.getElementById('shipping-name').focus();
}

addressesList.addEventListener('click', event => {
  const button = event.target.closest('[data-edit-address]');
  if (!button) return;
  const address = savedAddresses.find(item => String(item.id) === button.dataset.editAddress);
  if (address) showAddressForm(address);
});

shippingForm.addEventListener('submit', event => {
  event.preventDefault();
  saveAddress();
});


window.showAddForm = function() {
  showAddressForm();
}

window.hideAddForm = function() {
  const editedId = editingAddressId;
  editingAddressId = null;
  if (shippingForm) shippingForm.style.display = 'none';
  if (addAddressWrapper) addAddressWrapper.style.display = 'block';
  if (shippingError) shippingError.textContent = '';
  if (editedId !== null) addressesList.querySelector(`[data-edit-address="${editedId}"]`)?.focus();
}

// Add event listener for add address button
document.addEventListener('DOMContentLoaded', function() {
  const addAddressBtn = document.getElementById('add-address-btn');
  if (addAddressBtn) {
    addAddressBtn.addEventListener('click', showAddForm);
  }
});

async function loadAddresses() {
  selectedAddressId = null;
  document.getElementById('continue-to-payment-btn')?.remove();
  addressSelectionError.textContent = '';
  hideAddForm();
  try {
    const checkRes = await fetch('/api/auth/me');
    const checkData = await checkRes.json();
    if (!checkData.user) {
      addressesList.innerHTML = '<p style="color:#7a6e62;">Please log in to manage addresses.</p>';
      return;
    }
    const res = await fetch('/api/user/addresses');
    const data = await res.json();
    if (!res.ok) throw new Error('Could not load addresses');
    savedAddresses = data.addresses || [];
    if (savedAddresses.length) {
      addressesList.innerHTML = savedAddresses.map(addr => `
        <div class="saved-address-block">
        <button type="button" class="saved-address-card" data-address-id="${addr.id}" aria-pressed="false">
          <span class="address-select-indicator" aria-hidden="true"></span>
          <strong>${escapeHtml(addr.name)}</strong>
          <p>${escapeHtml(addr.email)}<br>${escapeHtml(addr.phone)}<br>${escapeHtml(addr.address)}${addr.address_line_2 ? '<br>' + escapeHtml(addr.address_line_2) : ''}<br>${escapeHtml(addr.city)} - ${escapeHtml(addr.pincode)}</p>
        </button>
        <button type="button" class="saved-address-edit" data-edit-address="${addr.id}" aria-label="Edit address for ${escapeHtml(addr.name)}" title="Edit address">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m14 5 5 5M4 20l1-5L16 4a2 2 0 0 1 3 0l1 1a2 2 0 0 1 0 3L9 19l-5 1Z"/></svg>
        </button>
        </div>
      `).join('');
      addressesList.insertAdjacentHTML('afterend', '<button type="button" id="continue-to-payment-btn" class="checkout-btn" aria-describedby="address-selection-error">Proceed to pay</button>');
    } else {
      addressesList.innerHTML = '<p style="color:#7a6e62;">No saved addresses yet.</p>';
    }

    window.selectAddress = function(addressId) {
      selectedAddressId = String(addressId);
      sessionStorage.setItem('selected_address_id', selectedAddressId);
      addressSelectionError.textContent = '';
      document.querySelectorAll('.saved-address-card').forEach(card => {
        const selected = card.dataset.addressId === String(addressId);
        card.classList.toggle('selected', selected);
        card.setAttribute('aria-pressed', String(selected));
      });
    };
    const previousSelection = sessionStorage.getItem('selected_address_id');
    if (savedAddresses.some(address => String(address.id) === previousSelection)) {
      selectAddress(previousSelection);
    } else {
      sessionStorage.removeItem('selected_address_id');
    }

    window.continueToPayment = function() {
      if (!selectedAddressId) {
        addressSelectionError.textContent = 'Please choose an address to proceed.';
        return;
      }
      window.location.href = '/shop/checkout';
    };
  } catch (err) {
    addressesList.innerHTML = '<p role="alert">Could not load addresses. Please refresh to try again.</p>';
  }
}

window.saveAddress = async function() {
  if (saveButton.disabled) return;
  shippingError.textContent = '';
  const nameInput = document.getElementById('shipping-name');
  const emailInput = document.getElementById('shipping-email');
  const phoneInput = document.getElementById('shipping-phone');
  const addressInput = document.getElementById('shipping-address');
  const addressLine2Input = document.getElementById('shipping-address-line-2');
  const cityInput = document.getElementById('shipping-city');
  const pincodeInput = document.getElementById('shipping-pincode');

  if (!nameInput || !emailInput || !phoneInput || !addressInput || !cityInput || !pincodeInput) {
    return;
  }

  const name = nameInput.value.trim();
  const email = emailInput.value.trim();
  const phone = phoneInput.value.trim();
  const address = addressInput.value.trim();
  const address_line_2 = addressLine2Input ? addressLine2Input.value.trim() : '';
  const city = cityInput.value.trim();
  const pincode = pincodeInput.value.trim();

  if (!name || !email || !phone || !address || !city || !pincode) {
    shippingError.textContent = 'Please fill in all required fields.';
    return;
  }

  if (!shippingForm.reportValidity()) return;
  const shippingData = { name, email, phone, address, address_line_2, city, pincode };
  const addressId = editingAddressId;
  setAddressBusy(true);
  saveButton.textContent = 'Saving...';
  try {
    const res = await fetch(addressId === null ? '/api/user/addresses' : `/api/user/addresses/${addressId}`, {
      method: addressId === null ? 'POST' : 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(shippingData),
    });
    if (!res.ok) {
      const data = await res.json();
      shippingError.textContent = data.error || 'Failed to save address';
      return;
    }
    sessionStorage.removeItem('shipping_form_data');
    if (addressId === null) sessionStorage.removeItem('selected_address_id');
    await loadAddresses();
    toast.textContent = addressId === null ? 'Address added. Choose an address to proceed to pay.' : 'Address updated.';
    toast.classList.add('show');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => toast.classList.remove('show'), 2600);
  } catch (e) {
    shippingError.textContent = 'Network error. Please try again.';
  } finally {
    setAddressBusy(false);
    saveButton.textContent = editingAddressId === null ? 'Add to address' : 'Save changes';
  }
};

deleteButton.addEventListener('click', async () => {
  const addressId = editingAddressId;
  if (addressId === null || deleteButton.disabled || !window.confirm('Delete this saved address?')) return;
  setAddressBusy(true);
  shippingError.textContent = '';
  try {
    const response = await fetch(`/api/user/addresses/${addressId}`, {method: 'DELETE'});
    if (!response.ok) {
      const data = await response.json();
      throw new Error(data.error || 'Could not delete the address.');
    }
    await loadAddresses();
    document.getElementById('add-address-btn').focus();
  } catch (error) {
    shippingError.textContent = error.message;
  } finally {
    setAddressBusy(false);
  }
});

  async function loadOrdersPage() {
    const list = document.getElementById('orders-list');
    if (!currentUser) {
      list.innerHTML = '<p class="no-orders">Please login to view your orders.</p>';
      return;
    }
    try {
      const [res, catalogRes] = await Promise.all([
        fetch('/api/orders'),
        fetch('/api/store/products'),
      ]);
      if (!res.ok) throw new Error('Could not load orders');
      const data = await res.json();
      const catalogData = catalogRes.ok ? await catalogRes.json() : { products: [] };
      const catalog = catalogData.products || [];
      if (!data.orders || !data.orders.length) {
        list.innerHTML = '<p class="no-orders">Please make an order to see your past orders.</p>';
        return;
      }
      const rupees = value => `₹ ${Number(value).toLocaleString('en-IN', {minimumFractionDigits: 0, maximumFractionDigits: 2})}`;
      list.innerHTML = data.orders.map(order => {
        let items = [];
        try { items = JSON.parse(order.items); } catch {}
        const date = new Date(order.created_at).toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' });
        const itemsList = items.map(i => `${escapeHtml(i.name)} × ${escapeHtml(i.qty)}`).join(', ');
        const fulfillment = orderFulfillmentMarkup(order);
        const reviewLinks = order.payment_state === 'COMPLETED' ? items.map(item => {
          const product = catalog.find(entry => entry.name === item.name && String(entry.color || '') === String(item.color || ''));
          return product ? `<a href="${escapeHtml(product.url)}#product-reviews">Review ${escapeHtml(item.name)}</a>` : '';
        }).filter(Boolean) : [];
        return `<div class="order-item">
          <div class="order-header">
            <span class="order-number">${escapeHtml(order.order_number)}</span>
            ${fulfillment.badge}
          </div>
          <p class="order-date">${date}</p>
          <p class="order-items">${itemsList}</p>
          <p class="order-total">Total: ${rupees(order.total_amount)}</p>
          ${fulfillment.tracking}
          ${reviewLinks.length ? `<div class="order-review-invitation"><p>Liked our product? Care to review? It will just take a few seconds.</p>${reviewLinks.join('')}</div>` : ''}
        </div>`;
      }).join('');
    } catch {
      list.innerHTML = '<p class="no-orders">Failed to load orders. Please try again.</p>';
    }
  }

document.addEventListener('account-updated', () => {
  loadAddresses();
  loadOrdersPage();
});
document.addEventListener('visibilitychange', () => {
  if (document.visibilityState === 'visible' && currentUser) loadOrdersPage();
});

document.getElementById('save-address-btn').addEventListener('click', () => saveAddress());
document.getElementById('cancel-form-btn').addEventListener('click', () => hideAddForm());
addressesList.addEventListener('click', event => {
  const card = event.target.closest('.saved-address-card');
  if (card) selectAddress(Number(card.dataset.addressId));
});
document.addEventListener('click', event => {
  if (event.target.closest('#continue-to-payment-btn')) continueToPayment();
});
