/* SAJILO Phase 4 & Phase 5 Progressive Enhancement:
 * - Pure static `/` (EN) & `/ne/` (NE) routes render natively with zero JS flash.
 * - Stores explicit language switch choice in localStorage + prefetches internal links on Safari/Firefox.
 * - Accessible native <dialog> tap-to-zoom photo lightbox (`Escape`, backdrop click, focus return).
 */
(function () {
  "use strict";

  var STORAGE_KEY = "sajilo_lang";
  var prefetched = {};

  function canPrefetch() {
    try {
      var conn = navigator.connection || navigator.mozConnection || navigator.webkitConnection;
      if (conn && (conn.saveData || /2g/.test(conn.effectiveType || ""))) {
        return false;
      }
    } catch (e) {}
    return true;
  }

  function hasSpeculationRules() {
    try {
      return Boolean(window.HTMLScriptElement && HTMLScriptElement.supports && HTMLScriptElement.supports("speculationrules"));
    } catch (e) {
      return false;
    }
  }

  function prefetchUrl(href) {
    if (!href || prefetched[href] || !canPrefetch()) {
      return;
    }
    prefetched[href] = true;
    try {
      var link = document.createElement("link");
      link.rel = "prefetch";
      link.href = href;
      link.as = "document";
      document.head.appendChild(link);
    } catch (e) {}
  }

  function cleanText(node) {
    if (!node) {
      return "";
    }
    return (node.textContent || "").replace(/\s+/g, " ").trim();
  }

  function pickFullResUrl(frame, img) {
    var source = frame.querySelector('source[type="image/webp"]');
    if (source) {
      var srcset = source.getAttribute("srcset") || "";
      var parts = srcset.split(",");
      var bestUrl = "";
      var bestW = -1;
      for (var i = 0; i < parts.length; i++) {
        var tokens = parts[i].trim().split(/\s+/);
        if (!tokens[0]) {
          continue;
        }
        var wMatch = tokens[1] ? /^(\d+)w$/.exec(tokens[1]) : null;
        var wVal = wMatch ? parseInt(wMatch[1], 10) : i;
        if (wVal >= bestW) {
          bestW = wVal;
          bestUrl = tokens[0];
        }
      }
      if (bestUrl) {
        return bestUrl;
      }
    }
    return img.currentSrc || img.getAttribute("src") || "";
  }

  function getLightboxCaption(frame, img) {
    var srCap = frame.querySelector("[data-lightbox-caption]");
    if (srCap) {
      return cleanText(srCap);
    }
    var fig = frame.closest ? frame.closest("figure") : null;
    if (fig) {
      var fc = fig.querySelector("figcaption");
      if (fc) {
        var strong = fc.querySelector("strong");
        var para = fc.querySelector("p");
        if (strong && para) {
          return cleanText(strong) + " — " + cleanText(para);
        }
        return cleanText(fc);
      }
    }
    var heroCard = frame.parentElement;
    if (heroCard) {
      var heroCap = heroCard.querySelector(".hero-visual-caption");
      if (heroCap) {
        return cleanText(heroCap);
      }
    }
    return img.getAttribute("alt") || "";
  }

  function initLightbox() {
    var dialog = document.getElementById("photo-lightbox");
    var lbImg = document.getElementById("lightbox-img");
    var lbCap = document.getElementById("lightbox-caption");
    var triggers = document.querySelectorAll("[data-lightbox]");
    if (!dialog || !lbImg || !lbCap || !triggers.length) {
      return;
    }

    var isNe = (document.documentElement.getAttribute("lang") || "en") === "ne";
    var zoomVerb = isNe ? "तस्बिर ठूलो पारेर हेर्नुहोस्" : "Tap to enlarge photo";
    var closeBtn = dialog.querySelector("[data-lightbox-close]");
    var activeTrigger = null;

    function closeLightbox() {
      if (typeof dialog.close === "function" && dialog.open) {
        dialog.close();
      } else {
        dialog.removeAttribute("open");
        if (activeTrigger && typeof activeTrigger.focus === "function") {
          activeTrigger.focus();
        }
      }
    }

    function openLightbox(frame, img) {
      var fullUrl = pickFullResUrl(frame, img);
      if (!fullUrl) {
        return;
      }
      activeTrigger = frame;
      lbImg.src = fullUrl;
      lbImg.alt = img.getAttribute("alt") || "";
      var w = img.getAttribute("width");
      var h = img.getAttribute("height");
      if (w && h) {
        lbImg.width = parseInt(w, 10);
        lbImg.height = parseInt(h, 10);
      }
      lbCap.textContent = getLightboxCaption(frame, img);
      if (typeof dialog.showModal === "function") {
        dialog.showModal();
      } else {
        dialog.setAttribute("open", "");
      }
      if (closeBtn && typeof closeBtn.focus === "function") {
        closeBtn.focus();
      }
    }

    for (var i = 0; i < triggers.length; i++) {
      (function (frame) {
        var img = frame.querySelector("img");
        if (!img) {
          return;
        }
        frame.setAttribute("role", "button");
        frame.setAttribute("tabindex", "0");
        frame.setAttribute("aria-haspopup", "dialog");
        frame.setAttribute("aria-label", zoomVerb + ": " + (img.getAttribute("alt") || ""));

        var badge = document.createElement("span");
        badge.className = "zoom-badge";
        badge.setAttribute("aria-hidden", "true");
        badge.innerHTML = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><circle cx="11" cy="11" r="8"/><line x1="21" y1="21" x2="16.65" y2="16.65"/><line x1="11" y1="8" x2="11" y2="14"/><line x1="8" y1="11" x2="14" y2="11"/></svg>';
        frame.appendChild(badge);

        frame.addEventListener("click", function () {
          openLightbox(frame, img);
        });
        frame.addEventListener("keydown", function (e) {
          if (e.key === "Enter" || e.key === " ") {
            e.preventDefault();
            openLightbox(frame, img);
          }
        });
      })(triggers[i]);
    }

    if (closeBtn) {
      closeBtn.addEventListener("click", closeLightbox);
    }
    dialog.addEventListener("click", function (e) {
      if (e.target === dialog) {
        closeLightbox();
      }
    });
    dialog.addEventListener("close", function () {
      if (activeTrigger && typeof activeTrigger.focus === "function") {
        activeTrigger.focus();
      }
    });
  }

  function init() {
    // 1. Record explicit language preference when user taps English / नेपाली link
    var langLinks = document.querySelectorAll("[data-set-lang]");
    for (var i = 0; i < langLinks.length; i++) {
      (function (el) {
        el.addEventListener("click", function () {
          var chosen = el.getAttribute("data-set-lang");
          if (chosen === "en" || chosen === "ne") {
            try {
              window.localStorage.setItem(STORAGE_KEY, chosen);
            } catch (e) {}
          }
        });
      })(langLinks[i]);
    }

    // 2. Fallback hover/touch prefetch for Safari iOS & Firefox (Chromium uses <script type="speculationrules">)
    if (!hasSpeculationRules()) {
      var internalLinks = document.querySelectorAll('a[href^="/"]');
      for (var j = 0; j < internalLinks.length; j++) {
        (function (anchor) {
          var href = anchor.getAttribute("href");
          if (!href || href.indexOf("/assets/") === 0 || href === window.location.pathname) {
            return;
          }
          anchor.addEventListener("pointerdown", function () { prefetchUrl(href); }, { passive: true });
          anchor.addEventListener("mouseenter", function () { prefetchUrl(href); }, { passive: true });
        })(internalLinks[j]);
      }
    }

    // 3. Accessible tap-to-zoom <dialog> photo lightbox
    initLightbox();

    // 4. Center active mobile nav pill horizontally inside .site-nav without touching vertical scroll
    var navEl = document.querySelector(".site-nav");
    var activeNav = navEl ? navEl.querySelector(".nav-link.is-active") : null;
    if (navEl && activeNav && window.innerWidth < 768 && navEl.scrollWidth > navEl.clientWidth) {
      navEl.scrollLeft = Math.max(0, activeNav.offsetLeft - (navEl.clientWidth - activeNav.offsetWidth) / 2);
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
