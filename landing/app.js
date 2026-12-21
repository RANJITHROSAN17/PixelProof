(() => {
  "use strict";

  const $ = (selector, root = document) => root.querySelector(selector);
  const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];

  // Toasts
  const toastRegion = $("#toastRegion");
  function toast(message) {
    const node = document.createElement("div");
    node.className = "toast";
    node.innerHTML = `<i><svg><use href="#i-check"/></svg></i><span>${message}</span>`;
    toastRegion.appendChild(node);
    window.setTimeout(() => {
      node.classList.add("out");
      window.setTimeout(() => node.remove(), 220);
    }, 2700);
  }
  $$("[data-toast]").forEach((el) => el.addEventListener("click", () => toast(el.dataset.toast)));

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
  function openTab(name, shouldScroll = false) {
    tabButtons.forEach((button) => button.setAttribute("aria-selected", String(button.dataset.tab === name)));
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
  function openCommand() {
    commandModal.hidden = false;
    document.body.style.overflow = "hidden";
    window.setTimeout(() => commandInput.focus(), 30);
  }
  function closeCommand() {
    commandModal.hidden = true;
    commandInput.value = "";
    filterCommands("");
    document.body.style.overflow = "";
  }
  $("#commandTrigger").addEventListener("click", openCommand);
  commandModal.addEventListener("click", (event) => { if (event.target === commandModal) closeCommand(); });
  function filterCommands(query) {
    const term = query.trim().toLowerCase();
    $$(".command-body button").forEach((item) => {
      item.hidden = term && !item.textContent.toLowerCase().includes(term);
    });
  }
  commandInput.addEventListener("input", () => filterCommands(commandInput.value));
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

  // ── New review modal ─────────────────────────────────────────────
  const reviewModal = $("#newReviewModal");
  const reviewForm = $("#reviewForm");
  const progressBar = $("#progressBar");
  function openReviewModal() {
    reviewModal.hidden = false;
    reviewForm.hidden = false;
    document.dispatchEvent(new CustomEvent("proof:review-open"));
    $("#runProgress").hidden = true;
    const liveResultEl = $("#liveResult");
    if (liveResultEl) { liveResultEl.hidden = true; liveResultEl.innerHTML = ""; }
    reviewModal.classList.remove("wide");
    progressBar.style.width = "10%";
    document.body.style.overflow = "hidden";
  }
  function closeReviewModal() {
    reviewModal.hidden = true;
    document.body.style.overflow = "";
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
  });
})();
