"use strict";

window.IuaDom = (function () {
  const tokenMeta = document.querySelector('meta[name="ati-token"]');
  const sessionToken = tokenMeta ? tokenMeta.getAttribute("content") || "" : "";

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

  function buildCopyRow(commandText, toolId) {
    const row = el("div", "cmd-row");
    row.appendChild(el("code", "", commandText));
    const runBtn = el("button", "btn btn-secondary btn-sm", "Ejecutar");
    runBtn.type = "button";
    runBtn.addEventListener("click", async () => {
      if (!toolId) {
        showError("No se pudo identificar la herramienta para ejecutar el comando.");
        return;
      }
      const targetEl = document.getElementById("target-input");
      const scopeEl = document.getElementById("scope-select");
      const payload = {
        tool_id: toolId,
        command: commandText,
        target: targetEl ? targetEl.value.trim() : "",
        scope: scopeEl ? scopeEl.value : "project",
        elevated: false,
      };
      runBtn.disabled = true;
      runBtn.textContent = "Abriendo…";
      try {
        let data = await apiPost("/api/run-step", payload);
        if (data.status === "needs_elevation") {
          const ok = window.confirm(data.detail + "\n\nComando: " + commandText);
          if (!ok) {
            runBtn.textContent = "Ejecutar";
            return;
          }
          payload.elevated = true;
          data = await apiPost("/api/run-step", payload);
        }
        if (data.status === "launched") {
          runBtn.textContent = "Abierta";
          showError("");
        } else {
          runBtn.textContent = "Ejecutar";
          showError(data.detail || "No se pudo ejecutar el comando.");
        }
        window.setTimeout(() => {
          runBtn.textContent = "Ejecutar";
        }, 1800);
      } catch (err) {
        runBtn.textContent = "Ejecutar";
        showError(err.message);
      } finally {
        runBtn.disabled = false;
      }
    });
    row.appendChild(runBtn);
    return row;
  }

  async function apiGet(url) {
    const res = await fetch(url, { method: "GET" });
    const data = await res.json();
    if (!res.ok) {
      throw new Error(data.error || "Error al consultar el servidor local iua.");
    }
    return data;
  }

  async function apiPost(url, payload) {
    const res = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-ATI-Token": sessionToken },
      body: JSON.stringify(payload),
    });
    const data = await res.json();
    if (!res.ok) {
      throw new Error(data.error || "La operación falló en el servidor local iua.");
    }
    return data;
  }

  function showResults(title, status, builder) {
    const panel = document.getElementById("results-panel");
    const badge = document.getElementById("result-status-badge");
    const body = document.getElementById("results-body");
    document.getElementById("results-heading").textContent = title;
    badge.className = badgeClassForStatus(status);
    badge.textContent = status;
    body.replaceChildren();
    builder(body);
    panel.classList.remove("hidden");
    panel.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }

  return { el, showError, setBusy, badgeClassForStatus, buildCopyRow, apiGet, apiPost, showResults };
})();
