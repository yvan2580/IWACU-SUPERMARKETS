const shell = document.querySelector('#auth-shell');
const signinSide = document.querySelector('.signin-side');
const signupSide = document.querySelector('.signup-side');
const signinMessage = document.querySelector('.signin-message');
const signupMessage = document.querySelector('.signup-message');
const signinNotice = document.querySelector('#form-notice');
const signupNotice = document.querySelector('#signup-notice');
const accountType = document.querySelector('#account-type');
const businessFields = document.querySelector('#business-fields');

function updateAccountFields() {
  const isBusiness = accountType?.value === 'business';
  if (businessFields) businessFields.hidden = !isBusiness;
  businessFields?.querySelectorAll('input, select').forEach((field) => {
    field.required = isBusiness && ['business-name', 'business-category', 'business-phone', 'district', 'opening-hours'].includes(field.id);
  });
}

accountType?.addEventListener('change', updateAccountFields);
updateAccountFields();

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
  const email = document.querySelector('#email');
  const password = document.querySelector('#password');

  if (!email.validity.valid) {
    showNotice(signinNotice, 'Enter a valid email address.', { field: email });
  } else if (password.value.length < 8) {
    showNotice(signinNotice, 'Your password must be at least 8 characters.', { field: password });
  } else {
    const submit = event.currentTarget.querySelector('[type="submit"]');
    const remember = event.currentTarget.querySelector('[name="remember"]');
    submit.disabled = true;
    try {
      const result = await window.IwacuApi.post('/auth/login/', {
        email: email.value.trim(),
        password: password.value,
        remember: Boolean(remember?.checked),
      });
      showNotice(signinNotice, `Signed in as ${result.user.name || result.user.email}. Redirecting…`, { success: true });
      window.setTimeout(() => {
        window.location.href = 'market.html';
      }, 700);
    } catch (error) {
      showNotice(signinNotice, error.message);
    } finally {
      submit.disabled = false;
    }
  }
});

document.querySelector('#signup-form').addEventListener('submit', async (event) => {
  event.preventDefault();
  const name = document.querySelector('#name');
  const email = document.querySelector('#signup-email');
  const newPassword = document.querySelector('#signup-password');
  const terms = document.querySelector('#signup-form [name="terms"]');
  const isBusiness = accountType?.value === 'business';

  if (!name.value.trim()) {
    showNotice(signupNotice, 'Enter your name to continue.', { field: name });
  } else if (!email.validity.valid) {
    showNotice(signupNotice, 'Enter a valid email address.', { field: email });
  } else if (newPassword.value.length < 8) {
    showNotice(signupNotice, 'Use at least 8 characters for your password.', { field: newPassword });
  } else if (!terms.checked) {
    showNotice(signupNotice, 'Please agree to the Terms and Privacy Policy.', { field: terms });
  } else {
    const form = event.currentTarget;
    const submit = form.querySelector('[type="submit"]');
    const payload = {
      full_name: name.value.trim(),
      email: email.value.trim(),
      password: newPassword.value,
      account_type: isBusiness ? 'business' : 'customer',
    };
    if (isBusiness) {
      payload.business_name = document.querySelector('#business-name').value.trim();
      payload.business_category = document.querySelector('#business-category').value;
      payload.business_phone = document.querySelector('#business-phone').value.trim();
      payload.district = document.querySelector('#district').value.trim();
      payload.sector = document.querySelector('#sector').value.trim();
      payload.street_address = document.querySelector('#street-address').value.trim();
      payload.opening_hours = document.querySelector('#opening-hours').value.trim();
      payload.business_description = document.querySelector('#business-description').value.trim();
      payload.listing_management = document.querySelector('#listing-management').value;
      const requiredFieldMap = {
        business_name: '#business-name',
        business_category: '#business-category',
        business_phone: '#business-phone',
        district: '#district',
        opening_hours: '#opening-hours',
      };
      for (const [key, selector] of Object.entries(requiredFieldMap)) {
        if (!payload[key]) {
          showNotice(signupNotice, 'Complete the required business details.', { field: document.querySelector(selector) });
          return;
        }
      }
    }
    submit.disabled = true;
    try {
      const result = await window.IwacuApi.post('/auth/register/', payload);
      if (result.account_type === 'business') {
        form.reset();
        updateAccountFields();
        showNotice(signupNotice, 'Your business application is received and awaiting Iwacu approval.', { success: true });
      } else {
        showNotice(signupNotice, 'Your customer account is ready. Redirecting…', { success: true });
        window.setTimeout(() => {
          window.location.href = 'market.html';
        }, 700);
      }
    } catch (error) {
      showNotice(signupNotice, error.message);
    } finally {
      submit.disabled = false;
    }
  }
});

document.querySelector('#forgot-link').addEventListener('click', (event) => {
  event.preventDefault();
  showNotice(signinNotice, 'Password reset is currently handled by Iwacu support. Contact support for help accessing your account.');
});

document.querySelector('.sso-button').addEventListener('click', () => {
  showNotice(signinNotice, 'Google sign-in is not available yet. Please sign in with your email and password.');
});

const infoMessages = {
  help: 'Need help? Contact Iwacu support or visit the Shop Request page for assistance.',
  terms: 'By creating an Iwacu account, you agree to provide accurate business and order details.',
  privacy: 'Iwacu uses your account details solely to manage storefronts, requests, and order fulfillment.',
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
