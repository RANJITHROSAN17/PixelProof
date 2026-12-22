(() => {
  "use strict";

  const $ = (selector, root = document) => root.querySelector(selector);
  const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];

  // Toasts
  const toastRegion = $("#toastRegion");
  function toast(message) {
    const node = document.createElement("div");
    node.className = "toast";
    const safe = String(message ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
    node.innerHTML = `<i><svg><use href="#i-check"/></svg></i><span>${safe}</span>`;
    toastRegion.appendChild(node);
    window.setTimeout(() => {
      node.classList.add("out");
      window.setTimeout(() => node.remove(), 220);
    }, 2700);
  }
  $$("[data-toast]").forEach((el) => el.addEventListener("click", () => toast(el.dataset.toast)));

  // ── Theme (light / dark, persisted; default follows the OS) ─────
  const themeBtn = $("#themeBtn");
  function applyTheme(theme, { persist = true } = {}) {
    document.documentElement.dataset.theme = theme;
    if (themeBtn) {
      themeBtn.setAttribute("aria-pressed", String(theme === "dark"));
      themeBtn.setAttribute("aria-label", theme === "dark" ? "Switch to light theme" : "Switch to dark theme");
      themeBtn.title = `Theme: ${theme}`;
      themeBtn.querySelector("use").setAttribute("href", theme === "dark" ? "#i-sun" : "#i-moon");
    }
    const meta = document.querySelector('meta[name="theme-color"]');
    if (meta) meta.content = theme === "dark" ? "#0e1218" : "#f3f5f8";
    if (persist) { try { localStorage.setItem("pixelproof.theme", theme); } catch (_) {} }
  }
  if (themeBtn) {
    applyTheme(document.documentElement.dataset.theme || "light", { persist: false });
    themeBtn.addEventListener("click", () =>
      applyTheme(document.documentElement.dataset.theme === "dark" ? "light" : "dark"));
  }
  window.__proofTheme = { apply: applyTheme };

  // Sidebar drawer
  const sidebar = $("#sidebar");
  const scrim = $("#sidebarScrim");
  function closeSidebar() {
    sidebar.classList.remove("open");
    scrim.classList.remove("open");
  }
  $("#menuBtn").addEventListener("click", () => {
    sidebar.classList.add("open");
    scrim.classList.add("open");
  });
  $("#closeSidebar").addEventListener("click", closeSidebar);
  scrim.addEventListener("click", closeSidebar);

  // ── View switching (sidebar nav → app views) ─────────────────────
  const APP_VIEWS = ["Overview", "Repositories", "Metrics", "Guardrails", "Integrations"];
  function showView(section) {
    const reviewPanel = document.getElementById("reviews");
    const isView = APP_VIEWS.includes(section);
    if (reviewPanel) reviewPanel.hidden = isView;
    $$(".app-view").forEach((view) => {
      view.hidden = !(isView && view.id === `view-${section.toLowerCase()}`);
    });
    $$(".nav-item").forEach((link) => {
      const active = (link.dataset.nav || "") === section;
      link.classList.toggle("active", active);
      active ? link.setAttribute("aria-current", "page") : link.removeAttribute("aria-current");
    });
    const crumbLast = $(".breadcrumbs span");
    if (crumbLast && isView) crumbLast.textContent = section;
    const crumbRepo = $("#crumbRepo");
    if (crumbRepo && isView) crumbRepo.textContent = "Workspace";
    if (window.__proofViews) window.__proofViews.onShow(section);
    try {
      history.replaceState(null, "", section === "Reviews" ? "#reviews" : `#${section.toLowerCase()}`);
    } catch (_) { /* file:// etc. */ }
    if (window.innerWidth <= 960) closeSidebar();
  }
  window.__proofShowView = showView;
  $$(".nav-item").forEach((item) => item.addEventListener("click", (event) => {
    event.preventDefault();
    showView(item.dataset.nav);
  }));
  $$(".breadcrumbs a").forEach((crumb) => crumb.addEventListener("click", (event) => {
    const target = (crumb.getAttribute("href") || "").replace("#", "");
    event.preventDefault();
    if (target === "repositories") showView("Repositories");
    else showView("Reviews");
  }));
  const initialHash = location.hash.replace("#", "").toLowerCase();
  const hashView = { overview: "Overview", repositories: "Repositories", metrics: "Metrics", guardrails: "Guardrails", integrations: "Integrations" }[initialHash];
  if (hashView) showView(hashView);

  // ── Review tabs ──────────────────────────────────────────────────
  const tabButtons = $$('[role="tab"][data-tab]');
  const tabPanels = $$(".tab-panel");
  tabButtons.forEach((b) => { b.tabIndex = b.getAttribute("aria-selected") === "true" ? 0 : -1; });
  function openTab(name, shouldScroll = false) {
    tabButtons.forEach((button) => {
      const selected = button.dataset.tab === name;
      button.setAttribute("aria-selected", String(selected));
      button.tabIndex = selected ? 0 : -1;
    });
    tabPanels.forEach((panel) => {
      const active = panel.id === `panel-${name}`;
      panel.classList.toggle("active", active);
      panel.hidden = !active;
    });
    if (shouldScroll) $(".section-tabs").scrollIntoView({ behavior: "smooth", block: "start" });
    // lazy-fill the code tab the first time it opens
    if (name === "changes" && window.__proofWorkspace) window.__proofWorkspace.refreshFiles();
  }
  window.__proofOpenTab = openTab;
  tabButtons.forEach((button) => button.addEventListener("click", () => openTab(button.dataset.tab)));
  // APG tabs pattern: arrows move focus + select, Home/End jump.
  tabButtons.forEach((button, index) => {
    button.addEventListener("keydown", (event) => {
      let next = null;
      if (event.key === "ArrowRight") next = tabButtons[(index + 1) % tabButtons.length];
      else if (event.key === "ArrowLeft") next = tabButtons[(index - 1 + tabButtons.length) % tabButtons.length];
      else if (event.key === "Home") next = tabButtons[0];
      else if (event.key === "End") next = tabButtons[tabButtons.length - 1];
      if (next) {
        event.preventDefault();
        next.focus();
        openTab(next.dataset.tab);
      }
    });
  });
  $$("[data-tab-jump]").forEach((button) => button.addEventListener("click", (event) => {
    event.preventDefault();
    openTab(button.dataset.tabJump, true);
  }));

  // ── Evidence lightbox (open handled by workspace with real images) ─
  const lightbox = $("#evidenceLightbox");
  $(".lightbox-close").addEventListener("click", closeLightbox);
  lightbox.addEventListener("click", (event) => { if (event.target === lightbox) closeLightbox(); });
  function closeLightbox() { lightbox.hidden = true; document.body.style.overflow = ""; }

  // ── Command menu ─────────────────────────────────────────────────
  const commandModal = $("#commandModal");
  const commandInput = $("#commandInput");
  let commandReturnFocus = null;
  function openCommand() {
    commandReturnFocus = document.activeElement;
    commandModal.hidden = false;
    document.body.style.overflow = "hidden";
    window.setTimeout(() => { commandInput.focus(); focusCommand(0); }, 30);
  }
  function closeCommand() {
    commandModal.hidden = true;
    commandInput.value = "";
    filterCommands("");
    $$(".command-body button.focused").forEach((b) => b.classList.remove("focused"));
    document.body.style.overflow = "";
    if (commandReturnFocus && document.contains(commandReturnFocus)) {
      commandReturnFocus.focus();
      commandReturnFocus = null;
    }
  }
  $("#commandTrigger").addEventListener("click", openCommand);
  commandModal.addEventListener("click", (event) => { if (event.target === commandModal) closeCommand(); });
  function filterCommands(query) {
    const term = query.trim().toLowerCase();
    $$(".command-body button").forEach((item) => {
      item.hidden = term && !item.textContent.toLowerCase().includes(term);
    });
  }
  commandInput.addEventListener("input", () => { filterCommands(commandInput.value); focusCommand(0); });
  // Keyboard navigation (footer promises ↑↓ / ↵): arrows move the
  // highlight among *visible* commands, Enter runs it.
  const visibleCommands = () => $$(".command-body button").filter((b) => !b.hidden);
  function focusCommand(index) {
    const items = visibleCommands();
    if (!items.length) return;
    const target = items[Math.max(0, Math.min(items.length - 1, index))];
    items.forEach((b) => b.classList.toggle("focused", b === target));
    target.focus();
  }
  commandInput.addEventListener("keydown", (event) => {
    const items = visibleCommands();
    const current = items.findIndex((b) => b.classList.contains("focused"));
    if (event.key === "ArrowDown") { event.preventDefault(); focusCommand(current < 0 ? 0 : (current + 1) % items.length); }
    else if (event.key === "ArrowUp") { event.preventDefault(); focusCommand(current <= 0 ? items.length - 1 : current - 1); }
    else if (event.key === "Enter") {
      event.preventDefault();
      const target = items.find((b) => b.classList.contains("focused")) || items[0];
      if (target) target.click();
    }
  });
  $$("[data-command]").forEach((button) => button.addEventListener("click", () => {
    const command = button.dataset.command;
    closeCommand();
    if (command === "new") openReviewModal();
    else if (command === "rerun") {
      const rerun = $("#rerunBtn");
      if (rerun) rerun.click();
      else toast("No review loaded yet");
    } else if (command === "evidence") {
      showView("Reviews");
      openTab("review", true);
      window.setTimeout(() => {
        const card = $(".visual-card");
        if (card) card.scrollIntoView({ behavior: "smooth", block: "center" });
        else toast("This review posted no screenshot pairs");
      }, 250);
    } else if (command === "current") showView("Reviews");
    else if (command === "copy-md") {
      if (window.__proofLive && window.__proofLive.exportMarkdown) window.__proofLive.exportMarkdown();
      else toast("Live Mode failed to load — refresh the page");
    } else if (command === "dl-json") {
      if (window.__proofLive && window.__proofLive.exportJson) window.__proofLive.exportJson();
      else toast("Live Mode failed to load — refresh the page");
    } else if (command === "runs") {
      window.open("https://github.com/RANJITHROSAN17/pixelproof-demo-app/actions", "_blank", "noopener");
    }
  }));

  // Shared focus trap — review modal, command palette, and (via
  // window.__proofTrapFocus) the live.js connect modal.
  window.__proofTrapFocus = function (container, event) {
    const nodes = Array.from(container.querySelectorAll(
      'a[href], button:not([disabled]), input:not([disabled]), select, textarea, [tabindex]:not([tabindex="-1"])'
    )).filter((n) => n.offsetParent !== null);
    if (!nodes.length) return;
    const first = nodes[0];
    const last = nodes[nodes.length - 1];
    if (event.shiftKey && document.activeElement === first) {
      last.focus();
      event.preventDefault();
    } else if (!event.shiftKey && document.activeElement === last) {
      first.focus();
      event.preventDefault();
    }
  };

  // ── New review modal ─────────────────────────────────────────────
  const reviewModal = $("#newReviewModal");
  const reviewForm = $("#reviewForm");
  const progressBar = $("#progressBar");
  let modalReturnFocus = null;
  function openReviewModal() {
    modalReturnFocus = document.activeElement;
    reviewModal.hidden = false;
    reviewForm.hidden = false;
    document.dispatchEvent(new CustomEvent("proof:review-open"));
    $("#runProgress").hidden = true;
    const liveResultEl = $("#liveResult");
    if (liveResultEl) { liveResultEl.hidden = true; liveResultEl.innerHTML = ""; }
    reviewModal.classList.remove("wide");
    progressBar.style.width = "10%";
    document.body.style.overflow = "hidden";
    window.setTimeout(() => { const f = $("#prUrl"); if (f) f.focus(); }, 40);
  }
  function closeReviewModal() {
    reviewModal.hidden = true;
    document.body.style.overflow = "";
    if (modalReturnFocus && document.contains(modalReturnFocus)) {
      modalReturnFocus.focus();
      modalReturnFocus = null;
    }
  }
  $("#newReviewBtn").addEventListener("click", openReviewModal);
  $$(".modal-close", reviewModal).forEach((button) => button.addEventListener("click", closeReviewModal));
  reviewModal.addEventListener("click", (event) => { if (event.target === reviewModal) closeReviewModal(); });
  reviewForm.addEventListener("submit", (event) => {
    event.preventDefault();
    if (window.__proofLive) window.__proofLive.startFromUrl();
    else toast("Live Mode failed to load — refresh the page");
  });

  // ── Connection shortcuts (account affordances are real) ──────────
  const openConnect = () => {
    if (window.__proofLive && window.__proofLive.openConnect) window.__proofLive.openConnect();
    else toast("Live Mode failed to load — refresh the page");
  };
  const accountBtn = $("#accountBtn");
  if (accountBtn) accountBtn.addEventListener("click", openConnect);
  const miniAvatar = $("#miniAvatar");
  if (miniAvatar) miniAvatar.addEventListener("click", openConnect);

  // ── Keyboard ─────────────────────────────────────────────────────
  document.addEventListener("keydown", (event) => {
    if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
      event.preventDefault();
      commandModal.hidden ? openCommand() : closeCommand();
    }
    if (event.key === "Escape") {
      if (!commandModal.hidden) closeCommand();
      else if (!reviewModal.hidden) closeReviewModal();
      else if (!lightbox.hidden) closeLightbox();
      else closeSidebar();
    }
    if (event.key === "Tab") {
      if (!commandModal.hidden) window.__proofTrapFocus(commandModal, event);
      else if (!reviewModal.hidden) window.__proofTrapFocus(reviewModal, event);
      else if (lightbox && !lightbox.hidden) window.__proofTrapFocus(lightbox, event);
    }
  });
})();
