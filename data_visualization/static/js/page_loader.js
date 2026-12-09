/**
 * Site-wide loaders:
 * - Full-page overlay for navigating to another page path
 * - Centered popup for same-page filters / in-page work
 */

const PAGE_LOADER_OVERLAY_ID = "page-loader-overlay";
const IN_PAGE_LOADER_OVERLAY_ID = "in-page-loader-overlay";

function getLoaderOwlSrc() {
  if (typeof window.pageLoaderOwlSrc === "string" && window.pageLoaderOwlSrc) {
    return window.pageLoaderOwlSrc;
  }
  return "";
}

function ensurePageLoaderOverlay() {
  let overlay = document.getElementById(PAGE_LOADER_OVERLAY_ID);
  if (overlay) {
    return overlay;
  }

  overlay = document.createElement("div");
  overlay.id = PAGE_LOADER_OVERLAY_ID;
  overlay.className = "page-loader-overlay";
  overlay.setAttribute("role", "status");
  overlay.setAttribute("aria-live", "polite");
  overlay.setAttribute("aria-busy", "true");
  overlay.hidden = true;
  overlay.appendChild(buildLoaderPanel("Loading…"));
  document.body.appendChild(overlay);
  return overlay;
}

function buildLoaderPanel(labelText) {
  const panel = document.createElement("div");
  panel.className = "page-loader-panel";

  const owlSrc = getLoaderOwlSrc();
  if (owlSrc) {
    const owl = document.createElement("img");
    owl.className = "page-loader-logo";
    owl.src = owlSrc;
    owl.alt = "Loading";
    panel.appendChild(owl);
  }

  const label = document.createElement("p");
  label.className = "page-loader-label";
  label.dataset.field = "label";
  label.textContent = labelText || "Loading…";
  panel.appendChild(label);

  const track = document.createElement("div");
  track.className = "page-loader-track";
  const bar = document.createElement("div");
  bar.className = "page-loader-bar";
  track.appendChild(bar);
  panel.appendChild(track);
  return panel;
}

function ensureInPageLoaderOverlay() {
  let overlay = document.getElementById(IN_PAGE_LOADER_OVERLAY_ID);
  if (overlay) {
    return overlay;
  }

  overlay = document.createElement("div");
  overlay.id = IN_PAGE_LOADER_OVERLAY_ID;
  overlay.className = "in-page-loader-overlay";
  overlay.setAttribute("role", "status");
  overlay.setAttribute("aria-live", "polite");
  overlay.setAttribute("aria-busy", "true");

  const modal = document.createElement("div");
  modal.className = "in-page-loader-modal";
  modal.appendChild(buildLoaderPanel("Loading…"));
  overlay.appendChild(modal);
  document.body.appendChild(overlay);
  return overlay;
}

function showPageLoader() {
  const overlay = ensurePageLoaderOverlay();
  overlay.hidden = false;
  // Next frame so the opacity transition runs.
  window.requestAnimationFrame(() => {
    overlay.classList.add("is-visible");
  });
}

function hidePageLoader() {
  const overlay = document.getElementById(PAGE_LOADER_OVERLAY_ID);
  if (!overlay) {
    return;
  }
  overlay.classList.remove("is-visible");
  overlay.hidden = true;
}

function showInPageLoader(message) {
  const overlay = ensureInPageLoaderOverlay();
  const label = overlay.querySelector("[data-field='label']");
  if (label) {
    label.textContent = message || "Loading…";
  }
  overlay.classList.add("is-visible");
}

function hideInPageLoader() {
  const overlay = document.getElementById(IN_PAGE_LOADER_OVERLAY_ID);
  if (overlay) {
    overlay.classList.remove("is-visible");
  }
}

function hideAllPageLoaders() {
  hidePageLoader();
  hideInPageLoader();
}

function normalizeLocationSearch(search) {
  if (!search || search === "?") {
    return "";
  }
  return search.startsWith("?") ? search : `?${search}`;
}

function wouldLeaveCurrentUrl(url) {
  if (!(url instanceof URL)) {
    return true;
  }
  return (
    url.pathname !== window.location.pathname ||
    url.search !== window.location.search ||
    url.hash !== window.location.hash
  );
}

function onPageReady() {
  // Full navigations replace the document; same-URL / cancelled navigations
  // leave the previous loader up — always clear on ready / restore.
  hideAllPageLoaders();
}

function isModifiedClick(event) {
  return (
    event.metaKey ||
    event.ctrlKey ||
    event.shiftKey ||
    event.altKey ||
    event.button !== 0
  );
}

function getNavigationKindForUrl(url) {
  if (!(url instanceof URL)) {
    return null;
  }
  if (url.origin !== window.location.origin) {
    return null;
  }
  if (
    url.pathname === window.location.pathname &&
    url.search === window.location.search
  ) {
    return null;
  }
  if (url.pathname !== window.location.pathname) {
    return "page";
  }
  return "in-page";
}

function shouldShowLoaderForAnchor(anchor) {
  if (!anchor || !anchor.href) {
    return null;
  }
  if (anchor.target && anchor.target !== "_self") {
    return null;
  }
  if (anchor.hasAttribute("download")) {
    return null;
  }
  let url;
  try {
    url = new URL(anchor.href, window.location.href);
  } catch (_error) {
    return null;
  }
  return getNavigationKindForUrl(url);
}

function showLoaderForNavigationKind(kind) {
  if (kind === "page") {
    showPageLoader();
    return;
  }
  if (kind === "in-page") {
    showInPageLoader();
  }
}

function hideLoadersIfEventCancelled(event) {
  // Capture-phase show runs before bubble handlers that may preventDefault.
  window.setTimeout(() => {
    if (event.defaultPrevented) {
      hideAllPageLoaders();
    }
  }, 0);
}

function onDocumentClick(event) {
  if (isModifiedClick(event)) {
    return;
  }
  const anchor = event.target.closest("a[href]");
  const kind = shouldShowLoaderForAnchor(anchor);
  if (!kind) {
    return;
  }
  showLoaderForNavigationKind(kind);
  hideLoadersIfEventCancelled(event);
}

function onDocumentSubmit(event) {
  const form = event.target;
  if (!(form instanceof HTMLFormElement)) {
    return;
  }
  if (form.dataset.errBound === "true") {
    // errors.js handles GET forms via fetch then navigates with setLocationSearch.
    return;
  }
  const method = (form.getAttribute("method") || "GET").toUpperCase();
  if (method !== "GET") {
    return;
  }
  showInPageLoader();
  hideLoadersIfEventCancelled(event);
}

document.addEventListener("click", onDocumentClick, true);
document.addEventListener("submit", onDocumentSubmit, true);
document.addEventListener("DOMContentLoaded", onPageReady);
window.addEventListener("pageshow", onPageReady);

function setLocationSearch(search) {
  const nextSearch = normalizeLocationSearch(search);
  if (nextSearch === window.location.search) {
    // Assigning the same search does not navigate — do not leave a stuck loader.
    hideAllPageLoaders();
    return;
  }
  showInPageLoader();
  window.location.search = nextSearch;
}

function assignWithPageLoader(url) {
  let parsedUrl;
  try {
    parsedUrl = new URL(url, window.location.href);
  } catch (_error) {
    parsedUrl = null;
  }
  if (parsedUrl && !wouldLeaveCurrentUrl(parsedUrl)) {
    hideAllPageLoaders();
    return;
  }
  let kind = "page";
  if (parsedUrl) {
    kind = getNavigationKindForUrl(parsedUrl) || "page";
  }
  showLoaderForNavigationKind(kind);
  window.location.assign(url);
}

function reloadWithPageLoader() {
  showInPageLoader();
  window.location.reload();
}

function submitFormWithPageLoader(form) {
  if (!form) {
    return;
  }
  showInPageLoader();
  form.submit();
}

window.showPageLoader = showPageLoader;
window.hidePageLoader = hidePageLoader;
window.showInPageLoader = showInPageLoader;
window.hideInPageLoader = hideInPageLoader;
window.setLocationSearch = setLocationSearch;
window.assignWithPageLoader = assignWithPageLoader;
window.reloadWithPageLoader = reloadWithPageLoader;
window.submitFormWithPageLoader = submitFormWithPageLoader;
