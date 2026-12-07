import { checkHealth, sendChatQuestion, submitFeedback } from "./apiClient.js";
import { StateManager } from "./stateManager.js";
import {
  removeLoadingIndicator,
  renderLoadingIndicator,
  renderMessage,
  renderWelcomeMessage,
} from "./uiRenderer.js";

const state = new StateManager();

const elements = {
  chatMessages: document.getElementById("chat-messages"),
  chatForm: document.getElementById("chat-form"),
  questionInput: document.getElementById("question-input"),
  categorySelect: document.getElementById("category-select"),
  charCounter: document.getElementById("char-counter"),
  sendBtn: document.getElementById("send-btn"),
  clearBtn: document.getElementById("clear-chat-btn"),
  errorBanner: document.getElementById("error-banner"),
  healthBadge: document.getElementById("health-badge"),
  quickChips: document.getElementById("quick-chips"),
};

function showError(message) {
  elements.errorBanner.textContent = message;
  elements.errorBanner.classList.remove("hidden");
}

function clearError() {
  elements.errorBanner.textContent = "";
  elements.errorBanner.classList.add("hidden");
}

function setLoading(loading) {
  state.isLoading = loading;
  elements.sendBtn.disabled = loading;
  elements.questionInput.disabled = loading;
}

async function handleFeedback(requestId, rating) {
  await submitFeedback({ requestId, rating });
}

function restoreConversation() {
  elements.chatMessages.replaceChildren();
  if (state.messages.length === 0) {
    renderWelcomeMessage(elements.chatMessages);
    return;
  }
  state.messages.forEach((msg) => renderMessage(elements.chatMessages, msg, handleFeedback));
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
  const apiHistory = state.getApiHistory();
  const userMessage = { role: "user", content: question };
  state.addMessage(userMessage);
  renderMessage(elements.chatMessages, userMessage, handleFeedback);

  elements.questionInput.value = "";
  elements.charCounter.textContent = "0 / 1000";
  setLoading(true);
  renderLoadingIndicator(elements.chatMessages);

  try {
    const response = await sendChatQuestion({
      question,
      conversationHistory: apiHistory,
      policyCategory: elements.categorySelect.value,
    });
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
    renderMessage(elements.chatMessages, assistantMessage, handleFeedback);
  } catch (err) {
    removeLoadingIndicator();
    showError(err.message || "Unable to reach the HR Policy Assistant backend.");
  } finally {
    setLoading(false);
    elements.questionInput.focus();
  }
}

async function initHealthStatus() {
  try {
    const data = await checkHealth();
    elements.healthBadge.textContent = data.status === "ok" ? "Online" : "Degraded";
    elements.healthBadge.classList.add(data.status === "ok" ? "ok" : "degraded");
  } catch {
    elements.healthBadge.textContent = "Offline";
    elements.healthBadge.classList.add("degraded");
  }
}

function bindEvents() {
  elements.chatForm.addEventListener("submit", (event) => {
    event.preventDefault();
    submitQuestion(elements.questionInput.value);
  });

  elements.questionInput.addEventListener("input", () => {
    elements.charCounter.textContent = `${elements.questionInput.value.length} / 1000`;
  });

  elements.questionInput.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      submitQuestion(elements.questionInput.value);
    }
  });

  elements.quickChips.addEventListener("click", (event) => {
    const chip = event.target.closest("button[data-question]");
    if (chip) {
      submitQuestion(chip.dataset.question);
    }
  });

  elements.clearBtn.addEventListener("click", () => {
    clearError();
    state.clear();
    restoreConversation();
  });
}

restoreConversation();
bindEvents();
initHealthStatus();
