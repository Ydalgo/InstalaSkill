"use strict";

(function () {
  const { el, showError, setBusy, apiGet, apiPost, showResults } = window.IuaDom;
  const R = window.IuaRender;

  const state = {
    data: null,
    selectedTools: new Set(),
    selectedAgents: new Set(),
    activeModule: "all",
    activeProfile: null,
    searchQuery: "",
  };

  function updateSelectionUi() {
    document.getElementById("selected-count").textContent =
      state.selectedTools.size + (state.selectedTools.size === 1 ? " seleccionada" : " seleccionadas");
    const consentTools = state.data.tools.filter((t) => state.selectedTools.has(t.id) && t.requires_consent);
    const box = document.getElementById("consent-box");
    if (consentTools.length) {
      document.getElementById("consent-text").textContent = consentTools
        .map((t) => t.name + ": " + (t.privacy_warning || "Envía metadatos externos."))
        .join(" | ");
      box.classList.remove("hidden");
    } else {
      box.classList.add("hidden");
      document.getElementById("consent-checkbox").checked = false;
    }
  }

  function renderProfiles() {
    const grid = document.getElementById("profiles-grid");
    grid.replaceChildren();
    for (const profile of state.data.profiles) {
      const btn = el("button", "profile-card" + (state.activeProfile === profile.id ? " active" : ""));
      btn.type = "button";
      btn.appendChild(el("span", "profile-title", profile.name));
      btn.appendChild(el("span", "profile-desc", profile.description));
      btn.appendChild(el("span", "badge badge-neutral", profile.tools.length + " herramientas"));
      btn.addEventListener("click", () => {
        state.activeProfile = profile.id;
        state.selectedTools = new Set(profile.tools);
        refreshLists();
      });
      grid.appendChild(btn);
    }
  }

  function renderModuleTabs() {
    const tabs = document.getElementById("module-tabs");
    tabs.replaceChildren();
    for (const mod of ["all", "pending"].concat(state.data.modules)) {
      const label = mod === "all" ? "Todos" : mod === "pending" ? "Pendientes" : mod;
      const btn = el("button", "tab" + (state.activeModule === mod ? " active" : ""), label);
      btn.type = "button";
      btn.addEventListener("click", () => {
        state.activeModule = mod;
        renderModuleTabs();
        renderTools();
      });
      tabs.appendChild(btn);
    }
  }

  function renderYdalgoShowcase() {
    const grid = document.getElementById("ydalgo-showcase");
    if (!grid) {
      return;
    }
    grid.replaceChildren();
    for (const tool of (state.data.tools || []).filter((t) => t.featured)) {
      const selected = state.selectedTools.has(tool.id);
      const card = el("article", "tool-card" + (selected ? " selected" : ""));
      const titleRow = el("div", "tool-title-row");
      titleRow.appendChild(el("span", "tool-name", tool.name));
      titleRow.appendChild(el("span", "badge badge-accent", Number(tool.rating || 0).toFixed(1) + "/5"));
      card.appendChild(titleRow);
      card.appendChild(el("p", "tool-desc", tool.description));
      const covRow = R.buildCoverageRow(tool.agent_coverage);
      if (covRow) {
        card.appendChild(covRow);
      }
      if (tool.source_url) {
        card.appendChild(R.buildExternalLink(tool.source_url));
      }
      if (tool.tutorial_steps && tool.tutorial_steps.length) {
        const details = el("details", "guide-details");
        details.appendChild(el("summary", "", "Tutorial rápido"));
        details.appendChild(R.buildTutorialBox(tool.tutorial_steps, "Pasos iniciales", tool.id));
        card.appendChild(details);
      }
      const btn = el("button", selected ? "btn btn-secondary btn-sm" : "btn btn-primary btn-sm", selected ? "Seleccionada" : "Añadir a la instalación");
      btn.type = "button";
      btn.addEventListener("click", () => {
        if (state.selectedTools.has(tool.id)) {
          state.selectedTools.delete(tool.id);
        } else {
          state.selectedTools.add(tool.id);
        }
        refreshLists();
      });
      card.appendChild(btn);
      grid.appendChild(card);
    }
  }

  function renderTools() {
    const grid = document.getElementById("tools-grid");
    grid.replaceChildren();
    const q = state.searchQuery.trim().toLowerCase();
    const filtered = state.data.tools.filter((t) => {
      if (state.activeModule === "pending") {
        const pend = (t.agent_coverage && t.agent_coverage.pending_in) || [];
        if (!pend.length) {
          return false;
        }
      } else if (state.activeModule !== "all" && t.module !== state.activeModule) {
        return false;
      }
      if (!q) {
        return true;
      }
      return [t.id, t.name, t.description, t.module].concat(t.tags || []).join(" ").toLowerCase().includes(q);
    });
    if (!filtered.length) {
      grid.appendChild(el("p", "hint", "No hay herramientas que coincidan con el filtro actual."));
      return;
    }
    for (const tool of filtered) {
      grid.appendChild(
        R.buildToolCard(tool, state.selectedTools.has(tool.id), (id, checked, card) => {
          if (checked) {
            state.selectedTools.add(id);
          } else {
            state.selectedTools.delete(id);
          }
          state.activeProfile = null;
          renderProfiles();
          renderYdalgoShowcase();
          card.classList.toggle("selected", checked);
          updateSelectionUi();
        })
      );
    }
  }

  function renderAgents() {
    const list = document.getElementById("agents-list");
    list.replaceChildren();
    for (const agent of state.data.agents) {
      const row = el("label", "toggle-row");
      const check = document.createElement("input");
      check.type = "checkbox";
      check.checked = state.selectedAgents.has(agent.id);
      check.addEventListener("change", () => {
        if (check.checked) {
          state.selectedAgents.add(agent.id);
        } else {
          state.selectedAgents.delete(agent.id);
        }
      });
      row.appendChild(check);
      row.appendChild(el("span", "", agent.name + (agent.installed && agent.id !== "generic" ? " (detectado)" : "")));
      list.appendChild(row);
    }
  }

  function refreshLists() {
    renderProfiles();
    renderYdalgoShowcase();
    renderTools();
    updateSelectionUi();
  }

  function collectPayload() {
    return {
      tool_ids: Array.from(state.selectedTools),
      agent_ids: Array.from(state.selectedAgents),
      scope: document.getElementById("scope-select").value,
      target: document.getElementById("target-input").value.trim(),
      allow_network_tools: document.getElementById("consent-checkbox").checked,
      install_binaries: document.getElementById("install-binaries-toggle").checked,
    };
  }

  async function runSync() {
    const badge = document.getElementById("sync-badge");
    const summary = document.getElementById("sync-summary");
    badge.className = "badge badge-neutral";
    badge.textContent = "Verificando…";
    try {
      const p = collectPayload();
      const data = await apiPost("/api/sync", { scope: p.scope, target: p.target, check_remote: true });
      const mism = data.summary.hash_mismatches || 0;
      badge.className = mism > 0 ? "badge badge-error" : data.remote_status === "updates_available" ? "badge badge-warn" : "badge badge-ok";
      badge.textContent = mism > 0 ? "Hash alterado (" + mism + ")" : data.remote_status === "offline" ? "Offline (hashes OK)" : "Catálogo al día";
      summary.textContent = "Estado remoto: " + data.remote_status + " | Verificados: " + data.summary.checked_files + " | Hashes divergentes: " + mism;
      R.renderSources(data.trusted_sources || []);
    } catch (err) {
      badge.className = "badge badge-warn";
      badge.textContent = "Sync sin conexión";
      summary.textContent = "No se pudo sincronizar ahora: " + err.message;
    }
  }

  async function loadState(preserveSelection) {
    setBusy(true);
    showError("");
    try {
      const data = await apiGet("/api/state");
      state.data = data;
      const targetInput = document.getElementById("target-input");
      if (!targetInput.value) {
        targetInput.value = data.default_target;
      }
      if (!preserveSelection) {
        const det = data.agents.filter((a) => a.installed && a.id !== "generic").map((a) => a.id);
        state.selectedAgents = new Set(det.length ? det : ["generic"]);
        const starter = data.profiles.find((p) => p.id === "starter");
        if (starter) {
          state.activeProfile = starter.id;
          state.selectedTools = new Set(starter.tools);
        }
      }
      R.updateAuditBadge(data.audit);
      R.renderEnvironment(data);
      renderModuleTabs();
      renderAgents();
      R.renderSources(data.trusted_sources || []);
      refreshLists();
    } catch (err) {
      showError(err.message);
    } finally {
      setBusy(false);
    }
  }

  document.getElementById("theme-toggle").addEventListener("click", () => {
    const root = document.documentElement;
    root.setAttribute("data-theme", root.getAttribute("data-theme") === "dark" ? "light" : "dark");
  });
  document.getElementById("tool-search").addEventListener("input", (e) => {
    state.searchQuery = e.target.value || "";
    renderTools();
  });
  document.getElementById("refresh-btn").addEventListener("click", () => loadState(true));
  document.getElementById("sync-btn").addEventListener("click", () => runSync());
  document.getElementById("check-updates-btn").addEventListener("click", async () => {
    const out = document.getElementById("updates-body");
    out.textContent = "Comprobando repositorio git y versiones instaladas…";
    try {
      const p = collectPayload();
      const data = await apiPost("/api/updates/check", { scope: p.scope, target: p.target, fetch: true });
      const pending = (data.tools && data.tools.outdated_ids) || [];
      out.textContent =
        "iua: " + data.self.detail +
        " | Herramientas/skills por actualizar: " + pending.length +
        (pending.length ? " (" + pending.join(", ") + ")" : "");
    } catch (err) {
      out.textContent = "No se pudo comprobar actualizaciones: " + err.message;
    }
  });
  document.getElementById("self-update-btn").addEventListener("click", async () => {
    const out = document.getElementById("updates-body");
    out.textContent = "Actualizando iua (git pull --ff-only)…";
    try {
      const data = await apiPost("/api/updates/self", {});
      out.textContent = data.detail;
    } catch (err) {
      out.textContent = "Error al autoactualizar iua: " + err.message;
    }
  });
  document.getElementById("update-all-btn").addEventListener("click", async () => {
    const out = document.getElementById("updates-body");
    setBusy(true);
    out.textContent = "Ejecutando actualización desatendida…";
    try {
      const data = await apiPost("/api/updates/all", collectPayload());
      out.textContent = data.detail;
      if (data.audit) {
        R.updateAuditBadge(data.audit);
      }
      await loadState(true);
    } catch (err) {
      out.textContent = "Error en actualización desatendida: " + err.message;
    } finally {
      setBusy(false);
    }
  });
  document.getElementById("preview-btn").addEventListener("click", async () => {
    showError("");
    setBusy(true);
    try {
      R.renderPlanResult(await apiPost("/api/plan", collectPayload()));
    } catch (err) {
      showError(err.message);
    } finally {
      setBusy(false);
    }
  });
  document.getElementById("install-btn").addEventListener("click", async () => {
    showError("");
    if (!state.selectedTools.size) {
      showError("Selecciona al menos una herramienta para instalar.");
      return;
    }
    setBusy(true);
    try {
      R.renderInstallResult(await apiPost("/api/install", collectPayload()));
      await loadState(true);
    } catch (err) {
      showError(err.message);
    } finally {
      setBusy(false);
    }
  });
  document.getElementById("audit-btn").addEventListener("click", async () => {
    showError("");
    setBusy(true);
    try {
      const p = collectPayload();
      const data = await apiPost("/api/audit", { scope: p.scope, target: p.target, check_binaries: true });
      R.updateAuditBadge(data.audit);
      showResults("Auditoría verificable", data.audit.status, (body) => {
        body.appendChild(el("p", "", "Evidencias: " + data.audit.summary.evidence_total + " (ok: " + data.audit.summary.ok + ", fallidas: " + data.audit.summary.fail + ")"));
      });
    } catch (err) {
      showError(err.message);
    } finally {
      setBusy(false);
    }
  });
  document.getElementById("uninstall-btn").addEventListener("click", async () => {
    showError("");
    if (!window.confirm("¿Desinstalar las herramientas gestionadas por iua?")) {
      return;
    }
    setBusy(true);
    try {
      const p = collectPayload();
      const data = await apiPost("/api/uninstall", { scope: p.scope, target: p.target, tool_ids: p.tool_ids });
      showResults("Desinstalación limpia", "ok", (body) => {
        body.appendChild(el("p", "", "Eliminadas: " + data.removed.length + " | Preservadas: " + data.skipped.length));
      });
      await loadState(true);
    } catch (err) {
      showError(err.message);
    } finally {
      setBusy(false);
    }
  });

  loadState(false).then(() => runSync());
})();
