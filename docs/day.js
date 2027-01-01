/* The day at the desk. Scrolling moves the clock: the camera never moves, only
   the light does. Each hour's example plays once when you get to it. At 7 AM you
   can hold F8 (the real key, or the link on a phone) and it plays for you.
   Without JavaScript you get the morning picture and all of the words. */
(function () {
  "use strict";
  var day = document.getElementById("day");
  if (!day) return;
  var $ = function (s, r) { return (r || day).querySelector(s); }, $$ = function (s, r) { return [].slice.call((r || day).querySelectorAll(s)); };
  var calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
  var small = matchMedia("(max-width: 699px)"), flat = matchMedia("(max-height: 480px)");
  var HOURS = [7, 9.25, 11, 12.5, 15, 17.1, 19.5, 22], WALL = [[32, 44, 49], [31, 54, 69], [32, 56, 72], [32, 57, 74], [32, 55, 69], [29, 37, 39], [7, 19, 28], [7, 19, 28]];
  var stage = $(".stage"), pic = $("#pic"), cv = $("#cv"), cx = cv.getContext("2d"), hh = $("#hh"), mh = $("#mh");
  var steps = $$(".step"), scrs = $$(".sc"), rail = $$(".rail a"), N = steps.length;
  // A phone on its side is too short for the desk to stay put, so there it all just scrolls
  function lay() { document.documentElement.classList.toggle("js", !flat.matches); }
  lay(); flat.addEventListener("change", function () { lay(); at = -1; read(); });

  /* ---------- the pictures: eight sharp ones first, then the minutes in between ---------- */
  var sets = {}, set;
  var name = function (k, f) { return "img/day/" + k + (f < 10 ? "0" : "") + f + ".webp"; };
  function load(f, then) {
    var s = set; if (s.im[f]) return then && then();
    var i = new Image(); i.onload = function () { s.im[f] = i; if (s === set) dirty = true; if (then) then(); }; i.onerror = function () { if (then) then(); };
    i.src = name(f % 7 ? s.k : s.k.toUpperCase() === "D" ? "d" : "s", f);
  }
  function choose() {
    var k = small.matches ? "s" : "d";
    set = sets[k] || (sets[k] = { k: k, im: [] });
    cv.width = k === "s" ? 1040 : 2100; cv.height = k === "s" ? 774 : 1200; dirty = true;
    if (set.started) return; set.started = true;
    var first = []; for (var i = 0; i < N; i++) first.push(i * 7);
    var rest = []; if (!calm && !(navigator.connection && navigator.connection.saveData)) for (i = 0; i < 50; i++) if (i % 7) rest.push(i);
    var here = Math.round(target / 7) * 7; first.sort(function (a, b) { return Math.abs(a - here) - Math.abs(b - here); });
    var q = first.concat(rest), s = set, next = function () { if (s === set && q.length) load(q.shift(), next); else if (q.length) s.started = false; };
    next(); next(); next(); next();
  }
  function near(f, dir) { for (; f >= 0 && f <= 49; f += dir) if (set.im[f]) return f; return -1; }
  function put(i) {
    if (set.k === "s") cx.drawImage(i, 0, 0, cv.width, cv.height);
    else { cx.drawImage(i, 0, 0, 3, i.naturalHeight, 0, 0, 101, 1200); cx.drawImage(i, 100, 0, 2000, 1200); }   // the wall runs on to the left
  }
  function draw(f) {
    var a = near(Math.floor(f), -1), b = near(Math.ceil(f), 1); if (a < 0) a = b; if (b < 0) b = a; if (a < 0) return;
    cx.globalAlpha = 1; put(set.im[a]);
    if (b > a) { var t = (f - a) / (b - a); if (t > 0.01) { cx.globalAlpha = t; put(set.im[b]); cx.globalAlpha = 1; } }
    var k = Math.min(N - 2, Math.floor(f / 7)), u = f / 7 - k, h = HOURS[k] + (HOURS[k + 1] - HOURS[k]) * u;
    hh.setAttribute("transform", "rotate(" + (h % 12 * 30).toFixed(1) + ")"); mh.setAttribute("transform", "rotate(" + (h % 1 * 360).toFixed(1) + ")");
    var c = WALL[k].map(function (v, i) { return Math.round(v + (WALL[k + 1][i] - v) * u); });
    var css = "rgb(" + c + ")"; if (css !== draw.css) { draw.css = css; document.documentElement.style.setProperty("--wall", css); }
    stage.style.setProperty("--p", (f / 49).toFixed(4));
  }

  /* ---------- what gets said and typed ---------- */
  var jobs = [], EX = [
    ["send the plans to john at gmail dot com", "Send the plans to john@gmail.com."], ["could we meet on Thursday question mark", "Could we meet on Thursday?"],
    ["the cabinet goes by the back door comma next to the fridge", "The cabinet goes by the back door, next to the fridge."], ["I'll bring the parts list exclamation point", "I'll bring the parts list!"]], n = 0;
  var later = function (f, ms) { jobs.push(setTimeout(f, ms)); };
  scrs.forEach(function (s) { var t = $("[data-type]", s); if (t) s.full = t.textContent; });
  steps.forEach(function (s) { var q = $("q", s); if (q) { q.full = q.textContent; cut(q); } });
  function cut(q) {
    q.textContent = "";
    q.full.split(" ").forEach(function (w, i) { if (i) q.append(" "); var e = document.createElement("i"); e.textContent = w; e.className = "said"; q.append(e); });
  }
  function finish() {
    jobs.forEach(clearTimeout); jobs = []; pic.classList.remove("k8", "k9");
    steps.forEach(function (s) { s.classList.remove("talking"); $$("q i", s).forEach(function (w) { w.className = "said"; }); });
    scrs.forEach(function (s) { s.classList.remove("busy", "talking", "sent", "p1", "p2", "p3", "p4"); var t = $("[data-type]", s); if (t) t.textContent = s.full; });
  }
  function start(i, held) {
    finish();
    var st = steps[i], sc = scrs[i], t = $("[data-type]", sc), ws = $$("q i", st), k = 0, t0 = Date.now(), tm = $(".tm", sc);
    if (calm) return;
    sc.classList.add("busy");
    if (i === 6) return;                                            // the recording: the styles do that one
    if (t) t.textContent = "";
    ws.forEach(function (w) { w.className = ""; });
    st.classList.add("talking"); sc.classList.add("talking"); pic.classList.add(st.dataset.key === "F9" ? "k9" : "k8");
    var pace = i === 7 ? 480 : Math.min(190, 3600 / ws.length);
    (function tick() {
      if (tm) tm.textContent = "0:0" + Math.min(9, Math.floor((Date.now() - t0) / 1000));
      if (k < ws.length) ws[k++].className = "said";
      if (i === 7) { if (k === 2) sc.classList.add("p1"); if (k === 4) sc.classList.add("p2"); if (k === 6) sc.classList.add("p3"); }
      if (k < ws.length) later(tick, pace); else if (held) later(tick, 300); else later(function () { stop(i); }, 450);
    })();
  }
  function stop(i) {
    var st = steps[i], sc = scrs[i], t = $("[data-type]", sc), k = 0;
    if (!st.classList.contains("talking")) return;
    jobs.forEach(clearTimeout); jobs = [];
    $$("q i", st).forEach(function (w) { w.className = "said"; });
    st.classList.remove("talking"); sc.classList.remove("talking"); pic.classList.remove("k8", "k9");
    if (i === 7) { sc.classList.add("p4"); later(finish, 2200); return; }
    if (!t) return;
    var caret = document.createElement("span"); caret.className = "caret";
    later(function type() {                                          // about 0.4 seconds, like the real one
      k = Math.min(sc.full.length, k + 3); t.textContent = sc.full.slice(0, k); t.append(caret);
      if (k < sc.full.length) return later(type, 22);
      if (t.hasAttribute("data-send")) later(function () { sc.classList.add("sent"); }, 420); else later(function () { caret.remove(); }, 900);
    }, 400);
  }

  /* ---------- hold F8 at the top of the page ---------- */
  var hold = $("#hold"), down = false; $(".try").hidden = false;
  function press() {
    if (down || at !== 0) return; down = true;
    var q = $("q", steps[0]); n = (n + 1) % EX.length;
    finish(); q.full = EX[n][0]; cut(q); scrs[0].full = EX[n][1]; if (calm) finish();
    start(0, true);
  }
  function release() { if (!down) return; down = false; stop(0); }
  document.addEventListener("keydown", function (e) { if (e.key === "F8" && !e.ctrlKey && !e.altKey && !e.metaKey && at === 0 && scrollY < innerHeight) { e.preventDefault(); if (!e.repeat) press(); } });
  document.addEventListener("keyup", function (e) { if (e.key === "F8") release(); });
  hold.addEventListener("pointerdown", function (e) { if (e.button) return; try { hold.setPointerCapture(e.pointerId); } catch (x) {} press(); });
  ["pointerup", "pointercancel", "lostpointercapture"].forEach(function (v) { hold.addEventListener(v, release); });
  hold.addEventListener("contextmenu", function (e) { e.preventDefault(); });
  hold.addEventListener("keydown", function (e) { if ((e.key === " " || e.key === "Enter") && !e.repeat) { e.preventDefault(); press(); } });
  hold.addEventListener("keyup", function (e) { if (e.key === " " || e.key === "Enter") { e.preventDefault(); release(); } });
  addEventListener("blur", release);

  /* ---------- the penguin's question, one language after another ----------
     Comes up when the first example is done, goes round once and then holds still. */
  var bub = $(".bub"), asks = $$(".ask span"), turn = 0, ready = false;
  function show() { bub.classList.toggle("up", ready && (at === 0 || flat.matches)); }
  setTimeout(function () {
    ready = true; show(); if (calm) return;
    var t = setInterval(function () {
      if (!bub.classList.contains("up") || bub.matches(":hover, :focus")) return;
      asks[turn % asks.length].className = ""; turn++; asks[turn % asks.length].className = "on";
      if (turn === asks.length) clearInterval(t);
    }, 2000);
  }, calm ? 0 : 3600);

  /* ---------- scrolling ---------- */
  var at = -1, target = 0, cur = -1, dirty = true, going = false;
  function read() {
    if (flat.matches) { if (at >= 0) finish(); at = -1; show(); return; }
    var top = parseFloat(getComputedStyle(stage).top) || 0, len = day.offsetHeight - stage.offsetHeight;
    var p = Math.max(0, Math.min(N - 1, (top - day.getBoundingClientRect().top) / len * (N - 1)));
    var k = Math.min(N - 2, Math.floor(p)), t = Math.max(0, Math.min(1, (p - k - 0.2) / 0.6)); t = t * t * (3 - 2 * t);
    target = (k + t) * 7; go(Math.round(p));
    if (calm) target = at * 7;
    if (!going) { going = true; requestAnimationFrame(frame); }
  }
  function go(i) {
    if (i === at) return; var first = at < 0; at = i; down = false;
    steps.forEach(function (s, k) { s.classList.toggle("on", k === i); }); scrs.forEach(function (s, k) { s.classList.toggle("on", k === i); });
    rail[0].parentNode.classList.toggle("night", i > 5); rail.forEach(function (a, k) { a.classList.toggle("on", k === i); if (k === i) a.setAttribute("aria-current", "true"); else a.removeAttribute("aria-current"); });
    show();
    finish(); if (!calm) { var t = $("[data-type]", scrs[i]); if (t) t.textContent = ""; if (i !== 6) scrs[i].classList.add("busy"); later(function () { start(i); }, first ? 900 : 450); }
  }
  function frame() {
    if (cur < 0 || calm) cur = target; else cur += (target - cur) * 0.2;
    if (Math.abs(target - cur) < 0.02) cur = target;
    if (dirty || cur !== frame.last) { dirty = false; frame.last = cur; draw(cur); }
    if (cur !== target || dirty) requestAnimationFrame(frame); else going = false;
  }
  // A link inside an hour that isn't showing: bring that hour up when the keyboard gets to it
  steps.forEach(function (s, i) { s.addEventListener("focusin", function () { if (i !== at && !flat.matches) scrollTo(0, scrollY + day.getBoundingClientRect().top - 60 + (day.offsetHeight - stage.offsetHeight) * i / (N - 1) + 2); }); });
  addEventListener("scroll", read, { passive: true }); addEventListener("resize", function () { dirty = true; read(); });
  small.addEventListener("change", function () { choose(); read(); });
  setInterval(function () { if (dirty && !going) { going = true; requestAnimationFrame(frame); } }, 200);
  read(); choose();

  /* ---------- the two speed bars, in real time ---------- */
  var race = document.getElementById("race"), again = document.getElementById("again");
  if (race && !calm && "IntersectionObserver" in window) {
    var run = function () { race.classList.remove("go"); void race.offsetWidth; setTimeout(function () { race.classList.add("go"); }, 350); };
    race.classList.add("ready"); again.hidden = false; again.addEventListener("click", run);
    var io = new IntersectionObserver(function (es) { if (es[0].isIntersecting) { io.disconnect(); run(); } }, { threshold: 0.8 }); io.observe(race);
  }
})();
