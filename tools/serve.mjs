// Shows the site as the host serves it: node tools/serve.mjs, then open http://127.0.0.1:8340/
import http from "node:http"; import { readFile, stat } from "node:fs/promises"; import { gzipSync } from "node:zlib"; import path from "node:path";
const root = path.join(import.meta.dirname, ".."), types = { html: "text/html; charset=utf-8", css: "text/css", js: "text/javascript", json: "application/json", xml: "application/xml", svg: "image/svg+xml", png: "image/png", jpg: "image/jpeg", webp: "image/webp", avif: "image/avif", mp4: "video/mp4", ico: "image/x-icon", txt: "text/plain" };
http.createServer(async (q, r) => {
  let p = path.join(root, decodeURIComponent(q.url.split("?")[0]));
  try { if ((await stat(p)).isDirectory()) p = path.join(p, "index.html"); let b = await readFile(p); const t = types[p.split(".").pop()] || "application/octet-stream"; const h = { "content-type": t, "cache-control": "max-age=600" }; if (/text|json|javascript|xml/.test(t)) { b = gzipSync(b); h["content-encoding"] = "gzip"; } h["content-length"] = b.length; r.writeHead(200, h); r.end(b);
  } catch { const b = await readFile(path.join(root, "404.html")); r.writeHead(404, { "content-type": types.html }); r.end(b); }
}).listen(8340, "127.0.0.1", () => console.log("http://127.0.0.1:8340/"));
