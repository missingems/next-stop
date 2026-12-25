(() => {
  const today = new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Singapore" }).format(new Date());
  document.querySelectorAll("[data-until], [data-from]").forEach((el) => { el.hidden = Boolean((el.dataset.until && today >= el.dataset.until) || (el.dataset.from && today < el.dataset.from)); });

  document.querySelectorAll("details.menu").forEach((menu) => {
    document.addEventListener("click", (event) => { if (!menu.contains(event.target)) menu.open = false; });
    document.addEventListener("keydown", (event) => { if (event.key === "Escape" && menu.open) { menu.open = false; menu.querySelector("summary").focus(); } });
  });

  const video = document.querySelector(".show video");
  if (video) {
    const button = document.querySelector(".play");
    const line = navigator.connection;
    let stopped = matchMedia("(prefers-reduced-motion: reduce)").matches || Boolean(line?.saveData) || /2g|3g/.test(line?.effectiveType || "");
    const play = () => {
      if (!video.src) video.src = matchMedia("(max-width: 700px)").matches ? video.dataset.small : video.dataset.src;
      video.play().catch(() => {});
    };
    video.addEventListener("playing", () => video.classList.add("on"));
    const label = () => { button.textContent = video.paused ? button.dataset.play : button.dataset.pause; };
    video.addEventListener("play", label);
    video.addEventListener("pause", label);
    button.addEventListener("click", () => { stopped = !video.paused; if (stopped) video.pause(); else play(); });
    new IntersectionObserver(([entry]) => { if (!entry.isIntersecting) video.pause(); else if (!stopped) play(); }, { threshold: 0.35 }).observe(video);
  }

  const bar = document.querySelector(".top"), nights = document.querySelectorAll(".night");
  if (nights.length) {
    const under = new Set(), high = bar.offsetHeight;
    const watch = new IntersectionObserver((entries) => {
      entries.forEach((entry) => under[entry.isIntersecting ? "add" : "delete"](entry.target));
      bar.classList.toggle("over-night", under.size > 0);
    }, { rootMargin: `-${Math.round(high / 2)}px 0px -${innerHeight - Math.round(high / 2) - 1}px 0px` });
    nights.forEach((night) => watch.observe(night));
  }

  const box = document.querySelector(".map-box");
  if (box) {
    const map = box.querySelector(".mrt-map"), button = box.querySelector(".zoom");
    const look = (x, y) => { map.scrollLeft = map.scrollWidth * x - map.clientWidth / 2; map.scrollTop = map.scrollHeight * y - map.clientHeight / 2; };
    look(0.58, 0.8);
    button.addEventListener("click", () => {
      const zoomed = box.classList.toggle("zoomed");
      button.textContent = zoomed ? button.dataset.out : button.dataset.in;
      look(0.58, 0.8);
    });
  }

  const input = document.getElementById("find");
  if (!input) return;
  const list = document.getElementById("found");
  const plain = (text) => text.toLowerCase().normalize("NFD").replace(/[^\p{L}\p{N} ]/gu, "");
  let data;
  const load = () => data ??= fetch("/data/find.json").then((r) => { if (!r.ok) throw new Error(r.status); return r.json(); }).then(({ m, b, s }) => [
    ...b.map(([no, ends, operator]) => ({ cls: `plate ${operator}`, url: `/bus/${no}/`, tag: no, name: `${input.dataset.bus} ${no}`, more: ends, key: no.toLowerCase(), text: no.toLowerCase() })),
    ...m.map(([slug, name, codes]) => ({ cls: `code ${codes.match(/^[A-Z]+/)[0]}`, url: `/mrt/${slug}/`, tag: codes.split(" ")[0], name, more: `MRT ${codes}`, key: plain(name), text: plain(`${name} ${codes} mrt lrt`) })),
    ...s.map(([code, name, road]) => ({ url: `/stop/${code}/`, tag: code, name, more: road, key: plain(name), text: plain(`${code} ${name} ${road}`) })),
  ]).catch((error) => { data = undefined; throw error; });
  const say = (text) => { const row = document.createElement("li"), line = document.createElement("p"); line.textContent = text; row.append(line); list.replaceChildren(row); list.hidden = false; };
  const rank = (item, query, words) => {
    if (item.tag.toLowerCase() === query) return 0;
    if (item.key === query) return 1;
    if (item.key.startsWith(query) || item.tag.toLowerCase().startsWith(query)) return 2;
    return words.every((w) => item.text.includes(w)) ? 3 : 9;
  };
  let turn = 0;
  const search = async () => {
    const mine = ++turn;
    const query = plain(input.value).replace(/^bus (?=\d)/, "").trim();
    if (!query) { list.hidden = true; return []; }
    const words = query.split(/\s+/);
    let all;
    try { all = await load(); } catch { if (mine === turn) say(input.dataset.fail); return null; }
    const hits = all.map((item) => [rank(item, query, words), item]).filter(([r]) => r < 9).sort((a, b) => a[0] - b[0]).slice(0, 8).map(([, item]) => item);
    if (mine !== turn) return hits;
    if (!hits.length) { say(input.dataset.none); return hits; }
    list.replaceChildren(...hits.map((item) => {
      const row = document.createElement("li"), link = document.createElement("a"), tag = document.createElement("b"), name = document.createElement("span"), more = document.createElement("small");
      link.href = item.url; tag.textContent = item.tag; if (item.cls) tag.className = item.cls; name.textContent = item.name; more.textContent = item.more;
      name.append(more); link.append(tag, name); row.append(link);
      return row;
    }));
    list.hidden = false;
    return hits;
  };
  input.addEventListener("focus", () => {
    load().catch(() => {});
    if (input.closest(".app") && matchMedia("(max-width: 860px)").matches) setTimeout(() => input.scrollIntoView({ block: "start" }), 60);
  }, { once: true });
  input.addEventListener("input", search);
  input.form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const typed = input.value.trim();
    if (/^\d{5}$/.test(typed)) { location.href = `/stop/${typed}/`; return; }
    const hits = await search();
    if (hits?.length) location.href = hits[0].url;
  });
  input.closest(".finder").addEventListener("keydown", (event) => {
    const links = [...list.querySelectorAll("a")], at = links.indexOf(document.activeElement);
    if (event.key === "Escape") { list.hidden = true; input.focus(); }
    if (event.key === "ArrowDown" && links.length) { event.preventDefault(); links[Math.min(at + 1, links.length - 1)].focus(); }
    if (event.key === "ArrowUp" && at >= 0) { event.preventDefault(); (links[at - 1] || input).focus(); }
  });
  document.addEventListener("click", (event) => { if (!event.target.closest(".finder")) list.hidden = true; });
  const asked = new URLSearchParams(location.search).get("q");
  if (asked) { input.value = asked; search(); }
})();
