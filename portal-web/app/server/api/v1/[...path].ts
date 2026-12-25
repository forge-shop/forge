import http from "node:http";
import https from "node:https";
import { appendResponseHeader, defineEventHandler, readRawBody, setResponseHeader, setResponseStatus } from "h3";

export default defineEventHandler(async (event) => {
  const target = process.env.API_PROXY_TARGET || "http://localhost:8000";
  const targetUrl = new URL(target);
  const path = event.path;

  const body =
    event.method !== "GET" && event.method !== "HEAD"
      ? await readRawBody(event)
      : undefined;

  console.log(`[API Proxy] ${event.method} ${path} body_len=${body ? body.length : 0} body_preview=${(body || "").substring(0, 200)}`);

  const headers: Record<string, string> = {};
  for (const [key, value] of Object.entries(Object.fromEntries(event.headers))) {
    const lower = key.toLowerCase();
    if (["host", "connection", "transfer-encoding"].includes(lower)) continue;
    headers[key] = value;
  }
  if (body) {
    headers["content-length"] = String(Buffer.byteLength(body));
  }

  const result = await new Promise((resolve, reject) => {
    const mod = targetUrl.protocol === "https:" ? https : http;
    const req = mod.request(
      {
        hostname: targetUrl.hostname,
        port: targetUrl.port,
        path,
        method: event.method,
        headers,
      },
      (res) => {
        let data = "";
        res.on("data", (chunk) => (data += chunk));
        res.on("end", () => {
          setResponseStatus(event, res.statusCode || 200, res.statusMessage || "");
          // 认证 Cookie 由后端 Set-Cookie 下发（forge_access / forge_refresh 为 httpOnly），
          // 必须原样回写给浏览器，否则 httpOnly 会话链路在 Nuxt BFF 层中断。
          const setCookies = res.headers["set-cookie"];
          if (setCookies && setCookies.length > 0) {
            for (const cookie of setCookies) {
              appendResponseHeader(event, "set-cookie", cookie);
            }
          }
          const contentType = res.headers["content-type"];
          if (contentType) {
            setResponseHeader(event, "content-type", contentType);
          }
          try { resolve(JSON.parse(data)); } catch { resolve(data); }
        });
      }
    );
    req.on("error", (err) => {
      console.error("[API Proxy] error:", err.message);
      reject(err);
    });
    if (body) req.write(body);
    req.end();
  });

  return result;
});
