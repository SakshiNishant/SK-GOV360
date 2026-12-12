import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

function getApiConnectSource(apiBaseUrl: string): string {
  const value = apiBaseUrl.trim();
  if (!value) return "";

  const match = /^(https?):\/\/(\[[0-9a-f:]+\]|[a-z0-9.-]+)(?::(\d{1,5}))?(?:[/?#]|$)/i.exec(value);
  if (!match || value.includes("@")) {
    throw new Error("VITE_API_BASE_URL must be a valid absolute HTTP(S) URL.");
  }

  const protocol = match[1].toLowerCase();
  const hostname = match[2].toLowerCase();
  const port = match[3];
  if (port && Number(port) > 65535) {
    throw new Error("VITE_API_BASE_URL contains an invalid port.");
  }

  const isLocalHttp =
    protocol === "http" &&
    ["localhost", "127.0.0.1", "[::1]"].includes(hostname);

  if (protocol !== "https" && !isLocalHttp) {
    throw new Error(
      "VITE_API_BASE_URL must use HTTPS, except for localhost development.",
    );
  }

  return `${protocol}://${hostname}${port ? `:${port}` : ""}`;
}

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, ".", "");
  const proxyTarget = env.VITE_API_PROXY_TARGET || "http://127.0.0.1:8000";
  const apiOrigin = getApiConnectSource(env.VITE_API_BASE_URL || "");
  const connectSources = [
    "'self'",
    apiOrigin,
    "http://127.0.0.1:8000",
    "http://localhost:8000",
    "ws://localhost:*",
    "ws://127.0.0.1:*",
  ]
    .filter(Boolean)
    .join(" ");

  return {
    plugins: [
      react(),
      tailwindcss(),
      {
        name: "sk-gov360-content-security-policy",
        transformIndexHtml(html) {
          return html.replace("__SK_GOV360_CONNECT_SRC__", connectSources);
        },
      },
    ],
    server: {
      port: 5173,
      proxy: {
        "/api": {
          target: proxyTarget,
          changeOrigin: true,
        },
        "/health": {
          target: proxyTarget,
          changeOrigin: true,
        },
      },
    },
  };
});
