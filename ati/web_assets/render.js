"use strict";

window.IuaRender = (function () {
  const { el, badgeClassForStatus, buildCopyRow, showResults } = window.IuaDom;

  function computeInstallSummary(tool) {
    const cov = tool.agent_coverage || {};
    const installedIn = cov.installed_in || [];
    const pendingIn = cov.pending_in || [];
    const totalDetected = installedIn.length + pendingIn.length;
    const hasSkill = installedIn.length > 0;
    const hasBinary = Boolean(tool.installed_binary);
    if (hasSkill && pendingIn.length === 0) {
      return { key: "installed", label: "Instalada", cls: "badge badge-ok", hasAny: true };
    }
    if (hasSkill && pendingIn.length > 0) {
      return {
        key: "partial",
        label: "Parcial (" + installedIn.length + "/" + totalDetected + ")",
        cls: "badge badge-warn",
        hasAny: true,
      };
    }
    if (hasBinary) {
      return {
        key: "partial",
        label: pendingIn.length ? "CLI listo · skill pendiente" : "CLI instalado",
        cls: "badge badge-warn",
        hasAny: true,
      };
    }
    return { key: "missing", label: "No instalada", cls: "badge badge-neutral", hasAny: false };
  }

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
        el("span", agent.installed ? "badge badge-ok" : "badge badge-neutral", agent.name)
      );
    }
    agentsCard.appendChild(agentsRow);
    const mgrCard = el("div", "env-card");
    mgrCard.appendChild(el("h3", "", "Gestores disponibles"));
    const mgrRow = el("div", "pill-row");
    for (const mgr of data.package_managers.length ? data.package_managers : ["ninguno"]) {
      mgrRow.appendChild(el("span", "badge badge-accent", mgr));
    }
    mgrCard.appendChild(mgrRow);
    container.appendChild(agentsCard);
    container.appendChild(mgrCard);
    if (data.coverage_summary) {
      const covCard = el("div", "env-card");
      covCard.appendChild(el("h3", "", "Resumen de tus instalaciones"));
      const covRow = el("div", "pill-row");
      covRow.appendChild(el("span", "badge badge-ok", "Completas: " + data.coverage_summary.all_installed));
      covRow.appendChild(el("span", "badge badge-warn", "Parciales: " + data.coverage_summary.partial));
      covRow.appendChild(el("span", "badge badge-neutral", "Sin instalar: " + data.coverage_summary.not_installed));
      covCard.appendChild(covRow);
      container.appendChild(covCard);
    }
  }

  function buildExternalLink(url) {
    const link = el("a", "tool-link", url);
    link.href = url;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    return link;
  }

  function buildCoverageLines(tool) {
    const cov = tool.agent_coverage || {};
    const installedIn = cov.installed_in || [];
    const pendingIn = cov.pending_in || [];
    const box = el("div", "coverage-box");
    if (installedIn.length) {
      box.appendChild(el("div", "coverage-line coverage-ok", "Instalada en: " + installedIn.join(", ")));
    }
    if (pendingIn.length) {
      box.appendChild(el("div", "coverage-line coverage-warn", "Falta en: " + pendingIn.join(", ")));
    }
    if (tool.installed_binary) {
      box.appendChild(el("div", "coverage-line coverage-ok", "CLI detectado: " + (tool.binary_version || "ok")));
    } else if (tool.kind === "cli" && tool.selected_manager) {
      box.appendChild(el("div", "coverage-line", "Instalable automáticamente con " + tool.selected_manager));
    }
    return box;
  }

  function buildTutorialBox(steps, titleText, toolId) {
    const box = el("div", "guide-step");
    box.appendChild(el("strong", "", titleText || "Pasos de configuración"));
    for (const step of steps) {
      box.appendChild(el("div", "result-meta", step.title + " — " + step.note));
      if (step.command) {
        box.appendChild(buildCopyRow(step.command, toolId));
      }
    }
    return box;
  }

  function buildConfigSection(tool, isInstalledOrPartial) {
    const steps = (tool.post_install_guide || []).concat(tool.tutorial_steps || []);
    const hasTips = tool.tips && tool.tips.length;
    const hasUsage = tool.usage_examples && tool.usage_examples.length;
    if (!steps.length && !hasTips && !hasUsage) {
      return null;
    }
    if (isInstalledOrPartial) {
      const panel = el("div", "config-open");
      panel.appendChild(el("div", "config-title", "Recursos de configuración (ya detectada)"));
      if (steps.length) {
        panel.appendChild(buildTutorialBox(steps.slice(0, 3), "Acciones rápidas", tool.id));
      }
      if (hasUsage) {
        const usage = el("div", "result-meta");
        usage.textContent = "Uso: " + tool.usage_examples[0];
        panel.appendChild(usage);
      }
      return panel;
    }
    const details = el("details", "guide-details");
    details.appendChild(el("summary", "", "Ver tutorial, requisitos y configuración"));
    if (steps.length) {
      details.appendChild(buildTutorialBox(steps, "Comandos de configuración", tool.id));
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
      usageBox.appendChild(el("strong", "", "Cómo usarla"));
      for (const ex of tool.usage_examples) {
        usageBox.appendChild(el("div", "result-meta", "• " + ex));
      }
      details.appendChild(usageBox);
    }
    return details;
  }

  function buildToolCard(tool, selected, onToggle) {
    const status = computeInstallSummary(tool);
    const card = el("article", "tool-card state-" + status.key + (selected ? " selected" : ""));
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
    titleRow.appendChild(el("span", status.cls, status.label));
    heading.appendChild(titleRow);

    const metaParts = [tool.module, "v" + tool.pinned_version];
    if (tool.rating && tool.rating > 0) {
      metaParts.push(Number(tool.rating).toFixed(1) + "/5");
    }
    if (tool.license) {
      metaParts.push(tool.license);
    }
    if (!tool.offline) {
      metaParts.push("usa red externa");
    }
    heading.appendChild(el("div", "tool-meta-line", metaParts.join(" · ")));

    top.appendChild(check);
    top.appendChild(heading);
    card.appendChild(top);
    card.appendChild(el("p", "tool-desc", tool.description));
    card.appendChild(buildCoverageLines(tool));

    if (tool.source_url) {
      card.appendChild(buildExternalLink(tool.source_url));
    }
    if (tool.privacy_warning) {
      card.appendChild(el("div", "tool-warning", tool.privacy_warning));
    }
    const configSection = buildConfigSection(tool, status.hasAny);
    if (configSection) {
      card.appendChild(configSection);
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
        card.appendChild(buildExternalLink(src.url));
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
      for (const [toolId, steps] of Object.entries(data.post_install_guides || {})) {
        if (!steps || !steps.length) {
          continue;
        }
        const card = el("div", "result-item");
        card.appendChild(el("strong", "", toolId));
        card.appendChild(buildTutorialBox(steps, "Configuración posterior", toolId));
        body.appendChild(card);
      }
    });
  }

  return {
    computeInstallSummary,
    updateAuditBadge,
    renderEnvironment,
    buildToolCard,
    buildCoverageLines,
    buildConfigSection,
    buildExternalLink,
    buildTutorialBox,
    renderSources,
    renderPlanResult,
    renderInstallResult,
  };
})();
