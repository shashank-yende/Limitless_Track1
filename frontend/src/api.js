import { getSessionToken } from "@descope/react-sdk";

const BASE = import.meta.env.VITE_API_BASE || "";

export const OUTBOUND = {
  github: import.meta.env.VITE_OUTBOUND_GITHUB_ID || "github",
  gdrive: import.meta.env.VITE_OUTBOUND_GDRIVE_ID || "google-drive",
  slack: import.meta.env.VITE_OUTBOUND_SLACK_ID || "slack",
  gmail: import.meta.env.VITE_OUTBOUND_GMAIL_ID || "gmail",
  gcalendar: import.meta.env.VITE_OUTBOUND_GCALENDAR_ID || "google-calendar",
};

export const APP_NAMES = { github: "GitHub", gdrive: "Google Drive", slack: "Slack", gmail: "Gmail", gcalendar: "Google Calendar" };

/** Error with a plain-language message plus the structured details from the API. */
export class ApiError extends Error {
  constructor(message, { status, code, data } = {}) {
    super(message);
    this.status = status;
    this.code = code;
    this.data = data;
  }
}

const GENERIC = {
  401: "Your session has expired. Please sign in again.",
  403: "You don't have access to this.",
  404: "That couldn't be found.",
  500: "Something went wrong on our side. Please try again.",
  502: "A connected service didn't respond. Please try again.",
  503: "The service is temporarily unavailable. Please try again shortly.",
};

export async function api(path, { method = "GET", body, signal } = {}) {
  let res;
  try {
    res = await fetch(BASE + path, {
      method,
      headers: { "Content-Type": "application/json", Authorization: `Bearer ${getSessionToken()}` },
      body: body ? JSON.stringify(body) : undefined,
      signal,
    });
  } catch (e) {
    if (e?.name === "AbortError") throw e;
    throw new ApiError("Can't reach the Sahakarya server. Check that the backend is running.", { code: "offline" });
  }
  const text = await res.text();
  let data;
  try { data = text ? JSON.parse(text) : null; } catch { data = null; }
  if (!res.ok) {
    const d = data?.detail;
    const message = (d && typeof d === "object" && d.message) ||
      (typeof d === "string" && !/^\[|Error code|Traceback/i.test(d) ? d : null) ||
      GENERIC[res.status] || "Something went wrong. Please try again.";
    throw new ApiError(message, { status: res.status, code: d?.code, data: d });
  }
  return data;
}

/** Multipart upload with the session token (browser sets the multipart boundary). */
export async function apiUpload(path, formData) {
  let res;
  try {
    res = await fetch(BASE + path, { method: "POST", headers: { Authorization: `Bearer ${getSessionToken()}` }, body: formData });
  } catch {
    throw new ApiError("Can't reach the Sahakarya server. Check that the backend is running.", { code: "offline" });
  }
  const data = await res.json().catch(() => null);
  if (!res.ok) {
    const d = data?.detail;
    throw new ApiError((d && typeof d === "object" && d.message) || GENERIC[res.status] || "Upload failed.", { status: res.status, code: d?.code, data: d });
  }
  return data;
}

/** Download a private file: fetched with the session token, saved locally, never exposed via a public URL. */
export async function apiDownload(path, filename) {
  const res = await fetch(BASE + path, { headers: { Authorization: `Bearer ${getSessionToken()}` } });
  if (!res.ok) {
    const d = (await res.json().catch(() => null))?.detail;
    throw new ApiError((d && d.message) || GENERIC[res.status] || "Download failed.", { status: res.status });
  }
  const url = URL.createObjectURL(await res.blob());
  const a = document.createElement("a");
  a.href = url;
  a.download = filename || "download";
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 2000);
}

export function formatBytes(n = 0) {
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`;
  return `${(n / 1024 / 1024).toFixed(1)} MB`;
}
