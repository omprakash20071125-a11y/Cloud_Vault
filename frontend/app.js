
(() => {
  "use strict";

  const API_BASE = String(window.CLOUD_VAULT_API_BASE_URL ||"https://cloud-vault-8dwl.onrender.com/api/v1").replace(/\/+$/, "");
  const app = document.getElementById("app");
  const toastRegion = document.getElementById("toast-region");

  const state = {
    accessToken: localStorage.getItem("cv_access_token"),
    refreshToken: localStorage.getItem("cv_refresh_token"),
    user: null,
    route: location.hash.replace(/^#\/?/, "") || "home",
    busy: false,
    folderId: null,
    folderStack: [],
    storage: null,
  };

  const navItems = [
    ["dashboard", "Overview", "⌂"],
    ["files", "My files", "▤"],
    ["folders", "Folders", "▣"],
    ["search", "Search", "⌕"],
    ["recycle-bin", "Recycle bin", "▧"],
    ["activity", "Activity", "◷"],
    ["settings", "Settings", "⚙"],
  ];

  function escapeHTML(value) {
    return String(value ?? "").replace(/[&<>"']/g, c => ({
      "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
    })[c]);
  }

  function toast(message, kind = "info") {
    const node = document.createElement("div");
    node.className = `toast ${kind}`;
    node.textContent = message;
    toastRegion.appendChild(node);
    setTimeout(() => node.remove(), 4200);
  }

  function setTokens(access, refresh) {
    state.accessToken = access;
    state.refreshToken = refresh;
    localStorage.setItem("cv_access_token", access);
    localStorage.setItem("cv_refresh_token", refresh);
  }

  function clearTokens() {
    state.accessToken = null;
    state.refreshToken = null;
    localStorage.removeItem("cv_access_token");
    localStorage.removeItem("cv_refresh_token");
  }

  function errorText(error) {
    if (typeof error === "string") return error;
    return error?.message || "Something went wrong. Please try again.";
  }

  async function refreshAccessToken() {
    if (!state.refreshToken) return false;

    try {
      const response = await fetch(`${API_BASE}/auth/refresh`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ refresh_token: state.refreshToken }),
      });

      if (!response.ok) throw new Error("Session expired");

      const data = await response.json();
      setTokens(data.access_token, data.refresh_token);
      return true;
    } catch {
      clearTokens();
      state.user = null;
      return false;
    }
  }

  async function api(path, options = {}, retried = false) {
    const headers = new Headers(options.headers || {});

    if (state.accessToken) {
      headers.set("Authorization", `Bearer ${state.accessToken}`);
    }

    if (
      options.body !== undefined &&
      !(options.body instanceof FormData) &&
      !headers.has("Content-Type")
    ) {
      headers.set("Content-Type", "application/json");
    }

    const response = await fetch(`${API_BASE}${path}`, {
      ...options,
      headers
    });

    if (
      response.status === 401 &&
      !retried &&
      !path.includes("/auth/login") &&
      !path.includes("/auth/register") &&
      !path.includes("/auth/refresh")
    ) {
      const refreshed = await refreshAccessToken();

      if (refreshed) return api(path, options, true);

      location.hash = "#/login";
      throw new Error("Your session has expired. Please sign in again.");
    }

    const raw = await response.text();
    let data = null;

    if (raw) {
      try {
        data = JSON.parse(raw);
      } catch {
        data = raw;
      }
    }

    if (!response.ok) {
      let message = response.statusText || "Request failed";

      if (data && typeof data === "object") {
        if (typeof data.detail === "string") {
          message = data.detail;
        } else if (Array.isArray(data.detail)) {
          message = data.detail.map(x => x.msg || JSON.stringify(x)).join(", ");
        } else if (typeof data.message === "string") {
          message = data.message;
        }
      } else if (typeof data === "string" && data) {
        message = data;
      }

      throw new Error(message);
    }

    return data;
  }

  const jsonBody = value => JSON.stringify(value);

  const formatBytes = bytes => {
    const n = Number(bytes || 0);
    if (!n) return "0 B";

    const units = ["B", "KB", "MB", "GB", "TB"];
    const i = Math.min(
      units.length - 1,
      Math.floor(Math.log(n) / Math.log(1024))
    );

    return `${(n / Math.pow(1024, i)).toFixed(i ? 1 : 0)} ${units[i]}`;
  };

  const formatDate = value =>
    value
      ? new Date(value).toLocaleDateString(undefined, {
          year: "numeric",
          month: "short",
          day: "numeric"
        })
      : "—";

  const formatDateTime = value => value ? new Date(value).toLocaleString() : "—";
  const initials = name => String(name || "U").trim().slice(0, 1).toUpperCase();

  function navigate(route) {
    if (route !== "folders") {
      state.folderId = null;
      state.folderStack = [];
    }

    location.hash = `#/${route}`;
  }

  function pageTitle(title, subtitle, action = "") {
    return `<div class="page-heading">
      <div>
        <h1 class="page-title">${escapeHTML(title)}</h1>
        <p class="page-subtitle">${escapeHTML(subtitle || "")}</p>
      </div>
      ${action}
    </div>`;
  }

  function emptyState(title, description, symbol = "⌕") {
    return `<div class="empty-state">
      <div class="empty-symbol">${symbol}</div>
      <div class="empty-title">${escapeHTML(title)}</div>
      <div class="empty-desc">${escapeHTML(description)}</div>
    </div>`;
  }

  function loadingState() {
    return `<div class="loading-state"><span class="spinner"></span> Loading your vault…</div>`;
  }

  function modal(title, fields, submitLabel = "Save") {
    return `<div class="modal-backdrop" id="modal-backdrop">
      <form class="modal-box" id="modal-form">
        <div class="modal-head">
          <h2>${escapeHTML(title)}</h2>
          <button type="button" class="modal-close" data-action="close-modal">×</button>
        </div>
        <div class="modal-fields">${fields}</div>
        <div class="modal-actions">
          <button type="button" class="button button-secondary" data-action="close-modal">Cancel</button>
          <button class="button button-primary" type="submit">${escapeHTML(submitLabel)}</button>
        </div>
      </form>
    </div>`;
  }


function renderLanding() {
  app.innerHTML = `
    <main class="landing">
      <nav class="landing-nav">
        <div class="landing-logo">
          <div class="brand-mark">C</div>
          <span class="landing-logo-name">Cloud Vault</span>
        </div>

        <div class="landing-nav-actions">
          <a class="landing-nav-link" href="#/login">Sign In</a>
          <a class="button button-primary" href="#/register">Get Started</a>
        </div>
      </nav>

      <section class="landing-hero">
        <div class="landing-copy">
          <div class="landing-eyebrow">
            <span>✦</span> YOUR PERSONAL CLOUD STORAGE
          </div>

          <h1>
            Your files.<br>
            Your space.<br>
            <span>Your control.</span>
          </h1>

          <p>
            A simple and secure place to store, organize, and manage
            your files. Keep everything important in one personal
            workspace.
          </p>

          <div class="landing-actions">
            <a class="button button-primary" href="#/register">
              Get Started <span>→</span>
            </a>

            <a class="button button-secondary" href="#/login">
              Sign In
            </a>
          </div>

          <div class="landing-note">
            Simple file management. Your personal space.
          </div>
        </div>

        <div class="landing-visual">
          <div class="landing-visual-card">
            <div class="landing-visual-header">
              <div>
                <div class="landing-visual-title">My Vault</div>
                <div class="landing-visual-caption">Personal workspace</div>
              </div>
              <span class="landing-visual-status">● Secure</span>
            </div>

            <div class="landing-storage">
              <div class="landing-storage-top">
                <span>Storage overview</span>
                <span>68% available</span>
              </div>
              <div class="progress">
                <span style="width:32%"></span>
              </div>
              <div class="landing-storage-foot">
                Manage your personal storage
              </div>
            </div>

            <div class="landing-file">
              <div class="landing-file-icon">▤</div>
              <div>
                <div class="landing-file-name">Documents</div>
                <div class="landing-file-meta">Your important files</div>
              </div>
              <div class="landing-file-size">Folder</div>
            </div>

            <div class="landing-file">
              <div class="landing-file-icon">▧</div>
              <div>
                <div class="landing-file-name">Images</div>
                <div class="landing-file-meta">Your photos and images</div>
              </div>
              <div class="landing-file-size">Folder</div>
            </div>

            <div class="landing-file">
              <div class="landing-file-icon">PDF</div>
              <div>
                <div class="landing-file-name">Project Report</div>
                <div class="landing-file-meta">PDF document</div>
              </div>
              <div class="landing-file-size">2.4 MB</div>
            </div>
          </div>
        </div>
      </section>

      <section class="landing-features">
        <div class="landing-section">
          <div class="landing-section-heading">
            <h2>Everything in one place.</h2>
            <p>
              Manage your digital files with a simple and organized workspace.
            </p>
          </div>

          <div class="landing-feature-grid">
            <article class="landing-feature">
              <div class="landing-feature-icon">♢</div>
              <h3>Secure Storage</h3>
              <p>
                Keep your personal files in your own dedicated storage space.
              </p>
            </article>

            <article class="landing-feature">
              <div class="landing-feature-icon">▣</div>
              <h3>Organized Workspace</h3>
              <p>
                Create folders, manage files, and keep everything organized.
              </p>
            </article>

            <article class="landing-feature">
              <div class="landing-feature-icon">↗</div>
              <h3>Easy File Access</h3>
              <p>
                Upload, download, rename, and manage your files with ease.
              </p>
            </article>
          </div>
        </div>
      </section>

      <footer class="landing-footer">
        <span>© ${new Date().getFullYear()} Cloud Vault</span>
        <span>Your files. Your space. Your control.</span>
      </footer>
    </main>
  `;
}

  function renderAuth(mode = "login", error = "") {
    const register = mode === "register";

    app.innerHTML = `<main class="auth-wrap">
      <section class="auth-card">
        <div class="auth-visual">
          <div class="auth-brand">
            <div class="brand-mark">C</div>
            <span>Cloud Vault</span>
          </div>
          <div>
            <div class="auth-tag">YOUR SPACE. YOUR CONTROL.</div>
            <h1>Everything important, in one secure place.</h1>
            <p>A personal file workspace running on infrastructure you control.</p>
          </div>
          <p>Private storage, built around you.</p>
        </div>

        <div class="auth-form-wrap">
          <form class="auth-form" id="auth-form">
            <div class="auth-eyebrow">${register ? "GET STARTED" : "WELCOME BACK"}</div>
            <h2>${register ? "Create your account" : "Sign in to your vault"}</h2>
            <p class="sub">${register ? "Set up your personal file space." : "Enter your account details to continue."}</p>

            ${register ? `
              <div class="field">
                <label for="username">Username</label>
                <input class="input" id="username" name="username" required minlength="3" maxlength="50" placeholder="Your name">
              </div>
            ` : ""}

            <div class="field">
              <label for="email">Email address</label>
              <input class="input" id="email" name="email" type="email" required placeholder="you@example.com">
            </div>

            <div class="field">
              <label for="password">Password</label>
              <div class="password-box">
                <input class="input" id="password" name="password" type="password" required ${register ? 'minlength="8" maxlength="128"' : ""} placeholder="••••••••">
                <button class="password-toggle" type="button" data-action="toggle-password">SHOW</button>
              </div>
            </div>

            ${error ? `<div class="form-error">${escapeHTML(error)}</div>` : ""}

            <button class="button button-primary auth-submit" type="submit">
              ${register ? "Create account" : "Sign in"}
            </button>

            <div class="auth-switch">
              ${register ? "Already have an account?" : "New to Cloud Vault?"}
              <button type="button" data-action="switch-auth" data-mode="${register ? "login" : "register"}">
                ${register ? "Sign in" : "Create an account"}
              </button>
            </div>
          </form>
        </div>
      </section>
    </main>`;

    document.getElementById("auth-form").addEventListener("submit", async event => {
      event.preventDefault();

      const form = new FormData(event.currentTarget);
      const email = String(form.get("email") || "").trim();
      const password = String(form.get("password") || "");
      const submit = event.currentTarget.querySelector('button[type="submit"]');

      submit.disabled = true;
      submit.textContent = "Please wait…";

      try {
        if (register) {
          const username = String(form.get("username") || "").trim();

          await api("/auth/register", {
            method: "POST",
            body: jsonBody({ email, username, password })
          });
        }

        const tokens = await api("/auth/login", {
          method: "POST",
          body: jsonBody({ email, password })
        });

        setTokens(tokens.access_token, tokens.refresh_token);
        await loadMe();
        navigate("dashboard");

        toast(
          register ? "Account created. Welcome to Cloud Vault!" : "Welcome back.",
          "success"
        );
      } catch (err) {
        renderAuth(mode, errorText(err));
      }
    });
  }

  async function loadMe() {
    state.user = await api("/auth/me");
  }

  function renderShell(content, active) {
    const user = state.user || {};

    const nav = navItems.map(([route, label, icon]) =>
      `<a class="nav-link ${active === route ? "active" : ""}" href="#/${route}">
        <span class="nav-icon">${icon}</span>${label}
      </a>`
    ).join("");

    const pct = Math.max(
      0,
      Math.min(100, Number(state.storage?.usage_percentage || 0))
    );

    app.innerHTML = `<div class="app-shell">
      <div class="mobile-overlay" id="mobile-overlay"></div>

      <aside class="sidebar" id="sidebar">
        <div class="sidebar-brand">
          <div class="brand-mark">C</div>
          <div>
            <div class="brand-name">Cloud Vault</div>
            <div class="brand-caption">Personal file space</div>
          </div>
        </div>

        <div class="nav-label">WORKSPACE</div>
        <nav class="nav-list">${nav}</nav>

        <div class="sidebar-bottom">
          <div class="storage-mini">
            <div class="storage-mini-head">
              <span>Storage used</span>
              <span>${pct.toFixed(1)}%</span>
            </div>
            <div class="progress"><span style="width:${pct}%"></span></div>
            <div class="storage-mini-foot">
              ${formatBytes(state.storage?.storage_used_bytes)}
              of ${formatBytes(state.storage?.storage_quota_bytes)}
            </div>
          </div>

          <div class="user-block">
            <div class="avatar">${escapeHTML(initials(user.username))}</div>
            <div class="user-meta">
              <div class="user-name">${escapeHTML(user.username || "User")}</div>
              <div class="user-email">${escapeHTML(user.email || "")}</div>
            </div>
            <button class="icon-button" title="Sign out" data-action="logout">⇥</button>
          </div>
        </div>
      </aside>

      <div class="main-area">
        <header class="topbar">
          <div class="topbar-left">
            <button class="mobile-menu" data-action="mobile-menu">☰</button>
            <span>Workspace</span>
          </div>
          <div class="topbar-right">Secure&nbsp; · &nbsp;Self-hosted&nbsp; · &nbsp;Personal</div>
        </header>

        <main class="page">${content}</main>
      </div>
    </div>`;
  }

  async function loadStorage() {
    try {
      state.storage = await api("/storage/usage");
    } catch {
      // Dashboard can still render.
    }
  }

  async function renderDashboard() {
    const [usage, files, folders] = await Promise.all([
      api("/storage/usage"),
      api("/files/?limit=5&offset=0"),
      api("/folders/?limit=5&offset=0"),
    ]);

    state.storage = usage;

    const pct = Math.max(0, Math.min(100, Number(usage.usage_percentage || 0)));

    const recent = (files.items || []).length
      ? files.items.map(file => `
        <div class="activity-item">
          <div class="file-symbol">▤</div>
          <div class="activity-main">
            <div class="activity-action">${escapeHTML(file.original_filename)}</div>
            <div class="activity-meta">${formatBytes(file.size_bytes)} · ${formatDate(file.created_at)}</div>
          </div>
          <span class="status">${escapeHTML(file.status)}</span>
        </div>
      `).join("")
      : emptyState("No files yet", "Upload your first file to see it here.", "▤");

    const content = `${pageTitle(
      "Overview",
      "A clear view of your personal file space.",
      `<a class="button button-primary" href="#/files">↑ &nbsp;Manage files</a>`
    )}

      <section class="grid stats-grid">
        <div class="card stat-card">
          <div class="stat-top"><span>Storage used</span><span class="stat-icon">▱</span></div>
          <div class="stat-value">${formatBytes(usage.storage_used_bytes)}</div>
          <div class="stat-note">of ${formatBytes(usage.storage_quota_bytes)} quota</div>
          <div class="progress"><span style="width:${pct}%"></span></div>
          <div class="stat-note">${pct.toFixed(1)}% used · ${formatBytes(usage.storage_available_bytes)} available</div>
        </div>

        <div class="card stat-card">
          <div class="stat-top"><span>Recent files</span><span class="stat-icon">▤</span></div>
          <div class="stat-value">${files.total}</div>
          <div class="stat-note">Files in your root directory</div>
          <a class="text-link" href="#/files" style="display:inline-block;margin-top:15px">Browse files ↗</a>
        </div>

        <div class="card stat-card">
          <div class="stat-top"><span>Root folders</span><span class="stat-icon">▣</span></div>
          <div class="stat-value">${folders.total}</div>
          <div class="stat-note">Folders in your root directory</div>
          <a class="text-link" href="#/folders" style="display:inline-block;margin-top:15px">Explore folders ↗</a>
        </div>
      </section>

      <section class="grid content-grid">
        <div class="card">
          <div class="card-heading">
            <div>
              <h2 class="card-title">Recent files</h2>
              <div class="card-desc">Your latest uploads in the root directory</div>
            </div>
            <a class="text-link" href="#/files">View all</a>
          </div>
          <div class="card-pad">${recent}</div>
        </div>

        <div class="card">
          <div class="card-heading">
            <div>
              <h2 class="card-title">Quick access</h2>
              <div class="card-desc">Jump back into your workspace</div>
            </div>
          </div>
          <div class="card-pad">
            <a class="quick-link" href="#/files">
              <span class="quick-icon">▤</span>
              <span><span class="quick-name">All files</span><div class="quick-desc">Browse and upload files</div></span>
              <span class="quick-arrow">↗</span>
            </a>
            <a class="quick-link" href="#/folders">
              <span class="quick-icon">▣</span>
              <span><span class="quick-name">Folders</span><div class="quick-desc">Organize your workspace</div></span>
              <span class="quick-arrow">↗</span>
            </a>
            <a class="quick-link" href="#/activity">
              <span class="quick-icon">◷</span>
              <span><span class="quick-name">Activity</span><div class="quick-desc">See recent changes</div></span>
              <span class="quick-arrow">↗</span>
            </a>
          </div>
        </div>
      </section>`;

    renderShell(content, "dashboard");
  }

  function fileIcon(type) {
    if (String(type || "").startsWith("image/")) return "▧";
    if (String(type || "").includes("pdf")) return "PDF";

    if (
      String(type || "").includes("spreadsheet") ||
      String(type || "").includes("excel")
    ) return "▦";

    return "▤";
  }

  function fileRows(items) {
    if (!items?.length) {
      return emptyState("No files here", "Upload a file to get started.", "▤");
    }

    return `<div class="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Name</th>
            <th>Size</th>
            <th>Created</th>
            <th>Status</th>
            <th style="text-align:right">Actions</th>
          </tr>
        </thead>
        <tbody>
          ${items.map(file => `
            <tr>
              <td>
                <div class="file-cell">
                  <div class="file-symbol">${escapeHTML(fileIcon(file.content_type))}</div>
                  <div>
                    <div class="file-title">${escapeHTML(file.original_filename)}</div>
                    <div class="file-subtitle">${escapeHTML(file.content_type)}</div>
                  </div>
                </div>
              </td>
              <td>${formatBytes(file.size_bytes)}</td>
              <td>${formatDate(file.created_at)}</td>
              <td><span class="status">${escapeHTML(file.status)}</span></td>
              <td>
                <div class="row-actions">
                  <button class="action-btn" title="Download" data-action="download-file" data-id="${file.id}">↓</button>
                  <button class="action-btn" title="Rename" data-action="rename-file" data-id="${file.id}" data-name="${escapeHTML(file.original_filename)}">✎</button>
                  <button class="action-btn" title="Move" data-action="move-file" data-id="${file.id}">⇄</button>
                  <button class="action-btn danger" title="Move to recycle bin" data-action="trash-file" data-id="${file.id}">🗑</button>
                </div>
              </td>
            </tr>
          `).join("")}
        </tbody>
      </table>
    </div>`;
  }

  async function renderFiles() {
    const [filePage, folderPage] = await Promise.all([
      api("/files/?limit=100&offset=0"),
      api("/folders/?limit=100&offset=0"),
    ]);

    state.storage = await api("/storage/usage").catch(() => state.storage);

    const content = `${pageTitle(
      "My files",
      "Upload and manage files in your root directory.",
      `<label class="button button-primary" for="file-upload">↑ &nbsp;Upload files<input id="file-upload" type="file" multiple hidden></label>`
    )}

      <div class="card">
        <div class="toolbar">
          <div class="toolbar-left">
            <strong style="font-size:11px">Root directory</strong>
            <span style="color:var(--muted);font-size:10px">${filePage.total} files · ${folderPage.total} folders</span>
          </div>
          <div class="toolbar-right">
            <input id="file-filter" class="search-input" placeholder="Filter these files…">
          </div>
        </div>

        ${folderPage.items?.length ? `
          <div class="folder-grid grid">
            ${folderPage.items.map(folder => `
              <div class="folder-card">
                <button class="folder-card-open" style="display:flex;min-width:0;flex:1;align-items:center;gap:11px;border:0;background:none;text-align:left"
                  data-action="open-folder" data-id="${folder.id}" data-name="${escapeHTML(folder.name)}">
                  <span class="folder-icon">▣</span>
                  <span class="folder-info">
                    <span class="folder-name">${escapeHTML(folder.name)}</span>
                    <span class="folder-date">Folder · ${formatDate(folder.updated_at)}</span>
                  </span>
                </button>
                <div class="folder-card-actions">
                  <button class="action-btn danger" title="Move folder to recycle bin"
                    data-action="trash-folder" data-id="${folder.id}">🗑</button>
                </div>
              </div>
            `).join("")}
          </div>
        ` : ""}

        <div id="files-table">${fileRows(filePage.items)}</div>
      </div>`;

    renderShell(content, "files");

    const input = document.getElementById("file-upload");

    input.addEventListener("change", async () => {
      await uploadFiles(input.files, null);
      input.value = "";
    });

    document.getElementById("file-filter").addEventListener("input", event => {
      const term = event.target.value.toLowerCase();

      const filtered = (filePage.items || []).filter(file =>
        file.original_filename.toLowerCase().includes(term)
      );

      document.getElementById("files-table").innerHTML = fileRows(filtered);
    });
  }

  async function renderFolders() {
    let current = null;
    let folders;
    let files = [];

    if (state.folderId) {
      current = await api(`/folders/${state.folderId}`);
      folders = current.children || [];
      files = current.files || [];
    } else {
      const page = await api("/folders/?limit=100&offset=0");
      folders = page.items || [];
    }

    const crumbs = `<div class="breadcrumbs">
      <button data-action="folder-root">My files</button>
      ${state.folderStack.map((folder, index) => `
        <span>›</span>
        <button data-action="folder-crumb" data-index="${index}">${escapeHTML(folder.name)}</button>
      `).join("")}
    </div>`;

    const folderCards = folders.length
      ? `<div class="folder-grid grid">
          ${folders.map(folder => `
            <div class="folder-card">
              <button style="display:flex;min-width:0;flex:1;align-items:center;gap:11px;border:0;background:none;text-align:left"
                data-action="open-folder" data-id="${folder.id}" data-name="${escapeHTML(folder.name)}">
                <span class="folder-icon">▣</span>
                <span class="folder-info">
                  <span class="folder-name">${escapeHTML(folder.name)}</span>
                  <span class="folder-date">Updated ${formatDate(folder.updated_at)}</span>
                </span>
              </button>
              <div class="folder-card-actions">
                <button class="action-btn" title="Rename" data-action="rename-folder" data-id="${folder.id}" data-name="${escapeHTML(folder.name)}">✎</button>
                <button class="action-btn danger" title="Move folder to recycle bin"
                  data-action="trash-folder" data-id="${folder.id}">🗑</button>
              </div>
            </div>
          `).join("")}
        </div>`
      : emptyState("No folders here", "Create a folder to organize your files.", "▣");

    const fileSection = current
      ? `<div class="folder-files">
          <div class="toolbar" style="padding:12px 0">
            <div class="toolbar-left">
              <strong style="font-size:11px">Files in this folder</strong>
              <span style="color:var(--muted);font-size:10px">${files.length} files</span>
            </div>
            <label class="button button-primary button-small" for="folder-upload">
              ↑ Upload<input id="folder-upload" type="file" multiple hidden>
            </label>
          </div>
          ${fileRows(files)}
        </div>`
      : "";

    const content = `${pageTitle(
      "Folders",
      "Organize your files with nested folders.",
      `<button class="button button-primary" data-action="create-folder">＋ &nbsp;New folder</button>`
    )}

      ${crumbs}

      <div class="card">
        ${current ? `
          <div class="card-heading">
            <div>
              <h2 class="card-title">${escapeHTML(current.name)}</h2>
              <div class="card-desc">${files.length} files · ${folders.length} subfolders</div>
            </div>
            <button class="button button-secondary button-small" data-action="folder-back">← Back</button>
          </div>
        ` : ""}

        ${folderCards}
        ${fileSection}
      </div>`;

    renderShell(content, "folders");

    const upload = document.getElementById("folder-upload");

    if (upload) {
      upload.addEventListener("change", async () => {
        await uploadFiles(upload.files, state.folderId);
        upload.value = "";
      });
    }
  }

  async function uploadFiles(fileList, folderId) {
    const files = Array.from(fileList || []);
    if (!files.length) return;

    toast(`Uploading ${files.length} file${files.length === 1 ? "" : "s"}…`, "info");

    try {
      for (const file of files) {
        const contentType = file.type || "application/octet-stream";

        const init = await api("/files/upload/init", {
          method: "POST",
          body: jsonBody({
            filename: file.name,
            content_type: contentType,
            size_bytes: file.size,
            folder_id: folderId || null
          }),
        });

        const putResponse = await fetch(init.upload_url, {
          method: "PUT",
          headers: { "Content-Type": contentType },
          body: file,
        });

        if (!putResponse.ok) {
          throw new Error(
            `Storage upload failed for ${file.name} (${putResponse.status}). Check Silo CORS and upload URL.`
          );
        }

        await api("/files/upload/complete", {
          method: "POST",
          body: jsonBody({ file_id: init.file_id })
        });
      }

      toast("Upload completed successfully.", "success");

      if (state.route === "folders") {
        await renderFolders();
      } else {
        await renderFiles();
      }
    } catch (error) {
      toast(errorText(error), "error");
    }
  }

  async function getDownloadUrl(id) {
    const response = await fetch(`${API_BASE}/files/${id}/download`, {
      headers: state.accessToken
        ? { Authorization: `Bearer ${state.accessToken}` }
        : {},
    });

    if (response.status === 401 && await refreshAccessToken()) {
      return getDownloadUrl(id);
    }

    if (!response.ok) {
      const text = await response.text();
      throw new Error(text || `Download request failed (${response.status})`);
    }

    const type = response.headers.get("content-type") || "";

    if (type.includes("application/json")) {
      const data = await response.json();
      const url = data.download_url || data.url || data.presigned_url;

      if (url) return url;

      throw new Error(
        "The download response did not contain download_url or url. Check the endpoint response in FastAPI Swagger."
      );
    }

    if (response.redirected && response.url) return response.url;

    const text = await response.text();

    if (/^https?:\/\//i.test(text.trim())) return text.trim();

    throw new Error("Unexpected download response. Check the endpoint response in FastAPI Swagger.");
  }

  async function downloadFile(id) {
    try {
      const url = await getDownloadUrl(id);
      const anchor = document.createElement("a");

      anchor.href = url;
      anchor.target = "_blank";
      anchor.rel = "noopener";

      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
    } catch (error) {
      toast(errorText(error), "error");
    }
  }

  async function showMoveFileModal(fileId) {
    try {
      const page = await api("/folders/?limit=100&offset=0");

      const options = (page.items || []).map(folder =>
        `<option value="${folder.id}">${escapeHTML(folder.name)}</option>`
      ).join("");

      openModal(
        "Move file",
        `<div class="field">
          <label for="modal-folder">Destination folder</label>
          <select class="select" id="modal-folder">
            <option value="">Root directory</option>
            ${options}
          </select>
        </div>`,
        async () => {
          const folderId = document.getElementById("modal-folder").value || null;

          await api(`/files/${fileId}/move`, {
            method: "PATCH",
            body: jsonBody({ folder_id: folderId })
          });

          closeModal();
          toast("File moved.", "success");
          await renderFiles();
        }
      );
    } catch (error) {
      toast(errorText(error), "error");
    }
  }

  function openModal(title, fieldsHTML, onSubmit) {
    closeModal();

    const wrapper = document.createElement("div");
    wrapper.innerHTML = modal(title, fieldsHTML);
    document.body.appendChild(wrapper.firstElementChild);

    document.getElementById("modal-form").addEventListener("submit", async event => {
      event.preventDefault();

      const submit = event.currentTarget.querySelector('button[type="submit"]');
      submit.disabled = true;

      try {
        await onSubmit();
      } catch (error) {
        toast(errorText(error), "error");
        submit.disabled = false;
      }
    });

    document.getElementById("modal-backdrop").addEventListener("click", event => {
      if (event.target.id === "modal-backdrop") closeModal();
    });
  }

  function closeModal() {
    document.getElementById("modal-backdrop")?.remove();
  }

  async function renderSearch() {
    const content = `${pageTitle(
      "Search",
      "Find files and folders across your vault."
    )}

      <form class="card toolbar" id="search-form">
        <div class="toolbar-left" style="flex:1">
          <span style="color:var(--muted)">⌕</span>
          <input id="search-query" class="search-input" style="width:100%;max-width:none;border:0"
            placeholder="Search by file or folder name…" required maxlength="255">
        </div>
        <button class="button button-primary" type="submit">Search</button>
      </form>

      <div id="search-results" style="margin-top:16px">
        ${emptyState("Search your vault", "Enter a name above to find matching files and folders.")}
      </div>`;

    renderShell(content, "search");

    document.getElementById("search-form").addEventListener("submit", async event => {
      event.preventDefault();

      const q = document.getElementById("search-query").value.trim();
      if (!q) return;

      const resultEl = document.getElementById("search-results");
      resultEl.innerHTML = loadingState();

      try {
        const result = await api(`/search/?${new URLSearchParams({
          q,
          limit: "50",
          offset: "0",
          sort_by: "created_at",
          sort_order: "desc"
        })}`);

        resultEl.innerHTML = `<div class="grid" style="gap:15px">
          <section class="card">
            <div class="card-heading">
              <h2 class="card-title">Files (${result.files_total})</h2>
            </div>
            ${result.files?.length
              ? fileRows(result.files)
              : `<div class="card-pad">${emptyState("No matching files", "Try a different search term.", "▤")}`}
          </section>

          <section class="card">
            <div class="card-heading">
              <h2 class="card-title">Folders (${result.folders_total})</h2>
            </div>
            ${result.folders?.length
              ? `<div class="folder-grid grid">
                  ${result.folders.map(folder => `
                    <div class="folder-card">
                      <span class="folder-icon">▣</span>
                      <span class="folder-info">
                        <span class="folder-name">${escapeHTML(folder.name)}</span>
                        <span class="folder-date">${formatDate(folder.created_at)}</span>
                      </span>
                    </div>
                  `).join("")}
                </div>`
              : `<div class="card-pad">${emptyState("No matching folders", "Try a different search term.", "▣")}`}
          </section>
        </div>`;
      } catch (error) {
        resultEl.innerHTML = `<div class="form-error">${escapeHTML(errorText(error))}</div>`;
      }
    });
  }

  async function renderRecycleBin() {
    const data = await api("/recycle-bin/");

    const files = data.files || [];
    const folders = data.folders || [];

    const fileSection = files.length
      ? `<div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>File</th>
                <th>Size</th>
                <th>Deleted</th>
                <th style="text-align:right">Actions</th>
              </tr>
            </thead>
            <tbody>
              ${files.map(file => `
                <tr>
                  <td>
                    <div class="file-cell">
                      <div class="file-symbol">▤</div>
                      <div class="file-title">${escapeHTML(file.original_filename)}</div>
                    </div>
                  </td>
                  <td>${formatBytes(file.size_bytes)}</td>
                  <td>${formatDate(file.deleted_at)}</td>
                  <td>
                    <div class="row-actions">
                      <button class="button button-secondary button-small"
                        data-action="restore-file" data-id="${file.id}">↶ Restore</button>
                      <button class="action-btn danger" title="Permanently delete"
                        data-action="purge-file" data-id="${file.id}">×</button>
                    </div>
                  </td>
                </tr>
              `).join("")}
            </tbody>
          </table>
        </div>`
      : emptyState("No deleted files", "Deleted files will appear here.", "▤");

    const folderSection = folders.length
      ? `<div class="folder-grid grid">
          ${folders.map(folder => `
            <div class="folder-card">
              <span class="folder-icon">▣</span>
              <span class="folder-info">
                <span class="folder-name">${escapeHTML(folder.name)}</span>
                <span class="folder-date">Deleted ${formatDate(folder.deleted_at)}</span>
              </span>
              <div class="folder-card-actions">
                <button class="action-btn" title="Restore"
                  data-action="restore-folder" data-id="${folder.id}">↶</button>
                <button class="action-btn danger" title="Permanently delete"
                  data-action="purge-folder" data-id="${folder.id}">×</button>
              </div>
            </div>
          `).join("")}
        </div>`
      : emptyState("No deleted folders", "Deleted folders will appear here.", "▣");

    const content = `${pageTitle(
      "Recycle bin",
      "Restore deleted items or permanently remove them."
    )}

      <div class="notice">
        Items in the recycle bin are soft-deleted. Permanent deletion cannot be undone.
      </div>

      <div class="grid" style="gap:16px">
        <section class="card">
          <div class="card-heading">
            <h2 class="card-title">Deleted files (${files.length})</h2>
          </div>
          ${fileSection}
        </section>

        <section class="card">
          <div class="card-heading">
            <h2 class="card-title">Deleted folders (${folders.length})</h2>
          </div>
          ${folderSection}
        </section>
      </div>`;

    renderShell(content, "recycle-bin");
  }

  async function renderActivity() {
    const result = await api("/activity/?limit=100&offset=0");

    const rows = (result.items || []).map(item => {
      const symbol =
        item.entity_type === "file" ? "▤" :
        item.entity_type === "folder" ? "▣" : "◉";

      return `<div class="activity-item">
        <div class="activity-icon">${symbol}</div>
        <div class="activity-main">
          <div class="activity-action">
            ${escapeHTML(String(item.action).replaceAll("_", " "))}
            ${item.entity_name ? ` · ${escapeHTML(item.entity_name)}` : ""}
          </div>
          <div class="activity-meta">
            ${escapeHTML(item.entity_type)} · ${formatDateTime(item.created_at)}
          </div>
        </div>
      </div>`;
    }).join("");

    const content = `${pageTitle(
      "Activity",
      "A timeline of changes in your vault."
    )}

      <div class="card card-pad">
        ${rows || emptyState("No activity yet", "Your file and folder actions will appear here.", "◷")}
      </div>`;

    renderShell(content, "activity");
  }

  async function renderSettings() {
    const user = state.user;

    const content = `${pageTitle(
      "Settings",
      "Manage your account and security."
    )}

      <div id="settings-message"></div>

      <div class="grid settings-grid">
        <form class="card settings-card" id="profile-form">
          <h3>Profile</h3>
          <p>Update the account details associated with your vault.</p>

          <div class="field">
            <label for="profile-username">Username</label>
            <input class="input" id="profile-username" value="${escapeHTML(user.username)}"
              required minlength="3" maxlength="50">
          </div>

          <div class="field">
            <label for="profile-email">Email</label>
            <input class="input" id="profile-email" type="email"
              value="${escapeHTML(user.email)}" required>
          </div>

          <div class="form-actions">
            <button class="button button-primary">Save profile</button>
          </div>
        </form>

        <form class="card settings-card" id="password-form">
          <h3>Change password</h3>
          <p>Use a strong password with at least 8 characters.</p>

          <div class="field">
            <label for="current-password">Current password</label>
            <input class="input" id="current-password" type="password" required>
          </div>

          <div class="field">
            <label for="new-password">New password</label>
            <input class="input" id="new-password" type="password"
              minlength="8" maxlength="128" required>
          </div>

          <div class="form-actions">
            <button class="button button-primary">Update password</button>
          </div>
        </form>

        <form class="card settings-card danger-card" id="delete-account-form">
          <h3>Delete account</h3>
          <p>This permanently deletes your account and associated stored files. This action cannot be undone.</p>

          <div class="field" style="max-width:360px">
            <label for="delete-password">Confirm with your password</label>
            <input class="input" id="delete-password" type="password" required>
          </div>

          <div class="form-actions">
            <button class="button button-danger">Delete account permanently</button>
          </div>
        </form>
      </div>`;

    renderShell(content, "settings");

    const message = (text, kind) => {
      document.getElementById("settings-message").innerHTML =
        `<div class="form-error" style="${kind === "success" ? "color:#16704f;background:#eaf8f1" : ""}">${escapeHTML(text)}</div>`;
    };

    document.getElementById("profile-form").addEventListener("submit", async event => {
      event.preventDefault();

      try {
        state.user = await api("/auth/me", {
          method: "PATCH",
          body: jsonBody({
            username: document.getElementById("profile-username").value.trim(),
            email: document.getElementById("profile-email").value.trim(),
          })
        });

        message("Profile updated.", "success");
        await renderSettings();
      } catch (error) {
        message(errorText(error), "error");
      }
    });

    document.getElementById("password-form").addEventListener("submit", async event => {
      event.preventDefault();

      try {
        await api("/auth/change-password", {
          method: "PATCH",
          body: jsonBody({
            current_password: document.getElementById("current-password").value,
            new_password: document.getElementById("new-password").value,
          })
        });

        message("Password changed successfully.", "success");
        document.getElementById("password-form").reset();
      } catch (error) {
        message(errorText(error), "error");
      }
    });

    document.getElementById("delete-account-form").addEventListener("submit", async event => {
      event.preventDefault();

      if (!confirm("Delete your account and stored files permanently?")) return;

      try {
        await api("/auth/me", {
          method: "DELETE",
          body: jsonBody({
            password: document.getElementById("delete-password").value
          })
        });

        clearTokens();
        state.user = null;
        navigate("register");
      } catch (error) {
        message(errorText(error), "error");
      }
    });
  }

  
async function renderRoute() {
  state.route = location.hash.replace(/^#\/?/, "") || "home";

  // Public landing page.
  if (state.route === "home") {
    if (state.accessToken || state.refreshToken) {
      try {
        await loadMe();
        navigate("dashboard");
        return;
      } catch {
        clearTokens();
      }
    }

    renderLanding();
    return;
  }

  // Public authentication pages.
  if (state.route === "login" || state.route === "register") {
    if (state.accessToken || state.refreshToken) {
      try {
        await loadMe();
        navigate("dashboard");
        return;
      } catch {
        clearTokens();
      }
    }

    renderAuth(state.route);
    return;
  }

  // All remaining pages require authentication.
  if (!state.user) {
    if (state.accessToken || state.refreshToken) {
      try {
        await loadMe();
      } catch {
        clearTokens();
      }
    }

    if (!state.user) {
      location.hash = "#/login";
      renderAuth("login");
      return;
    }
  }

  await loadStorage();

  const route = state.route;

  try {
    if (route === "dashboard") {
      await renderDashboard();
    } else if (route === "files") {
      await renderFiles();
    } else if (route === "folders") {
      await renderFolders();
    } else if (route === "search") {
      await renderSearch();
    } else if (route === "recycle-bin") {
      await renderRecycleBin();
    } else if (route === "activity") {
      await renderActivity();
    } else if (route === "settings") {
      await renderSettings();
    } else {
      navigate("dashboard");
    }
  } catch (error) {
    renderShell(
      `${pageTitle("Something went wrong", "The page could not load from the API.")}
        <div class="card card-pad">
          <div class="form-error">${escapeHTML(errorText(error))}</div>
          <button class="button button-secondary" data-action="retry">Try again</button>
        </div>`,
      route
    );
  }
}


  async function openFolder(id, name) {
    state.folderId = id;
    state.folderStack.push({ id, name });
    location.hash = "#/folders";
    await renderRoute();
  }

  async function logout() {
    try {
      if (state.refreshToken) {
        await fetch(`${API_BASE}/auth/logout`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: jsonBody({ refresh_token: state.refreshToken }),
        });
      }
    } catch {
      // Clear local session either way.
    }

    clearTokens();
    state.user = null;
    state.folderId = null;
    state.folderStack = [];
    location.hash = "#/home";
    renderLanding();
  }

  document.addEventListener("click", async event => {
    const actionEl = event.target.closest("[data-action]");
    if (!actionEl) return;

    const action = actionEl.dataset.action;

    try {
      if (action === "switch-auth") {
        renderAuth(actionEl.dataset.mode);
      }

      else if (action === "toggle-password") {
        const input = document.getElementById("password");
        input.type = input.type === "password" ? "text" : "password";
        actionEl.textContent = input.type === "password" ? "SHOW" : "HIDE";
      }

      else if (action === "logout") {
        await logout();
      }

      else if (action === "mobile-menu") {
        document.getElementById("sidebar")?.classList.add("open");
        document.getElementById("mobile-overlay")?.classList.add("show");
      }

      else if (action === "retry") {
        await renderRoute();
      }

      else if (action === "close-modal") {
        closeModal();
      }

      else if (action === "open-folder") {
        await openFolder(actionEl.dataset.id, actionEl.dataset.name);
      }

      else if (action === "folder-root") {
        state.folderId = null;
        state.folderStack = [];
        await renderFolders();
      }

      else if (action === "folder-back") {
        state.folderStack.pop();
        state.folderId = state.folderStack.length
          ? state.folderStack[state.folderStack.length - 1].id
          : null;
        await renderFolders();
      }

      else if (action === "folder-crumb") {
        const index = Number(actionEl.dataset.index);
        state.folderStack = state.folderStack.slice(0, index + 1);
        state.folderId = state.folderStack[index]?.id || null;
        await renderFolders();
      }

      else if (action === "create-folder") {
        openModal(
          "Create folder",
          `<div class="field">
            <label for="modal-folder-name">Folder name</label>
            <input class="input" id="modal-folder-name" required maxlength="255" autofocus>
          </div>`,
          async () => {
            const name = document.getElementById("modal-folder-name").value.trim();

            if (!name) throw new Error("Enter a folder name.");

            await api("/folders/", {
              method: "POST",
              body: jsonBody({
                name,
                parent_id: state.folderId || null
              })
            });

            closeModal();
            toast("Folder created.", "success");
            await renderFolders();
          }
        );
      }

      else if (action === "rename-folder") {
        const id = actionEl.dataset.id;

        openModal(
          "Rename folder",
          `<div class="field">
            <label for="modal-folder-name">Folder name</label>
            <input class="input" id="modal-folder-name" required maxlength="255"
              value="${escapeHTML(actionEl.dataset.name)}">
          </div>`,
          async () => {
            const name = document.getElementById("modal-folder-name").value.trim();

            if (!name) throw new Error("Enter a folder name.");

            await api(`/folders/${id}`, {
              method: "PATCH",
              body: jsonBody({ name })
            });

            closeModal();
            toast("Folder renamed.", "success");
            await renderFolders();
          }
        );
      }

      else if (action === "download-file") {
        await downloadFile(actionEl.dataset.id);
      }

      else if (action === "rename-file") {
        const id = actionEl.dataset.id;

        openModal(
          "Rename file",
          `<div class="field">
            <label for="modal-file-name">File name</label>
            <input class="input" id="modal-file-name" required maxlength="255"
              value="${escapeHTML(actionEl.dataset.name)}">
          </div>`,
          async () => {
            const filename = document.getElementById("modal-file-name").value.trim();

            if (!filename) throw new Error("Enter a file name.");

            await api(`/files/${id}`, {
              method: "PATCH",
              body: jsonBody({ filename })
            });

            closeModal();
            toast("File renamed.", "success");

            if (state.route === "folders") {
              await renderFolders();
            } else {
              await renderFiles();
            }
          }
        );
      }

      else if (action === "move-file") {
        await showMoveFileModal(actionEl.dataset.id);
      }

      // Soft-delete a file.
      else if (action === "trash-file") {
        const id = actionEl.dataset.id;

        if (!confirm("Move this file to the recycle bin?")) return;

        await api(`/files/${id}`, { method: "DELETE" });

        toast("File moved to the recycle bin.", "success");

        if (state.route === "folders") {
          await renderFolders();
        } else if (state.route === "search") {
          await renderSearch();
        } else {
          await renderFiles();
        }
      }

      // Soft-delete a folder.
      else if (action === "trash-folder") {
        const id = actionEl.dataset.id;

        if (!confirm("Move this folder and its contents to the recycle bin?")) return;

        await api(`/folders/${id}`, { method: "DELETE" });

        toast("Folder moved to the recycle bin.", "success");

        // If the current folder was deleted, return to its parent.
        const deletedIndex = state.folderStack.findIndex(folder => folder.id === id);

        if (deletedIndex !== -1) {
          state.folderStack = state.folderStack.slice(0, deletedIndex);
          state.folderId = state.folderStack.length
            ? state.folderStack[state.folderStack.length - 1].id
            : null;
        }

        if (state.route === "search") {
          await renderSearch();
        } else {
          await renderFolders();
        }
      }

      else if (action === "restore-file") {
        await api(`/recycle-bin/files/${actionEl.dataset.id}/restore`, {
          method: "POST"
        });

        toast("File restored.", "success");
        await renderRecycleBin();
      }

      else if (action === "restore-folder") {
        await api(`/recycle-bin/folders/${actionEl.dataset.id}/restore`, {
          method: "POST"
        });

        toast("Folder restored.", "success");
        await renderRecycleBin();
      }

      // Permanent deletion: this must remove the object from S3-compatible storage.
      else if (action === "purge-file") {
        if (!confirm("Permanently delete this file? This cannot be undone.")) return;

        await api(`/recycle-bin/files/${actionEl.dataset.id}`, {
          method: "DELETE"
        });

        toast("File permanently deleted.", "success");
        await renderRecycleBin();
      }

      else if (action === "purge-folder") {
        if (!confirm("Permanently delete this folder and its contents? This cannot be undone.")) return;

        await api(`/recycle-bin/folders/${actionEl.dataset.id}`, {
          method: "DELETE"
        });

        toast("Folder permanently deleted.", "success");
        await renderRecycleBin();
      }
    } catch (error) {
      toast(errorText(error), "error");
    }
  });

  document.addEventListener("click", event => {
    if (event.target.id === "mobile-overlay") {
      document.getElementById("sidebar")?.classList.remove("open");
      event.target.classList.remove("show");
    }
  });

  window.addEventListener("hashchange", () => {
    const sidebar = document.getElementById("sidebar");
    const overlay = document.getElementById("mobile-overlay");

    sidebar?.classList.remove("open");
    overlay?.classList.remove("show");

    renderRoute();
  });

  window.addEventListener("DOMContentLoaded", renderRoute);
  renderRoute();
})();
