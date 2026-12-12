export class ApiError extends Error {
  status: number;
  detail: string;
  validationErrors: Array<{ loc?: Array<string | number>; msg: string; type?: string }>;
  retryAfterSeconds: number | null;
  requestId: string | null;

  constructor(
    message: string,
    status: number,
    options?: {
      validationErrors?: Array<{ loc?: Array<string | number>; msg: string; type?: string }>;
      retryAfterSeconds?: number | null;
      requestId?: string | null;
    },
  ) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.detail = message;
    this.validationErrors = options?.validationErrors ?? [];
    this.retryAfterSeconds = options?.retryAfterSeconds ?? null;
    this.requestId = options?.requestId ?? null;
  }
}

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL ?? "").replace(/\/+$/, "");
const DEFAULT_TIMEOUT_MS = 15000;

let tokenGetter: () => string | null = () => null;
let unauthorizedHandler: (() => void) | null = null;

export function configureApiAuth(options: {
  getToken: () => string | null;
  onUnauthorized: () => void;
}) {
  tokenGetter = options.getToken;
  unauthorizedHandler = options.onUnauthorized;
}

function buildUrl(path: string, query?: Record<string, string | number | boolean | undefined | null>): string {
  const normalizedPath = path.startsWith("/") ? path : `/${path}`;
  const base = `${API_BASE_URL}${normalizedPath}`;
  if (!query) return base;
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(query)) {
    if (value !== undefined && value !== null && value !== "") {
      params.set(key, String(value));
    }
  }
  const qs = params.toString();
  return qs ? `${base}?${qs}` : base;
}

async function parseErrorResponse(response: Response): Promise<ApiError> {
  const requestId = response.headers.get("X-Request-ID");
  const retryAfterHeader = response.headers.get("Retry-After");
  const retryAfterSeconds = retryAfterHeader ? Number.parseInt(retryAfterHeader, 10) || null : null;

  let detail = `Request failed (${response.status})`;
  let validationErrors: Array<{ loc?: Array<string | number>; msg: string; type?: string }> = [];

  try {
    const contentType = response.headers.get("content-type") ?? "";
    if (contentType.includes("application/json")) {
      const body = (await response.json()) as { detail?: unknown };
      if (typeof body.detail === "string" && body.detail.trim()) {
        detail = body.detail;
      } else if (Array.isArray(body.detail)) {
        validationErrors = body.detail
          .filter((item): item is { loc?: Array<string | number>; msg?: string; type?: string } => typeof item === "object" && item !== null)
          .map((item) => ({
            loc: Array.isArray(item.loc) ? item.loc : undefined,
            msg: typeof item.msg === "string" ? item.msg : "Invalid value",
            type: typeof item.type === "string" ? item.type : undefined,
          }));
        if (validationErrors.length > 0) {
          detail = validationErrors.map((err) => err.msg).join("; ");
        }
      }
    }
  } catch {
    // Keep sanitized fallback message
  }

  return new ApiError(detail, response.status, {
    validationErrors,
    retryAfterSeconds,
    requestId,
  });
}

export interface RequestOptions {
  method?: "GET" | "POST" | "PATCH" | "PUT" | "DELETE";
  body?: unknown;
  query?: Record<string, string | number | boolean | undefined | null>;
  timeoutMs?: number;
  skipAuth?: boolean;
  skipUnauthorizedCallback?: boolean;
}

async function executeFetch(
  url: string,
  init: RequestInit,
  timeoutMs: number,
): Promise<Response> {
  const controller = new AbortController();
  const timer = globalThis.setTimeout(() => controller.abort(), timeoutMs);
  try {
    return await fetch(url, {
      ...init,
      signal: controller.signal,
    });
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") {
      throw new ApiError("Request timed out. Please try again.", 408);
    }
    throw new ApiError("Unable to reach server. Please verify backend connectivity.", 0);
  } finally {
    globalThis.clearTimeout(timer);
  }
}

export async function apiRequest<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const method = options.method ?? "GET";
  const timeoutMs = options.timeoutMs ?? DEFAULT_TIMEOUT_MS;
  const url = buildUrl(path, options.query);
  const headers = new Headers();
  headers.set("Accept", "application/json");

  if (!options.skipAuth) {
    const token = tokenGetter();
    if (token) {
      headers.set("Authorization", `Bearer ${token}`);
    }
  }

  let requestBody: BodyInit | undefined;
  if (options.body instanceof FormData) {
    requestBody = options.body;
  } else if (options.body !== undefined) {
    headers.set("Content-Type", "application/json");
    requestBody = JSON.stringify(options.body);
  }

  const maxAttempts = method === "GET" ? 2 : 1;
  let lastError: unknown;

  for (let attempt = 1; attempt <= maxAttempts; attempt++) {
    try {
      const response = await executeFetch(
        url,
        {
          method,
          headers,
          body: requestBody,
        },
        timeoutMs,
      );

      if (response.status === 401 && !options.skipUnauthorizedCallback && unauthorizedHandler) {
        unauthorizedHandler();
      }

      if (!response.ok) {
        const apiError = await parseErrorResponse(response);
        if (method === "GET" && attempt < maxAttempts && [502, 503, 504].includes(response.status)) {
          lastError = apiError;
          continue;
        }
        throw apiError;
      }

      if (response.status === 204) {
        return undefined as T;
      }

      const contentType = response.headers.get("content-type") ?? "";
      if (contentType.includes("application/json")) {
        return (await response.json()) as T;
      }
      return undefined as T;
    } catch (error) {
      lastError = error;
      if (
        method === "GET" &&
        attempt < maxAttempts &&
        error instanceof ApiError &&
        (error.status === 0 || error.status === 408 || [502, 503, 504].includes(error.status))
      ) {
        continue;
      }
      throw error;
    }
  }

  throw lastError;
}

export async function apiDownloadBlob(path: string): Promise<{ blob: Blob; filename: string | null }> {
  const url = buildUrl(path);
  const headers = new Headers();
  const token = tokenGetter();
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  const response = await executeFetch(
    url,
    {
      method: "GET",
      headers,
    },
    30000,
  );

  if (response.status === 401 && unauthorizedHandler) {
    unauthorizedHandler();
  }

  if (!response.ok) {
    throw await parseErrorResponse(response);
  }

  const disposition = response.headers.get("Content-Disposition") ?? "";
  let filename: string | null = null;
  const utf8Match = /filename\*=UTF-8''([^;]+)/i.exec(disposition);
  if (utf8Match?.[1]) {
    try {
      filename = decodeURIComponent(utf8Match[1]);
    } catch {
      filename = utf8Match[1];
    }
  } else {
    const basicMatch = /filename="?([^";]+)"?/i.exec(disposition);
    if (basicMatch?.[1]) {
      filename = basicMatch[1];
    }
  }

  const blob = await response.blob();
  return { blob, filename };
}
