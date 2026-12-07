/**
 * Safe DOM-based renderer (never uses innerHTML for model or user content).
 */
export function renderWelcomeMessage(container) {
  const card = document.createElement("article");
  card.className = "message assistant";

  const text = document.createElement("div");
  text.className = "message-text";
  text.textContent =
    "Hello! Ask me any question about company HR policies—annual leave, sick leave, " +
    "work from home, official holidays, late arrival, benefits, or resignation notice periods.";
  card.appendChild(text);
  container.appendChild(card);
}

export function renderMessage(container, message, onFeedback) {
  const article = document.createElement("article");
  article.className = `message ${message.role}`;

  if (message.role === "assistant" && message.status && message.status !== "answered") {
    const tag = document.createElement("span");
    tag.className = `status-tag ${message.status}`;
    tag.textContent = message.status.replaceAll("_", " ");
    article.appendChild(tag);
  }

  const textEl = document.createElement("div");
  textEl.className = "message-text";
  textEl.textContent = message.content;
  article.appendChild(textEl);

  if (Array.isArray(message.warnings) && message.warnings.length > 0) {
    message.warnings.forEach((warning) => {
      const warnBox = document.createElement("div");
      warnBox.className = "warning-box";
      warnBox.textContent = warning;
      article.appendChild(warnBox);
    });
  }

  if (Array.isArray(message.citations) && message.citations.length > 0) {
    article.appendChild(_buildCitationsSection(message.citations));
  }

  if (message.role === "assistant" && message.requestId) {
    article.appendChild(_buildFooter(message, onFeedback));
  }

  container.appendChild(article);
  container.scrollTop = container.scrollHeight;
}

export function renderLoadingIndicator(container) {
  const loader = document.createElement("article");
  loader.id = "loading-indicator";
  loader.className = "message assistant typing-indicator";
  loader.textContent = "Searching company HR policies...";
  container.appendChild(loader);
  container.scrollTop = container.scrollHeight;
}

export function removeLoadingIndicator() {
  const existing = document.getElementById("loading-indicator");
  if (existing) {
    existing.remove();
  }
}

function _buildCitationsSection(citations) {
  const wrapper = document.createElement("div");
  wrapper.className = "citations-section";

  const toggle = document.createElement("button");
  toggle.type = "button";
  toggle.className = "citations-toggle";
  toggle.textContent = `Sources (${citations.length})`;

  const list = document.createElement("div");
  list.className = "citations-list";

  citations.forEach((cit) => {
    const card = document.createElement("div");
    card.className = "citation-card";

    const header = document.createElement("div");
    header.className = "citation-header";
    const loc = cit.page_number ? `Page ${cit.page_number}` : cit.section_title || "Policy Section";
    header.textContent = `${cit.source_filename} — ${loc}`;

    const excerpt = document.createElement("div");
    excerpt.className = "citation-excerpt";
    excerpt.textContent = cit.excerpt;

    card.appendChild(header);
    card.appendChild(excerpt);
    list.appendChild(card);
  });

  toggle.addEventListener("click", () => {
    list.classList.toggle("hidden");
  });

  wrapper.appendChild(toggle);
  wrapper.appendChild(list);
  return wrapper;
}

function _buildFooter(message, onFeedback) {
  const footer = document.createElement("div");
  footer.className = "message-footer";

  const latency = document.createElement("span");
  const totalMs = message.metadata?.total_latency_ms;
  latency.textContent = totalMs ? `${totalMs} ms` : "";

  const actions = document.createElement("div");
  actions.className = "feedback-actions";

  const upBtn = document.createElement("button");
  upBtn.type = "button";
  upBtn.className = "feedback-btn";
  upBtn.textContent = "Helpful";

  const downBtn = document.createElement("button");
  downBtn.type = "button";
  downBtn.className = "feedback-btn";
  downBtn.textContent = "Not helpful";

  const handleClick = async (rating, activeBtn, otherBtn) => {
    activeBtn.disabled = true;
    otherBtn.disabled = true;
    try {
      await onFeedback(message.requestId, rating);
      activeBtn.classList.add("active");
    } catch {
      activeBtn.disabled = false;
      otherBtn.disabled = false;
    }
  };

  upBtn.addEventListener("click", () => handleClick("helpful", upBtn, downBtn));
  downBtn.addEventListener("click", () => handleClick("not_helpful", downBtn, upBtn));

  actions.appendChild(upBtn);
  actions.appendChild(downBtn);
  footer.appendChild(latency);
  footer.appendChild(actions);
  return footer;
}
