(() => {
  document.querySelectorAll("details.menu").forEach((menu) => {
    document.addEventListener("click", (event) => { if (!menu.contains(event.target)) menu.open = false; });
    document.addEventListener("keydown", (event) => { if (event.key === "Escape" && menu.open) { menu.open = false; menu.querySelector("summary").focus(); } });
  });
  const wall = document.querySelector(".wall");
  if (!wall) return;
  const source = document.getElementById("wall-data");
  if (!source) return;
  const data = JSON.parse(source.textContent);
  const rowsEl = wall.querySelector(".rows");
  const dark = matchMedia("(prefers-color-scheme: dark)");
  const rowCount = { iphone: 3, ipad: 3, duo: 3, watch: 3 };
  const gap = 18;

  function center() {
    const img = rowsEl.querySelector("img");
    if (!img) return;
    const width = img.getBoundingClientRect().width;
    const step = width + gap;
    const offset = ((wall.clientWidth / 2 - width / 2) % step + step) % step - step;
    wall.style.setProperty("--step", step + "px");
    wall.style.setProperty("--start", offset + "px");
  }

  function shuffle(list, seed) {
    const out = list.slice();
    for (let i = out.length - 1; i > 0; i--) {
      seed = (seed * 9301 + 49297) % 233280;
      const j = Math.floor((seed / 233280) * (i + 1));
      [out[i], out[j]] = [out[j], out[i]];
    }
    return out;
  }

  function render(device) {
    const set = data[device];
    const shots = set && set.shots;
    wall.dataset.device = device;
    if (!shots) { rowsEl.replaceChildren(); return; }
    const count = rowCount[device];
    const rows = [];
    for (let r = 0; r < count; r++) {
      const row = document.createElement("div");
      row.className = "row";
      row.style.setProperty("--t", Math.max(60, shots.length * 6) + "s");
      let order = shuffle(shots, r * 7 + 3);
      while (order.length < 8) order = order.concat(order);
      for (const pass of [0, 1]) {
        for (const shot of order) {
          const img = document.createElement("img");
          img.src = dark.matches && shot.d ? shot.d : shot.l;
          img.alt = pass ? "" : shot.a;
          if (pass) img.setAttribute("aria-hidden", "true");
          img.decoding = "async";
          img.width = set.w;
          img.height = set.h;
          img.dataset.l = shot.l;
          if (shot.d) img.dataset.d = shot.d;
          row.append(img);
        }
      }
      rows.push(row);
    }
    rowsEl.replaceChildren(...rows);
    center();
  }

  const buttons = document.querySelectorAll(".glass [data-device]");
  buttons.forEach((button) => button.addEventListener("click", () => {
    buttons.forEach((b) => b.setAttribute("aria-pressed", String(b === button)));
    render(button.dataset.device);
    try { localStorage.setItem("device", button.dataset.device); } catch (_) {}
  }));

  addEventListener("resize", center);
  dark.addEventListener("change", () => {
    wall.querySelectorAll("img[data-l]").forEach((img) => {
      img.src = dark.matches && img.dataset.d ? img.dataset.d : img.dataset.l;
    });
  });

  let start = "iphone";
  try { const saved = localStorage.getItem("device"); if (saved && data[saved]) start = saved; } catch (_) {}
  buttons.forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.device === start)));
  render(start);
})();
