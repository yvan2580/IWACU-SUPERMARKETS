const shell = document.querySelector('#auth-shell');
const signinSide = document.querySelector('.signin-side');
const signupSide = document.querySelector('.signup-side');
const signinMessage = document.querySelector('.signin-message');
const signupMessage = document.querySelector('.signup-message');
const signinNotice = document.querySelector('#form-notice');
const signupNotice = document.querySelector('#signup-notice');

function clearNotice(noticeEl) {
  if (!noticeEl) return;
  noticeEl.textContent = '';
  delete noticeEl.dataset.state;
  const form = noticeEl.closest('form');
  if (!form) return;
  form.querySelectorAll('[aria-invalid]').forEach((field) => {
    field.removeAttribute('aria-invalid');
    field.removeAttribute('aria-describedby');
  });
}

function showNotice(noticeEl, message, { success = false, field = null } = {}) {
  if (!noticeEl) return;
  clearNotice(noticeEl);
  noticeEl.dataset.state = success ? 'success' : 'error';
  noticeEl.textContent = message;
  if (field) {
    field.setAttribute('aria-invalid', 'true');
    field.setAttribute('aria-describedby', noticeEl.id);
    field.focus();
  }
}

function setPanelAvailability(el, active) {
  if (!el) return;
  el.toggleAttribute('inert', !active);
  el.setAttribute('aria-hidden', String(!active));
}

function setMode(mode, { moveFocus = false } = {}) {
  const isSignup = mode === 'signup';
  shell.classList.toggle('is-signup', isSignup);
  document.title = isSignup ? 'Create account · Iwacu' : 'Sign in · Iwacu';

  setPanelAvailability(signinSide, !isSignup);
  setPanelAvailability(signupSide, isSignup);
  setPanelAvailability(signinMessage, !isSignup);
  setPanelAvailability(signupMessage, isSignup);

  clearNotice(signinNotice);
  clearNotice(signupNotice);

  if (moveFocus) {
    const firstInput = (isSignup ? signupSide : signinSide)?.querySelector('input');
    firstInput?.focus({ preventScroll: true });
  }
}

function safeNextUrl() {
  const next = new URLSearchParams(window.location.search).get('next') || 'market.html';
  try {
    const resolved = new URL(next, window.location.href);
    if (resolved.origin !== window.location.origin) return 'market.html';
    return resolved.pathname.endsWith('auth.html') ? 'market.html' : resolved.href;
  } catch {
    return 'market.html';
  }
}

document.querySelectorAll('[data-mode]').forEach((button) => {
  button.addEventListener('click', () => {
    setMode(button.dataset.mode, { moveFocus: true });
  });
});

document.querySelectorAll('[data-password-toggle]').forEach((button) => {
  const input = document.getElementById(button.dataset.passwordToggle);
  if (!input) return;

  button.addEventListener('click', () => {
    const showing = input.type === 'text';
    input.type = showing ? 'password' : 'text';
    button.textContent = showing ? 'Show' : 'Hide';
    button.setAttribute('aria-label', showing ? 'Show password' : 'Hide password');
    button.setAttribute('aria-pressed', String(!showing));
  });
});

document.querySelectorAll('form input').forEach((input) => {
  input.addEventListener('input', () => {
    if (input.hasAttribute('aria-invalid')) {
      input.removeAttribute('aria-invalid');
      input.removeAttribute('aria-describedby');
    }
  });
});

document.querySelector('#signin-form').addEventListener('submit', async (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  const email = document.querySelector('#email');
  const password = document.querySelector('#password');
  const remember = form.querySelector('[name="remember"]');

  if (!email.validity.valid || !email.value.trim()) {
    showNotice(signinNotice, 'Enter a valid email address.', { field: email });
    return;
  }
  if (!password.value) {
    showNotice(signinNotice, 'Enter your password.', { field: password });
    return;
  }

  const submit = form.querySelector('[type="submit"]');
  const label = submit.querySelector('span');
  const originalText = label?.textContent || 'Sign in';
  submit.disabled = true;
  if (label) label.textContent = 'Signing in…';
  try {
    const result = await window.IwacuApi.post('/auth/login/', {
      email: email.value.trim(),
      password: password.value,
      device_name: 'Web browser',
    });
    window.IwacuApi.setToken(result.token, { remember: Boolean(remember?.checked) });
    const fullName = [result.user?.first_name, result.user?.last_name].filter(Boolean).join(' ').trim();
    showNotice(signinNotice, `Signed in as ${fullName || result.user?.email}. Redirecting…`, { success: true });
    window.setTimeout(() => {
      window.location.href = safeNextUrl();
    }, 500);
  } catch (error) {
    showNotice(signinNotice, error.message);
  } finally {
    submit.disabled = false;
    if (label) label.textContent = originalText;
  }
});

document.querySelector('#signup-form').addEventListener('submit', async (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  const firstName = document.querySelector('#first-name');
  const lastName = document.querySelector('#last-name');
  const phoneNumber = document.querySelector('#phone-number');
  const email = document.querySelector('#signup-email');
  const newPassword = document.querySelector('#signup-password');
  const terms = form.querySelector('[name="terms"]');

  if (!firstName.value.trim()) {
    showNotice(signupNotice, 'Enter your first name.', { field: firstName });
    return;
  }
  if (!lastName.value.trim()) {
    showNotice(signupNotice, 'Enter your last name.', { field: lastName });
    return;
  }
  if (!phoneNumber.value.trim()) {
    showNotice(signupNotice, 'Enter your phone number.', { field: phoneNumber });
    return;
  }
  if (!email.validity.valid || !email.value.trim()) {
    showNotice(signupNotice, 'Enter a valid email address.', { field: email });
    return;
  }
  if (newPassword.value.length < 10) {
    showNotice(signupNotice, 'Use at least 10 characters for your password.', { field: newPassword });
    return;
  }
  if (!terms.checked) {
    showNotice(signupNotice, 'Please agree to the Terms and Privacy Policy.', { field: terms });
    return;
  }

  const submit = form.querySelector('[type="submit"]');
  const label = submit.querySelector('span');
  const originalText = label?.textContent || 'Create account';
  const cleanEmail = email.value.trim();
  submit.disabled = true;
  if (label) label.textContent = 'Creating account…';

  try {
    await window.IwacuApi.post('/auth/register/', {
      email: cleanEmail,
      password: newPassword.value,
      first_name: firstName.value.trim(),
      last_name: lastName.value.trim(),
      phone_number: phoneNumber.value.trim(),
    });
    const loginResult = await window.IwacuApi.post('/auth/login/', {
      email: cleanEmail,
      password: newPassword.value,
      device_name: 'Web browser',
    });
    window.IwacuApi.setToken(loginResult.token, { remember: false });
    showNotice(signupNotice, 'Your account is ready. Redirecting…', { success: true });
    window.setTimeout(() => {
      window.location.href = safeNextUrl();
    }, 500);
  } catch (error) {
    showNotice(signupNotice, error.message);
  } finally {
    submit.disabled = false;
    if (label) label.textContent = originalText;
  }
});

document.querySelector('#forgot-link').addEventListener('click', (event) => {
  event.preventDefault();
  showNotice(signinNotice, 'Password resets are currently handled by Iwacu support.');
});

const infoMessages = {
  help: 'Need help? Sign in to check your orders or contact Iwacu support.',
  terms: 'By creating an Iwacu account, you agree to provide accurate delivery and contact details.',
  privacy: 'Iwacu uses your account details solely to manage your cart, saved addresses, and orders.',
};

document.querySelectorAll('[data-info]').forEach((link) => {
  link.addEventListener('click', (event) => {
    event.preventDefault();
    const targetNotice = shell.classList.contains('is-signup') ? signupNotice : signinNotice;
    showNotice(targetNotice, infoMessages[link.dataset.info] ?? '');
  });
});

const initialMode =
  new URLSearchParams(window.location.search).get('mode') === 'signup' ||
  window.location.hash === '#signup'
    ? 'signup'
    : 'signin';

setMode(initialMode);
