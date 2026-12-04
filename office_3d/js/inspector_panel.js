/* Inspector panel: displays verified work-item snapshots and proposes gated decisions. */
(() => {
  "use strict";

  const agents = [
    { id: "01_trend_analyst", name: "Trend Analyst", division: "Riset & Strategi" },
    { id: "02_audience_researcher", name: "Audience Researcher", division: "Riset & Strategi" },
    { id: "03_policy_guard", name: "Policy Guard", division: "Riset & Strategi" },
    { id: "04_content_strategist", name: "Content Strategist", division: "Produksi Konten" },
    { id: "05_content_planner", name: "Content Planner", division: "Produksi Konten" },
    { id: "06_scriptwriter", name: "Scriptwriter", division: "Produksi Konten" },
    { id: "07_copywriter", name: "Copywriter", division: "Produksi Konten" },
    { id: "08_visual_director", name: "Visual Director", division: "Produksi Konten" },
    { id: "09_video_producer", name: "Video Producer", division: "Produksi Konten" },
    { id: "10_archive_librarian", name: "Archive Librarian", division: "Produksi Konten" },
    { id: "11_platform_adapter", name: "Platform Adapter", division: "Distribusi & Interaksi" },
    { id: "12_platform_publisher", name: "Platform Publisher", division: "Distribusi & Interaksi" },
    { id: "13_community_manager", name: "Community Manager", division: "Distribusi & Interaksi" },
    { id: "14_qa_auditor", name: "QA Auditor", division: "Evaluasi & Manajemen" },
    { id: "15_quality_evaluator", name: "Quality Evaluator", division: "Evaluasi & Manajemen" },
    { id: "16_orchestrator", name: "Orchestrator", division: "Evaluasi & Manajemen" },
  ];
  const platforms = new Set(["fb_pro", "youtube", "tiktok"]);
  const workflowStatuses = new Set([
    "QUEUED",
    "IN_PROGRESS",
    "GUARD_REVIEW",
    "QA_REVIEW",
    "WAITING_OWNER_APPROVAL",
    "REVISION_NEEDED",
    "BLOCKED",
    "COMPLETED",
    "REJECTED",
  ]);
  const decisionCodes = ["APPROVE", "REVISE", "HOLD", "REJECT"];
  const versionPattern = /^v[1-9][0-9]*$/;
  const agentById = new Map(agents.map((agent) => [agent.id, agent]));

  const state = {
    connection: { connected: false, source: null, verifiedAt: null },
    owner: { authorized: false, ownerId: null, source: null, verifiedAt: null },
    selectedAgentId: null,
    snapshot: null,
    pendingRequest: null,
    requestSequence: 0,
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
  dialog.id = "inspector-panel-dialog";
  dialog.setAttribute("aria-labelledby", "inspector-panel-title");

  const heading = element("div", "section-heading");
  const titleGroup = element("div");
  titleGroup.append(
    element("p", "eyebrow", "AGENT INSPECTOR / HUMAN GATE"),
    element("h2", "", "Detail agen dan keputusan"),
  );
  titleGroup.lastChild.id = "inspector-panel-title";
  const closeButton = element("button", "quiet-button", "Tutup");
  closeButton.type = "button";
  closeButton.addEventListener("click", () => dialog.close());
  heading.append(titleGroup, closeButton);

  const connectionNotice = element(
    "p",
    "connection-banner",
    "Backend/live belum terhubung. Tidak ada status tugas atau keputusan yang disimpan.",
  );
  connectionNotice.setAttribute("role", "status");

  const identity = element("div", "agent-detail", "Pilih agen untuk melihat detail.");
  identity.id = "inspector-agent-identity";
  const workItem = element("dl", "agent-detail");
  workItem.id = "inspector-work-item";
  const versionNote = element(
    "p",
    "wallboard-note",
    "Versi dan riwayat keputusan belum tersedia dari backend.",
  );
  const actionHeading = element("h3", "", "Keputusan Owner");
  const actionNote = element(
    "p",
    "wallboard-note",
    "Aksi hanya diajukan ke backend; tampilan ini tidak menyetujui atau mengubah artefak.",
  );
  const actionStatus = element("p", "agent-detail", "Tindakan nonaktif sampai koneksi, data, dan otorisasi Owner terverifikasi.");
  actionStatus.setAttribute("role", "status");
  const actions = element("div", "view-controls");

  const decisionButtons = new Map();
  for (const decision of decisionCodes) {
    const button = element("button", "quiet-button", `Ajukan ${decision}`);
    button.type = "button";
    button.disabled = true;
    button.dataset.decision = decision;
    button.addEventListener("click", () => proposeDecision(decision));
    decisionButtons.set(decision, button);
    actions.append(button);
  }

  dialog.append(heading, connectionNotice, identity, workItem, versionNote, actionHeading, actionNote, actions, actionStatus);
  document.body.append(dialog);

  function setText(node, value) {
    node.textContent = value;
  }

  function validConnection(detail) {
    return Boolean(
      detail
      && detail.connected === true
      && typeof detail.source === "string"
      && detail.source.trim()
      && typeof detail.verifiedAt === "string"
      && detail.verifiedAt.trim(),
    );
  }

  function readSnapshot(detail) {
    if (
      !detail
      || detail.verified !== true
      || typeof detail.source !== "string"
      || !detail.source.trim()
      || typeof detail.verifiedAt !== "string"
      || !detail.verifiedAt.trim()
      || typeof detail.workItemId !== "string"
      || !detail.workItemId.trim()
      || !agentById.has(detail.agentId)
      || !versionPattern.test(detail.artifactVersion)
      || !workflowStatuses.has(detail.status)
      || !Array.isArray(detail.platforms)
      || detail.platforms.length === 0
      || detail.platforms.some((platform) => !platforms.has(platform))
    ) {
      return null;
    }
    return {
      workItemId: detail.workItemId,
      agentId: detail.agentId,
      artifactVersion: detail.artifactVersion,
      status: detail.status,
      platforms: [...new Set(detail.platforms)],
      source: detail.source,
      verifiedAt: detail.verifiedAt,
    };
  }

  function setAgent(agentId) {
    if (!agentById.has(agentId)) {
      setText(identity, "Agen tidak dikenal; detail tidak ditampilkan.");
      return;
    }
    state.selectedAgentId = agentId;
    if (!state.snapshot || state.snapshot.agentId !== agentId) {
      state.snapshot = null;
    }
    render();
    if (!dialog.open) {
      dialog.showModal();
    }
  }

  function renderWorkItem() {
    workItem.replaceChildren();
    const agent = state.selectedAgentId ? agentById.get(state.selectedAgentId) : null;
    const fields = [
      ["Agen", agent ? `${agent.id} · ${agent.name}` : "Belum dipilih"],
      ["Divisi", agent ? agent.division : "Belum tersedia"],
      ["Batch", state.snapshot?.workItemId ?? "Belum tersedia"],
      ["Versi artefak", state.snapshot?.artifactVersion ?? "Belum tersedia"],
      ["Status estafet", state.snapshot?.status ?? "Belum tersedia"],
      ["Platform", state.snapshot?.platforms.join(", ") ?? "Belum tersedia"],
      ["Sumber data", state.snapshot?.source ?? "Backend/live belum terhubung"],
    ];
    for (const [label, value] of fields) {
      const term = element("dt", "", label);
      const description = element("dd", "", value);
      workItem.append(term, description);
    }
  }

  function canPropose() {
    return Boolean(
      state.connection.connected
      && state.owner.authorized
      && state.selectedAgentId
      && state.snapshot
      && state.snapshot.agentId === state.selectedAgentId
      && versionPattern.test(state.snapshot.artifactVersion),
    );
  }

  function render() {
    const agent = state.selectedAgentId ? agentById.get(state.selectedAgentId) : null;
    setText(
      identity,
      agent ? `${agent.id} · ${agent.name} — ${agent.division}` : "Pilih agen untuk melihat detail.",
    );
    renderWorkItem();

    const isConnected = state.connection.connected;
    setText(
      connectionNotice,
      isConnected
        ? `Backend terverifikasi melalui ${state.connection.source}. Tindakan tetap harus disahkan backend.`
        : "Backend/live belum terhubung. Status operasional dan keputusan belum tersedia.",
    );
    const enabled = canPropose();
    for (const [decision, button] of decisionButtons) {
      button.disabled = !enabled || state.pendingRequest !== null;
      button.title = enabled
        ? `Ajukan ${decision} untuk ${state.snapshot.artifactVersion}.`
        : "Menunggu koneksi backend, snapshot berversi, dan otorisasi Owner.";
    }
    if (state.snapshot) {
      const next = nextVersion(state.snapshot.artifactVersion);
      setText(
        versionNote,
        `Versi saat ini ${state.snapshot.artifactVersion}. REVISE hanya mengusulkan ${next}; versi baru berlaku setelah backend mencatatnya.`,
      );
    } else {
      setText(versionNote, "Versi dan riwayat keputusan belum tersedia dari backend; tidak ada v1 yang diasumsikan.");
    }
    if (!enabled) {
      setText(actionStatus, "Tindakan nonaktif: backend, snapshot versi, dan otorisasi Owner harus terverifikasi.");
    }
  }

  function nextVersion(version) {
    if (!versionPattern.test(version)) {
      throw new TypeError("Versi artefak harus menggunakan format v1, v2, ...");
    }
    return `v${BigInt(version.slice(1)) + 1n}`;
  }

  function proposeDecision(decision) {
    if (!decisionCodes.includes(decision) || !canPropose()) {
      setText(actionStatus, "Keputusan tidak dikirim: koneksi, versi, atau otorisasi tidak valid.");
      return;
    }
    state.requestSequence += 1;
    const requestId = `approval-${Date.now()}-${state.requestSequence}`;
    const proposedNextVersion = decision === "REVISE"
      ? nextVersion(state.snapshot.artifactVersion)
      : null;
    const detail = {
      requestId,
      workItemId: state.snapshot.workItemId,
      agentId: state.snapshot.agentId,
      decision,
      artifactVersion: state.snapshot.artifactVersion,
      proposedNextVersion,
      platforms: [...state.snapshot.platforms],
      ownerId: state.owner.ownerId,
      requestedAt: new Date().toISOString(),
    };
    state.pendingRequest = {
      requestId,
      decision,
      artifactVersion: state.snapshot.artifactVersion,
      proposedNextVersion,
    };
    render();
    setText(
      actionStatus,
      `${decision} diajukan untuk ${detail.artifactVersion}; belum dicatat sampai backend memberi konfirmasi terverifikasi.`,
    );
    window.dispatchEvent(new CustomEvent("office:approval-decision-requested", { detail }));
  }

  document.addEventListener("click", (event) => {
    const desk = event.target instanceof Element
      ? event.target.closest("button[data-agent-id]")
      : null;
    if (desk) {
      setAgent(desk.dataset.agentId);
    }
  }, true);

  for (const eventName of ["office:agent-selected", "office:5a:agent-selected"]) {
    window.addEventListener(eventName, (event) => {
      const agentId = event.detail?.agentId ?? event.detail?.id;
      if (typeof agentId === "string") {
        setAgent(agentId);
      }
    });
  }

  window.addEventListener("office:backend-status", (event) => {
    const detail = event.detail;
    state.connection = validConnection(detail)
      ? { connected: true, source: detail.source, verifiedAt: detail.verifiedAt }
      : { connected: false, source: null, verifiedAt: null };
    if (!state.connection.connected) {
      state.owner = { authorized: false, ownerId: null, source: null, verifiedAt: null };
    }
    render();
  });

  window.addEventListener("office:owner-authorization", (event) => {
    const detail = event.detail;
    state.owner = (
      state.connection.connected
      && detail?.authorized === true
      && typeof detail.ownerId === "string"
      && detail.ownerId.trim()
      && typeof detail.source === "string"
      && detail.source.trim()
      && typeof detail.verifiedAt === "string"
      && detail.verifiedAt.trim()
    )
      ? {
          authorized: true,
          ownerId: detail.ownerId,
          source: detail.source,
          verifiedAt: detail.verifiedAt,
        }
      : { authorized: false, ownerId: null, source: null, verifiedAt: null };
    render();
  });

  window.addEventListener("office:work-item-snapshot", (event) => {
    const snapshot = readSnapshot(event.detail);
    if (!snapshot) {
      state.snapshot = null;
      setText(actionStatus, "Snapshot tidak valid atau tidak terverifikasi; tindakan dinonaktifkan.");
      render();
      return;
    }
    state.snapshot = snapshot;
    if (state.selectedAgentId !== snapshot.agentId) {
      state.selectedAgentId = snapshot.agentId;
    }
    render();
  });

  window.addEventListener("office:approval-decision-result", (event) => {
    const result = event.detail;
    const pending = state.pendingRequest;
    if (!result || !pending || result.requestId !== pending.requestId) {
      return;
    }
    const expectedVersion = pending.decision === "REVISE"
      ? pending.proposedNextVersion
      : pending.artifactVersion;
    const verified = (
      result.verified === true
      && result.recorded === true
      && result.decision === pending.decision
      && typeof result.source === "string"
      && result.source.trim()
      && typeof result.verifiedAt === "string"
      && result.verifiedAt.trim()
      && result.artifactVersion === expectedVersion
      && (
        pending.decision !== "REVISE"
        || result.previousVersion === pending.artifactVersion
      )
    );
    setText(
      actionStatus,
      verified
        ? `Backend mengonfirmasi keputusan ${result.decision} untuk ${result.artifactVersion}. Menunggu snapshot status terbaru.`
        : "Keputusan belum terkonfirmasi oleh backend; status artefak tidak berubah.",
    );
    state.pendingRequest = null;
    render();
  });

  window.OfficeInspectorPanel = Object.freeze({
    open: setAgent,
    setSnapshot(snapshot) {
      window.dispatchEvent(new CustomEvent("office:work-item-snapshot", { detail: snapshot }));
    },
    setBackendStatus(connection) {
      window.dispatchEvent(new CustomEvent("office:backend-status", { detail: connection }));
    },
    setOwnerAuthorization(authorization) {
      window.dispatchEvent(new CustomEvent("office:owner-authorization", { detail: authorization }));
    },
  });
})();
