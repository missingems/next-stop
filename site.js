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
  const target = { iphone: 290, ipad: 250, duo: 200, watch: 210 };
  let device = "iphone";
  let gap = 18;
  let rowsShown = 0;

  function fit() {
    const set = data[device];
    const space = rowsEl.clientHeight;
    if (!set || !space) return 3;
    gap = wall.clientWidth < 600 ? 12 : 18;
    const rows = Math.max(2, Math.round(space / (target[device] + gap)));
    const height = Math.floor((space - gap * (rows + 1)) / rows);
    wall.style.setProperty("--gap", gap + "px");
    wall.style.setProperty("--card-h", height + "px");
    return rows;
  }

  function center() {
    const set = data[device];
    if (!set) return;
    const height = parseFloat(getComputedStyle(wall).getPropertyValue("--card-h")) || set.h;
    const width = height * set.w / set.h;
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

  function render(next) {
    device = next;
    const set = data[device];
    const shots = set && set.shots;
    wall.dataset.device = device;
    if (!shots) { rowsEl.replaceChildren(); rowsShown = 0; return; }
    const count = fit();
    rowsShown = count;
    const middle = Math.floor(count / 2);
    const rows = [];
    for (let r = 0; r < count; r++) {
      const row = document.createElement("div");
      row.className = (r - middle) % 2 ? "row half" : "row";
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

  addEventListener("resize", () => {
    if (!data[device]) return;
    const rows = fit();
    if (rows !== rowsShown) render(device); else center();
  });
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
