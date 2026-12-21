(() => {
  "use strict";

  const $ = (selector, root = document) => root.querySelector(selector);
  const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];
  const store = {
    set(key, value) { try { localStorage.setItem(key, JSON.stringify(value)); } catch (_) {} },
    get(key, fallback = null) { try { const value = localStorage.getItem(key); return value ? JSON.parse(value) : fallback; } catch (_) { return fallback; } }
  };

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
  $$('[data-toast]').forEach((el) => el.addEventListener("click", () => toast(el.dataset.toast)));

  // Sidebar drawer and navigation affordances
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
    if (crumbLast) crumbLast.textContent = section === "Reviews" ? "PR #482" : section;
    const crumbRepo = $('.breadcrumbs a[href="#acme-web"]');
    if (crumbRepo) crumbRepo.textContent = section === "Reviews" ? "acme-web" : "Workspace";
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
  // breadcrumbs mirror the same routing
  $$(".breadcrumbs a").forEach((crumb) => crumb.addEventListener("click", (event) => {
    const target = (crumb.getAttribute("href") || "").replace("#", "");
    event.preventDefault();
    if (target === "repositories") showView("Repositories");
    else showView("Reviews");
  }));
  // initial route from hash
  const initialHash = location.hash.replace("#", "").toLowerCase();
  const hashView = { overview: "Overview", repositories: "Repositories", metrics: "Metrics", guardrails: "Guardrails", integrations: "Integrations" }[initialHash];
  if (hashView) showView(hashView);

  // Review tabs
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
  }
  tabButtons.forEach((button) => button.addEventListener("click", () => openTab(button.dataset.tab)));
  $$('[data-tab-jump]').forEach((button) => button.addEventListener("click", (event) => {
    event.preventDefault();
    openTab(button.dataset.tabJump, true);
  }));

  // Evidence viewport and compare modes
  const stage = $("#evidenceStage");
  const baseImage = $("#baseImage");
  const headImage = $("#headImage");
  const overlayBase = $("#overlayBase");
  const overlayHeadImage = $("#overlayHeadImage");
  const diffBadge = $("#diffBadge");
  const changedPixels = $("#changedPixels");
  const totalPixels = $("#totalPixels");
  const viewportData = {
    mobile: {
      base: "assets/base-mobile.png", head: "assets/head-mobile.png",
      changed: "18.25% changed", pixels: "60,109", total: "329,160"
    },
    desktop: {
      base: "assets/base-desktop.png", head: "assets/head-desktop.png",
      changed: "0.00% stable", pixels: "0", total: "921,600"
    }
  };
  $$('[data-viewport]').forEach((button) => button.addEventListener("click", () => {
    $$('[data-viewport]').forEach((item) => item.classList.toggle("active", item === button));
    const data = viewportData[button.dataset.viewport];
    [baseImage, overlayBase].forEach((img) => { img.src = data.base; });
    [headImage, overlayHeadImage].forEach((img) => { img.src = data.head; });
    diffBadge.textContent = data.changed;
    diffBadge.style.background = button.dataset.viewport === "desktop" ? "rgba(34,140,102,.92)" : "rgba(222,54,73,.92)";
    changedPixels.textContent = data.pixels;
    totalPixels.textContent = data.total;
    toast(button.dataset.viewport === "desktop" ? "Desktop capture is pixel-stable" : "Showing the blocking mobile regression");
  }));

  const overlayControl = $("#overlayControl");
  $$('[data-view]').forEach((button) => button.addEventListener("click", () => {
    $$('[data-view]').forEach((item) => item.classList.toggle("active", item === button));
    stage.dataset.mode = button.dataset.view;
    overlayControl.classList.toggle("visible", button.dataset.view === "overlay");
  }));

  const compareRange = $("#compareRange");
  const overlayHead = $("#overlayHead");
  const compareHandle = $("#compareHandle");
  function setComparePosition(value) {
    overlayHead.style.width = `${value}%`;
    compareHandle.style.left = `${value}%`;
  }
  compareRange.addEventListener("input", () => setComparePosition(compareRange.value));

  // Clipboard helpers
  async function copyText(text, successMessage) {
    try {
      await navigator.clipboard.writeText(text);
    } catch (_) {
      const area = document.createElement("textarea");
      area.value = text;
      area.style.position = "fixed";
      area.style.opacity = "0";
      document.body.appendChild(area);
      area.select();
      document.execCommand("copy");
      area.remove();
    }
    toast(successMessage);
  }
  $("#shareBtn").addEventListener("click", () => copyText(window.location.href, "Review link copied"));
  $("#copyEvidence").addEventListener("click", () => copyText(`${window.location.href}#visual-evidence`, "Evidence link copied"));
  $("#copyPatch").addEventListener("click", () => copyText("styles.css:118\n+ .nav { position: absolute; top: 14px; left: 18px; }\n+ .logo { position: relative; z-index: 0; }", "Patch copied"));
  $("#copyLog").addEventListener("click", () => copyText("Ran 4 tests in 0.005s\nOK\n⚠ Tests pass, but they assert structure—not visual layout.", "Test log copied"));

  // Evidence lightbox
  const lightbox = $("#evidenceLightbox");
  $("#expandEvidence").addEventListener("click", () => { lightbox.hidden = false; document.body.style.overflow = "hidden"; });
  $(".lightbox-close").addEventListener("click", closeLightbox);
  lightbox.addEventListener("click", (event) => { if (event.target === lightbox) closeLightbox(); });
  function closeLightbox() { lightbox.hidden = true; document.body.style.overflow = ""; }

  // Review decision and post action
  let currentDecision = "request";
  $$("[data-decision]").forEach((button) => button.addEventListener("click", () => {
    currentDecision = button.dataset.decision;
    store.set("pixelproof.review.482.decision", currentDecision);
    $$("[data-decision]").forEach((item) => {
      const selected = item === button;
      item.classList.toggle("selected", selected);
      item.setAttribute("aria-checked", String(selected));
    });
    const post = $("#postReview");
    const labels = { approve: "Approve on GitHub", comment: "Post comment to GitHub", request: "Post review to GitHub" };
    post.lastChild.textContent = labels[currentDecision];
  }));
  const savedDecision = store.get("pixelproof.review.482.decision", "request");
  const savedDecisionButton = $(`[data-decision="${savedDecision}"]`);
  if (savedDecisionButton) savedDecisionButton.click();

  $("#postReview").addEventListener("click", () => {
    // Honest behavior: the workspace PR (#482 acme-web) is demo data and has no
    // real repo behind it — never fake a GitHub post. Route to the live path.
    const liveApi = window.__proofLive;
    if (liveApi && liveApi.hasLiveReview && liveApi.hasLiveReview()) {
      toast("Demo PR — post your decision from the live review's result panel");
    } else if (liveApi && liveApi.isConnected && liveApi.isConnected()) {
      toast("Demo workspace — run a live review first, then post the real decision");
    } else {
      toast("Demo PR — connect GitHub and run a live review to post a real decision");
    }
  });

  // Re-run flow — routes into the REAL pipeline (Live Mode). No fake runs.
  const rerunButton = $("#rerunBtn");
  function rerunReview() {
    if (window.__proofLive && window.__proofLive.startFromUrl) {
      // startFromUrl opens the review modal, connects first if needed,
      // dispatches the workflow and streams the live run.
      window.__proofLive.startFromUrl();
    } else {
      toast("Live Mode failed to load — refresh the page");
    }
  }
  rerunButton.addEventListener("click", rerunReview);

  // Command menu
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
    else if (command === "rerun") rerunReview();
    else if (command === "evidence") { showView("Reviews"); openTab("review", true); window.setTimeout(() => $(".visual-card").scrollIntoView({ behavior: "smooth", block: "center" }), 250); }
    else if (command === "toast") toast("storefront PR #91 is demo history — run a live review for real results");
    else toast("Review #482 is already open");
  }));

  // New review modal with a realistic staged run
  const reviewModal = $("#newReviewModal");
  const reviewForm = $("#reviewForm");
  const runProgress = $("#runProgress");
  const progressBar = $("#progressBar");
  const progressCopy = $("#progressCopy");
  function openReviewModal() {
    reviewModal.hidden = false;
    reviewForm.hidden = false;
    runProgress.hidden = true;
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
    // Live Mode: dispatch the real pipeline on GitHub Actions (see live.js).
    if (window.__proofLive) window.__proofLive.startFromUrl();
    else toast("Live Mode failed to load — refresh the page");
  });

  // Keyboard handling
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
