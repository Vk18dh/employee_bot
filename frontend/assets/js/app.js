import { API_BASE, checkHealth, sendChatQuestion, submitFeedback } from "./apiClient.js";
import { AuthManager } from "./authManager.js";
import { StateManager } from "./stateManager.js";
import {
  cancelActiveReveal,
  removeLoadingIndicator,
  renderLoadingIndicator,
  renderMessage,
} from "./uiRenderer.js";

const state = new StateManager();
const authManager = new AuthManager(API_BASE);
let conversationEpoch = 0;

const elements = {
  welcomeHero: document.getElementById("welcome-hero"),
  chatMessages: document.getElementById("chat-messages"),
  chatForm: document.getElementById("chat-form"),
  questionInput: document.getElementById("question-input"),
  categorySelect: document.getElementById("category-select"),
  charCounter: document.getElementById("char-counter"),
  sendBtn: document.getElementById("send-btn"),
  authBtn: document.getElementById("auth-btn"),
  clearBtn: document.getElementById("clear-chat-btn"),
  errorBanner: document.getElementById("error-banner"),
  errorText: document.getElementById("error-text"),
  dismissErrorBtn: document.getElementById("dismiss-error-btn"),
  healthBadge: document.getElementById("health-badge"),
  healthLabel: document.getElementById("health-label"),
  quickChips: document.getElementById("quick-chips"),
};

function showError(message) {
  elements.errorText.textContent = message;
  elements.errorBanner.classList.remove("hidden");
}

function clearError() {
  elements.errorText.textContent = "";
  elements.errorBanner.classList.add("hidden");
}

function setActiveChatView(hasMessages) {
  if (hasMessages) {
    elements.welcomeHero.classList.add("hidden");
    elements.chatMessages.classList.remove("hidden");
  } else {
    elements.chatMessages.classList.add("hidden");
    elements.welcomeHero.classList.remove("hidden");
  }
}

function resizeTextarea() {
  const input = elements.questionInput;
  input.style.height = "auto";
  input.style.height = `${Math.min(input.scrollHeight, 150)}px`;
}

function setLoading(loading) {
  state.isLoading = loading;
  elements.sendBtn.disabled = loading;
  elements.questionInput.disabled = loading;
}

async function handleFeedback(requestId, rating) {
  const accessToken = await authManager.getAccessToken();
  await submitFeedback({ requestId, rating, accessToken });
}

function restoreConversation() {
  cancelActiveReveal();
  elements.chatMessages.replaceChildren();
  if (state.messages.length === 0) {
    setActiveChatView(false);
    return;
  }
  setActiveChatView(true);
  state.messages.forEach((msg) =>
    renderMessage(elements.chatMessages, msg, handleFeedback, { animateReveal: false })
  );
}

async function submitQuestion(rawQuestion) {
  if (state.isLoading) {
    return;
  }
  const question = rawQuestion.trim();
  if (!question) {
    showError("Please enter an HR policy question.");
    return;
  }

  clearError();
  setActiveChatView(true);
  const requestEpoch = conversationEpoch;

  const apiHistory = state.getApiHistory();
  const userMessage = { role: "user", content: question };
  state.addMessage(userMessage);
  renderMessage(elements.chatMessages, userMessage, handleFeedback);

  elements.questionInput.value = "";
  resizeTextarea();
  elements.charCounter.textContent = "0 / 1000";
  setLoading(true);
  renderLoadingIndicator(elements.chatMessages);

  try {
    const accessToken = await authManager.getAccessToken();
    updateAuthUi();
    const response = await sendChatQuestion({
      question,
      conversationHistory: apiHistory,
      policyCategory: elements.categorySelect.value,
      accessToken,
    });
    if (requestEpoch !== conversationEpoch) {
      return;
    }
    removeLoadingIndicator();
    const assistantMessage = {
      role: "assistant",
      requestId: response.request_id,
      status: response.status,
      content: response.answer,
      citations: response.citations || [],
      warnings: response.warnings || [],
      metadata: response.metadata || {},
    };
    state.addMessage(assistantMessage);
    renderMessage(elements.chatMessages, assistantMessage, handleFeedback, {
      animateReveal: true,
    });
  } catch (err) {
    if (requestEpoch !== conversationEpoch) {
      return;
    }
    removeLoadingIndicator();
    showError(err.message || "Unable to reach the HR Policy Assistant backend.");
  } finally {
    if (requestEpoch === conversationEpoch) {
      setLoading(false);
      elements.questionInput.focus();
    }
  }
}

async function initHealthStatus() {
  try {
    const data = await checkHealth();
    const isOk = data.status === "ok";
    elements.healthLabel.textContent = isOk ? "Online" : "Degraded";
    elements.healthBadge.classList.remove("ok", "degraded");
    elements.healthBadge.classList.add(isOk ? "ok" : "degraded");
  } catch {
    elements.healthLabel.textContent = "Offline";
    elements.healthBadge.classList.remove("ok", "degraded");
    elements.healthBadge.classList.add("degraded");
  }
}

function updateAuthUi() {
  if (!authManager.enabled) {
    elements.authBtn.classList.add("hidden");
    return;
  }
  elements.authBtn.classList.remove("hidden");
  const signedIn = Boolean(authManager.account);
  elements.authBtn.classList.toggle("signed-in", signedIn);
  elements.authBtn.textContent = signedIn
    ? `${authManager.getDisplayName()} (Sign out)`
    : "Sign in with Microsoft";
}

async function initAuth() {
  await authManager.init();
  updateAuthUi();
}

function bindEvents() {
  elements.authBtn.addEventListener("click", async () => {
    try {
      clearError();
      if (authManager.account) {
        await authManager.signOut();
      } else {
        await authManager.signIn();
      }
      updateAuthUi();
    } catch (err) {
      showError(err.message || "Microsoft sign-in failed.");
    }
  });
  elements.chatForm.addEventListener("submit", (event) => {
    event.preventDefault();
    submitQuestion(elements.questionInput.value);
  });

  elements.questionInput.addEventListener("input", () => {
    resizeTextarea();
    elements.charCounter.textContent = `${elements.questionInput.value.length} / 1000`;
  });

  elements.questionInput.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      submitQuestion(elements.questionInput.value);
    }
  });

  elements.quickChips.addEventListener("click", (event) => {
    const card = event.target.closest("button[data-question]");
    if (card) {
      submitQuestion(card.dataset.question);
    }
  });

  elements.clearBtn.addEventListener("click", () => {
    conversationEpoch += 1;
    clearError();
    removeLoadingIndicator();
    setLoading(false);
    state.clear();
    restoreConversation();
    elements.questionInput.focus();
  });

  elements.dismissErrorBtn.addEventListener("click", () => {
    clearError();
  });
}

restoreConversation();
bindEvents();
initAuth();
initHealthStatus();
