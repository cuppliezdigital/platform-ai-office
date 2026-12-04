/* Render the configured roster and clearly mark absent live connections. */
(() => {
  "use strict";

  const agents = [
    { order: 1, id: "01_trend_analyst", name: "Trend Analyst", zone: "research" },
    { order: 2, id: "02_audience_researcher", name: "Audience Researcher", zone: "research" },
    { order: 3, id: "03_policy_guard", name: "Policy Guard", zone: "research" },
    { order: 4, id: "04_content_strategist", name: "Content Strategist", zone: "production" },
    { order: 5, id: "05_content_planner", name: "Content Planner", zone: "production" },
    { order: 6, id: "06_scriptwriter", name: "Scriptwriter", zone: "production" },
    { order: 7, id: "07_copywriter", name: "Copywriter", zone: "production" },
    { order: 8, id: "08_visual_director", name: "Visual Director", zone: "production" },
    { order: 9, id: "09_video_producer", name: "Video Producer", zone: "production" },
    { order: 10, id: "10_archive_librarian", name: "Archive Librarian", zone: "production" },
    { order: 11, id: "11_platform_adapter", name: "Platform Adapter", zone: "distribution" },
    { order: 12, id: "12_platform_publisher", name: "Platform Publisher", zone: "distribution" },
    { order: 13, id: "13_community_manager", name: "Community Manager", zone: "distribution" },
    { order: 14, id: "14_qa_auditor", name: "QA Auditor", zone: "evaluation" },
    { order: 15, id: "15_quality_evaluator", name: "Quality Evaluator", zone: "evaluation" },
    { order: 16, id: "16_orchestrator", name: "Orchestrator", zone: "evaluation" },
  ];

  const zoneNames = {
    research: "Riset & Strategi",
    production: "Produksi Konten",
    distribution: "Distribusi & Interaksi",
    evaluation: "Evaluasi & Manajemen",
  };
  const svgNamespace = "http://www.w3.org/2000/svg";
  const visualStatuses = new Set([
    "IDLE",
    "QUEUED",
    "IN_PROGRESS",
    "GUARD_REVIEW",
    "QA_REVIEW",
    "WAITING_OWNER_APPROVAL",
    "REVISION_NEEDED",
    "BLOCKED",
    "COMPLETED",
    "REJECTED",
    "ERROR",
  ]);
  const deskByAgentId = new Map();

  const detail = document.getElementById("agent-detail");
  const backendStatus = document.getElementById("backend-status");
  const liveDataStatus = document.getElementById("live-data-status");
  const viewToggle = document.getElementById("view-toggle");
  const motionToggle = document.getElementById("motion-toggle");

  function makeAvatar() {
    const avatar = document.createElementNS(svgNamespace, "svg");
    avatar.setAttribute("class", "agent-avatar");
    avatar.setAttribute("viewBox", "0 0 36 36");
    avatar.setAttribute("aria-hidden", "true");
    avatar.setAttribute("focusable", "false");

    const shapes = [
      ["path", "avatar-torso", { d: "M6 35c.7-7 4.7-10 12-10s11.3 3 12 10H6Z" }],
      ["path", "avatar-arm avatar-arm--left", { d: "m10 27-4 5" }],
      ["path", "avatar-arm avatar-arm--right", { d: "m26 27 4 5" }],
      ["circle", "avatar-face", { cx: "18", cy: "15", r: "7" }],
      ["path", "avatar-hair", { d: "M11 14c0-6 3-9 7-9s7 3 7 9c-2-2-4-3-7-3s-5 1-7 3Z" }],
      ["circle", "avatar-eye", { cx: "15.5", cy: "15.5", r: ".65" }],
      ["circle", "avatar-eye", { cx: "20.5", cy: "15.5", r: ".65" }],
      ["path", "avatar-smile", { d: "M15.5 18.5c1.5 1.2 3.5 1.2 5 0" }],
    ];
    for (const [tag, className, attributes] of shapes) {
      const shape = document.createElementNS(svgNamespace, tag);
      shape.setAttribute("class", className);
      for (const [name, value] of Object.entries(attributes)) {
        shape.setAttribute(name, value);
      }
      avatar.append(shape);
    }
    return avatar;
  }

  function makeDesk(agent) {
    const listItem = document.createElement("li");
    const button = document.createElement("button");
    button.className = "agent-desk";
    button.type = "button";
    button.dataset.agentId = agent.id;
    button.dataset.visualStatus = "NOT_CONNECTED";
    button.setAttribute(
      "aria-label",
      `${String(agent.order).padStart(2, "0")} ${agent.name}. Status kerja belum tersedia karena backend belum terhubung.`,
    );

    const number = document.createElement("span");
    number.className = "agent-number";
    number.setAttribute("aria-hidden", "true");
    number.textContent = String(agent.order).padStart(2, "0");

    const copy = document.createElement("span");
    copy.className = "agent-copy";
    const name = document.createElement("span");
    name.className = "agent-name";
    name.textContent = agent.name;
    const status = document.createElement("span");
    status.className = "agent-status";
    status.dataset.state = "not-connected";
    status.textContent = "BELUM TERHUBUNG";

    copy.append(name, status);
    button.append(number, makeAvatar(), copy);
    deskByAgentId.set(agent.id, button);
    button.addEventListener("click", () => {
      if (!detail) {
        return;
      }
      const title = document.createElement("strong");
      title.textContent = `${String(agent.order).padStart(2, "0")} · ${agent.name}`;
      const description = document.createElement("span");
      description.textContent =
        ` — ${zoneNames[agent.zone]}. Status kerja tidak tersedia: backend dan data live belum terhubung.`;
      detail.replaceChildren(title, description);
    });
    listItem.append(button);
    return listItem;
  }

  window.OfficeDeskVisual = Object.freeze({
    setStatus(update) {
      if (
        !update
        || typeof update.agentId !== "string"
        || !visualStatuses.has(update.status)
        || update.connected !== true
        || update.verified !== true
        || typeof update.source !== "string"
        || !update.source.trim()
        || typeof update.verifiedAt !== "string"
        || !update.verifiedAt.trim()
      ) {
        return false;
      }
      const desk = deskByAgentId.get(update.agentId);
      if (!desk) {
        return false;
      }
      desk.dataset.visualStatus = update.status;
      return true;
    },
  });

  for (const zone of Object.keys(zoneNames)) {
    const list = document.querySelector(`[data-agent-zone="${zone}"]`);
    if (!list) {
      console.error(`Daftar meja untuk zona ${zone} tidak ditemukan.`);
      continue;
    }
    const fragment = document.createDocumentFragment();
    for (const agent of agents.filter((entry) => entry.zone === zone)) {
      fragment.append(makeDesk(agent));
    }
    list.replaceChildren(fragment);
  }

  if (backendStatus) {
    backendStatus.textContent = "BELUM TERHUBUNG";
  }
  if (liveDataStatus) {
    liveDataStatus.textContent = "BELUM TERHUBUNG";
  }

  if (viewToggle) {
    viewToggle.addEventListener("click", () => {
      const flat = document.body.classList.toggle("is-flat");
      viewToggle.setAttribute("aria-pressed", String(flat));
      viewToggle.textContent = flat ? "Tampilan 3D" : "Tampilan 2D";
    });
  }

  if (motionToggle) {
    motionToggle.addEventListener("click", () => {
      const reduced = document.body.classList.toggle("reduce-motion");
      motionToggle.setAttribute("aria-pressed", String(reduced));
      motionToggle.textContent = reduced ? "Gerakan dikurangi" : "Kurangi gerakan";
    });
  }
})();
