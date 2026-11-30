
function initializeDailyRecapControls() {
  const generateBtn = document.getElementById("generateRecapBtn");
  const openChatBtn = document.getElementById("openChatBtn");
  const closeChatBtn = document.getElementById("agentChatClose");
  const sendBtn = document.getElementById("agentChatSendBtn");
  const chatOverlay = document.getElementById("agentChatOverlay");
  const chatInput = document.getElementById("agentChatInput");
  const confirmOk = document.getElementById("generateRecapConfirmOk");
  const confirmCancel = document.getElementById("generateRecapConfirmCancel");
  const confirmClose = document.getElementById("generateRecapConfirmClose");
  const confirmOverlay = document.getElementById("generate-recap-confirm-overlay");

  if (generateBtn) {
    generateBtn.addEventListener("click", openGenerateRecapConfirm);
  }
  if (confirmOk) {
    confirmOk.addEventListener("click", generateDailyRecap);
  }
  if (confirmCancel) {
    confirmCancel.addEventListener("click", closeGenerateRecapConfirm);
  }
  if (confirmClose) {
    confirmClose.addEventListener("click", closeGenerateRecapConfirm);
  }
  if (confirmOverlay) {
    confirmOverlay.addEventListener("click", (event) => {
      if (event.target === confirmOverlay) {
        closeGenerateRecapConfirm();
      }
    });
  }
  if (openChatBtn) {
    openChatBtn.addEventListener("click", openAgentChat);
  }
  const dailyRecapCard = document.getElementById("dailyRecapCard");
  if (dailyRecapCard) {
    dailyRecapCard.addEventListener("click", (event) => {
      if (dailyRecapCard.classList.contains("is-unavailable")) {
        return;
      }
      if (event.target.closest(".daily-recap-actions")) {
        return;
      }
      if (event.target.closest("a[href]")) {
        return;
      }
      const expanded = dailyRecapCard.classList.contains("is-expanded");
      setRecapExpanded(!expanded);
    });
  }
  if (closeChatBtn) {
    closeChatBtn.addEventListener("click", closeAgentChat);
  }
  if (chatOverlay) {
    chatOverlay.addEventListener("click", (event) => {
      if (event.target === chatOverlay && !agentChatBusy) {
        closeAgentChat();
      }
    });
    const chatCard = chatOverlay.querySelector(".agent-chat-card");
    if (chatCard) {
      chatCard.addEventListener("click", (event) => {
        event.stopPropagation();
      });
    }
  }
  if (sendBtn) {
    sendBtn.addEventListener("click", sendAgentChatMessage);
  }
  if (chatInput) {
    chatInput.addEventListener("keydown", (event) => {
      if (event.key === "Enter" && !event.shiftKey) {
        event.preventDefault();
        sendAgentChatMessage(event);
      }
    });
  }
  document.addEventListener("keydown", (event) => {
    if (event.key !== "Escape") {
      return;
    }
    if (isAgentChatOpen()) {
      closeAgentChat();
      return;
    }
    closeGenerateRecapConfirm();
  });

  loadDailyRecap();
}

initializeComparisonPeriod();
initializeLastButton();
initializeDailyRecapControls();
initializeWeeklyRecapControls();
renderFxMatrix();
