"use strict";

(function () {
  const tokenMeta = document.querySelector('meta[name="ati-token"]');
  const sessionToken = tokenMeta ? tokenMeta.getAttribute("content") || "" : "";

  const state = {
    data: null,
    selectedTools: new Set(),
    selectedAgents: new Set(),
    activeModule: "all",
    activeProfile: null,
    searchQuery: "",
    busy: false,
  };

  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) {
      node.className = className;
    }
    if (text !== undefined && text !== null) {
      node.textContent = String(text);
    }
    return node;
  }

  function showError(message) {
    const box = document.getElementById("action-error");
    if (!message) {
      box.classList.add("hidden");
      box.textContent = "";
      return;
    }
    box.textContent = message;
    box.classList.remove("hidden");
  }

  function setBusy(isBusy) {
    state.busy = isBusy;
    const ids = ["preview-btn", "install-btn", "audit-btn", "uninstall-btn", "refresh-btn"];
    for (const id of ids) {
      const btn = document.getElementById(id);
      if (btn) {
        btn.disabled = isBusy;
      }
    }
  }

  function badgeClassForStatus(status) {
    if (status === "passed" || status === "installed" || status === "already_installed") {
      return "badge badge-ok";
    }
    if (status === "failed") {
      return "badge badge-error";
    }
    if (status === "unavailable_manager" || status === "warning" || status === "dry_run") {
      return "badge badge-warn";
    }
    return "badge badge-neutral";
  }

  async function apiGet(url) {
    const res = await fetch(url, { method: "GET" });
    const data = await res.json();
    if (!res.ok) {
      throw new Error(data.error || "Error al consultar el servidor local ATI.");
    }
    return data;
  }

  async function apiPost(url, payload) {
    const res = await fetch(url, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-ATI-Token": sessionToken,
      },
      body: JSON.stringify(payload),
    });
    const data = await res.json();
    if (!res.ok) {
      throw new Error(data.error || "La operación falló en el servidor local ATI.");
    }
    return data;
  }

  function updateAuditBadge(audit) {
    const badge = document.getElementById("audit-badge");
    const status = audit ? audit.status : "unverified";
    badge.className = badgeClassForStatus(status);
    badge.textContent = "Auditoría: " + status;
  }

  function renderEnvironment() {
    const container = document.getElementById("env-summary");
    container.replaceChildren();

    const agentsCard = el("div", "env-card");
    agentsCard.appendChild(el("h3", "", "Agentes detectados"));
    const agentsRow = el("div", "pill-row");
    for (const agent of state.data.agents) {
      if (agent.id === "generic") {
        continue;
      }
      const cls = agent.installed ? "badge badge-ok" : "badge badge-neutral";
      const label = agent.name + (agent.installed ? " ✓" : "");
      agentsRow.appendChild(el("span", cls, label));
    }
    agentsCard.appendChild(agentsRow);

    const mgrCard = el("div", "env-card");
    mgrCard.appendChild(el("h3", "", "Gestores de paquetes disponibles"));
    const mgrRow = el("div", "pill-row");
    if (state.data.package_managers.length === 0) {
      mgrRow.appendChild(el("span", "badge badge-warn", "Ninguno detectado"));
    } else {
      for (const mgr of state.data.package_managers) {
        mgrRow.appendChild(el("span", "badge badge-accent", mgr));
      }
    }
    mgrCard.appendChild(mgrRow);

    container.appendChild(agentsCard);
    container.appendChild(mgrCard);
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
        renderProfiles();
        renderTools();
        updateSelectionUi();
      });
      grid.appendChild(btn);
    }
  }

  function renderModuleTabs() {
    const tabs = document.getElementById("module-tabs");
    tabs.replaceChildren();
    const modules = ["all"].concat(state.data.modules);
    for (const mod of modules) {
      const label = mod === "all" ? "Todos" : mod;
      const btn = el("button", "tab" + (state.activeModule === mod ? " active" : ""), label);
      btn.type = "button";
      btn.setAttribute("role", "tab");
      btn.setAttribute("aria-selected", state.activeModule === mod ? "true" : "false");
      btn.addEventListener("click", () => {
        state.activeModule = mod;
        renderModuleTabs();
        renderTools();
      });
      tabs.appendChild(btn);
    }
  }

  function buildCopyRow(commandText) {
    const row = el("div", "cmd-row");
    row.appendChild(el("code", "", commandText));
    const copyBtn = el("button", "btn btn-ghost btn-sm", "Copiar");
    copyBtn.type = "button";
    copyBtn.addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText(commandText);
        copyBtn.textContent = "Copiado";
        window.setTimeout(() => {
          copyBtn.textContent = "Copiar";
        }, 1200);
      } catch (_err) {
        copyBtn.textContent = "Manual";
      }
    });
    row.appendChild(copyBtn);
    return row;
  }

  function renderTools() {
    const grid = document.getElementById("tools-grid");
    grid.replaceChildren();
    const q = state.searchQuery.trim().toLowerCase();

    const filtered = state.data.tools.filter((tool) => {
      if (state.activeModule !== "all" && tool.module !== state.activeModule) {
        return false;
      }
      if (!q) {
        return true;
      }
      const haystack = [tool.id, tool.name, tool.description, tool.module]
        .concat(tool.tags || [])
        .join(" ")
        .toLowerCase();
      return haystack.includes(q);
    });

    if (filtered.length === 0) {
      grid.appendChild(el("p", "hint", "No hay herramientas que coincidan con el filtro actual."));
      return;
    }

    for (const tool of filtered) {
      const selected = state.selectedTools.has(tool.id);
      const card = el("article", "tool-card" + (selected ? " selected" : ""));

      const top = el("div", "tool-top");
      const check = document.createElement("input");
      check.type = "checkbox";
      check.className = "tool-check";
      check.checked = selected;
      check.id = "tool-chk-" + tool.id;
      check.addEventListener("change", () => {
        if (check.checked) {
          state.selectedTools.add(tool.id);
        } else {
          state.selectedTools.delete(tool.id);
        }
        state.activeProfile = null;
        renderProfiles();
        card.classList.toggle("selected", check.checked);
        updateSelectionUi();
      });

      const heading = el("div", "tool-heading");
      const titleRow = el("div", "tool-title-row");
      const titleLabel = el("label", "tool-name", tool.name);
      titleLabel.htmlFor = check.id;
      titleRow.appendChild(titleLabel);
      titleRow.appendChild(el("span", "tool-version", "v" + tool.pinned_version));
      heading.appendChild(titleRow);

      const badges = el("div", "pill-row");
      badges.appendChild(el("span", "badge badge-neutral", tool.module));
      if (tool.rating && tool.rating > 0) {
        badges.appendChild(
          el("span", "badge badge-accent", "★ " + Number(tool.rating).toFixed(1) + "/5")
        );
      }
      if (tool.license) {
        badges.appendChild(el("span", "badge badge-neutral", tool.license));
      }
      if (tool.origin_format && tool.origin_format !== "universal" && tool.origin_format !== "cli") {
        badges.appendChild(el("span", "badge badge-accent", "Origen: " + tool.origin_format + " (auto-adaptable)"));
      }
      if (tool.installed_binary) {
        badges.appendChild(el("span", "badge badge-ok", "CLI detectado: " + (tool.binary_version || "ok")));
      } else if (tool.kind === "cli" && tool.selected_manager) {
        badges.appendChild(el("span", "badge badge-accent", "Auto con " + tool.selected_manager));
      } else if (tool.kind === "skill") {
        badges.appendChild(el("span", "badge badge-neutral", "Skill modular"));
      } else {
        badges.appendChild(el("span", "badge badge-warn", "Requiere gestor manual"));
      }
      if (!tool.offline) {
        badges.appendChild(el("span", "badge badge-warn", "Usa red externa"));
      }
      heading.appendChild(badges);

      top.appendChild(check);
      top.appendChild(heading);
      card.appendChild(top);

      card.appendChild(el("p", "tool-desc", tool.description));

      if (tool.license_note) {
        card.appendChild(el("div", "result-meta", "Licencia (" + tool.license + "): " + tool.license_note));
      }
      if (tool.external_deps && tool.external_deps.length > 0) {
        card.appendChild(
          el("div", "result-meta", "Dependencias externas: " + tool.external_deps.join(", "))
        );
      }
      if (tool.vibecoding_integration) {
        card.appendChild(
          el("div", "result-meta", "Integración vibecoding: " + tool.vibecoding_integration)
        );
      }

      if (tool.source_url) {
        const link = el("a", "tool-link", tool.source_url);
        link.href = tool.source_url;
        link.target = "_blank";
        link.rel = "noopener noreferrer";
        card.appendChild(link);
      }

      if (tool.privacy_warning) {
        card.appendChild(el("div", "tool-warning", tool.privacy_warning));
      }
      if (tool.maintenance_note) {
        card.appendChild(el("div", "tool-note", tool.maintenance_note));
      }

      const hasTips = tool.tips && tool.tips.length > 0;
      const hasUsage = tool.usage_examples && tool.usage_examples.length > 0;
      const hasTutorial = tool.tutorial_steps && tool.tutorial_steps.length > 0;
      const hasGuide = tool.post_install_guide && tool.post_install_guide.length > 0;
      if (hasTips || hasUsage || hasTutorial || hasGuide) {
        const details = el("details", "guide-details");
        details.appendChild(
          el("summary", "", "Tutorial, consejos, cómo usarla y configuración posterior")
        );
        if (hasTutorial) {
          const tutBox = el("div", "guide-step");
          tutBox.appendChild(el("strong", "", "Tutorial paso a paso"));
          for (const step of tool.tutorial_steps) {
            tutBox.appendChild(el("div", "result-meta", step.title + " — " + step.note));
            if (step.command) {
              tutBox.appendChild(buildCopyRow(step.command));
            }
          }
          details.appendChild(tutBox);
        }
        if (hasTips) {
          const tipBox = el("div", "guide-step");
          tipBox.appendChild(el("strong", "", "Consejos"));
          for (const tip of tool.tips) {
            tipBox.appendChild(el("div", "result-meta", "• " + tip));
          }
          details.appendChild(tipBox);
        }
        if (hasUsage) {
          const usageBox = el("div", "guide-step");
          usageBox.appendChild(el("strong", "", "Cómo usarla una vez instalada"));
          for (const ex of tool.usage_examples) {
            usageBox.appendChild(buildCopyRow(ex));
          }
          details.appendChild(usageBox);
        }
        if (hasGuide) {
          for (const step of tool.post_install_guide) {
            const stepBox = el("div", "guide-step");
            stepBox.appendChild(el("strong", "", step.title));
            stepBox.appendChild(el("div", "result-meta", step.note));
            if (step.command) {
              stepBox.appendChild(buildCopyRow(step.command));
            }
            details.appendChild(stepBox);
          }
        }
        card.appendChild(details);
      }

      grid.appendChild(card);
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
      const text = agent.name + (agent.installed && agent.id !== "generic" ? " (detectado)" : "");
      row.appendChild(check);
      row.appendChild(el("span", "", text));
      list.appendChild(row);
    }
  }

  function updateSelectionUi() {
    document.getElementById("selected-count").textContent =
      state.selectedTools.size + (state.selectedTools.size === 1 ? " seleccionada" : " seleccionadas");

    const consentTools = state.data.tools.filter(
      (t) => state.selectedTools.has(t.id) && t.requires_consent
    );
    const box = document.getElementById("consent-box");
    const text = document.getElementById("consent-text");
    if (consentTools.length > 0) {
      text.textContent = consentTools
        .map((t) => t.name + ": " + (t.privacy_warning || "Envía metadatos a un servicio externo."))
        .join(" | ");
      box.classList.remove("hidden");
    } else {
      box.classList.add("hidden");
      document.getElementById("consent-checkbox").checked = false;
    }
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

  function showResults(title, status, builder) {
    const panel = document.getElementById("results-panel");
    const heading = document.getElementById("results-heading");
    const badge = document.getElementById("result-status-badge");
    const body = document.getElementById("results-body");
    heading.textContent = title;
    badge.className = badgeClassForStatus(status);
    badge.textContent = status;
    body.replaceChildren();
    builder(body);
    panel.classList.remove("hidden");
    panel.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }

  function renderPlanResult(data) {
    const plan = data.plan;
    const writable = plan.actions.filter(
      (a) => a.action_type === "write_canonical" || a.action_type === "write_adapter"
    );
    showResults("Vista previa (simulación sin cambios)", "dry_run", (body) => {
      body.appendChild(
        el(
          "p",
          "",
          "Se escribirían " +
            writable.length +
            " archivo(s) de skill en " +
            plan.scope +
            " (" +
            plan.target_root +
            ")."
        )
      );
      if (plan.blocked_tools.length > 0) {
        body.appendChild(
          el("div", "tool-warning", "Bloqueadas por falta de consentimiento: " + plan.blocked_tools.join(", "))
        );
      }
      if (data.binary_previews && data.binary_previews.length > 0) {
        const list = el("div", "result-list");
        for (const item of data.binary_previews) {
          const row = el("div", "result-item");
          row.appendChild(el("strong", "", item.tool_id + " — "));
          row.appendChild(el("span", badgeClassForStatus(item.status), item.status));
          row.appendChild(el("div", "result-meta", item.detail));
          list.appendChild(row);
        }
        body.appendChild(list);
      }
    });
  }

  function renderInstallResult(data) {
    updateAuditBadge(data.audit);
    showResults("Instalación finalizada y verificada", data.audit.status, (body) => {
      body.appendChild(
        el(
          "p",
          "",
          "Skills configuradas: " +
            data.apply.written.length +
            " | Copias de seguridad: " +
            data.apply.backups.length +
            " | Auditoría: " +
            data.audit.status
        )
      );
      body.appendChild(el("div", "result-meta", "Informe JSON: " + data.report_json));
      body.appendChild(el("div", "result-meta", "Informe Markdown: " + data.report_md));

      if (data.binary_results && data.binary_results.length > 0) {
        body.appendChild(el("h3", "", "Estado de binarios CLI"));
        const list = el("div", "result-list");
        for (const res of data.binary_results) {
          const row = el("div", "result-item");
          row.appendChild(el("strong", "", res.tool_id + " — "));
          row.appendChild(el("span", badgeClassForStatus(res.status), res.status));
          row.appendChild(el("div", "result-meta", res.detail));
          if (res.stderr_tail) {
            row.appendChild(el("div", "result-meta", "stderr: " + res.stderr_tail));
          }
          list.appendChild(row);
        }
        body.appendChild(list);
      }

      const guideEntries = Object.entries(data.post_install_guides || {});
      if (guideEntries.length > 0) {
        body.appendChild(el("h3", "", "Siguientes pasos de configuración"));
        const gList = el("div", "result-list");
        for (const [toolId, steps] of guideEntries) {
          if (!steps || steps.length === 0) {
            continue;
          }
          const card = el("div", "result-item");
          card.appendChild(el("strong", "", toolId));
          for (const step of steps) {
            card.appendChild(el("div", "result-meta", step.title + " — " + step.note));
            if (step.command) {
              card.appendChild(buildCopyRow(step.command));
            }
          }
          gList.appendChild(card);
        }
        body.appendChild(gList);
      }
    });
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
        const detectedIds = data.agents
          .filter((a) => a.installed && a.id !== "generic")
          .map((a) => a.id);
        state.selectedAgents = new Set(detectedIds.length > 0 ? detectedIds : ["generic"]);
        const starter = data.profiles.find((p) => p.id === "starter");
        if (starter) {
          state.activeProfile = starter.id;
          state.selectedTools = new Set(starter.tools);
        }
      }
      updateAuditBadge(data.audit);
      renderEnvironment();
      renderYdalgoShowcase();
      renderProfiles();
      renderModuleTabs();
      renderTools();
      renderAgents();
      renderSources(data.trusted_sources || []);
      updateSelectionUi();
    } catch (err) {
      showError(err.message);
    } finally {
      setBusy(false);
    }
  }

  function renderYdalgoShowcase() {
    const grid = document.getElementById("ydalgo-showcase");
    if (!grid) {
      return;
    }
    grid.replaceChildren();
    const featured = (state.data.tools || []).filter((t) => t.featured);
    for (const tool of featured) {
      const selected = state.selectedTools.has(tool.id);
      const card = el("article", "tool-card" + (selected ? " selected" : ""));
      const titleRow = el("div", "tool-title-row");
      titleRow.appendChild(el("span", "tool-name", tool.name));
      titleRow.appendChild(el("span", "badge badge-accent", "★ " + Number(tool.rating || 0).toFixed(1)));
      titleRow.appendChild(el("span", "badge badge-neutral", tool.license || "Revisar repo"));
      card.appendChild(titleRow);
      card.appendChild(el("p", "tool-desc", tool.description));
      if (tool.source_url) {
        const link = el("a", "tool-link", tool.source_url);
        link.href = tool.source_url;
        link.target = "_blank";
        link.rel = "noopener noreferrer";
        card.appendChild(link);
      }
      if (tool.tutorial_steps && tool.tutorial_steps.length > 0) {
        const details = el("details", "guide-details");
        details.appendChild(el("summary", "", "Tutorial rápido"));
        for (const step of tool.tutorial_steps) {
          const stepBox = el("div", "guide-step");
          stepBox.appendChild(el("strong", "", step.title));
          stepBox.appendChild(el("div", "result-meta", step.note));
          if (step.command) {
            stepBox.appendChild(buildCopyRow(step.command));
          }
          details.appendChild(stepBox);
        }
        card.appendChild(details);
      }
      const toggleBtn = el(
        "button",
        selected ? "btn btn-secondary btn-sm" : "btn btn-primary btn-sm",
        selected ? "Seleccionada ✓" : "Añadir a la instalación"
      );
      toggleBtn.type = "button";
      toggleBtn.addEventListener("click", () => {
        if (state.selectedTools.has(tool.id)) {
          state.selectedTools.delete(tool.id);
        } else {
          state.selectedTools.add(tool.id);
        }
        renderYdalgoShowcase();
        renderTools();
        updateSelectionUi();
      });
      card.appendChild(toggleBtn);
      grid.appendChild(card);
    }
  }

  function renderSources(sources) {
    const grid = document.getElementById("sources-grid");
    if (!grid) {
      return;
    }
    grid.replaceChildren();
    for (const src of sources) {
      const card = el("div", "env-card");
      card.appendChild(el("h3", "", src.name + " (" + src.trust_level + ")"));
      card.appendChild(el("p", "profile-desc", src.focus || ""));
      if (src.url) {
        const link = el("a", "tool-link", src.url);
        link.href = src.url;
        link.target = "_blank";
        link.rel = "noopener noreferrer";
        card.appendChild(link);
      }
      grid.appendChild(card);
    }
  }

  async function runSync() {
    const badge = document.getElementById("sync-badge");
    const summary = document.getElementById("sync-summary");
    if (!badge || !summary) {
      return;
    }
    badge.className = "badge badge-neutral";
    badge.textContent = "Verificando…";
    try {
      const payload = collectPayload();
      const data = await apiPost("/api/sync", {
        scope: payload.scope,
        target: payload.target,
        check_remote: true,
      });
      const mismatches = data.summary.hash_mismatches || 0;
      if (mismatches > 0) {
        badge.className = "badge badge-error";
        badge.textContent = "Hash alterado (" + mismatches + ")";
      } else if (data.remote_status === "updates_available") {
        badge.className = "badge badge-warn";
        badge.textContent = "Actualizaciones disponibles";
      } else if (data.remote_status === "offline") {
        badge.className = "badge badge-neutral";
        badge.textContent = "Modo offline (hashes OK)";
      } else {
        badge.className = "badge badge-ok";
        badge.textContent = "Catálogo al día";
      }
      summary.textContent =
        "Estado remoto: " +
        data.remote_status +
        " | Archivos verificados: " +
        data.summary.checked_files +
        " | Hashes divergentes: " +
        mismatches +
        " | Nuevas skills remotas: " +
        data.summary.remote_new_tools;
      if (data.trusted_sources) {
        renderSources(data.trusted_sources);
      }
    } catch (err) {
      badge.className = "badge badge-warn";
      badge.textContent = "Sync sin conexión";
      summary.textContent = "No se pudo sincronizar ahora: " + err.message;
    }
  }

  const syncBtn = document.getElementById("sync-btn");
  if (syncBtn) {
    syncBtn.addEventListener("click", () => {
      runSync();
    });
  }

  document.getElementById("theme-toggle").addEventListener("click", () => {
    const root = document.documentElement;
    const current = root.getAttribute("data-theme");
    root.setAttribute("data-theme", current === "dark" ? "light" : "dark");
  });

  document.getElementById("tool-search").addEventListener("input", (event) => {
    state.searchQuery = event.target.value || "";
    renderTools();
  });

  document.getElementById("refresh-btn").addEventListener("click", () => {
    loadState(true);
  });

  document.getElementById("preview-btn").addEventListener("click", async () => {
    showError("");
    setBusy(true);
    try {
      const data = await apiPost("/api/plan", collectPayload());
      renderPlanResult(data);
    } catch (err) {
      showError(err.message);
    } finally {
      setBusy(false);
    }
  });

  document.getElementById("install-btn").addEventListener("click", async () => {
    showError("");
    if (state.selectedTools.size === 0) {
      showError("Selecciona al menos una herramienta para instalar.");
      return;
    }
    setBusy(true);
    try {
      const data = await apiPost("/api/install", collectPayload());
      renderInstallResult(data);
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
      const payload = collectPayload();
      const data = await apiPost("/api/audit", {
        scope: payload.scope,
        target: payload.target,
        check_binaries: true,
      });
      updateAuditBadge(data.audit);
      showResults("Auditoría verificable", data.audit.status, (body) => {
        body.appendChild(
          el(
            "p",
            "",
            "Evidencias: " +
              data.audit.summary.evidence_total +
              " (ok: " +
              data.audit.summary.ok +
              ", fallidas: " +
              data.audit.summary.fail +
              ")"
          )
        );
        body.appendChild(el("div", "result-meta", "Informe JSON: " + data.report_json));
        body.appendChild(el("div", "result-meta", "Informe Markdown: " + data.report_md));
      });
    } catch (err) {
      showError(err.message);
    } finally {
      setBusy(false);
    }
  });

  document.getElementById("uninstall-btn").addEventListener("click", async () => {
    showError("");
    if (!window.confirm("¿Desinstalar las herramientas gestionadas por ATI seleccionadas (o todas si no hay selección)?")) {
      return;
    }
    setBusy(true);
    try {
      const payload = collectPayload();
      const data = await apiPost("/api/uninstall", {
        scope: payload.scope,
        target: payload.target,
        tool_ids: payload.tool_ids,
      });
      showResults("Desinstalación limpia", "ok", (body) => {
        body.appendChild(el("p", "", "Eliminadas: " + data.removed.length + " | Preservadas por edición manual: " + data.skipped.length));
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
