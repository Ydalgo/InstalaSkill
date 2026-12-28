"use strict";

window.IuaRender = (function () {
  const { el, badgeClassForStatus, buildCopyRow, showResults } = window.IuaDom;

  function updateAuditBadge(audit) {
    const badge = document.getElementById("audit-badge");
    const status = audit ? audit.status : "unverified";
    badge.className = badgeClassForStatus(status);
    badge.textContent = "Auditoría: " + status;
  }

  function renderEnvironment(data) {
    const container = document.getElementById("env-summary");
    container.replaceChildren();
    const agentsCard = el("div", "env-card");
    agentsCard.appendChild(el("h3", "", "Agentes detectados"));
    const agentsRow = el("div", "pill-row");
    for (const agent of data.agents) {
      if (agent.id === "generic") {
        continue;
      }
      agentsRow.appendChild(
        el(
          "span",
          agent.installed ? "badge badge-ok" : "badge badge-neutral",
          agent.name + (agent.installed ? " (detectado)" : "")
        )
      );
    }
    agentsCard.appendChild(agentsRow);
    const mgrCard = el("div", "env-card");
    mgrCard.appendChild(el("h3", "", "Gestores de paquetes disponibles"));
    const mgrRow = el("div", "pill-row");
    if (data.package_managers.length === 0) {
      mgrRow.appendChild(el("span", "badge badge-warn", "Ninguno detectado"));
    } else {
      for (const mgr of data.package_managers) {
        mgrRow.appendChild(el("span", "badge badge-accent", mgr));
      }
    }
    mgrCard.appendChild(mgrRow);
    container.appendChild(agentsCard);
    container.appendChild(mgrCard);
    if (data.coverage_summary) {
      const covCard = el("div", "env-card");
      covCard.appendChild(el("h3", "", "Estado por agente"));
      const covRow = el("div", "pill-row");
      covRow.appendChild(el("span", "badge badge-ok", "Completas: " + data.coverage_summary.all_installed));
      covRow.appendChild(el("span", "badge badge-warn", "Parciales: " + data.coverage_summary.partial));
      covRow.appendChild(el("span", "badge badge-neutral", "Pendientes: " + data.coverage_summary.not_installed));
      covCard.appendChild(covRow);
      container.appendChild(covCard);
    }
  }

  function buildTutorialBox(steps, titleText, toolId) {
    const box = el("div", "guide-step");
    box.appendChild(el("strong", "", titleText || "Tutorial paso a paso"));
    for (const step of steps) {
      box.appendChild(el("div", "result-meta", step.title + " — " + step.note));
      if (step.command) {
        box.appendChild(buildCopyRow(step.command, toolId));
      }
    }
    return box;
  }

  function buildToolDetails(tool) {
    const hasAny =
      (tool.tips && tool.tips.length) ||
      (tool.usage_examples && tool.usage_examples.length) ||
      (tool.tutorial_steps && tool.tutorial_steps.length) ||
      (tool.post_install_guide && tool.post_install_guide.length);
    if (!hasAny) {
      return null;
    }
    const details = el("details", "guide-details");
    details.appendChild(el("summary", "", "Tutorial, consejos, cómo usarla y configuración posterior"));
    if (tool.tutorial_steps && tool.tutorial_steps.length) {
      details.appendChild(buildTutorialBox(tool.tutorial_steps, "Tutorial paso a paso", tool.id));
    }
    if (tool.tips && tool.tips.length) {
      const box = el("div", "guide-step");
      box.appendChild(el("strong", "", "Consejos"));
      for (const tip of tool.tips) {
        box.appendChild(el("div", "result-meta", "• " + tip));
      }
      details.appendChild(box);
    }
    if (tool.usage_examples && tool.usage_examples.length) {
      const box = el("div", "guide-step");
      box.appendChild(el("strong", "", "Cómo usarla una vez instalada"));
      for (const ex of tool.usage_examples) {
        box.appendChild(el("div", "result-meta", "• " + ex));
      }
      details.appendChild(box);
    }
    for (const step of tool.post_install_guide || []) {
      const box = el("div", "guide-step");
      box.appendChild(el("strong", "", step.title));
      box.appendChild(el("div", "result-meta", step.note));
      if (step.command) {
        box.appendChild(buildCopyRow(step.command, tool.id));
      }
      details.appendChild(box);
    }
    return details;
  }

  function buildToolBadges(tool) {
    const badges = el("div", "pill-row");
    badges.appendChild(el("span", "badge badge-neutral", tool.module));
    if (tool.rating && tool.rating > 0) {
      badges.appendChild(el("span", "badge badge-accent", Number(tool.rating).toFixed(1) + "/5"));
    }
    if (tool.license) {
      badges.appendChild(el("span", "badge badge-neutral", tool.license));
    }
    if (tool.origin_format && tool.origin_format !== "universal" && tool.origin_format !== "cli") {
      badges.appendChild(el("span", "badge badge-accent", "Origen: " + tool.origin_format + " (auto-adaptable)"));
    }
    if (tool.installed_binary) {
      badges.appendChild(el("span", "badge badge-ok", "CLI: " + (tool.binary_version || "ok")));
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
    return badges;
  }

  function buildCoverageRow(coverage) {
    if (!coverage) {
      return null;
    }
    const row = el("div", "pill-row");
    for (const aid of coverage.installed_in || []) {
      const cell = (coverage.by_agent || {})[aid] || {};
      const scopeLabel = cell.scope === "both" ? "proy+global" : cell.scope || "";
      row.appendChild(el("span", "badge badge-ok", "OK " + aid + (scopeLabel ? " (" + scopeLabel + ")" : "")));
    }
    for (const aid of coverage.pending_in || []) {
      row.appendChild(el("span", "badge badge-warn", "Pendiente: " + aid));
    }
    return row.childNodes.length ? row : null;
  }

  function buildExternalLink(url) {
    const link = el("a", "tool-link", url);
    link.href = url;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    return link;
  }

  function buildToolCard(tool, selected, onToggle) {
    const card = el("article", "tool-card" + (selected ? " selected" : ""));
    const top = el("div", "tool-top");
    const check = document.createElement("input");
    check.type = "checkbox";
    check.className = "tool-check";
    check.checked = selected;
    check.id = "tool-chk-" + tool.id;
    check.addEventListener("change", () => onToggle(tool.id, check.checked, card));
    const heading = el("div", "tool-heading");
    const titleRow = el("div", "tool-title-row");
    const label = el("label", "tool-name", tool.name);
    label.htmlFor = check.id;
    titleRow.appendChild(label);
    titleRow.appendChild(el("span", "tool-version", "v" + tool.pinned_version));
    heading.appendChild(titleRow);
    heading.appendChild(buildToolBadges(tool));
    top.appendChild(check);
    top.appendChild(heading);
    card.appendChild(top);
    card.appendChild(el("p", "tool-desc", tool.description));
    const covRow = buildCoverageRow(tool.agent_coverage);
    if (covRow) {
      card.appendChild(covRow);
    }
    if (tool.license_note) {
      card.appendChild(el("div", "result-meta", "Licencia (" + tool.license + "): " + tool.license_note));
    }
    if (tool.external_deps && tool.external_deps.length) {
      card.appendChild(el("div", "result-meta", "Dependencias externas: " + tool.external_deps.join(", ")));
    }
    if (tool.source_url) {
      card.appendChild(buildExternalLink(tool.source_url));
    }
    if (tool.privacy_warning) {
      card.appendChild(el("div", "tool-warning", tool.privacy_warning));
    }
    if (tool.maintenance_note) {
      card.appendChild(el("div", "tool-note", tool.maintenance_note));
    }
    const details = buildToolDetails(tool);
    if (details) {
      card.appendChild(details);
    }
    return card;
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

  function renderPlanResult(data) {
    const plan = data.plan;
    const writable = plan.actions.filter(
      (a) => a.action_type === "write_canonical" || a.action_type === "write_adapter"
    );
    showResults("Vista previa (simulación sin cambios)", "dry_run", (body) => {
      body.appendChild(el("p", "", "Se escribirían " + writable.length + " archivo(s) en " + plan.scope + "."));
      if (plan.blocked_tools.length) {
        body.appendChild(el("div", "tool-warning", "Bloqueadas por privacidad: " + plan.blocked_tools.join(", ")));
      }
      const list = el("div", "result-list");
      for (const item of data.binary_previews || []) {
        const row = el("div", "result-item");
        row.appendChild(el("strong", "", item.tool_id + " — "));
        row.appendChild(el("span", badgeClassForStatus(item.status), item.status));
        row.appendChild(el("div", "result-meta", item.detail));
        list.appendChild(row);
      }
      body.appendChild(list);
    });
  }

  function renderInstallResult(data) {
    updateAuditBadge(data.audit);
    showResults("Instalación finalizada y verificada", data.audit.status, (body) => {
      body.appendChild(
        el("p", "", "Skills: " + data.apply.written.length + " | Backups: " + data.apply.backups.length + " | Auditoría: " + data.audit.status)
      );
      body.appendChild(el("div", "result-meta", "Informe JSON: " + data.report_json));
      body.appendChild(el("div", "result-meta", "Informe Markdown: " + data.report_md));
      const bList = el("div", "result-list");
      for (const res of data.binary_results || []) {
        const row = el("div", "result-item");
        row.appendChild(el("strong", "", res.tool_id + " — "));
        row.appendChild(el("span", badgeClassForStatus(res.status), res.status));
        row.appendChild(el("div", "result-meta", res.detail));
        if (res.stderr_tail) {
          row.appendChild(el("div", "result-meta", "stderr: " + res.stderr_tail));
        }
        bList.appendChild(row);
      }
      body.appendChild(bList);
      for (const [toolId, steps] of Object.entries(data.post_install_guides || {})) {
        if (!steps || !steps.length) {
          continue;
        }
        const card = el("div", "result-item");
        card.appendChild(el("strong", "", toolId));
        for (const step of steps) {
          card.appendChild(el("div", "result-meta", step.title + " — " + step.note));
          if (step.command) {
            card.appendChild(buildCopyRow(step.command, toolId));
          }
        }
        body.appendChild(card);
      }
    });
  }

  return {
    updateAuditBadge,
    renderEnvironment,
    buildToolCard,
    buildCoverageRow,
    buildExternalLink,
    buildTutorialBox,
    renderSources,
    renderPlanResult,
    renderInstallResult,
  };
})();
