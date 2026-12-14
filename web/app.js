"use strict";

const $ = selector => document.querySelector(selector);
const clone = selector => $(selector).content.cloneNode(true);
const main = $("#main");
const site = document.title;
const description = $('meta[name="description"]').content;
const episodePath = /^\/episodes\/(\d{4}-\d{2}-\d{2})\/$/;
const clock = t => Math.floor(t / 60) + ":" + String(Math.floor(t % 60)).padStart(2, "0");
const dateFormat = new Intl.DateTimeFormat("en-NZ", {
  weekday: "long", year: "numeric", month: "long", day: "numeric", timeZone: "UTC"
});

function showDate(time, date) {
  time.dateTime = date;
  time.textContent = dateFormat.format(new Date(date + "T00:00:00Z"));
}

function archive(episodes) {
  main.append(clone("#archive-section"));
  const list = $("#archive ul");
  const rows = episodes.map(ep => {
    const row = clone("#archive-item").querySelector("li");
    row.querySelector("a").href = `/episodes/${ep.date}/`;
    showDate(row.querySelector("time"), ep.date);
    row.querySelector("p").textContent = ep.summary;
    row.querySelector(".length span").textContent = clock(ep.duration_seconds);
    list.append(row);
    const text = [ep.date, ep.title, row.textContent].join(" ").toLowerCase();
    return {row, text};
  });
  const search = $(".search input");
  search.oninput = () => {
    const query = search.value.toLowerCase().trim();
    for (const {row, text} of rows) row.hidden = !text.includes(query);
    $(".empty").hidden = rows.some(({row}) => !row.hidden);
  };
  search.oninput();
}

function headlines(items) {
  const list = $("#headlines ol");
  for (const {text, sources} of items) {
    const item = document.createElement("li");
    const links = document.createElement("div");
    links.className = "sources";
    for (const {url, host} of sources) {
      if (!/^https?:\/\//i.test(url)) continue;
      const link = clone("#source").querySelector("a");
      link.href = url;
      link.querySelector("span").textContent = host;
      links.append(link);
    }
    item.append(text, links);
    list.append(item);
  }
}

function transcript(script, timings) {
  const section = $("#transcript");
  let index = 0;
  for (const paragraph of script.trim().split(/\n\s*\n/)) {
    const p = document.createElement("p");
    if (!timings) {
      p.textContent = paragraph;
    } else {
      for (const token of paragraph.split(/(\s+)/)) {
        if (!token.trim()) {
          p.append(token);
          continue;
        }
        const word = document.createElement("span");
        const timing = timings[index++];
        word.dataset.start = timing.s;
        word.dataset.end = timing.e;
        word.textContent = token;
        p.append(word);
      }
    }
    section.append(p);
  }
}

function briefing(ep, episodes, home, signal) {
  main.append(clone("#briefing"));
  $(".eyebrow").textContent = home ? "Latest episode" : "Daily briefing";
  $(".info .length span").textContent = Math.max(1, Math.round(ep.duration_seconds / 60)) + " min";
  const time = $(".cover time");
  showDate(time, ep.date);
  if (ep.title.replace(/^AI Daily News — /, "").replace(",", "") === time.textContent.replace(",", "")) {
    const [weekday, ...date] = time.textContent.split(" ");
    time.replaceChildren(weekday, document.createElement("br"), date.join(" "));
    $("h1").append(time);
  } else {
    $("h1").textContent = ep.title;
  }
  $(".cover p").textContent = ep.summary;
  const audio = $("audio");
  audio.setAttribute("aria-label", ep.title);
  audio.src = ep.audio_url;
  $("audio a").href = $(".download").href = ep.audio_url;
  $(".download").download = `ai-news-${ep.date}.mp3`;
  $(".wave input").max = ep.duration_seconds;
  $(".duration").textContent = clock(ep.duration_seconds);

  headlines(ep.headlines);
  transcript(ep.script, ep.timings);
  const index = episodes.findIndex(item => item.date === ep.date);
  for (const [rel, neighbour] of [["prev", episodes[index + 1]], ["next", episodes[index - 1]]]) {
    const link = $(`.neighbours [rel=${rel}]`);
    if (!home && neighbour) link.href = `/episodes/${neighbour.date}/`;
    else link.remove();
  }
  if (home) $(".neighbours").remove();
  else if (!$(".neighbours a")) {
    const link = document.createElement("a");
    link.href = "/#archive";
    link.textContent = "All episodes";
    $(".neighbours").append(link);
  }
  initialise(audio, signal);
}

function karaoke(audio, seek, signal) {
  const words = [...document.querySelectorAll("#transcript [data-start]")];
  if (!words.length) return () => {};

  const starts = words.map(word => Number(word.dataset.start));
  const ends = words.map(word => Number(word.dataset.end));
  const motion = matchMedia("(prefers-reduced-motion: reduce)");
  const follow = $(".follow button");
  let current = -1, tabIndex = 0, resumeAt = 0, following = true;
  let checkAt = 0, scrollingUntil = 0;
  $(".follow").hidden = false;
  follow.onclick = () => {
    following = !following;
    follow.setAttribute("aria-pressed", following);
    if (following) resumeAt = 0;
  };

  function hold() { resumeAt = performance.now() + 5000; }
  window.addEventListener("scroll", () => {
    if (performance.now() > scrollingUntil) hold();
  }, {passive: true, signal});
  for (const event of ["wheel", "touchmove"]) {
    window.addEventListener(event, hold, {passive: true, signal});
  }
  window.addEventListener("pointerdown", e => {
    if (e.clientX >= document.documentElement.clientWidth) hold();
  }, {signal});
  window.addEventListener("keydown", e => {
    if (["PageUp", "PageDown", "Home", "End", "ArrowUp", "ArrowDown", " "].includes(e.key)) hold();
  }, {signal});

  // One tab stop for the transcript. Arrow keys move between words.
  function focusWord(index, focus = false) {
    words[tabIndex].tabIndex = -1;
    tabIndex = index;
    words[index].tabIndex = 0;
    if (focus) words[index].focus();
  }
  words.forEach((word, i) => {
    word.setAttribute("role", "button");
    word.tabIndex = i === 0 ? 0 : -1;
    word.onclick = () => {
      focusWord(i);
      seek(starts[i]);
    };
    word.onkeydown = e => {
      if (e.key === "Enter" || e.key === " ") word.click();
      else if (e.key === "ArrowRight") focusWord(Math.min(i + 1, words.length - 1), true);
      else if (e.key === "ArrowLeft") focusWord(Math.max(i - 1, 0), true);
      else return;
      e.preventDefault();
      hold();
    };
  });

  return function highlight(t) {
    let lo = 0, hi = words.length;
    while (lo < hi) {
      const mid = (lo + hi) >> 1;
      if (starts[mid] <= t) lo = mid + 1;
      else hi = mid;
    }
    const i = lo && t < ends[lo - 1] ? lo - 1 : -1;
    if (i !== current) {
      words[current]?.classList.remove("current");
      current = i;
      words[i]?.classList.add("current");
    }
    const now = performance.now();
    if (audio.paused || i < 0 || !following || now < resumeAt || now < checkAt) return;
    checkAt = now + 250;
    const rect = words[i].getBoundingClientRect();
    if (rect.top < 100 || rect.bottom > innerHeight - 110) {
      scrollingUntil = now + (motion.matches ? 100 : 1200);
      words[i].scrollIntoView({block: "center", behavior: motion.matches ? "instant" : "smooth"});
      checkAt = now + 800;
    }
  };
}

function initialise(audio, signal) {
  const player = $(".player"), toggle = $(".toggle"), slider = $(".wave input");
  const speed = $(".speed"), sound = $(".sound"), elapsed = $(".elapsed");
  // Keep the existing resume keys across the move to /api audio URLs.
  const key = "ai-news:" + audio.getAttribute("src").replace(/^\/api/, "");
  let lastSave = -1, frame;
  const duration = () => Number.isFinite(audio.duration) ? audio.duration : Number(slider.max);

  function seek(t) {
    audio.currentTime = Math.min(duration(), Math.max(0, t));
    update();
  }
  const highlight = karaoke(audio, seek, signal);
  function update() {
    const t = audio.currentTime;
    slider.value = t;
    $(".wave").style.setProperty("--played", 100 * t / duration() + "%");
    elapsed.textContent = clock(t);
    slider.setAttribute("aria-valuetext", clock(t) + " of " + clock(duration()));
    highlight(t);
  }
  function save() {
    if (!audio.readyState) return;
    lastSave = Math.floor(audio.currentTime);
    try {
      if (audio.ended || audio.currentTime === 0) localStorage.removeItem(key);
      else localStorage.setItem(key, audio.currentTime);
    } catch { /* Storage can be disabled. */ }
  }
  function metadata() {
    slider.max = duration();
    $(".duration").textContent = clock(duration());
    try {
      const saved = Number(localStorage.getItem(key));
      if (!audio.currentTime && saved > 0 && saved < duration()) audio.currentTime = saved;
    } catch { /* Playback works without storage. */ }
    update();
  }
  function tick() {
    if (audio.paused) return;
    highlight(audio.currentTime);
    frame = requestAnimationFrame(tick);
  }
  function playback() {
    const playing = !audio.paused;
    toggle.classList.toggle("playing", playing);
    toggle.setAttribute("aria-label", playing ? "Pause" : "Play");
    cancelAnimationFrame(frame);
    if (!playing) save();
    else if ($("#transcript [data-start]")) tick();
  }
  function nativeControls() {
    player.classList.remove("floating");
    $(".controls").hidden = true;
    audio.controls = true;
  }
  toggle.onclick = () => {
    if (audio.paused) audio.play().catch(err => {
      if (err.name !== "AbortError") nativeControls();
    });
    else audio.pause();
  };
  $(".back").onclick = () => seek(audio.currentTime - 15);
  $(".jump:not(.back)").onclick = () => seek(audio.currentTime + 15);
  slider.oninput = () => seek(Number(slider.value));
  sound.onclick = () => { audio.muted = !audio.muted; };
  audio.onvolumechange = () => {
    sound.classList.toggle("silent", audio.muted);
    sound.setAttribute("aria-label", audio.muted ? "Unmute" : "Mute");
  };
  speed.onclick = () => {
    const rates = [1, 1.25, 1.5, 2];
    audio.playbackRate = rates[(rates.indexOf(audio.playbackRate) + 1) % rates.length];
    speed.textContent = audio.playbackRate + "x";
    speed.setAttribute("aria-label", "Playback speed, " + speed.textContent);
  };
  audio.ontimeupdate = () => {
    update();
    if (Math.floor(audio.currentTime) !== lastSave) save();
  };
  audio.onplay = audio.onpause = playback;
  audio.onseeked = audio.onended = save;
  window.addEventListener("pagehide", save, {signal});
  signal.addEventListener("abort", () => {
    save();
    cancelAnimationFrame(frame);
    audio.onplay = audio.onpause = audio.ontimeupdate = audio.onloadedmetadata = null;
    audio.onseeked = audio.onended = audio.onerror = audio.onvolumechange = null;
    audio.pause();
    audio.removeAttribute("src");
    audio.load();
  });
  if (audio.readyState >= 1) metadata();
  else audio.onloadedmetadata = metadata;
  audio.onerror = nativeControls;
  if (audio.error) return;
  audio.controls = false;
  $(".controls").hidden = false;

  if ($("#transcript") && "IntersectionObserver" in window) {
    const observer = new IntersectionObserver(([entry]) => {
      const floating = entry.boundingClientRect.bottom <= 80 && !audio.controls;
      player.style.minHeight = floating ? player.offsetHeight + "px" : "";
      player.classList.toggle("floating", floating);
    }, {rootMargin: "-80px 0px 0px"});
    observer.observe(player);
    signal.addEventListener("abort", () => observer.disconnect());
  }
}

async function getJSON(path, signal) {
  const response = await fetch(path, {signal});
  if (!response.ok) throw new Error(response.status === 404 ? "Episode not found" : "Could not load episodes");
  return response.json();
}

let page, currentPath;
async function render() {
  page?.abort();
  page = new AbortController();
  const {signal} = page;
  currentPath = location.pathname;
  const home = currentPath === "/";
  const latest = $('.mast nav a[href="/"]');
  if (home) latest.setAttribute("aria-current", "page");
  else latest.removeAttribute("aria-current");
  $('link[rel="canonical"]').href = "https://news.9l.nz" + currentPath;
  document.title = site;
  $('meta[name="description"]').content = description;
  main.textContent = "Loading episodes…";
  try {
    const episodes = await getJSON("/api/episodes", signal);
    const date = home ? episodes[0]?.date : episodePath.exec(currentPath)[1];
    const ep = date && await getJSON("/api/episodes/" + date, signal);
    if (signal.aborted) return;
    main.replaceChildren();
    if (ep) {
      if (!home) {
        document.title = ep.title + " | " + site;
        $('meta[name="description"]').content = ep.summary;
      }
      briefing(ep, episodes, home, signal);
    } else {
      const heading = document.createElement("h1");
      heading.textContent = site;
      main.append(heading);
    }
    if (home) archive(episodes);
    const anchor = document.getElementById(location.hash.slice(1));
    if (anchor) anchor.scrollIntoView();
    else window.scrollTo(0, 0);
  } catch (error) {
    if (signal.aborted) return;
    page.abort();
    const heading = document.createElement("h1");
    heading.textContent = error.message === "Episode not found" ? error.message : "Could not load episodes";
    const link = document.createElement("a");
    link.className = "details";
    link.href = "/";
    link.textContent = home ? "Try again" : "Listen to the latest episode";
    main.replaceChildren(heading, link);
  }
}

// Keep native anchor, download, external and modified-click behaviour.
document.addEventListener("click", event => {
  const link = event.target.closest("a[href]");
  if (!link || event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey ||
      event.shiftKey || event.altKey || link.origin !== location.origin ||
      link.pathname === location.pathname || (link.pathname !== "/" && !episodePath.test(link.pathname))) return;
  event.preventDefault();
  history.pushState(null, "", link.href);
  render();
});
window.addEventListener("popstate", () => {
  if (location.pathname !== currentPath) render();
});
render();
