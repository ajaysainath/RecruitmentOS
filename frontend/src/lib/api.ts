
const BASE_URL = (
  process.env.NEXT_PUBLIC_API_URL ??
  "http://localhost:8000"
).replace(/\/+$/, "");

const REQUEST_TIMEOUT_MS = 30000;

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

let accessToken: string | null = null;
let sessionVersion = 0;
let refreshInFlight: Promise<boolean> | null = null;
let logoutInProgress = false;

export function setAccessToken(token: string | null) {
  sessionVersion += 1;
  accessToken = token;
}

export function validateAccessToken(data: unknown): string {
  if (
    typeof data !== "object" ||
    data === null ||
    !("access_token" in data) ||
    typeof data.access_token !== "string" ||
    !data.access_token.trim() ||
    /\s/.test(data.access_token)
  ) {
    throw new ApiError(502, "Invalid authentication response.");
  }

  return data.access_token;
}

type RequestOptions = {
  method?: string;
  body?: unknown;
};

async function send(
  path: string,
  { method = "GET", body }: RequestOptions,
): Promise<Response> {
  if (
    !path.startsWith("/api/") ||
    path.includes("\\") ||
    /[\r\n]/.test(path)
  ) {
    throw new ApiError(0, "Invalid API path.");
  }

  const headers: Record<string, string> = {
    Accept: "application/json",
  };

  if (body !== undefined) {
    headers["Content-Type"] = "application/json";
  }

  if (accessToken) {
    headers.Authorization = `Bearer ${accessToken}`;
  }

  const controller = new AbortController();

  const timeout = setTimeout(
    () => controller.abort(),
    REQUEST_TIMEOUT_MS,
  );

  try {
    const response = await fetch(`${BASE_URL}${path}`, {
      method: method.toUpperCase(),
      headers,
      body:
        body !== undefined
          ? JSON.stringify(body)
          : undefined,
      credentials: "include",
      cache: "no-store",
      redirect: "error",
      signal: controller.signal,
    });

    // Keep the timeout active while reading the body.
    const content = await response.arrayBuffer();

    return new Response(
      content.byteLength > 0 ? content : null,
      {
        status: response.status,
        statusText: response.statusText,
        headers: response.headers,
      },
    );
  } catch {
    if (controller.signal.aborted) {
      throw new ApiError(0, "Request timed out. Please try again.");
    }

    throw new ApiError(
      0,
      "Cannot reach the server. Check your connection.",
    );
  } finally {
    clearTimeout(timeout);
  }
}

function errorMessage(
  data: unknown,
  fallback: string,
): string {
  const detail = (
    data as { detail?: unknown } | null
  )?.detail;

  if (typeof detail === "string") {
    return detail;
  }

  if (Array.isArray(detail)) {
    const messages = detail
      .map((item) => {
        if (
          typeof item === "object" &&
          item !== null &&
          typeof item.msg === "string"
        ) {
          return item.msg.replace(/^Value error, /, "");
        }

        return "";
      })
      .filter(Boolean);

    if (messages.length) {
      return messages.join(". ");
    }
  }

  return fallback;
}

async function parse<T>(res: Response): Promise<T> {
  if (res.status === 204) {
    return undefined as T;
  }

  let data: unknown;

  try {
    data = await res.json();
  } catch {
    throw new ApiError(
      res.ok ? 502 : res.status,
      "The server returned an invalid response.",
    );
  }

  if (!res.ok) {
    throw new ApiError(
      res.status,
      errorMessage(
        data,
        res.statusText || "Request failed.",
      ),
    );
  }

  return data as T;
}

export function refreshAccessToken(): Promise<boolean> {
  if (logoutInProgress) {
    return Promise.resolve(false);
  }

  if (refreshInFlight) {
    return refreshInFlight;
  }

  const version = sessionVersion;

  refreshInFlight = (async () => {
    try {
      const res = await send("/api/auth/refresh", {
        method: "POST",
      });

      if (!res.ok) {
        if (
          sessionVersion === version &&
          (res.status === 401 || res.status === 403)
        ) {
          setAccessToken(null);
        }

        return false;
      }

      const token = validateAccessToken(await res.json());

      if (
        logoutInProgress ||
        sessionVersion !== version
      ) {
        return false;
      }

      accessToken = token;
      return true;
    } catch {
      return false;
    } finally {
      refreshInFlight = null;
    }
  })();

  return refreshInFlight;
}

export async function logoutSession(): Promise<void> {
  logoutInProgress = true;
  setAccessToken(null);

  try {
    if (refreshInFlight) {
      await refreshInFlight;
    }

    const res = await send("/api/auth/logout", {
      method: "POST",
    });

    await parse<void>(res);
  } finally {
    setAccessToken(null);
    logoutInProgress = false;
  }
}

export async function api<T>(
  path: string,
  options: RequestOptions = {},
): Promise<T> {
  const method = (options.method ?? "GET").toUpperCase();

  const version = sessionVersion;
  const originalToken = accessToken;

  const authPath = path.split("?")[0];

  const excludedRoutes = [
    "/api/auth/login",
    "/api/auth/register",
    "/api/auth/refresh",
    "/api/auth/logout",
  ];

  const canRetry =
    (method === "GET" || method === "HEAD") &&
    !excludedRoutes.includes(authPath);

  let res = await send(path, options);

  if (
    res.status === 401 &&
    canRetry &&
    !logoutInProgress &&
    sessionVersion === version
  ) {
    const alreadyRefreshed =
      accessToken !== null &&
      accessToken !== originalToken;

    if (
      alreadyRefreshed ||
      (await refreshAccessToken())
    ) {
      if (
        !logoutInProgress &&
        sessionVersion === version
      ) {
        res = await send(path, options);
      }
    }
  }

  if (sessionVersion !== version) {
    throw new ApiError(401, "Session changed. Please try again.");
  }

  return parse<T>(res);
}
