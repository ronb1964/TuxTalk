/* TuxTalk website: the menu, light and dark, links, copy buttons, the
   screenshot viewer, the "Which Linux" picker and the feature search.
   No libraries, and every page is complete without it. */
(function () {
  "use strict";
  var reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  if (reduceMotion) document.querySelectorAll("video[autoplay]").forEach(function (v) { v.removeAttribute("autoplay"); v.pause(); });

  /* ---------- Menu on a phone ---------- */
  var menuBtn = document.getElementById("menu-btn"), menu = document.getElementById("menu");
  var setMenu = function (open) { menu.classList.toggle("open", open); menuBtn.setAttribute("aria-expanded", String(open)); };
  menuBtn.addEventListener("click", function () { setMenu(!menu.classList.contains("open")); });
  menu.addEventListener("click", function () { setMenu(false); });
  document.addEventListener("keydown", function (e) { if (e.key === "Escape" && menu.classList.contains("open")) { setMenu(false); menuBtn.focus(); } });

  /* ---------- Every page starts at the top (or at its #section) ----------
     Going from the long home page to Privacy must not keep the old scroll
     position. The browser normally handles this, but the preview's frame can
     put an old position back after the page loads, so until the visitor
     scrolls or clicks, keep them at the spot they were sent to. */
  try { history.scrollRestoration = "manual"; } catch (e) { /* older browsers */ }
  var visitorMoved = false;
  ["wheel", "touchstart", "keydown", "mousedown"].forEach(function (ev) {
    window.addEventListener(ev, function () { visitorMoved = true; }, { passive: true, once: true });
  });
  var goToLandingSpot = function () {
    if (visitorMoved) return;
    var id = location.hash.slice(1);
    var target = id && document.getElementById(id);
    if (target) target.scrollIntoView({ block: "start", behavior: "instant" });
    else window.scrollTo({ top: 0, behavior: "instant" });
  };
  goToLandingSpot();
  window.addEventListener("load", goToLandingSpot);
  setTimeout(goToLandingSpot, 250);
  setTimeout(goToLandingSpot, 800);

  /* ---------- Light / dark switch ---------- */
  var root = document.documentElement;
  var themeBtn = document.getElementById("theme-btn");
  if (themeBtn) {
    themeBtn.addEventListener("click", function () {
      // Work out what's showing now (a saved choice, or the system setting).
      var current = root.getAttribute("data-theme") ||
        (window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
      var next = current === "dark" ? "light" : "dark";
      root.setAttribute("data-theme", next);
      try { localStorage.setItem("tuxtalk-theme", next); } catch (e) { /* private window: fine */ }
    });
  }

  /* ---------- In-page links (header menu, the TuxTalk name, skip link) ----------
     Plain "#section" links work on their own on the real site, but inside a
     sandboxed frame (like the private preview) the browser may ignore them.
     So scroll in script: smooth unless reduce motion is on, landing below
     the sticky header (scroll-margin-top in style.css), and move keyboard
     focus there too. "#top" goes to the very top. */
  document.querySelectorAll('a[href^="#"]').forEach(function (a) {
    var id = a.getAttribute("href").slice(1);
    if (!id) return;
    a.addEventListener("click", function (e) {
      var target = document.getElementById(id);
      if (!target) return;
      e.preventDefault();
      var behavior = reduceMotion ? "auto" : "smooth";
      if (id === "top") window.scrollTo({ top: 0, behavior: behavior });
      else target.scrollIntoView({ behavior: behavior, block: "start" });
      // The address must follow, or a refresh after the TuxTalk name jumps
      // back to the #videos the visitor arrived with.
      try { history.replaceState(null, "", location.pathname + location.search + (id === "top" ? "" : "#" + id)); }
      catch (e) { /* sandboxed preview frame: scrolling is what matters there */ }
      if (id !== "top") {
        if (!target.hasAttribute("tabindex")) target.setAttribute("tabindex", "-1");
        target.focus({ preventScroll: true });
      }
    });
  });

  /* ---------- Copy buttons on the install commands ---------- */
  document.querySelectorAll(".cmd .copy").forEach(function (btn) {
    btn.addEventListener("click", function () {
      var code = btn.parentElement.querySelector("code");
      var text = code.textContent;
      var done = function () {
        btn.textContent = "Copied";
        setTimeout(function () { btn.textContent = "Copy"; }, 1600);
      };
      var selectIt = function () {
        // Clipboard refused: select the text so Ctrl+C works.
        var range = document.createRange();
        range.selectNodeContents(code);
        var sel = window.getSelection();
        sel.removeAllRanges();
        sel.addRange(range);
        btn.textContent = "Press Ctrl+C";
        setTimeout(function () { btn.textContent = "Copy"; }, 2400);
      };
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(text).then(done, selectIt);
      } else {
        selectIt();
      }
    });
  });

  /* ---------- Screenshot strip buttons ---------- */
  var strip = document.querySelector(".strip");
  if (strip) {
    var btns = document.querySelectorAll(".strip-btn");
    var updateBtns = function () {
      btns[0].disabled = strip.scrollLeft < 8;
      btns[1].disabled = strip.scrollLeft + strip.clientWidth > strip.scrollWidth - 8;
    };
    btns.forEach(function (b) {
      b.addEventListener("click", function () {
        strip.scrollBy({ left: Number(b.getAttribute("data-dir")) * strip.clientWidth * 0.8, behavior: reduceMotion ? "auto" : "smooth" });
      });
    });
    strip.addEventListener("scroll", updateBtns, { passive: true });
    updateBtns();
  }

  /* ---------- Screenshot viewer ----------
     Each screenshot is a link to its file, so it still opens with
     JavaScript off. With it on, the click opens the big version in a
     dialog on this page instead: Esc or Close shuts it, the arrow keys
     (or a swipe on a phone) step through, and focus goes back to the
     screenshot you opened. It shows the same image the page already
     loaded, so it works in the preview too. */
  var lb = document.getElementById("lightbox");
  var zooms = Array.prototype.slice.call(document.querySelectorAll(".strip .zoom"));
  if (lb && zooms.length && typeof lb.showModal === "function") {
    var lbImg = document.getElementById("lb-img");
    var lbCap = document.getElementById("lb-cap");
    var lbCount = document.getElementById("lb-count");
    var at = 0, opener = null;
    var show = function (i) {
      at = (i + zooms.length) % zooms.length;
      var thumb = zooms[at].querySelector("img");
      thumb.loading = "eager";  // a lazy one may not have loaded yet
      lbImg.src = thumb.currentSrc || thumb.src;
      lbImg.alt = thumb.alt;
      var cap = zooms[at].parentElement.querySelector("figcaption");
      lbCap.textContent = cap ? cap.textContent : thumb.alt;
      lbCount.textContent = (at + 1) + " of " + zooms.length;
    };
    zooms.forEach(function (z, i) {
      z.addEventListener("click", function (e) {
        e.preventDefault();
        opener = z;
        show(i);
        lb.showModal();
        document.getElementById("lb-close").focus();
      });
    });
    document.getElementById("lb-close").addEventListener("click", function () { lb.close(); });
    document.getElementById("lb-prev").addEventListener("click", function () { show(at - 1); });
    document.getElementById("lb-next").addEventListener("click", function () { show(at + 1); });
    lb.addEventListener("keydown", function (e) {
      if (e.key === "ArrowLeft") { e.preventDefault(); show(at - 1); }
      else if (e.key === "ArrowRight") { e.preventDefault(); show(at + 1); }
    });
    // A click on the dark area around the picture closes it.
    lb.addEventListener("click", function (e) {
      if (e.target === lb || e.target.classList.contains("lb-figure")) lb.close();
    });
    lb.addEventListener("close", function () {
      if (opener) opener.focus({ preventScroll: true });
    });
    var touchX = null;
    lb.addEventListener("touchstart", function (e) { touchX = e.touches[0].clientX; }, { passive: true });
    lb.addEventListener("touchend", function (e) {
      if (touchX === null) return;
      var dx = e.changedTouches[0].clientX - touchX;
      if (Math.abs(dx) > 50) show(dx < 0 ? at + 1 : at - 1);
      touchX = null;
    });
  }

  /* ---------- Which Linux are you on? ---------- */
  var picker = document.getElementById("picker");
  if (picker) {
    var tabs = [].slice.call(picker.querySelectorAll("[role=tab]"));
    var pick = function (t, focus) {
      tabs.forEach(function (x) {
        var on = x === t, pane = document.getElementById(x.getAttribute("aria-controls"));
        x.setAttribute("aria-selected", String(on)); x.tabIndex = on ? 0 : -1; pane.hidden = !on; pane.setAttribute("role", "tabpanel");
      });
      if (focus) t.focus();
    };
    picker.querySelector(".tabs").hidden = false;
    tabs.forEach(function (t, i) {
      t.addEventListener("click", function () { pick(t); });
      t.addEventListener("keydown", function (e) {
        var d = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[e.key];
        if (d) { e.preventDefault(); pick(tabs[(i + d + tabs.length) % tabs.length], true); }
      });
    });
    // Some browsers say which Linux they're on
    var ua = navigator.userAgent;
    pick(tabs[/fedora/i.test(ua) ? 1 : /suse/i.test(ua) ? 2 : /arch linux|manjaro/i.test(ua) ? 3 : 0]);
  }

  /* ---------- Find a feature ---------- */
  var find = document.getElementById("find");
  if (find) {
    var items = [].slice.call(document.querySelectorAll(".ff")), feats = [].slice.call(document.querySelectorAll(".feat")), found = document.getElementById("found");
    var words = items.map(function (el) { return el.textContent.toLowerCase(); });
    find.addEventListener("input", function () {
      var q = find.value.trim().toLowerCase().split(/\s+/).filter(Boolean), n = 0;
      items.forEach(function (el, i) { var hit = q.every(function (w) { return words[i].indexOf(w) > -1; }); el.hidden = !hit; if (hit) n++; });
      feats.forEach(function (s) { if (!s.classList.contains("ff")) s.hidden = !s.querySelector(".ff:not([hidden])"); });
      document.querySelector(".jump").hidden = q.length > 0;
      found.textContent = !q.length ? "" : n ? n + (n === 1 ? " match" : " matches") : "Nothing with that word. Try another one, or ask in Discussions.";
    });
  }
})();
