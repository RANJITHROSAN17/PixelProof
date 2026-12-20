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
  $$(".nav-item").forEach((item) => item.addEventListener("click", (event) => {
    event.preventDefault();
    const section = item.dataset.nav;
    if (section !== "Reviews") toast(`${section} is ready in the full workspace`);
    $$(".nav-item").forEach((link) => {
      const active = link === item;
      link.classList.toggle("active", active);
      active ? link.setAttribute("aria-current", "page") : link.removeAttribute("aria-current");
    });
    window.setTimeout(() => {
      if (section !== "Reviews") {
        $$(".nav-item").forEach((link) => link.classList.toggle("active", link.dataset.nav === "Reviews"));
      }
    }, 900);
    if (window.innerWidth <= 960) closeSidebar();
  }));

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

  $("#postReview").addEventListener("click", (event) => {
    const button = event.currentTarget;
    const original = button.innerHTML;
    button.disabled = true;
    button.innerHTML = `<svg class="is-spinning"><use href="#i-refresh"/></svg>Posting to GitHub…`;
    window.setTimeout(() => {
      button.innerHTML = `<svg><use href="#i-check"/></svg>Review posted`;
      store.set("pixelproof.review.482.posted", {
        decision: currentDecision,
        note: $("#reviewNote").value,
        postedAt: new Date().toISOString()
      });
      toast(`${currentDecision === "request" ? "Changes requested" : currentDecision === "approve" ? "Pull request approved" : "Comment posted"} on GitHub`);
      window.setTimeout(() => { button.innerHTML = original; button.disabled = false; }, 1800);
    }, 1000);
  });

  // Re-run flow
  const rerunButton = $("#rerunBtn");
  function rerunReview() {
    if (rerunButton.disabled) return;
    rerunButton.disabled = true;
    rerunButton.querySelector("svg").classList.add("is-spinning");
    rerunButton.querySelector("span").textContent = "Reviewing…";
    toast("New evidence run started");
    window.setTimeout(() => {
      rerunButton.querySelector("svg").classList.remove("is-spinning");
      rerunButton.querySelector("span").textContent = "Review complete";
      toast("Review complete · same blocking issue confirmed");
      window.setTimeout(() => {
        rerunButton.querySelector("span").textContent = "Re-run review";
        rerunButton.disabled = false;
      }, 1800);
    }, 2300);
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
    else if (command === "evidence") { openTab("review", true); window.setTimeout(() => $(".visual-card").scrollIntoView({ behavior: "smooth", block: "center" }), 250); }
    else if (command === "toast") toast("Opening storefront / PR #91");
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
    reviewForm.hidden = true;
    runProgress.hidden = false;
    const steps = [
      { width: 30, text: "Running the repository test suite…" },
      { width: 58, text: "Capturing deterministic BASE and HEAD screenshots…" },
      { width: 82, text: "Measuring pixel changes and filtering noise…" },
      { width: 100, text: "Nemotron is grounding the final review…" }
    ];
    const items = $$(".run-progress li");
    steps.forEach((step, index) => window.setTimeout(() => {
      progressBar.style.width = `${step.width}%`;
      progressCopy.textContent = step.text;
      items.forEach((item, itemIndex) => {
        item.classList.toggle("active", itemIndex === Math.min(index + 1, items.length - 1));
        item.classList.toggle("done", itemIndex <= index);
      });
      if (index === steps.length - 1) {
        store.set("pixelproof.lastReview", {
          url: $("#prUrl").value,
          executor: $("#executor").value,
          completedAt: new Date().toISOString()
        });
        window.setTimeout(() => {
          closeReviewModal();
          toast("Review complete · evidence packet is ready");
        }, 750);
      }
    }, 550 * (index + 1)));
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
