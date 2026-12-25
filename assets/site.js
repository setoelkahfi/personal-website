// Tooltip for the graph. The page and its filter work without this file.
const tip = document.getElementById("tip");
const [tipName, tipMeta] = tip.children;

function show(dot) {
  document.querySelectorAll(".timeline a.on").forEach((a) => a.classList.remove("on"));
  dot.classList.add("on");
  tipName.textContent = dot.dataset.name;
  tipMeta.textContent = dot.dataset.meta;
  tip.hidden = false;
  const at = dot.firstElementChild.getBoundingClientRect();
  const box = tip.getBoundingClientRect();
  const left = Math.max(8, Math.min(at.x + at.width / 2 - box.width / 2, innerWidth - box.width - 8));
  const top = at.y - box.height - 10;
  tip.style.left = `${left}px`;
  tip.style.top = `${top < 8 ? at.bottom + 10 : top}px`;
}

function hide() {
  tip.hidden = true;
  document.querySelectorAll(".timeline a.on").forEach((a) => a.classList.remove("on"));
}

// Dots are smaller than a finger, so the nearest one within 16px answers.
function nearest(svg, event) {
  let best = null;
  let distance = 16;
  for (const dot of svg.querySelectorAll("a")) {
    const box = dot.firstElementChild.getBoundingClientRect();
    const d = Math.hypot(event.clientX - box.x - box.width / 2, event.clientY - box.y - box.height / 2);
    if (d < distance) [best, distance] = [dot, d];
  }
  return best;
}

for (const svg of document.querySelectorAll(".timeline svg:not(.line)")) {
  let touch = false;
  svg.addEventListener("pointerdown", (e) => (touch = e.pointerType === "touch"));
  svg.addEventListener("pointermove", (e) => {
    const dot = nearest(svg, e);
    svg.style.cursor = dot ? "pointer" : "";
    dot ? show(dot) : hide();
  });
  svg.addEventListener("pointerleave", (e) => e.pointerType !== "touch" && hide());
  svg.addEventListener("focusin", (e) => e.target.closest("a") && show(e.target.closest("a")));
  svg.addEventListener("focusout", hide);
  svg.addEventListener("click", (e) => {
    const dot = nearest(svg, e);
    if (!dot || e.detail === 0) return; // keyboard activation follows the link itself
    e.preventDefault();
    // On touch the first tap names the dot, the second opens it.
    if (touch && !dot.dataset.armed) {
      svg.querySelectorAll("a").forEach((a) => delete a.dataset.armed);
      dot.dataset.armed = "1";
      show(dot);
    } else {
      location.href = dot.getAttribute("href");
    }
  });
}
addEventListener("scroll", hide, { passive: true });
addEventListener("keydown", (e) => e.key === "Escape" && hide());

addEventListener("change", hide);

// Daily downloads: the day under the pointer, or stepped to with the arrow keys.
for (const svg of document.querySelectorAll("svg.line")) {
  const values = svg.dataset.values.split(",").map(Number);
  const [left, right, top, bottom, high] = ["left", "right", "top", "bottom", "high"].map((k) => +svg.dataset[k]);
  const at = svg.querySelector(".at");
  let index = values.length - 1;
  const read = (n) => {
    index = Math.max(0, Math.min(values.length - 1, n));
    const x = left + (index * (right - left)) / (values.length - 1);
    const y = bottom - (values[index] / high) * (bottom - top);
    at.setAttribute("cx", x);
    at.setAttribute("cy", y);
    const date = new Date(`${svg.dataset.start}T00:00:00Z`);
    date.setUTCDate(date.getUTCDate() + index);
    tipName.textContent = `${values[index].toLocaleString("en-US")} downloads`;
    tipMeta.textContent = date.toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" });
    tip.hidden = false;
    const dot = at.getBoundingClientRect();
    const box = tip.getBoundingClientRect();
    tip.style.left = `${Math.max(8, Math.min(dot.x - box.width / 2, innerWidth - box.width - 8))}px`;
    tip.style.top = `${dot.y - box.height - 10 < 8 ? dot.bottom + 10 : dot.y - box.height - 10}px`;
  };
  const clear = () => {
    at.setAttribute("cx", -9);
    hide();
  };
  const point = (e) => {
    const box = svg.getBoundingClientRect();
    const x = ((e.clientX - box.x) / box.width) * svg.viewBox.baseVal.width;
    read(Math.round(((x - left) / (right - left)) * (values.length - 1)));
  };
  svg.addEventListener("pointermove", point);
  svg.addEventListener("pointerdown", point);
  svg.addEventListener("pointerleave", (e) => e.pointerType !== "touch" && clear());
  svg.addEventListener("focus", () => read(index));
  svg.addEventListener("blur", clear);
  svg.addEventListener("keydown", (e) => {
    const to = { ArrowLeft: index - 1, ArrowRight: index + 1, Home: 0, End: values.length - 1 }[e.key];
    if (to === undefined) return;
    e.preventDefault();
    read(to);
  });
}

// Dark mode follows the system until the button says otherwise.
const theme = document.querySelector(".theme");
const system = matchMedia("(prefers-color-scheme: dark)");
const isDark = () => (document.documentElement.dataset.theme ?? (system.matches ? "dark" : "light")) === "dark";
const paint = () => theme.setAttribute("aria-pressed", isDark());
theme.hidden = false;
theme.addEventListener("click", () => {
  const next = isDark() ? "light" : "dark";
  document.documentElement.dataset.theme = next;
  try {
    localStorage.setItem("theme", next);
  } catch {}
  paint();
});
system.addEventListener("change", paint);
paint();
