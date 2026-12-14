"use strict";

const $ = selector => document.querySelector(selector);
const search = $(".search input");
if (search) {
  const rows = [...document.querySelectorAll("#archive li")];
  $(".search").hidden = false;
  search.addEventListener("input", () => {
    const query = search.value.toLowerCase().trim();
    for (const row of rows) {
      const date = row.querySelector("time").dateTime;
      row.hidden = !(row.textContent.toLowerCase() + " " + date).includes(query);
    }
    $(".empty").hidden = rows.some(row => !row.hidden);
  });
}

function karaoke(audio, seek) {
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
  }, {passive: true});
  for (const event of ["wheel", "touchmove"]) {
    window.addEventListener(event, hold, {passive: true});
  }
  window.addEventListener("pointerdown", e => {
    if (e.clientX >= document.documentElement.clientWidth) hold();
  });
  window.addEventListener("keydown", e => {
    if (["PageUp", "PageDown", "Home", "End", "ArrowUp", "ArrowDown", " "].includes(e.key)) hold();
  });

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

function initialise(audio) {
  const player = $(".player"), toggle = $(".toggle"), slider = $(".wave input");
  const speed = $(".speed"), sound = $(".sound"), elapsed = $(".elapsed");
  const key = "ai-news:" + audio.getAttribute("src");
  let lastSave = -1, frame;
  const duration = () => Number.isFinite(audio.duration) ? audio.duration : Number(slider.max);
  const clock = t => Math.floor(t / 60) + ":" + String(Math.floor(t % 60)).padStart(2, "0");

  function seek(t) {
    audio.currentTime = Math.min(duration(), Math.max(0, t));
    update();
  }
  const highlight = karaoke(audio, seek);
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
  window.addEventListener("pagehide", save);
  if (audio.readyState >= 1) metadata();
  else audio.onloadedmetadata = metadata;
  audio.onerror = nativeControls;
  if (audio.error) return;
  audio.controls = false;
  $(".controls").hidden = false;

  if ($("#transcript") && "IntersectionObserver" in window) {
    new IntersectionObserver(([entry]) => {
      const floating = entry.boundingClientRect.bottom <= 80 && !audio.controls;
      player.style.minHeight = floating ? player.offsetHeight + "px" : "";
      player.classList.toggle("floating", floating);
    }, {rootMargin: "-80px 0px 0px"}).observe(player);
  }
}

if ($("audio")) initialise($("audio"));
