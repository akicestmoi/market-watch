const AGENT_CHAT_STORAGE_KEY = "marketWatchAgentChatMessages";
const AGENT_CHAT_DISPLAY_TIMEZONE = "Europe/Paris";

let agentChatMessages = loadAgentChatMessages();
let agentChatBusy = false;

function getAgentChatTimestampIso() {
  return new Date().toISOString();
}

function getAgentChatDayParts(isoTimestamp) {
  if (!isoTimestamp) {
    return null;
  }
  const parsed = new Date(isoTimestamp);
  if (Number.isNaN(parsed.getTime())) {
    return null;
  }
  const parts = new Intl.DateTimeFormat("en-GB", {
    timeZone: AGENT_CHAT_DISPLAY_TIMEZONE,
    weekday: "long",
    day: "2-digit",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  }).formatToParts(parsed);
  const byType = {};
  parts.forEach((part) => {
    if (part.type !== "literal") {
      byType[part.type] = part.value;
    }
  });
  if (!byType.year || !byType.month || !byType.day) {
    return null;
  }
  const monthIndex = [
    "Jan",
    "Feb",
    "Mar",
    "Apr",
    "May",
    "Jun",
    "Jul",
    "Aug",
    "Sep",
    "Oct",
    "Nov",
    "Dec",
  ].indexOf(byType.month);
  const monthNumber = String(monthIndex + 1).padStart(2, "0");
  return {
    dayKey: `${byType.year}-${monthNumber}-${byType.day}`,
    dayLabel: `${byType.weekday}, ${byType.day} ${byType.month} ${byType.year}`,
    timeLabel: `${byType.hour}:${byType.minute}`,
  };
}

function formatAgentChatTimestamp(isoTimestamp) {
  const parts = getAgentChatDayParts(isoTimestamp);
  return parts ? parts.timeLabel : "";
}

function appendAgentChatDaySectionIfNeeded(container, isoTimestamp) {
  const parts = getAgentChatDayParts(isoTimestamp);
  if (!parts || !container) {
    return;
  }
  if (container.dataset.lastChatDayKey === parts.dayKey) {
    return;
  }
  container.dataset.lastChatDayKey = parts.dayKey;
  const section = document.createElement("div");
  section.className = "agent-chat-day-section";
  section.setAttribute("role", "separator");
  section.setAttribute("aria-label", parts.dayLabel);
  section.textContent = parts.dayLabel;
  container.appendChild(section);
}

function loadAgentChatMessages() {
  try {
    const raw = sessionStorage.getItem(AGENT_CHAT_STORAGE_KEY);
    if (!raw) {
      return [];
    }
    const parsed = JSON.parse(raw);
    if (!Array.isArray(parsed)) {
      return [];
    }
    return parsed
      .filter(
        (message) =>
          message &&
          (message.role === "user" ||
            message.role === "assistant" ||
            message.role === "proposal")
      )
      .map((message) => ({
        role: message.role,
        content: String(message.content || ""),
        created_at:
          typeof message.created_at === "string" ? message.created_at : undefined,
        fields: Array.isArray(message.fields) ? message.fields : undefined,
      }))
      .filter((message) => message.content || (message.fields && message.fields.length));
  } catch (err) {
    return [];
  }
}

function saveAgentChatMessages() {
  try {
    sessionStorage.setItem(AGENT_CHAT_STORAGE_KEY, JSON.stringify(agentChatMessages));
  } catch (err) {
    // Ignore quota / private-mode failures.
  }
}
