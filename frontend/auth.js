/**
 * KargoGraph – Minimal client-side auth (localStorage, no server login required)
 * Accounts are stored as hashed objects in localStorage under "kg_accounts".
 * Session is stored under "kg_session" = { username, email, displayName }.
 */

const KG_ACCOUNTS_KEY = "kg_accounts";
const KG_SESSION_KEY  = "kg_session";

/* ── helpers ── */
function _hash(str) {
  // Tiny deterministic hash – NOT cryptographic, fine for a local school project
  let h = 0;
  for (let i = 0; i < str.length; i++) {
    h = (Math.imul(31, h) + str.charCodeAt(i)) | 0;
  }
  return h.toString(16);
}

function _loadAccounts() {
  try { return JSON.parse(localStorage.getItem(KG_ACCOUNTS_KEY)) || {}; }
  catch { return {}; }
}
function _saveAccounts(accounts) {
  localStorage.setItem(KG_ACCOUNTS_KEY, JSON.stringify(accounts));
}

/* ── public API ── */
const KGAuth = {
  /** Returns current session object or null */
  session() {
    try { return JSON.parse(localStorage.getItem(KG_SESSION_KEY)); }
    catch { return null; }
  },

  isLoggedIn() { return !!this.session(); },

  /** Register a new account. Returns { ok, error } */
  register(email, username, password) {
    if (!email || !username || !password) return { ok: false, error: "All fields required." };
    if (password.length < 4)              return { ok: false, error: "Password must be at least 4 characters." };
    const accounts = _loadAccounts();
    const key = username.toLowerCase();
    if (accounts[key])                    return { ok: false, error: "Username already taken." };
    if (Object.values(accounts).some(a => a.email === email.toLowerCase()))
                                          return { ok: false, error: "Email already in use." };
    accounts[key] = { email: email.toLowerCase(), username, passwordHash: _hash(password) };
    _saveAccounts(accounts);
    this._startSession(accounts[key]);
    return { ok: true };
  },

  /** Login. Returns { ok, error } */
  login(usernameOrEmail, password) {
    if (!usernameOrEmail || !password) return { ok: false, error: "All fields required." };
    const accounts = _loadAccounts();
    let account = null;
    const lo = usernameOrEmail.toLowerCase();
    if (accounts[lo]) {
      account = accounts[lo];
    } else {
      account = Object.values(accounts).find(a => a.email === lo);
    }
    if (!account)                         return { ok: false, error: "Account not found." };
    if (account.passwordHash !== _hash(password))
                                          return { ok: false, error: "Incorrect password." };
    this._startSession(account);
    return { ok: true };
  },

  _startSession(account) {
    localStorage.setItem(KG_SESSION_KEY, JSON.stringify({
      username: account.username,
      email: account.email,
    }));
  },

  logout() {
    localStorage.removeItem(KG_SESSION_KEY);
  },

  /** Update email or password. Returns { ok, error } */
  updateAccount({ newEmail, currentPassword, newPassword }) {
    const sess = this.session();
    if (!sess) return { ok: false, error: "Not logged in." };
    const accounts = _loadAccounts();
    const key = sess.username.toLowerCase();
    const account = accounts[key];
    if (!account) return { ok: false, error: "Account not found." };

    if (newEmail) {
      account.email = newEmail.toLowerCase();
    }
    if (currentPassword && newPassword) {
      if (account.passwordHash !== _hash(currentPassword))
        return { ok: false, error: "Current password is incorrect." };
      account.passwordHash = _hash(newPassword);
    }
    _saveAccounts(accounts);
    this._startSession(account);
    return { ok: true };
  },

  /* ── Saved Routes ── */
  _routesKey() {
    const s = this.session();
    return s ? `kg_routes_${s.username.toLowerCase()}` : null;
  },

  getSavedRoutes() {
    const k = this._routesKey();
    if (!k) return [];
    try { return JSON.parse(localStorage.getItem(k)) || []; }
    catch { return []; }
  },

  saveRoute(routeObj) {
    const k = this._routesKey();
    if (!k) return { ok: false, error: "Must be logged in to save routes." };
    const routes = this.getSavedRoutes();
    const entry = {
      id:        Date.now(),
      name:      routeObj.name || `Route ${routes.length + 1}`,
      start:     routeObj.start,
      startName: routeObj.startName,
      dest:      routeObj.dest,
      destName:  routeObj.destName,
      distKm:    routeObj.distKm,
      fuelL:     routeObj.fuelL,
      fuelPhp:   routeObj.fuelPhp,
      path:      routeObj.path || [],
      stops:     routeObj.stops || [],
      mode:      routeObj.mode || "ordered_exact",
      savedAt:   new Date().toLocaleString("en-PH"),
    };
    routes.unshift(entry);
    localStorage.setItem(k, JSON.stringify(routes));
    return { ok: true, entry };
  },

  deleteRoute(id) {
    const k = this._routesKey();
    if (!k) return;
    const routes = this.getSavedRoutes().filter(r => r.id !== id);
    localStorage.setItem(k, JSON.stringify(routes));
  },
};

/* ── Navbar injection ── */
/**
 * Call injectNavbar(activePage) from each page.
 * activePage: "home" | "plan" | "modify" | "saved" | "about" | "account"
 */
function injectNavbar(activePage) {
  const sess = KGAuth.session();
  const isLoggedIn = !!sess;

  const navItems = [
    { id: "home",    href: "home.html",         label: "Home",         icon: `<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M3 12l2-2m0 0l7-7 7 7M5 10v10a1 1 0 001 1h3m10-11l2 2m-2-2v10a1 1 0 01-1 1h-3m-6 0a1 1 0 001-1v-4a1 1 0 011-1h2a1 1 0 011 1v4a1 1 0 001 1m-6 0h6"/>` },
    { id: "plan",    href: "plan_route.html",    label: "Plan a Route", icon: `<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 20l-5.447-2.724A1 1 0 013 16.382V5.618a1 1 0 011.447-.894L9 7m0 13l6-3m-6 3V7m6 10l4.553 2.276A1 1 0 0021 18.382V7.618a1 1 0 00-.553-.894L15 4m0 13V4m0 0L9 7"/>` },
    { id: "modify",  href: "modify_map.html",    label: "Modify Map",   icon: `<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M11 5H6a2 2 0 00-2 2v11a2 2 0 002 2h11a2 2 0 002-2v-5m-1.414-9.414a2 2 0 112.828 2.828L11.828 15H9v-2.828l8.586-8.586z"/>` },
    { id: "saved",   href: "saved_routes.html",  label: "Saved Routes", icon: `<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M5 5a2 2 0 012-2h10a2 2 0 012 2v16l-7-3.5L5 21V5z"/>` },
    { id: "about",   href: "about.html",         label: "About",        icon: `<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13 16h-1v-4h-1m1-4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z"/>` },
    {
      id: "account",
      href: "account.html",
      label: isLoggedIn ? (sess.username) : "Log In",
      icon: `<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M5.121 17.804A13.937 13.937 0 0112 16c2.5 0 4.847.655 6.879 1.804M15 10a3 3 0 11-6 0 3 3 0 016 0zm6 2a9 9 0 11-18 0 9 9 0 0118 0z"/>`,
    },
  ];

  const links = navItems.map(item => {
    const isActive = item.id === activePage;
    const base   = "px-3 py-1.5 rounded-lg text-xs font-semibold transition-colors flex items-center gap-1.5";
    const active = "text-brand-900 bg-brand-50 border border-brand-200 font-bold";
    const inactive = "text-slate-600 hover:text-brand-900 hover:bg-slate-100";
    return `
      <a href="${item.href}" class="${base} ${isActive ? active : inactive}">
        <svg class="w-3.5 h-3.5 ${isActive ? 'text-sky-600' : 'text-slate-500'}" fill="none" stroke="currentColor" viewBox="0 0 24 24">${item.icon}</svg>
        ${item.label}
      </a>`;
  }).join("");

  const html = `
  <header class="bg-white border-b border-slate-200 sticky top-0 z-30 shadow-sm" id="kg-navbar">
    <div class="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 h-16 flex items-center justify-between">

      <!-- Brand / Logo -->
      <a href="home.html" class="flex items-center text-brand-900 group shrink-0">
        <svg class="w-8 h-8 mr-2 text-brand-900 transition-transform group-hover:scale-105" viewBox="0 0 24 24" fill="currentColor">
          <path d="M2 7h5v2H2V7zm-1 4h6v2H1v-2zm3 4h4v2H4v-2z" opacity="0.75"/>
          <path d="M9 5h7c.55 0 1 .45 1 1v2h2.5c.38 0 .73.22.89.55l2 4c.07.14.11.3.11.45V16c0 .55-.45 1-1 1h-1.18c-.41 1.16-1.52 2-2.82 2s-2.41-.84-2.82-2H13.82c-.41 1.16-1.52 2-2.82 2s-2.41-.84-2.82-2H8c-.55 0-1-.45-1-1V6c0-.55.45-1 1-1h1zm8.5 4V7H9v8h.18c.41-1.16 1.52-2 2.82-2s2.41.84 2.82 2h1.36c.41-1.16 1.52-2 2.82-2s2.41.84 2.82 2h.5v-2.5l-1.6-3.2A1 1 0 0 0 20 11h-2.5zm-5.5 8c.83 0 1.5-.67 1.5-1.5S12.83 14 12 14s-1.5.67-1.5 1.5.67 1.5 1.5 1.5zm6.5 0c.83 0 1.5-.67 1.5-1.5s-.67-1.5-1.5-1.5-1.5.67-1.5 1.5.67 1.5 1.5 1.5z"/>
        </svg>
        <div class="leading-none hidden sm:block">
          <span class="text-xs font-black tracking-widest text-brand-900 uppercase">CPE 3104 | GROUP 5</span>
          <span class="block text-[10px] text-slate-500 font-medium">Final Course Project</span>
        </div>
      </a>

      <!-- Nav links -->
      <nav class="hidden md:flex items-center gap-1">${links}</nav>

      <!-- Authors badge -->
      <div class="shrink-0">
        <div class="skewed-tag bg-brand-900 text-white px-3 py-1.5 rounded shadow-sm hover:bg-brand-800 transition-colors">
          <span class="text-[10px] font-bold tracking-wider uppercase">AYAP | LASTIMOZO | RACELIS</span>
        </div>
      </div>

    </div>
  </header>`;

  // Write into placeholder
  const placeholder = document.getElementById("navbar-placeholder");
  if (placeholder) placeholder.outerHTML = html;
}
