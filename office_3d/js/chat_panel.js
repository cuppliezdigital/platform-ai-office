/* Direct and @mention group chat composer with explicit offline and pending states. */
(() => {
  "use strict";

  const agents = [
    { id: "01_trend_analyst", name: "Trend Analyst" },
    { id: "02_audience_researcher", name: "Audience Researcher" },
    { id: "03_policy_guard", name: "Policy Guard" },
    { id: "04_content_strategist", name: "Content Strategist" },
    { id: "05_content_planner", name: "Content Planner" },
    { id: "06_scriptwriter", name: "Scriptwriter" },
    { id: "07_copywriter", name: "Copywriter" },
    { id: "08_visual_director", name: "Visual Director" },
    { id: "09_video_producer", name: "Video Producer" },
    { id: "10_archive_librarian", name: "Archive Librarian" },
    { id: "11_platform_adapter", name: "Platform Adapter" },
    { id: "12_platform_publisher", name: "Platform Publisher" },
    { id: "13_community_manager", name: "Community Manager" },
    { id: "14_qa_auditor", name: "QA Auditor" },
    { id: "15_quality_evaluator", name: "Quality Evaluator" },
    { id: "16_orchestrator", name: "Orchestrator" },
  ];
  const agentById = new Map(agents.map((agent) => [agent.id, agent]));
  const agentByHandle = new Map();
  const platforms = new Set(["fb_pro", "youtube", "tiktok"]);
  const mentionPattern = /(?<![A-Za-z0-9_])@([A-Za-z0-9_-]+)/g;

  function slug(value) {
    return value
      .normalize("NFD")
      .replace(/[\u0300-\u036f]/g, "")
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, "_")
      .replace(/^_+|_+$/g, "");
  }

  for (const agent of agents) {
    const shortId = agent.id.replace(/^\d+_/, "");
    const nameHandle = slug(agent.name);
    for (const handle of new Set([
      agent.id,
      shortId,
      nameHandle,
      shortId.replaceAll("_", "-"),
      nameHandle.replaceAll("_", "-"),
    ])) {
      agentByHandle.set(handle, agent);
    }
  }

  const state = {
    connected: false,
    connectionSource: null,
    verifiedAt: null,
    requestSequence: 0,
    pending: new Map(),
  };

  function element(tag, className, text) {
    const node = document.createElement(tag);
    if (className) {
      node.className = className;
    }
    if (text !== undefined) {
      node.textContent = text;
    }
    return node;
  }

  const dialog = element("dialog", "panel");
  dialog.id = "chat-panel-dialog";
  dialog.setAttribute("aria-labelledby", "chat-panel-title");

  const header = element("div", "section-heading");
  const headerText = element("div");
  headerText.append(
    element("p", "eyebrow", "INTERNAL CHAT / ROUTING"),
    element("h2", "", "Chat dengan agen"),
  );
  headerText.lastChild.id = "chat-panel-title";
  const closeButton = element("button", "quiet-button", "Tutup");
  closeButton.type = "button";
  closeButton.addEventListener("click", () => dialog.close());
  header.append(headerText, closeButton);

  const connectionStatus = element(
    "p",
    "connection-banner",
    "Chat backend belum terhubung. Pesan tidak dikirim atau disimpan.",
  );
  connectionStatus.setAttribute("role", "status");

  const form = element("form");
  const modeLabel = element("label", "", "Jenis percakapan");
  modeLabel.htmlFor = "chat-conversation-type";
  const mode = element("select", "quiet-button");
  mode.id = "chat-conversation-type";
  for (const [value, label] of [["direct", "1-on-1"], ["group", "Grup · @mention"]]) {
    const option = element("option", "", label);
    option.value = value;
    mode.append(option);
  }

  const directContainer = element("div");
  const recipientLabel = element("label", "", "Pilih agen");
  recipientLabel.htmlFor = "chat-recipient";
  const recipient = element("select", "quiet-button");
  recipient.id = "chat-recipient";
  const placeholder = element("option", "", "Pilih penerima");
  placeholder.value = "";
  recipient.append(placeholder);
  for (const agent of agents) {
    const option = element("option", "", `${agent.id} · ${agent.name}`);
    option.value = agent.id;
    recipient.append(option);
  }
  directContainer.append(recipientLabel, recipient);

  const groupHint = element(
    "p",
    "wallboard-note",
    "Di grup, sebut agen dengan @nama_agen, misalnya @trend_analyst atau @qa_auditor.",
  );
  groupHint.hidden = true;

  const messageLabel = element("label", "", "Pesan");
  messageLabel.htmlFor = "chat-message";
  const message = element("textarea", "agent-detail");
  message.id = "chat-message";
  message.rows = 4;
  message.cols = 40;
  message.maxLength = 4000;
  message.required = true;
  message.placeholder = "Tulis pesan untuk agen…";

  const routePreview = element("p", "agent-detail", "Pratinjau penerima belum tersedia.");
  routePreview.id = "chat-route-preview";
  routePreview.setAttribute("aria-live", "polite");
  const chatHistory = element("div", "agent-detail", "Belum ada riwayat chat terverifikasi.");
  chatHistory.id = "chat-history";
  chatHistory.setAttribute("aria-live", "polite");
  chatHistory.setAttribute("aria-label", "Riwayat pesan terkonfirmasi");
  const formStatus = element(
    "p",
    "agent-detail",
    "Pratinjau routing lokal tersedia; pengiriman menunggu koneksi backend.",
  );
  formStatus.id = "chat-form-status";
  formStatus.setAttribute("role", "status");

  const controls = element("div", "view-controls");
  const previewButton = element("button", "quiet-button", "Pratinjau routing");
  previewButton.type = "button";
  const sendButton = element("button", "quiet-button", "Kirim ke backend");
  sendButton.type = "submit";
  sendButton.disabled = true;
  controls.append(previewButton, sendButton);

  form.append(
    modeLabel,
    mode,
    directContainer,
    groupHint,
    messageLabel,
    message,
    routePreview,
    controls,
    formStatus,
  );
  dialog.append(header, connectionStatus, form, chatHistory);
  document.body.append(dialog);

  const openButton = element("button", "quiet-button", "Chat agen");
  openButton.type = "button";
  openButton.setAttribute("aria-haspopup", "dialog");
  openButton.setAttribute("aria-controls", dialog.id);
  openButton.addEventListener("click", () => openDialog());
  const controlsHost = document.querySelector(".view-controls");
  if (controlsHost) {
    controlsHost.append(openButton);
  }

  function parseMentions(text) {
    const handles = [...text.matchAll(mentionPattern)].map((match) => match[1].toLowerCase());
    const recipients = [];
    const unknown = [];
    for (const handle of handles) {
      const agent = agentByHandle.get(handle);
      if (!agent) {
        unknown.push(handle);
      } else if (!recipients.some((entry) => entry.id === agent.id)) {
        recipients.push(agent);
      }
    }
    return { recipients, unknown };
  }

  function getRecipients() {
    if (mode.value === "direct") {
      const agent = agentById.get(recipient.value);
      return agent
        ? { recipients: [agent], unknown: [] }
        : { recipients: [], unknown: ["Pilih satu penerima untuk chat 1-on-1"] };
    }
    return parseMentions(message.value);
  }

  function showRoutePreview() {
    const { recipients, unknown } = getRecipients();
    if (unknown.length) {
      routePreview.textContent = `Rute belum valid: ${unknown.join(", ")}.`;
      return false;
    }
    if (recipients.length === 0) {
      routePreview.textContent = "Tidak ada @mention agen yang dikenali.";
      return false;
    }
    routePreview.textContent = `Pratinjau penerima (${mode.value === "direct" ? "1-on-1" : "grup"}): ${
      recipients.map((agent) => `${agent.id} · ${agent.name}`).join("; ")
    }. Ini belum mengirim pesan.`;
    return true;
  }

  function updateConnection(detail) {
    state.connected = Boolean(
      detail
      && detail.connected === true
      && typeof detail.source === "string"
      && detail.source.trim()
      && typeof detail.verifiedAt === "string"
      && detail.verifiedAt.trim(),
    );
    state.connectionSource = state.connected ? detail.source : null;
    state.verifiedAt = state.connected ? detail.verifiedAt : null;
    connectionStatus.textContent = state.connected
      ? `Status koneksi dilaporkan terverifikasi oleh ${state.connectionSource}; konfirmasi backend tetap diperlukan.`
      : "Chat backend belum terhubung. Pesan tidak dikirim atau disimpan.";
    sendButton.disabled = !state.connected;
  }

  function openDialog() {
    if (!dialog.open) {
      dialog.showModal();
    }
    updateConnection({
      connected: state.connected,
      source: state.connectionSource,
      verifiedAt: state.verifiedAt,
    });
  }

  mode.addEventListener("change", () => {
    const direct = mode.value === "direct";
    directContainer.hidden = !direct;
    groupHint.hidden = direct;
    showRoutePreview();
  });
  recipient.addEventListener("change", showRoutePreview);
  message.addEventListener("input", () => {
    if (mode.value === "group") {
      showRoutePreview();
    }
  });
  previewButton.addEventListener("click", showRoutePreview);

  form.addEventListener("submit", (event) => {
    event.preventDefault();
    const text = message.value.trim();
    if (!state.connected) {
      formStatus.textContent = "Tidak terkirim: koneksi backend/live belum terhubung.";
      return;
    }
    if (!text) {
      formStatus.textContent = "Pesan kosong tidak dapat dikirim.";
      return;
    }
    if (!showRoutePreview()) {
      formStatus.textContent = "Tidak terkirim: periksa penerima atau @mention.";
      return;
    }

    const { recipients } = getRecipients();
    state.requestSequence += 1;
    const requestId = `chat-${Date.now()}-${state.requestSequence}`;
    state.pending.set(requestId, {
      text,
      recipientIds: recipients.map((agent) => agent.id),
      requestedAt: new Date().toISOString(),
    });
    formStatus.textContent =
      "Permintaan routing dibuat; pesan belum dianggap terkirim sampai backend mengonfirmasi.";
    window.dispatchEvent(new CustomEvent("office:chat-message-requested", {
      detail: {
        requestId,
        conversationType: mode.value,
        recipientAgentIds: recipients.map((agent) => agent.id),
        message: text,
      },
    }));
  });

  window.addEventListener("office:backend-status", (event) => {
    updateConnection(event.detail);
  });

  window.addEventListener("office:chat-message-result", (event) => {
    const result = event.detail;
    if (!result || !state.pending.has(result.requestId)) {
      return;
    }
    const pending = state.pending.get(result.requestId);
    state.pending.delete(result.requestId);
    const confirmed = (
      result.recorded === true
      && result.sent === true
      && typeof result.messageId === "string"
      && result.messageId.trim()
      && typeof result.source === "string"
      && result.source.trim()
      && typeof result.verifiedAt === "string"
      && result.verifiedAt.trim()
    );
    if (!confirmed) {
      formStatus.textContent = "Backend tidak mengonfirmasi pengiriman; riwayat tidak diubah.";
      return;
    }
    const line = element(
      "p",
      "",
      `${result.verifiedAt} · ${pending.recipientIds.join(", ")} · ${pending.text}`,
    );
    line.dataset.messageId = result.messageId;
    if (chatHistory.childElementCount === 0) {
      chatHistory.textContent = "";
    }
    chatHistory.append(line);
    formStatus.textContent = `Backend mengonfirmasi pesan ${result.messageId}.`;
    message.value = "";
  });

  for (const eventName of ["office:chat:open", "office:5a:chat-open"]) {
    window.addEventListener(eventName, openDialog);
  }

  window.OfficeChatPanel = Object.freeze({
    open: openDialog,
    previewRecipients: getRecipients,
    setBackendStatus(connection) {
      window.dispatchEvent(new CustomEvent("office:backend-status", { detail: connection }));
    },
  });

  updateConnection({ connected: false });
  showRoutePreview();
})();
