export const API_BASE = (window.APP_CONFIG?.API_BASE_URL || "/api/v1").replace(/\/+$/, "");

function buildAuthHeaders(accessToken, includeJsonContentType = true) {
  const headers = includeJsonContentType ? { "Content-Type": "application/json" } : {};
  if (accessToken) {
    headers.Authorization = `Bearer ${accessToken}`;
  }
  return headers;
}

async function parseApiResponse(response, defaultErrorMessage) {
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    if (response.status === 401 || response.status === 403) {
      throw new Error(
        data?.error?.message || "Access denied. Check your sign-in session or HR Admin role."
      );
    }
    throw new Error(data?.error?.message || defaultErrorMessage || `HTTP ${response.status}`);
  }
  return data;
}

/**
 * Thin REST client communicating with the FastAPI backend.
 */
export async function checkHealth() {
  const response = await fetch(`${API_BASE}/health`);
  if (!response.ok) {
    throw new Error("Health check failed");
  }
  return response.json();
}

export async function sendChatQuestion({
  question,
  conversationHistory,
  policyCategory,
  accessToken = null,
}) {
  const controller = new AbortController();
  const timeoutId = setTimeout(() => controller.abort(), 35000);

  try {
    const response = await fetch(`${API_BASE}/chat`, {
      method: "POST",
      headers: buildAuthHeaders(accessToken),
      signal: controller.signal,
      body: JSON.stringify({
        question,
        conversation_history: conversationHistory,
        policy_category: policyCategory || null,
      }),
    });

    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      if (response.status === 401 || response.status === 403) {
        throw new Error(
          data?.error?.message || "Please sign in with your Microsoft account to continue."
        );
      }
      const msg = data?.error?.message || `Request failed with status ${response.status}`;
      throw new Error(msg);
    }
    return data;
  } catch (err) {
    if (err.name === "AbortError") {
      throw new Error("The request timed out. Please try again.");
    }
    throw err;
  } finally {
    clearTimeout(timeoutId);
  }
}

export async function submitFeedback({ requestId, rating, accessToken = null }) {
  const response = await fetch(`${API_BASE}/feedback`, {
    method: "POST",
    headers: buildAuthHeaders(accessToken),
    body: JSON.stringify({ request_id: requestId, rating }),
  });
  return parseApiResponse(response, "Unable to record feedback.");
}

export async function fetchCurrentUser({ accessToken }) {
  const response = await fetch(`${API_BASE}/auth/me`, {
    headers: buildAuthHeaders(accessToken, false),
  });
  return parseApiResponse(response, "Unable to inspect signed-in profile.");
}

export async function listDocuments({ accessToken }) {
  const response = await fetch(`${API_BASE}/documents`, {
    headers: buildAuthHeaders(accessToken, false),
  });
  return parseApiResponse(response, "Unable to load HR documents.");
}

export async function uploadDocument({
  file,
  policyCategory,
  effectiveDate,
  forceReindex,
  accessToken,
}) {
  const formData = new FormData();
  formData.append("file", file);
  formData.append("policy_category", policyCategory || "general");
  formData.append("effective_date", effectiveDate || "");
  formData.append("force_reindex", String(Boolean(forceReindex)));

  const response = await fetch(`${API_BASE}/documents/upload`, {
    method: "POST",
    headers: buildAuthHeaders(accessToken, false),
    body: formData,
  });
  return parseApiResponse(response, "Failed to upload and index document.");
}

export async function syncDocuments({ forceReindex = false, accessToken }) {
  const response = await fetch(`${API_BASE}/documents/ingest`, {
    method: "POST",
    headers: buildAuthHeaders(accessToken),
    body: JSON.stringify({ blob_name: null, force_reindex: Boolean(forceReindex) }),
  });
  return parseApiResponse(response, "Failed to sync documents from Blob Storage.");
}

export async function deleteDocument({ documentId, accessToken }) {
  const response = await fetch(`${API_BASE}/documents/${encodeURIComponent(documentId)}`, {
    method: "DELETE",
    headers: buildAuthHeaders(accessToken, false),
  });
  return parseApiResponse(response, "Failed to delete document.");
}
