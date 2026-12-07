const API_BASE = (window.APP_CONFIG?.API_BASE_URL || "/api/v1").replace(/\/+$/, "");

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

export async function sendChatQuestion({ question, conversationHistory, policyCategory }) {
  const controller = new AbortController();
  const timeoutId = setTimeout(() => controller.abort(), 35000);

  try {
    const response = await fetch(`${API_BASE}/chat`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      signal: controller.signal,
      body: JSON.stringify({
        question,
        conversation_history: conversationHistory,
        policy_category: policyCategory || null,
      }),
    });

    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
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

export async function submitFeedback({ requestId, rating }) {
  const response = await fetch(`${API_BASE}/feedback`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ request_id: requestId, rating }),
  });
  if (!response.ok) {
    throw new Error("Unable to record feedback.");
  }
  return response.json();
}
