
function buildProposalFieldsFromResponse(data) {
  const candidates = [
    ["title", data.proposed_recap_title],
    ["main_summary", data.proposed_main_summary],
    ["us_summary", data.proposed_us_summary],
    ["eur_summary", data.proposed_eur_summary],
    ["jp_summary", data.proposed_jp_summary],
    ["additional_summary", data.proposed_additional_summary],
  ];
  return candidates
    .filter(([, value]) => typeof value === "string" && value.trim())
    .map(([key, value]) => ({
      key,
      label: PROPOSAL_FIELD_LABELS[key] || key,
      value: value.trim(),
    }));
}

function formatProposalContent(fields) {
  return fields
    .map((field) => `Proposed ${field.label}:\n${field.value}`)
    .join("\n\n");
}

function appendAgentChatTimestamp(bubble, isoTimestamp) {
  const formatted = formatAgentChatTimestamp(isoTimestamp);
  if (!formatted) {
    return;
  }
  const meta = document.createElement("div");
  meta.className = "agent-chat-bubble-meta";
  meta.textContent = formatted;
  bubble.appendChild(meta);
}

function appendProposalBubble(container, message) {
  appendAgentChatDaySectionIfNeeded(container, message.created_at);
  const bubble = document.createElement("div");
  bubble.className = "agent-chat-bubble proposal";
  appendAgentChatTimestamp(bubble, message.created_at);

  const heading = document.createElement("div");
  heading.className = "agent-chat-proposal-heading";
  heading.textContent = "Suggested changes";
  bubble.appendChild(heading);

  const fields = Array.isArray(message.fields) && message.fields.length
    ? message.fields
    : null;

  if (fields) {
    fields.forEach((field) => {
      const block = document.createElement("div");
      block.className = "agent-chat-proposal-field";

      const label = document.createElement("div");
      label.className = "agent-chat-proposal-label";
      label.textContent = `Proposed ${field.label}`;
      block.appendChild(label);

      const body = document.createElement("div");
      body.className = "agent-chat-proposal-body";
      body.textContent = field.value;
      block.appendChild(body);

      bubble.appendChild(block);
    });
  } else {
    const body = document.createElement("div");
    body.className = "agent-chat-proposal-body";
    body.textContent = message.content || "";
    bubble.appendChild(body);
  }

  const note = document.createElement("div");
  note.className = "agent-chat-proposal-footer";
  note.textContent = "Not saved yet — approve or order to apply.";
  bubble.appendChild(note);

  container.appendChild(bubble);
}

function renderAgentChatMessages(options = {}) {
  const container = document.getElementById("agentChatMessages");
  if (!container) {
    return;
  }
  container.innerHTML = "";
  delete container.dataset.lastChatDayKey;
  agentChatMessages.forEach((message) => {
    if (message.role === "proposal") {
      appendProposalBubble(container, message);
      return;
    }
    appendAgentChatDaySectionIfNeeded(container, message.created_at);
    const bubble = document.createElement("div");
    bubble.className = `agent-chat-bubble ${message.role}`;
    appendAgentChatTimestamp(bubble, message.created_at);
    const body = document.createElement("div");
    body.className = "agent-chat-bubble-body";
    body.textContent = message.content;
    bubble.appendChild(body);
    container.appendChild(bubble);
  });
  if (options.pending) {
    appendAgentChatDaySectionIfNeeded(container, getAgentChatTimestampIso());
    const pending = document.createElement("div");
    pending.className = "agent-chat-bubble pending";
    pending.id = "agentChatPending";
    pending.textContent = "Agent is thinking…";
    container.appendChild(pending);
  }
  saveAgentChatMessages();
  container.scrollTop = container.scrollHeight;
}

function appendAgentChatNote(text) {
  const container = document.getElementById("agentChatMessages");
  if (!container || !text) {
    return;
  }
  const noteTimestamp = getAgentChatTimestampIso();
  appendAgentChatDaySectionIfNeeded(container, noteTimestamp);
  const note = document.createElement("div");
  note.className = "agent-chat-bubble system-note";
  appendAgentChatTimestamp(note, noteTimestamp);
  const body = document.createElement("div");
  body.className = "agent-chat-bubble-body";
  body.textContent = text;
  note.appendChild(body);
  container.appendChild(note);
  container.scrollTop = container.scrollHeight;
}

function openAgentChat() {
  if (!isDayComparisonActive()) {
    renderDailyRecapUnavailableForComparison();
    return;
  }
  const overlay = document.getElementById("agentChatOverlay");
  if (!overlay) {
    return;
  }
  const input = document.getElementById("agentChatInput");
  renderAgentChatMessages();
  overlay.classList.add("active");
  overlay.setAttribute("aria-hidden", "false");
  if (input) {
    input.focus();
  }
}

function closeAgentChat() {
  if (agentChatBusy) {
    return;
  }
  const overlay = document.getElementById("agentChatOverlay");
  if (!overlay) {
    return;
  }
  overlay.classList.remove("active");
  overlay.setAttribute("aria-hidden", "true");
}

function isAgentChatOpen() {
  const overlay = document.getElementById("agentChatOverlay");
  return Boolean(overlay && overlay.classList.contains("active"));
}

async function sendAgentChatMessage(event) {
  if (event) {
    event.preventDefault();
    event.stopPropagation();
  }
  const input = document.getElementById("agentChatInput");
  const sendBtn = document.getElementById("agentChatSendBtn");
  const overlay = document.getElementById("agentChatOverlay");
  if (!input || agentChatBusy || (sendBtn && sendBtn.disabled)) {
    return;
  }
  const question = input.value.trim();
  if (!question) {
    return;
  }

  const priorMessages = agentChatMessages
    .filter((message) => message.role === "user" || message.role === "assistant")
    .map((message) => ({
      role: message.role,
      content: message.content,
    }));

  agentChatBusy = true;
  agentChatMessages.push({
    role: "user",
    content: question,
    created_at: getAgentChatTimestampIso(),
  });
  renderAgentChatMessages({ pending: true });
  if (overlay) {
    overlay.classList.add("active");
    overlay.setAttribute("aria-hidden", "false");
  }
  input.value = "";
  if (sendBtn) {
    sendBtn.disabled = true;
  }
  input.disabled = true;

  try {
    const response = await fetch("/analysis/chat", {
      method: "POST",
      headers: {
        Accept: "application/json",
        "Content-Type": "application/json",
        "X-CSRFToken": getCsrfToken(),
      },
      body: JSON.stringify({
        question,
        messages: priorMessages,
      }),
    });

    let data = {};
    try {
      data = await response.json();
    } catch (parseErr) {
      throw new Error(`HTTP ${response.status}: invalid JSON response`);
    }

    if (!response.ok) {
      const detail =
        data.message ||
        data.error ||
        (data.error_message ? JSON.stringify(data.error_message) : null) ||
        `HTTP ${response.status}`;
      throw new Error(detail);
    }

    let answer = data.answer;
    if (!answer && Array.isArray(data.messages)) {
      const lastAssistant = [...data.messages]
        .reverse()
        .find((message) => message.role === "assistant" && message.content);
      answer = lastAssistant ? lastAssistant.content : null;
    }
    agentChatMessages.push({
      role: "assistant",
      content: answer || "(empty reply)",
      created_at: getAgentChatTimestampIso(),
    });

    const proposalFields = buildProposalFieldsFromResponse(data);
    if (proposalFields.length && !data.recap_updated) {
      agentChatMessages.push({
        role: "proposal",
        content: formatProposalContent(proposalFields),
        fields: proposalFields,
        created_at: getAgentChatTimestampIso(),
      });
    }

    renderAgentChatMessages();

    if (data.recap_updated) {
      await loadDailyRecap();
      appendAgentChatNote("Daily recap was updated — reloaded on the page.");
    }

    if (data.cursor_guidelines_prompt) {
      appendAgentChatNote(
        "Suggested Cursor prompt to edit market-analysis.md:\n\n" +
          data.cursor_guidelines_prompt
      );
    }
  } catch (err) {
    agentChatMessages.push({
      role: "assistant",
      content: `Chat failed: ${err.message}`,
      created_at: getAgentChatTimestampIso(),
    });
    renderAgentChatMessages();
  } finally {
    agentChatBusy = false;
    if (overlay) {
      overlay.classList.add("active");
      overlay.setAttribute("aria-hidden", "false");
    }
    if (sendBtn) {
      sendBtn.disabled = false;
    }
    input.disabled = false;
    input.focus();
  }
}
