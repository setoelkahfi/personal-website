// Tooltip for the timeline, filters for the list. The page reads fully without this file.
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

for (const svg of document.querySelectorAll(".timeline svg")) {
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

const form = document.querySelector(".filters");
form.hidden = false;
form.addEventListener("submit", (e) => e.preventDefault());
form.addEventListener("input", () => {
  const { family, registry, q } = Object.fromEntries(new FormData(form));
  const needle = q.trim().toLowerCase();
  let count = 0;
  for (const table of document.querySelectorAll("#list table")) {
    let inTable = 0;
    for (const row of table.tBodies[0].rows) {
      const ok = (!family || row.dataset.family === family) && (!registry || row.dataset.registry === registry) && (!needle || row.cells[0].textContent.toLowerCase().includes(needle));
      row.hidden = !ok;
      if (ok) inTable++;
    }
    table.hidden = !inTable;
    count += inTable;
  }
  form.querySelector("output").textContent = family || registry || needle ? `${count} shown` : "";
  document.querySelector("#list .empty").hidden = count > 0;
});

// A project picked in the chart opens its pull requests.
function openTarget() {
  const target = location.hash && document.getElementById(location.hash.slice(1));
  if (target?.tagName === "DETAILS") target.open = true;
}
addEventListener("hashchange", openTarget);
openTarget();
