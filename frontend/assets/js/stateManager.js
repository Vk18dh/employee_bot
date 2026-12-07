const STORAGE_KEY = "employee_policy_chat_history_v1";
const MAX_STORED_MESSAGES = 20;
const MAX_API_HISTORY_TURNS = 6;

export class StateManager {
  constructor() {
    this.isLoading = false;
    this.messages = this._loadFromSession();
  }

  _loadFromSession() {
    try {
      const raw = sessionStorage.getItem(STORAGE_KEY);
      return raw ? JSON.parse(raw) : [];
    } catch {
      return [];
    }
  }

  _persist() {
    try {
      const trimmed = this.messages.slice(-MAX_STORED_MESSAGES);
      sessionStorage.setItem(STORAGE_KEY, JSON.stringify(trimmed));
    } catch {
      // Ignore storage quota errors gracefully
    }
  }

  addMessage(entry) {
    this.messages.push(entry);
    this._persist();
  }

  getApiHistory() {
    return this.messages
      .filter((msg) => msg.role === "user" || (msg.role === "assistant" && msg.status === "answered"))
      .slice(-MAX_API_HISTORY_TURNS)
      .map((msg) => ({ role: msg.role, content: msg.content }));
  }

  clear() {
    this.messages = [];
    try {
      sessionStorage.removeItem(STORAGE_KEY);
    } catch {
      // Ignore
    }
  }
}
