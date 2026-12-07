/**
 * Safe DOM-based renderer (never uses innerHTML for model or user content).
 * Supports animated Gemini-style thinking shimmer and smooth word-reveal streaming.
 */

let activeRevealToken = 0;

export function cancelActiveReveal() {
  activeRevealToken += 1;
}

export function renderMessage(container, message, onFeedback, options = {}) {
  const { animateReveal = false } = options;
  const article = document.createElement("article");
  article.className = `message ${message.role}`;

  if (message.role === "assistant") {
    article.appendChild(_buildAssistantHeader());
    if (message.status && message.status !== "answered") {
      const tag = document.createElement("span");
      tag.className = `status-tag ${message.status}`;
      tag.textContent = message.status.replaceAll("_", " ");
      article.appendChild(tag);
    }
  }

  const textEl = document.createElement("div");
  textEl.className = "message-text";
  article.appendChild(textEl);
  container.appendChild(article);

  const attachPostRevealExtras = () => {
    const extras = document.createDocumentFragment();
    if (Array.isArray(message.warnings) && message.warnings.length > 0) {
      message.warnings.forEach((warning) => {
        const warnBox = document.createElement("div");
        warnBox.className = "warning-box fade-reveal";
        warnBox.textContent = warning;
        extras.appendChild(warnBox);
      });
    }
    if (Array.isArray(message.citations) && message.citations.length > 0) {
      const citEl = _buildCitationsSection(message.citations);
      citEl.classList.add("fade-reveal");
      extras.appendChild(citEl);
    }
    if (message.role === "assistant" && message.requestId) {
      const footerEl = _buildFooter(message, onFeedback);
      footerEl.classList.add("fade-reveal");
      extras.appendChild(footerEl);
    }
    article.appendChild(extras);
    container.scrollTop = container.scrollHeight;
  };

  const prefersReduced =
    typeof window !== "undefined" &&
    window.matchMedia &&
    window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  if (animateReveal && message.role === "assistant" && !prefersReduced) {
    _revealTextSmoothly(container, textEl, message.content, attachPostRevealExtras);
  } else {
    textEl.textContent = message.content;
    attachPostRevealExtras();
  }
}

export function renderLoadingIndicator(container) {
  removeLoadingIndicator();
  const loader = document.createElement("article");
  loader.id = "loading-indicator";
  loader.className = "message assistant thinking-card";

  const header = document.createElement("div");
  header.className = "thinking-header";

  const icon = document.createElement("img");
  icon.src = "/assets/images/logo.svg";
  icon.alt = "";
  icon.className = "sparkle-spin";

  const label = document.createElement("span");
  label.textContent = "Searching company HR policies...";

  header.appendChild(icon);
  header.appendChild(label);

  const shimmerWrap = document.createElement("div");
  shimmerWrap.className = "shimmer-lines";
  ["w-90", "w-75", "w-55"].forEach((widthClass) => {
    const line = document.createElement("span");
    line.className = `shimmer-line ${widthClass}`;
    shimmerWrap.appendChild(line);
  });

  loader.appendChild(header);
  loader.appendChild(shimmerWrap);
  container.appendChild(loader);
  container.scrollTop = container.scrollHeight;
}

export function removeLoadingIndicator() {
  const existing = document.getElementById("loading-indicator");
  if (existing) {
    existing.remove();
  }
}

function _revealTextSmoothly(container, targetEl, fullText, onDone) {
  const token = ++activeRevealToken;
  const words = fullText.split(/(\s+)/);
  const total = words.length;
  if (total <= 12) {
    targetEl.textContent = fullText;
    onDone();
    return;
  }

  let index = 0;
  const step = Math.max(2, Math.ceil(total / 42));

  function tick() {
    if (token !== activeRevealToken) {
      return;
    }
    index = Math.min(index + step, total);
    targetEl.textContent = words.slice(0, index).join("");
    container.scrollTop = container.scrollHeight;
    if (index < total) {
      requestAnimationFrame(tick);
    } else {
      onDone();
    }
  }

  requestAnimationFrame(tick);
}

function _buildAssistantHeader() {
  const head = document.createElement("div");
  head.className = "assistant-head";

  const icon = document.createElement("img");
  icon.src = "/assets/images/logo.svg";
  icon.alt = "";
  icon.className = "assistant-badge-icon";

  const title = document.createElement("span");
  title.className = "assistant-name";
  title.textContent = "Policy Assistant";

  head.appendChild(icon);
  head.appendChild(title);
  return head;
}

function _buildCitationsSection(citations) {
  const wrapper = document.createElement("div");
  wrapper.className = "citations-section";

  const toggle = document.createElement("button");
  toggle.type = "button";
  toggle.className = "citations-toggle";
  toggle.setAttribute("aria-expanded", "false");
  toggle.textContent = `Sources (${citations.length}) ▾`;

  const list = document.createElement("div");
  list.className = "citations-list hidden";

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
    const isHidden = list.classList.toggle("hidden");
    toggle.setAttribute("aria-expanded", String(!isHidden));
    toggle.textContent = `Sources (${citations.length}) ${isHidden ? "▾" : "▴"}`;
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
