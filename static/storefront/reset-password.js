{
  const urlParams = new URLSearchParams(window.location.search);
  const token = urlParams.get('token');
  const resetForm = document.getElementById('reset-form');
  const resetError = document.getElementById('reset-error');
  const toast = document.getElementById('toast');
  let toastTimer;

  if (!token) {
    resetError.textContent = 'Invalid or expired reset link.';
    resetForm.style.display = 'none';
  }

  if (resetForm) {
    resetForm.addEventListener('submit', async e => {
      e.preventDefault();
      resetError.textContent = '';
      const password = document.getElementById('reset-password').value;
      const confirm = document.getElementById('reset-confirm').value;
      if (!password || password.length < 10) {
        resetError.textContent = 'Password must be at least 10 characters.';
        return;
      }
      if (password !== confirm) {
        resetError.textContent = 'Passwords do not match.';
        return;
      }
      try {
        const res = await fetch('/api/auth/reset-password', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ token, password }),
        });
        const data = await res.json();
        if (!res.ok) {
          resetError.textContent = data.error || 'Password reset failed';
          return;
        }
        toast.textContent = 'Password reset successful. Redirecting to login...';
        toast.classList.add('show');
        clearTimeout(toastTimer);
        toastTimer = setTimeout(() => { window.location.href = '/shop/'; }, 2000);
      } catch {
        resetError.textContent = 'Network error. Try again.';
      }
    });
  }
}
