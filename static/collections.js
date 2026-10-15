/* Continuously scrolling product groups; native scrolling remains available. */
(() => {
  const strip = document.getElementById("collection-strip");
  if (!strip) return;
  const groups = [...strip.querySelectorAll(".collection-group")];
  if (!groups.length) return;
  const shortcuts = [...document.querySelectorAll("[data-collection-target]")];
  const controls = [...document.querySelectorAll("[data-strip-direction]")];
  const playback = document.getElementById("collection-playback");
  const motion = window.matchMedia("(prefers-reduced-motion: reduce)");
  let paused = motion.matches;
  let hovering = false;
  let touching = false;
  let visible = true;
  let resumeAt = 0;
  let cycleWidth = 0;
  let position = strip.scrollLeft;
  let lastWritten = strip.scrollLeft;
  let lastTime = 0;
  const clones = [];

  const appendCopy = () => {
    for (const group of groups) {
      const copy = group.cloneNode(true);
      copy.removeAttribute("id");
      copy.removeAttribute("aria-labelledby");
      copy.setAttribute("aria-hidden", "true");
      copy.dataset.collectionCopy = group.id;
      copy.querySelectorAll("[id]").forEach((el) => el.removeAttribute("id"));
      copy
        .querySelectorAll("a, button, [tabindex]")
        .forEach((el) => el.setAttribute("tabindex", "-1"));
      strip.append(copy);
      clones.push(copy);
    }
  };
  const measure = () => {
    if (!clones.length) appendCopy();
    cycleWidth =
      clones[0].getBoundingClientRect().left -
      groups[0].getBoundingClientRect().left;
    // Enough repeated content to cover the viewport even with one small group.
    while (
      cycleWidth > 0 &&
      strip.scrollWidth < cycleWidth + strip.clientWidth + 1
    )
      appendCopy();
  };
  const syncPlayback = () => {
    playback.setAttribute("aria-pressed", String(paused));
    playback.setAttribute(
      "aria-label",
      paused ? "Tiếp tục chạy dải sản phẩm" : "Tạm dừng dải sản phẩm",
    );
    playback.querySelector("i").className = paused
      ? "fa-solid fa-play"
      : "fa-solid fa-pause";
  };
  playback.addEventListener("click", () => {
    paused = !paused;
    syncPlayback();
  });
  motion.addEventListener("change", () => {
    paused = motion.matches;
    syncPlayback();
  });
  strip.addEventListener("pointerenter", (event) => {
    if (event.pointerType === "mouse") hovering = true;
  });
  strip.addEventListener("pointerleave", () => {
    hovering = false;
  });
  strip.addEventListener("pointerdown", () => {
    touching = true;
  });
  const release = () => {
    if (touching) resumeAt = performance.now() + 2500;
    touching = false;
  };
  window.addEventListener("pointerup", release);
  window.addEventListener("pointercancel", release);
  strip.addEventListener(
    "wheel",
    () => {
      resumeAt = performance.now() + 2500;
    },
    { passive: true },
  );

  const jumpTo = (left) => {
    resumeAt = performance.now() + 2500;
    strip.scrollTo({ left, behavior: motion.matches ? "instant" : "smooth" });
  };
  controls.forEach((button) =>
    button.addEventListener("click", () => {
      let target =
        strip.scrollLeft +
        Number(button.dataset.stripDirection) *
          Math.min(strip.clientWidth * 0.8, 800);
      if (target < 0 && cycleWidth) {
        strip.scrollLeft += cycleWidth;
        target += cycleWidth;
      }
      jumpTo(target);
    }),
  );
  shortcuts.forEach((button) =>
    button.addEventListener("click", () => {
      const target = document.getElementById(button.dataset.collectionTarget);
      const inset = parseFloat(getComputedStyle(strip).paddingLeft);
      jumpTo(
        strip.scrollLeft +
          target.getBoundingClientRect().left -
          strip.getBoundingClientRect().left -
          inset,
      );
    }),
  );
  let activeId = "";
  const updateActive = () => {
    const edge =
      strip.getBoundingClientRect().left +
      parseFloat(getComputedStyle(strip).paddingLeft) +
      80;
    let active = groups[0].id;
    for (const group of [...groups, ...clones]) {
      if (group.getBoundingClientRect().left <= edge)
        active = group.dataset.collectionCopy || group.id;
      else break;
    }
    if (active === activeId) return;
    activeId = active;
    shortcuts.forEach((button) => {
      if (button.dataset.collectionTarget === active)
        button.setAttribute("aria-current", "true");
      else button.removeAttribute("aria-current");
    });
  };
  strip.addEventListener("scroll", updateActive, { passive: true });
  const observer = new IntersectionObserver((entries) => {
    visible = entries[0].isIntersecting;
  });
  observer.observe(strip);
  new ResizeObserver(measure).observe(strip);
  measure();
  syncPlayback();
  updateActive();
  const tick = (time) => {
    const elapsed = lastTime ? Math.min(time - lastTime, 64) : 0;
    lastTime = time;
    if (strip.scrollLeft !== lastWritten) position = strip.scrollLeft;
    if (
      !paused &&
      !hovering &&
      !touching &&
      visible &&
      !document.hidden &&
      !strip.matches(":focus-within") &&
      time >= resumeAt &&
      cycleWidth > 0
    ) {
      position += elapsed * 0.035; // 35 CSS pixels per second, independent of refresh rate.
      if (position >= cycleWidth) position %= cycleWidth;
      strip.scrollLeft = position;
    } else {
      position = strip.scrollLeft;
    }
    lastWritten = strip.scrollLeft;
    requestAnimationFrame(tick);
  };
  requestAnimationFrame(tick);
})();
