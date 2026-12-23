(() => {
  /**
   * This module initializes the complete front-end workspace.
   *
   * It is organized into these areas:
   * - session and authentication
   * - navigation and theme
   * - API data loading and rendering
   * - tasks, blueprints, reports, and notifications
   */

  const THEME_KEY = "wf_theme_v3";

  let currentUser = null;
  let allEmployees = [];
  let allBlueprints = [];
  let allTasks = [];
  let allReports = [];
  let userNotifications = [];
  let unreadNotificationCount = 0;
  let workspacePollHandle = null;
  let workspaceDataLoaded = false;
  let lastRenderedTaskDate = "";
  let dashboardSummary = null;
  let myTasksFilter = "IN_PROGRESS";
  let overviewTasksFilter = "IN_PROGRESS";
  let tasksStepsFilter = "IN_PROGRESS";
  let activityMonitorFilter = "IN_PROGRESS";

  /**
   * Retrieves a DOM element by its stable HTML id.
   * @param {string} elementId
   * @returns {HTMLElement | null}
   */
  const getElementById = (elementId) => document.getElementById(elementId);

  document.addEventListener("click", (event) => {
    document.querySelectorAll(".bp-dep-dropdown[open]").forEach((dropdown) => {
      if (!dropdown.contains(event.target)) dropdown.open = false;
    });
  });

  document.addEventListener("click", (event) => {
    if (!(event.target instanceof Element)) return;

    const chart = event.target.closest(".chart-scroll-wrapper");
    if (!chart) return;

    const svg = chart.querySelector(".pert-svg");
    if (!svg || (event.target !== chart && event.target !== svg && event.target !== svg.firstElementChild)) {
      return;
    }

    const dialog = getElementById("pert-zoom-dialog");
    const content = getElementById("pert-zoom-content");
    const title = getElementById("pert-zoom-title");
    const enlargedSvg = svg.cloneNode(true);
    const originalWidth = Number(svg.getAttribute("width")) || svg.getBoundingClientRect().width;
    const originalHeight = Number(svg.getAttribute("height")) || svg.getBoundingClientRect().height;
    const scale = Math.min(
      (window.innerWidth * 0.92) / originalWidth,
      (window.innerHeight * 0.78) / originalHeight
    );
    enlargedSvg.style.width = `${originalWidth * scale}px`;
    enlargedSvg.style.height = `${originalHeight * scale}px`;
    content.replaceChildren(enlargedSvg);
    title.textContent =
      chart.closest(".task-card")?.querySelector(".card-title")?.textContent?.trim() ||
      "PERT diagram";
    if (!dialog.open) dialog.showModal();
  });

  function showPertStepDependencies(step) {
    const stepId = step.dataset.stepId || "Step";
    const stepName = step.dataset.stepName || "";
    const dependencies = JSON.parse(step.dataset.stepDependencies || "[]");
    const content = getElementById("pert-dependency-content");
    const dialog = getElementById("pert-dependency-dialog");
    const title = getElementById("pert-dependency-title");
    const view = document.createElement("div");
    view.className = "pert-dependency-view";

    const dependencyGroup = document.createElement("section");
    dependencyGroup.className = "pert-dependency-group";
    const heading = document.createElement("h3");
    heading.className = "pert-dependency-heading";
    heading.textContent = "Must be completed first";
    dependencyGroup.append(heading);

    if (dependencies.length) {
      const list = document.createElement("div");
      list.className = "pert-dependency-list";
      const chart = step.closest(".pert-svg");
      dependencies.forEach((dependency) => {
        const label = String(dependency);
        const dependencyId = label.split(": ", 1)[0];
        const dependencyNode = Array.from(
          chart.querySelectorAll(".pert-step-node")
        ).find((node) => node.dataset.stepId === dependencyId);
        const dependencyColor =
          dependencyNode?.querySelector("rect")?.getAttribute("stroke") || "";
        const card = document.createElement("div");
        card.className = "pert-dependency-card";
        if (dependencyColor) {
          card.style.setProperty("--pert-step-color", dependencyColor);
        }
        const swatch = document.createElement("span");
        swatch.className = "pert-dependency-swatch";
        const dependencyName = document.createElement("span");
        dependencyName.className = "pert-dependency-name";
        dependencyName.textContent = label;
        card.append(swatch, dependencyName);
        list.append(card);
      });
      dependencyGroup.append(list);
    } else {
      const emptyState = document.createElement("p");
      emptyState.className = "pert-dependency-empty";
      emptyState.textContent = "This step has no dependencies.";
      dependencyGroup.append(emptyState);
    }
    view.append(dependencyGroup);

    const arrow = document.createElement("div");
    arrow.className = "pert-dependency-arrow";
    arrow.setAttribute("aria-hidden", "true");
    arrow.textContent = "→";
    view.append(arrow);

    const currentStep = document.createElement("div");
    currentStep.className = "pert-dependency-group";
    const currentHeading = document.createElement("h3");
    currentHeading.className = "pert-dependency-heading";
    currentHeading.textContent = "Selected step";
    currentStep.append(currentHeading);

    const currentCard = document.createElement("div");
    currentCard.className = "pert-dependency-current";
    const currentSwatch = document.createElement("span");
    currentSwatch.className = "pert-dependency-swatch";
    const currentName = document.createElement("span");
    currentName.className = "pert-dependency-name";
    currentName.textContent = `${stepId}: ${stepName}`;
    const stepColor = step.querySelector("rect")?.getAttribute("stroke") || "";
    if (stepColor) currentCard.style.setProperty("--pert-step-color", stepColor);
    currentCard.append(currentSwatch, currentName);
    currentStep.append(currentCard);
    view.append(currentStep);

    content.replaceChildren(view);
    title.textContent = `Dependencies: ${stepId}: ${stepName}`;
    if (!dialog.open) dialog.showModal();
  }

  document.addEventListener("click", (event) => {
    if (!(event.target instanceof Element)) return;
    const step = event.target.closest(".pert-svg .pert-step-node");
    if (step) showPertStepDependencies(step);
  });

  document.addEventListener("keydown", (event) => {
    if (event.key !== "Enter" && event.key !== " ") return;
    if (!(event.target instanceof Element)) return;
    const step = event.target.closest(".pert-svg .pert-step-node");
    if (!step) return;
    event.preventDefault();
    showPertStepDependencies(step);
  });

  getElementById("pert-zoom-close-btn").addEventListener("click", () => getElementById("pert-zoom-dialog").close());
  getElementById("pert-zoom-done-btn").addEventListener("click", () => getElementById("pert-zoom-dialog").close());
  getElementById("pert-zoom-dialog").addEventListener("click", (event) => {
    if (event.target === getElementById("pert-zoom-dialog")) getElementById("pert-zoom-dialog").close();
  });
  getElementById("pert-dependency-close-btn").addEventListener("click", () => getElementById("pert-dependency-dialog").close());
  getElementById("pert-dependency-done-btn").addEventListener("click", () => getElementById("pert-dependency-dialog").close());
  getElementById("pert-dependency-dialog").addEventListener("click", (event) => {
    if (event.target === getElementById("pert-dependency-dialog")) getElementById("pert-dependency-dialog").close();
  });

  /**
   * Converts API errors, validation messages, and unknown values into readable text.
   * @param {*} value
   * @returns {string}
   */
  function extractErrorText(value) {
    if (value == null) return "";
    if (value instanceof Error) return value.message || "Unexpected error";
    if (typeof value === "string") return value;
    if (typeof value === "number" || typeof value === "boolean") return String(value);
    if (Array.isArray(value)) {
      return value.map(extractErrorText).filter(Boolean).join(" | ");
    }
    if (typeof value === "object") {
      if (typeof value.msg === "string") {
        const location = Array.isArray(value.loc) ? value.loc.slice(1).join(".") : "";
        return location ? `${location}: ${value.msg}` : value.msg;
      }
      if (value.detail !== undefined) return extractErrorText(value.detail);
      if (value.message !== undefined) return extractErrorText(value.message);
      try {
        return JSON.stringify(value);
      } catch {
        return "Unexpected error object";
      }
    }
    return String(value);
  }

  /**
   * Formats a response payload as a user-facing API error message.
   * @param {*} data
   * @param {number|string|null} fallbackStatus
   * @returns {string}
   */
  function formatApiError(data, fallbackStatus) {
    const extracted = extractErrorText(data);
    return extracted || `Request failed (${fallbackStatus || "error"})`;
  }

  /**
   * Displays a success or error notice in the application dialog.
   * @param {string} title
   * @param {*} message
   * @param {boolean} isError
   * @returns {void}
   */
  function showAlert(title, message, isError = false) {
    const safeMsg = extractErrorText(message) || "Unexpected error";

    getElementById("app-alert-title").textContent = extractErrorText(title) || "Notice";
    getElementById("app-alert-message").textContent = safeMsg;
    const icon = getElementById("app-alert-icon");
    icon.classList.toggle("success", !isError);
    icon.innerHTML = isError
      ? '<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="10"/><line x1="12" y1="8" x2="12" y2="12"/><line x1="12" y1="16" x2="12.01" y2="16"/></svg>'
      : '<svg viewBox="0 0 24 24"><polyline points="20 6 9 17 4 12"/></svg>';
    const alertModal = getElementById("app-alert-modal");
    if (typeof alertModal.showModal === "function") {
      if (!alertModal.open) alertModal.showModal();
    } else {
      alertModal.classList.add("open");
    }
  }

  /**
   * Shows a reusable confirmation dialog before deleting or removing an item.
   * @param {string} itemName
   * @param {string} details
   * @param {string} actionLabel
   * @returns {Promise<boolean>}
   */
  function confirmDelete(itemName, details = "This action cannot be undone.", actionLabel = "Delete") {
    const dialog = getElementById("delete-confirm-modal");
    getElementById("delete-confirm-title").textContent =
      `Are You Sure You Want To Delete ${itemName}?`;
    getElementById("delete-confirm-message").textContent = details;
    getElementById("confirm-delete-btn").textContent = actionLabel;

    return new Promise((resolve) => {
      dialog.addEventListener(
        "close",
        () => {
          const confirmed = dialog.returnValue === "delete";
          dialog.returnValue = "";
          resolve(confirmed);
        },
        { once: true }
      );
      dialog.showModal();
    });
  }

  getElementById("cancel-delete-btn").addEventListener("click", () => {
    getElementById("delete-confirm-modal").close("cancel");
  });

  getElementById("confirm-delete-btn").addEventListener("click", () => {
    getElementById("delete-confirm-modal").close("delete");
  });

  /**
   * Sends an API request and converts unsuccessful responses into errors.
   * @param {string} url
   * @param {RequestInit} options
   * @returns {Promise<*>}
   */
  async function apiFetch(url, options = {}) {
    const authHeaders = currentUser?.emp_id
      ? { "X-Employee-Id": String(currentUser.emp_id) }
      : {};
    const response = await fetch(url, {
      headers: { "Content-Type": "application/json", ...authHeaders, ...(options.headers || {}) },
      cache: "no-store",
      ...options,
    });
    if (response.status === 204) return null;
    const rawText = await response.text();
    let data = null;
    try {
      data = rawText ? JSON.parse(rawText) : null;
    } catch {
      data = { detail: rawText };
    }
    if (!response.ok) {
      const error = new Error(formatApiError(data, response.status));
      error.status = response.status;
      throw error;
    }
    return data;
  }

  /* ========================================================================
     AUTHENTICATION
     ======================================================================== */

  /**
   * Applies CEO-only controls and selects the default page for the signed-in role.
   * @returns {void}
   */
  function applyRoleVisibility() {
    const isCeo = Boolean(currentUser && (currentUser.create_task || currentUser.role === "CEO"));
    document.querySelectorAll("[data-ceo-only='true']").forEach((el) => {
      el.style.display = isCeo ? "" : "none";
    });
    getElementById("active-user-label").textContent = `${currentUser.name} (${currentUser.role})`;

    const defaultView = isCeo ? "view-overview" : "view-my-tasks";
    switchView(defaultView);
  }

  /**
   * Unlocks the application and starts workspace data synchronization.
   * @param {Object} user
   * @returns {Promise<void>}
   */
  async function enterWorkspace(user) {
    currentUser = user;
    getElementById("login-error-box").style.display = "none";
    getElementById("login-gate").classList.add("hidden");
    getElementById("app-shell").classList.remove("locked");
    applyRoleVisibility();
    await refreshAllData();
    if (workspacePollHandle !== null) clearInterval(workspacePollHandle);
    workspacePollHandle = window.setInterval(() => {
      if (!document.hidden) void refreshAllData();
    }, 10000);
  }

  /**
   * Clears workspace state and returns the interface to the login screen.
   * @returns {void}
   */
  function exitToLoginGate() {
    if (workspacePollHandle !== null) {
      clearInterval(workspacePollHandle);
      workspacePollHandle = null;
    }
    currentUser = null;
    workspaceDataLoaded = false;
    userNotifications = [];
    unreadNotificationCount = 0;
    renderNotifications();
    getElementById("signout-confirm-modal").classList.remove("open");
    getElementById("app-shell").classList.add("locked");
    getElementById("login-gate").classList.remove("hidden");
    getElementById("login-password").value = "";
    setLoginPasswordVisibility(false);
  }

  function setLoginPasswordVisibility(visible) {
    getElementById("login-password").type = visible ? "text" : "password";
    getElementById("login-password-toggle").setAttribute("aria-pressed", String(visible));
    getElementById("login-password-toggle").setAttribute("aria-label", visible ? "Hide password" : "Show password");
  }

  getElementById("login-password-toggle").addEventListener("click", () => {
    setLoginPasswordVisibility(getElementById("login-password").type === "password");
  });

  getElementById("login-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const email = getElementById("login-email").value.trim();
    const password = getElementById("login-password").value;
    const errBox = getElementById("login-error-box");
    const submitBtn = getElementById("login-submit-btn");

    errBox.style.display = "none";
    submitBtn.disabled = true;
    submitBtn.textContent = "SIGNING IN...";

    try {
      const user = await apiFetch("/auth/login", {
        method: "POST",
        body: JSON.stringify({ email, password }),
      });
      currentUser = user;
      await enterWorkspace(user);
    } catch (err) {
      errBox.textContent = extractErrorText(err?.message || err) || "Invalid email or password.";
      errBox.style.display = "block";
    } finally {
      submitBtn.disabled = false;
      submitBtn.textContent = "LOGIN";
    }
  });

  getElementById("login-forgot-btn").addEventListener("click", () => {
    showAlert("Password Reset", "Contact your system administrator or CEO to reset your PostgreSQL account password.");
  });

  getElementById("signout-btn").addEventListener("click", () => {
    getElementById("signout-confirm-modal").classList.add("open");
  });

  getElementById("cancel-signout-btn").addEventListener("click", () => {
    getElementById("signout-confirm-modal").classList.remove("open");
  });

  getElementById("confirm-signout-btn").addEventListener("click", () => {
    exitToLoginGate();
  });

  getElementById("close-app-alert-btn").addEventListener("click", () => {
    const alertModal = getElementById("app-alert-modal");
    if (typeof alertModal.close === "function") {
      alertModal.close();
    } else {
      alertModal.classList.remove("open");
    }
  });

  getElementById("app-alert-modal").addEventListener("close", () => {
    getElementById("app-alert-modal").returnValue = "";
  });

  getElementById("cancel-delete-task-btn").addEventListener("click", () => {
    getElementById("delete-task-confirm-modal").close("cancel");
  });

  getElementById("confirm-delete-task-btn").addEventListener("click", () => {
    getElementById("delete-task-confirm-modal").close("delete");
  });

  if (!("closedBy" in HTMLDialogElement.prototype)) {
    document.querySelectorAll('dialog[closedby="any"]').forEach((dialog) => {
      dialog.addEventListener("click", (event) => {
        if (event.target !== dialog) return;
        const rect = dialog.getBoundingClientRect();
        const isDialogContent =
          rect.top <= event.clientY &&
          event.clientY <= rect.top + rect.height &&
          rect.left <= event.clientX &&
          event.clientX <= rect.left + rect.width;
        if (!isDialogContent) dialog.close();
      });
    });
  }

  /* ========================================================================
     NAVIGATION & THEME
     ======================================================================== */
  /**
   * Show the selected page and update the active navigation breadcrumb.
   * @param {string} viewId
   * @returns {void}
   */
  function switchView(viewId) {
    document.querySelectorAll(".page-view").forEach((sec) => {
      sec.classList.toggle("active", sec.id === viewId);
    });
    document.querySelectorAll(".nav-btn").forEach((btn) => {
      const active = btn.dataset.view === viewId;
      btn.classList.toggle("active", active);
      if (active) {
        const label = btn.querySelector("span")?.textContent || "Workspace";
        getElementById("topbar-breadcrumb").textContent = label;
      }
    });
    if (viewId === "view-rag" && currentUser && (currentUser.create_task || currentUser.role === "CEO")) {
      void loadRagRecommendations();
    }
  }

  document.querySelectorAll(".nav-btn").forEach((btn) => {
    btn.addEventListener("click", () => switchView(btn.dataset.view));
  });

  function renderRagRecommendations(recommendations) {
    const list = getElementById("rag-recommendations-list");
    list.replaceChildren();
    if (!recommendations.length) {
      list.textContent = "No pending recommendations.";
      return;
    }

    recommendations.forEach((recommendation) => {
      const card = document.createElement("article");
      card.className = "rag-recommendation-card";

      const heading = document.createElement("h3");
      heading.textContent = `${recommendation.target_type === "blueprint" ? "Blueprint" : "Task"} #${recommendation.target_id}: ${recommendation.target_name}`;
      card.append(heading);

      const summary = document.createElement("p");
      summary.className = "rag-recommendation-summary";
      summary.textContent = recommendation.summary;
      card.append(summary);

      const changes = document.createElement("ul");
      changes.className = "rag-recommendation-changes";
      (recommendation.changes || []).forEach((change) => {
        const item = document.createElement("li");
        item.textContent = `${change.label}: ${change.before} → ${change.after}`;
        changes.append(item);
      });
      card.append(changes);

      const actions = document.createElement("div");
      actions.className = "rag-recommendation-actions";
      [
        { decision: "reject", label: "Reject", className: "btn-secondary" },
        { decision: "accept", label: "Accept & Apply", className: "btn-primary" },
      ].forEach(({ decision, label, className }) => {
        const button = document.createElement("button");
        button.type = "button";
        button.className = className;
        button.dataset.ragDecision = decision;
        button.dataset.recommendationId = String(recommendation.id);
        button.textContent = label;
        actions.append(button);
      });
      card.append(actions);
      list.append(card);
    });
  }

  async function loadRagRecommendations() {
    const list = getElementById("rag-recommendations-list");
    if (!currentUser || !(currentUser.create_task || currentUser.role === "CEO")) return;
    list.textContent = "Loading pending recommendations...";
    try {
      const result = await apiFetch("/rag/recommendations");
      renderRagRecommendations(Array.isArray(result.recommendations) ? result.recommendations : []);
    } catch (error) {
      list.textContent = `Could not load recommendations: ${error?.message || "Request failed."}`;
    }
  }

  getElementById("rag-recommendations-list").addEventListener("click", async (event) => {
    if (!(event.target instanceof Element)) return;
    const button = event.target.closest("button[data-rag-decision]");
    if (!button || button.disabled) return;
    if (!currentUser || !(currentUser.create_task || currentUser.role === "CEO")) {
      showAlert("Access Denied", "Only a CEO can decide on RAG recommendations.", true);
      return;
    }

    const card = button.closest(".rag-recommendation-card");
    card.querySelectorAll("button").forEach((item) => {
      item.disabled = true;
    });
    try {
      const decision = button.dataset.ragDecision;
      const recommendationId = button.dataset.recommendationId;
      await apiFetch(`/rag/recommendations/${encodeURIComponent(recommendationId)}/decision`, {
        method: "POST",
        body: JSON.stringify({ decision }),
      });
      showAlert(
        decision === "accept" ? "Recommendation Applied" : "Recommendation Rejected",
        decision === "accept"
          ? "The approved workflow changes have been applied."
          : "The recommendation was rejected."
      );
      await loadRagRecommendations();
      await refreshNotifications();
    } catch (error) {
      showAlert("RAG Decision Failed", error?.message || "The decision could not be saved.", true);
      await loadRagRecommendations();
    }
  });

  getElementById("rag-query-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const isCeo = Boolean(currentUser && (currentUser.create_task || currentUser.role === "CEO"));
    if (!isCeo) {
      showAlert("Access Denied", "The RAG Advisor is available to CEOs only.", true);
      return;
    }

    const question = getElementById("rag-question-input").value.trim();
    if (!question) {
      getElementById("rag-question-input").focus();
      return;
    }

    const submitButton = getElementById("rag-query-submit");
    const answerPanel = getElementById("rag-answer-panel");
    const answer = getElementById("rag-answer");
    const sources = getElementById("rag-sources");
    submitButton.disabled = true;
    submitButton.textContent = "Generating...";
    answerPanel.hidden = false;
    answer.textContent = "Reviewing recent reports and task statuses...";
    sources.textContent = "";
    sources.hidden = true;

    try {
      const result = await apiFetch("/rag/query", {
        method: "POST",
        body: JSON.stringify({ question }),
      });
      if (typeof result?.answer !== "string" || !result.answer.trim()) {
        throw new Error("The RAG service returned an empty answer.");
      }

      answer.textContent = result.answer;
      const reportIds = Array.isArray(result.sources?.reports) ? result.sources.reports : [];
      const taskIds = Array.isArray(result.sources?.tasks) ? result.sources.tasks : [];
      const blueprintIds = Array.isArray(result.sources?.blueprints) ? result.sources.blueprints : [];
      const sourceSummary = (label, ids) => {
        if (!ids.length) return "";
        const shownIds = ids.slice(0, 5).map((id) => `#${id}`).join(", ");
        const remainingCount = ids.length - Math.min(ids.length, 5);
        return `${label}: ${shownIds}${remainingCount ? ` (+${remainingCount} more)` : ""}`;
      };
      sources.textContent = [
        sourceSummary("Reports", reportIds),
        sourceSummary("Tasks", taskIds),
        sourceSummary("Blueprints", blueprintIds),
      ].filter(Boolean).join(" · ");
      sources.hidden = !sources.textContent;
      await loadRagRecommendations();
      await refreshNotifications();
    } catch (error) {
      answer.textContent = error?.message || "The RAG request failed.";
    } finally {
      submitButton.disabled = false;
      submitButton.textContent = "Ask RAG Advisor";
    }
  });

  document.querySelectorAll(".task-filter-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const filterScope = btn.closest("[data-filter-scope]")?.dataset.filterScope || "my-tasks";
      const selectedFilter = btn.dataset.taskFilter;
      if (filterScope === "overview") {
        overviewTasksFilter = selectedFilter;
        syncTaskFilterButtons("overview", overviewTasksFilter);
        renderOverview();
      } else if (filterScope === "tasks-steps") {
        tasksStepsFilter = selectedFilter;
        syncTaskFilterButtons("tasks-steps", tasksStepsFilter);
        renderTasksAndPert();
      } else if (filterScope === "activity") {
        activityMonitorFilter = selectedFilter;
        syncTaskFilterButtons("activity", activityMonitorFilter);
        renderActivityMonitor();
      } else {
        myTasksFilter = selectedFilter;
        renderMyTasks();
      }
    });
  });

  /**
   * Apply the selected color theme and persist the preference.
   * @param {boolean} dark
   * @returns {void}
   */
  function applyTheme(dark) {
    document.body.classList.toggle("dark-mode", dark);
    getElementById("theme-toggle-label").textContent = dark ? "Light Mode" : "Dark Mode";
    localStorage.setItem(THEME_KEY, dark ? "dark" : "light");
  }

  getElementById("theme-toggle-btn").addEventListener("click", () => {
    applyTheme(!document.body.classList.contains("dark-mode"));
  });

  /* ========================================================================
     DATA FETCHING & RENDERING
     ======================================================================== */
  /**
   * Reloads all workspace data and rerenders only sections whose data changed.
   * @returns {Promise<void>}
   */
  async function refreshAllData() {
    if (!currentUser) return;
    const requestingUserId = Number(currentUser.emp_id);
    const isCeo = Boolean(currentUser.create_task || currentUser.role === "CEO");
    const taskUrl = isCeo ? "/tasks" : `/tasks?emp_id=${currentUser.emp_id}`;
    const currentDate = localDateString();
    const taskDateChanged = currentDate !== lastRenderedTaskDate;

    try {
      const [employees, blueprints, tasks, ledger, summary] = await Promise.all([
        apiFetch("/employees"),
        apiFetch("/factory/blueprints"),
        apiFetch(taskUrl),
        apiFetch("/reports/ledger"),
        apiFetch("/dashboard/summary"),
      ]);
      if (!currentUser || Number(currentUser.emp_id) !== requestingUserId) return;
      lastRenderedTaskDate = currentDate;

      const nextEmployees = Array.isArray(employees)
        ? employees.map((employee) => ({
            ...employee,
            emp_id: Number(employee.emp_id ?? employee.EMP_ID),
            name: employee.name ?? employee.EMP_Name ?? "Employee",
            email: employee.email ?? employee.EMP_Email ?? "",
            role: employee.role ?? employee.Job_Title ?? "Employee",
            create_task: Boolean(employee.create_task),
          }))
        : [];
      const nextBlueprints = Array.isArray(blueprints) ? blueprints : [];
      const nextTasks = Array.isArray(tasks) ? tasks : [];
      const nextReports = Array.isArray(ledger) ? ledger : [];
      const nextSummary = summary || null;
      const firstLoad = !workspaceDataLoaded;
      const employeesChanged = firstLoad || JSON.stringify(nextEmployees) !== JSON.stringify(allEmployees);
      const blueprintsChanged = firstLoad || JSON.stringify(nextBlueprints) !== JSON.stringify(allBlueprints);
      const tasksChanged = firstLoad || JSON.stringify(nextTasks) !== JSON.stringify(allTasks);
      const reportsChanged = firstLoad || JSON.stringify(nextReports) !== JSON.stringify(allReports);
      const summaryChanged = firstLoad || JSON.stringify(nextSummary) !== JSON.stringify(dashboardSummary);

      allEmployees = nextEmployees;
      allBlueprints = nextBlueprints;
      allTasks = nextTasks;
      allReports = nextReports;
      dashboardSummary = nextSummary;
      workspaceDataLoaded = true;

      if (tasksChanged || summaryChanged) renderOverview();
      if (tasksChanged || taskDateChanged) {
        renderTasksAndPert();
        renderMyTasks();
        renderActivityMonitor();
        renderReportFormOptions();
      }
      if (blueprintsChanged) renderBlueprints();
      if (employeesChanged || tasksChanged) renderAssignments();
      if (reportsChanged || tasksChanged) renderReportLedger();
      void refreshNotifications();
    } catch (err) {
      console.error("Data sync error:", err);
    }
  }

  document.addEventListener("visibilitychange", () => {
    if (!document.hidden && currentUser) void refreshAllData();
  });

  /**
   * Render dashboard metrics, active tasks, and team workload.
   * @returns {void}
   */
  function renderOverview() {
    if (!dashboardSummary) return;
    getElementById("kpi-workflows").textContent = dashboardSummary.total_workflows ?? 0;
    getElementById("kpi-pert-nodes").textContent = `${dashboardSummary.total_pert_nodes ?? 0} PERT nodes`;
    getElementById("kpi-completed-steps").textContent = dashboardSummary.completed_steps ?? 0;
    getElementById("kpi-pending-steps").textContent = `${dashboardSummary.pending_steps ?? 0} pending`;
    getElementById("kpi-assigned-staff").textContent = dashboardSummary.assigned_employees_count ?? 0;
    getElementById("kpi-total-staff").textContent = `of ${dashboardSummary.total_employees ?? 0} employees`;
    getElementById("kpi-reports").textContent = dashboardSummary.total_reports ?? 0;
    getElementById("kpi-verified-reports").textContent = `${dashboardSummary.verified_reports ?? 0} verified sign-offs`;

    syncTaskFilterButtons("overview", overviewTasksFilter);
    const visibleTasks = filterTasksByStatus(allTasks, overviewTasksFilter);
    const tbody = getElementById("overview-tasks-tbody");
    tbody.innerHTML = visibleTasks.length
      ? visibleTasks
          .map(
            (task) => `
          <tr>
            <td><span class="mono-code">${task.task_id}</span></td>
            <td><strong>${escapeHtml(task.title)}</strong></td>
            <td><span class="step-progress-pill">${escapeHtml(task.stage)}</span></td>
            <td><span class="status-badge ${task.status === "COMPLETED" ? "completed" : "in-progress"}">${task.status}</span></td>
          </tr>`
          )
          .join("")
      : `<tr><td colspan="4" class="card-meta">${
          allTasks.length && overviewTasksFilter !== "ALL"
            ? overviewTasksFilter === "COMPLETED"
              ? "No completed workflows found."
              : "No in-progress workflows found."
            : "No active workflows found."
        }</td></tr>`;

    const teamBox = getElementById("overview-team-list");
    const teamLoad = dashboardSummary.team_load || [];
    teamBox.innerHTML = teamLoad
      .map(
        (m) => `
      <div class="overview-member-row">
        <div class="overview-member-info">
          <div class="member-avatar sm ${m.role === "CEO" ? "amber" : ""}">${getInitials(m.name)}</div>
          <div>
            <div class="member-name">${escapeHtml(m.name)}</div>
            <div class="member-role">${escapeHtml(m.role)}</div>
          </div>
        </div>
        <span class="step-progress-pill ${m.active_count > 0 ? "emerald" : ""}">${m.active_count} tasks</span>
      </div>`
      )
      .join("");
  }

  function buildPertSvg(pert) {
    return pert?.svg || "";
  }

  function formatDays(value) {
    const days = Number(value) || 0;
    return Number.isInteger(days) ? days : Number(days.toFixed(2));
  }

  /**
   * Format a step's planned-vs-actual duration for compact step lists.
   * @param {Object} step
   * @returns {string}
   */
  function formatStepDurationLabel(step) {
    const planned = Number(step?.duration_days);
    const actual = Number(step?.actual_duration_days);
    if (Number.isInteger(actual) && actual > 0 && actual !== planned) {
      return `${actual}d actual / ${planned}d planned`;
    }
    return `${Number.isInteger(planned) ? planned : 1}d`;
  }

  /**
   * Format a step's planned-vs-actual duration for detail panels.
   * @param {Object} step
   * @returns {string}
   */
  function formatStepDurationDetails(step) {
    const planned = Number(step?.duration_days);
    const actual = Number(step?.actual_duration_days);
    if (Number.isInteger(actual) && actual > 0 && actual !== planned) {
      return `${actual} days (planned ${planned})`;
    }
    return `${Number.isInteger(planned) ? planned : 1} days`;
  }

  function localDateString(date = new Date()) {
    const year = date.getFullYear();
    const month = String(date.getMonth() + 1).padStart(2, "0");
    const day = String(date.getDate()).padStart(2, "0");
    return `${year}-${month}-${day}`;
  }

  function formatTaskDate(dateString) {
    if (!dateString) return "";
    return new Date(`${dateString}T00:00:00`).toLocaleDateString("en-GB");
  }

  function isTaskOverdue(task) {
    return task.status !== "COMPLETED" && Boolean(task.end_date) && task.end_date < localDateString();
  }

  function taskDateRangeMarkup(task) {
    if (!task.start_date && !task.end_date) return "";
    const overdue = isTaskOverdue(task);
    return `
      <div class="task-date-range${overdue ? " overdue" : ""}">
        ${task.start_date ? `<span>Start: ${escapeHtml(formatTaskDate(task.start_date))}</span>` : ""}
        ${task.end_date ? `<span>Finish: ${escapeHtml(formatTaskDate(task.end_date))}${overdue ? " · Overdue" : ""}</span>` : ""}
      </div>`;
  }

  /**
   * Normalize a task status into a comparable token such as IN_PROGRESS.
   * @param {Object} task
   * @returns {string}
   */
  function getTaskStatus(task) {
    return String(task.status || "").trim().toUpperCase().replace(/[\s-]+/g, "_");
  }

  /**
   * Filter tasks using the shared Completed / In Progress / All filter.
   * @param {Object[]} tasks
   * @param {string} filter
   * @returns {Object[]}
   */
  function filterTasksByStatus(tasks, filter) {
    return tasks.filter((task) => {
      const status = getTaskStatus(task);
      if (filter === "COMPLETED") return status === "COMPLETED";
      if (filter === "IN_PROGRESS") return status === "IN_PROGRESS";
      return true;
    });
  }

  /**
   * Mark the active button inside one task filter group.
   * @param {string} filterScope
   * @param {string} activeFilter
   * @returns {void}
   */
  function syncTaskFilterButtons(filterScope, activeFilter) {
    document.querySelectorAll(`[data-filter-scope="${filterScope}"] .task-filter-btn`).forEach((btn) => {
      const active = btn.dataset.taskFilter === activeFilter;
      btn.classList.toggle("selected", active);
      btn.setAttribute("aria-pressed", String(active));
    });
  }

  /**
   * Renders workflow cards, PERT diagrams, and task edit/delete controls.
   * @returns {void}
   */
  function renderTasksAndPert() {
    const grid = getElementById("tasks-card-grid");
    syncTaskFilterButtons("tasks-steps", tasksStepsFilter);
    const visibleTasks = filterTasksByStatus(allTasks, tasksStepsFilter);
    if (!visibleTasks.length) {
      const emptyMessage = !allTasks.length
        ? "No workflows assigned or launched yet."
        : tasksStepsFilter === "COMPLETED"
          ? "No completed workflows found."
          : "No in-progress workflows found.";
      grid.innerHTML = `<div class="panel-card"><div class="panel-body card-meta">${emptyMessage}</div></div>`;
      return;
    }
    const canEditTasks = Boolean(currentUser && (currentUser.create_task || currentUser.role === "CEO"));

    grid.innerHTML = visibleTasks
      .map(
        (task) => `
      <article class="task-card${isTaskOverdue(task) ? " overdue" : ""}">
        <div class="card-top-bar">
          <span class="card-tag">${task.task_id}</span>
          <span class="status-badge ${task.status === "COMPLETED" ? "completed" : "in-progress"}">${task.status}</span>
        </div>
        <h3 class="card-title">${escapeHtml(task.title)}</h3>
        ${taskDateRangeMarkup(task)}
        <fieldset class="fieldset-box">
          <legend class="fieldset-legend">PERT Critical Path (${formatDays(task.pert?.project_duration_days)} days)</legend>
          <div class="chart-scroll-wrapper">${buildPertSvg(task.pert)}</div>
        </fieldset>
        <ul class="step-list">
          ${task.steps
            .map(
              (step) => `
            <li class="step-item">
              <span><strong>${step.step_id}:</strong> ${escapeHtml(step.step_name)} (${formatStepDurationLabel(step)})</span>
              <span class="status-badge ${step.status === "COMPLETED" ? "completed" : step.status === "IN PROGRESS" ? "in-progress" : "pending"}">${step.status}</span>
            </li>`
            )
            .join("")}
        </ul>
        <div class="card-footer">
          <span>Lead: <strong class="assigned-team">${escapeHtml(task.ceo_name)}</strong></span>
          <span>${escapeHtml(task.stage)}</span>
          ${
            canEditTasks
                ? `<div class="header-actions">
                  <button type="button" class="btn-secondary btn-sm edit-task-btn" data-task-id="${escapeHtml(task.db_task_id)}">Edit Task</button>
                  <button type="button" class="btn-danger-outline btn-sm delete-task-btn" data-task-id="${escapeHtml(task.db_task_id)}">Delete Task</button>
                </div>`
              : ""
          }
        </div>
      </article>`
      )
      .join("");

    grid.querySelectorAll(".edit-task-btn").forEach((button) => {
      button.addEventListener("click", async () => {
        const task = allTasks.find((item) => String(item.db_task_id) === button.dataset.taskId);
        if (!task) return;
        try {
          await ensureEmployeesLoaded();
          openTaskEditor(task);
        } catch (err) {
          showAlert("Task Error", err instanceof Error ? err.message : extractErrorText(err), true);
        }
      });
    });

    grid.querySelectorAll(".delete-task-btn").forEach((button) => {
      button.addEventListener("click", async () => {
        const taskId = button.dataset.taskId;
        const task = allTasks.find((item) => String(item.db_task_id) === taskId);
        if (!task) return;
        const confirmDialog = getElementById("delete-task-confirm-modal");
        getElementById("delete-task-confirm-name").textContent = task.title;
        const confirmed = await new Promise((resolve) => {
          confirmDialog.addEventListener(
            "close",
            () => {
              const accepted = confirmDialog.returnValue === "delete";
              confirmDialog.returnValue = "";
              resolve(accepted);
            },
            { once: true }
          );
          confirmDialog.showModal();
        });
        if (!confirmed) return;

        button.disabled = true;
        const previousTasks = allTasks;
        const previousReports = allReports;
        allTasks = allTasks.filter((item) => String(item.db_task_id) !== taskId);
        allReports = allReports.filter((report) => String(report.db_task_id) !== taskId);

        try {
          renderTasksAndPert();
          renderMyTasks();
          renderActivityMonitor();
          renderAssignments();
          renderReportLedger();
          renderReportFormOptions();
          await apiFetch(`/tasks/${encodeURIComponent(taskId)}`, {
            method: "DELETE",
          });
          showAlert("Task Deleted", `"${task.title}" and its related records have been deleted.`);
          await refreshAllData();
        } catch (err) {
          allTasks = previousTasks;
          allReports = previousReports;
          renderTasksAndPert();
          renderMyTasks();
          renderActivityMonitor();
          renderAssignments();
          renderReportLedger();
          renderReportFormOptions();
          showAlert("Delete Error", err instanceof Error ? err.message : extractErrorText(err), true);
        } finally {
          button.disabled = false;
        }
      });
    });
  }

  function appendTaskStepAssigneeOptions(card, assignedEmployees = []) {
    const assignedIds = assignedEmployees.map((employee) => Number(employee.emp_id));
    card.dataset.originalEmployeeIds = JSON.stringify(assignedIds);
    const list = document.createElement("div");
    list.className = "task-step-assignee-list";
    list.innerHTML = allEmployees.length
      ? allEmployees
          .map(
            (employee) => `
              <label class="task-step-assignee-option">
                <input type="checkbox" class="task-step-assignee-checkbox" value="${Number(employee.emp_id)}"
                  ${assignedIds.includes(Number(employee.emp_id)) ? "checked" : ""} />
                <span>${escapeHtml(employee.name)}</span>
              </label>`
          )
          .join("")
      : `<span class="card-meta">No employees available.</span>`;
    card.appendChild(list);
  }

  function addTaskEditStepRow(container, step = null) {
    addBlueprintStepRowToContainer(
      container,
      step?.step_name || "",
      step?.duration_days ?? step?.duration ?? 1,
      step?.dependency || "None",
      true
    );
    const card = container.lastElementChild;
    if (step?.db_step_id != null) card.dataset.stepId = String(step.db_step_id);
    if (step?.activity_id != null) {
      card.dataset.activityId = String(step.activity_id);
      const removeButton = card.querySelector(".remove-bp-step-btn");
      removeButton.disabled = true;
      removeButton.title = "Cannot remove a step with workflow activity history";
    }
    appendTaskStepAssigneeOptions(card, step?.assignees || []);
  }

  function openTaskEditor(task) {
    getElementById("edit-task-id").value = String(task.db_task_id);
    getElementById("edit-task-title").value = task.title || "";
    const container = getElementById("edit-task-steps-container");
    container.innerHTML = "";
    (task.steps || []).forEach((step) => addTaskEditStepRow(container, step));
    if (!container.children.length) addTaskEditStepRow(container);
    refreshStepDependencyDropdowns(container);
    getElementById("edit-task-modal").showModal();
  }

  function collectTaskEditSteps(container) {
    const cards = [...container.querySelectorAll(".step-builder-card")];
    const validCards = cards.filter((card) => card.querySelector(".bp-step-name")?.value.trim());
    const validCodes = validCards.map((_, idx) => `STP-${String(idx + 1).padStart(2, "0")}`);

    return validCards.map((card, idx) => {
      const originalEmployees = JSON.parse(card.dataset.originalEmployeeIds || "[]");
      const selectedEmployees = [...card.querySelectorAll(".task-step-assignee-checkbox:checked")]
        .map((checkbox) => Number(checkbox.value));
      const dependencies = idx === 0
        ? []
        : getSelectedDependencies(card.querySelector(".bp-step-dep"))
            .filter((dependency) => validCodes.slice(0, idx).includes(dependency));
      return {
        step_id: card.dataset.stepId ? Number(card.dataset.stepId) : null,
        activity_id: card.dataset.activityId ? Number(card.dataset.activityId) : null,
        step_name: card.querySelector(".bp-step-name").value.trim(),
        duration: Number(card.querySelector(".bp-step-days").value),
        dependencies: dependencies.length ? dependencies.join(",") : "None",
        add_employee_ids: selectedEmployees.filter((employeeId) => !originalEmployees.includes(employeeId)),
        remove_employee_ids: originalEmployees.filter((employeeId) => !selectedEmployees.includes(employeeId)),
      };
    });
  }

  getElementById("edit-task-add-step-btn").addEventListener("click", () =>
    addTaskEditStepRow(getElementById("edit-task-steps-container"))
  );
  getElementById("close-edit-task-modal").addEventListener("click", () => getElementById("edit-task-modal").close());
  getElementById("cancel-edit-task-btn").addEventListener("click", () => getElementById("edit-task-modal").close());
  getElementById("edit-task-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const taskId = getElementById("edit-task-id").value;
    const title = getElementById("edit-task-title").value.trim();
    const steps = collectTaskEditSteps(getElementById("edit-task-steps-container"));
    if (!title || !steps.length) {
      showAlert("Missing Fields", "Enter a task title and at least one named step.", true);
      return;
    }
    if (!haveValidDurations(steps)) {
      showAlert("Invalid Duration", "Enter a positive whole-number duration in days for every step.", true);
      return;
    }
    if (!currentUser || !(currentUser.create_task || currentUser.role === "CEO")) {
      showAlert("Task Error", "Only CEOs can edit tasks.", true);
      return;
    }

    const saveButton = getElementById("save-edit-task-btn");
    saveButton.disabled = true;
    saveButton.textContent = "Saving...";
    try {
      await apiFetch(`/tasks/${encodeURIComponent(taskId)}`, {
        method: "PUT",
        body: JSON.stringify({
          title,
          steps,
        }),
      });
      getElementById("edit-task-modal").close();
      await refreshAllData();
      showAlert("Task Updated", `"${title}" has been updated.`);
    } catch (err) {
      showAlert("Task Error", err instanceof Error ? err.message : extractErrorText(err), true);
    } finally {
      saveButton.disabled = false;
      saveButton.textContent = "Save Changes";
    }
  });

  /**
   * Renders tasks assigned to the currently signed-in employee.
   * @returns {void}
   */
  function renderMyTasks() {
    const assignedTasks = allTasks.filter((task) =>
      (task.assignees || []).some((assignee) => Number(assignee.emp_id) === Number(currentUser.emp_id))
    );
    const activeCount = assignedTasks.filter((task) => getTaskStatus(task) === "IN_PROGRESS").length;
    const badge = getElementById("my-tasks-badge");
    badge.textContent = activeCount;
    badge.style.display = activeCount > 0 ? "inline-block" : "none";

    syncTaskFilterButtons("my-tasks", myTasksFilter);

    const myTasks = filterTasksByStatus(assignedTasks, myTasksFilter);
    const grid = getElementById("my-tasks-grid");
    if (!myTasks.length) {
      const emptyMessage = !assignedTasks.length
        ? "You have no assigned tasks right now."
        : myTasksFilter === "COMPLETED"
          ? "You have no completed tasks."
          : myTasksFilter === "IN_PROGRESS"
            ? "You have no in-progress tasks."
            : "You have no assigned tasks right now.";
      grid.innerHTML = `<div class="panel-card"><div class="panel-body card-meta">${emptyMessage}</div></div>`;
      return;
    }

    grid.innerHTML = myTasks
      .map(
        (task) => {
          const currentStep = task.steps?.[Number(task.current_step_index)];
          const canCompleteCurrentStep = (currentStep?.assignees || []).some(
            (assignee) => Number(assignee.emp_id) === Number(currentUser.emp_id)
          );
          return `
      <article class="task-card${isTaskOverdue(task) ? " overdue" : ""}">
        <div class="card-top-bar">
          <span class="card-tag">${task.task_id}</span>
          <span class="status-badge ${task.status === "COMPLETED" ? "completed" : "in-progress"}">${task.stage}</span>
        </div>
        <h3 class="card-title">${escapeHtml(task.title)}</h3>
        ${taskDateRangeMarkup(task)}
        <div class="card-meta">Current Step: <strong>${escapeHtml(task.current_step)}</strong></div>
        <fieldset class="fieldset-box">
          <legend class="fieldset-legend">PERT Critical Path (${formatDays(task.pert?.project_duration_days)} days)</legend>
          <div class="chart-scroll-wrapper">${buildPertSvg(task.pert)}</div>
        </fieldset>
        <div class="card-footer">
          <span>${task.steps.length} total steps</span>
          ${
            task.status !== "COMPLETED"
              ? canCompleteCurrentStep
                ? `<button type="button" class="btn-primary btn-sm advance-step-btn" data-task-id="${task.db_task_id}">Complete Current Step</button>`
                : `<span class="card-meta">Waiting for the current step assignee</span>`
              : `<span class="step-progress-pill emerald">All Steps Done</span>`
          }
        </div>
      </article>`
        }
      )
      .join("");

    grid.querySelectorAll(".advance-step-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const task = allTasks.find((item) => String(item.db_task_id) === btn.dataset.taskId);
        if (task) openStepCompletionReport(task);
      });
    });
  }

  /**
   * Opens the report dialog used to complete or advance a task step.
   * @param {Object} task
   * @returns {void}
   */
  function openStepCompletionReport(task) {
    const currentStepIndex = Number(task.current_step_index);
    const currentStep = task.steps?.[currentStepIndex];
    if (!currentStep) {
      showAlert("Task Error", "The current step could not be found. Refresh the task and try again.", true);
      return;
    }

    const reportType =
      currentStepIndex === task.steps.length - 1 ? "Completion Sign-Off" : "Progress Update";
    getElementById("complete-step-report-task").textContent = `${task.task_id} — ${task.title}`;
    getElementById("complete-step-report-step").textContent = `${currentStep.step_id}: ${currentStep.step_name}`;
    getElementById("complete-step-report-type").textContent = reportType;
    const reportContentField = getElementById("complete-step-report-content");
    reportContentField.value = "";
    reportContentField.setAttribute("aria-invalid", "false");
    getElementById("complete-step-report-modal").dataset.taskId = String(task.db_task_id);
    getElementById("complete-step-report-modal").showModal();
    reportContentField.focus();
  }

  getElementById("close-complete-step-report-btn").addEventListener("click", () =>
    getElementById("complete-step-report-modal").close()
  );
  getElementById("cancel-complete-step-report-btn").addEventListener("click", () =>
    getElementById("complete-step-report-modal").close()
  );
  getElementById("complete-step-report-content").addEventListener("input", (event) => {
    event.currentTarget.setAttribute("aria-invalid", "false");
  });
  getElementById("complete-step-report-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const reportContentField = getElementById("complete-step-report-content");
    const reportContent = reportContentField.value.trim();
    if (!reportContent) {
      reportContentField.setAttribute("aria-invalid", "true");
      getElementById("app-alert-modal").addEventListener(
        "close",
        () => {
          if (getElementById("complete-step-report-modal").open) {
            reportContentField.focus();
          }
        },
        { once: true }
      );
      showAlert("Missing Report Details", "Enter report details before completing this step.", true);
      return;
    }

    const taskId = getElementById("complete-step-report-modal").dataset.taskId;
    if (!taskId) {
      showAlert("Task Error", "The selected task could not be identified. Close this form and try again.", true);
      return;
    }

    const submitButton = getElementById("submit-complete-step-report-btn");
    submitButton.disabled = true;
    submitButton.textContent = "Submitting...";
    try {
      const result = await apiFetch(
        `/tasks/${encodeURIComponent(taskId)}/advance?emp_id=${encodeURIComponent(currentUser.emp_id)}`,
        {
          method: "POST",
          body: JSON.stringify({ report_content: reportContent }),
        }
      );
      getElementById("complete-step-report-modal").close();
      await refreshAllData();
      const reportType = result?.completion_report_type || getElementById("complete-step-report-type").textContent;
      showAlert("Step Completed", `${reportType} submitted and the step was completed.`);
    } catch (err) {
      showAlert("Step Completion Blocked", err instanceof Error ? err.message : extractErrorText(err), true);
    } finally {
      submitButton.disabled = false;
      submitButton.textContent = "Submit Report & Complete Step";
    }
  });

  /**
   * Render task activity statuses, dependencies, and employee assignments.
   * @returns {void}
   */
  function renderActivityMonitor() {
    const list = getElementById("activity-monitor-list");
    syncTaskFilterButtons("activity", activityMonitorFilter);
    const visibleTasks = filterTasksByStatus(allTasks, activityMonitorFilter);
    if (!visibleTasks.length) {
      const emptyMessage = !allTasks.length
        ? "No activity records available."
        : activityMonitorFilter === "COMPLETED"
          ? "No completed tasks found."
          : "No in-progress tasks found.";
      list.innerHTML = `<div class="card-meta">${emptyMessage}</div>`;
      return;
    }
    const openTaskIds = new Set(
      [...list.querySelectorAll(".activity-task-dropdown[open]")].map((dropdown) => dropdown.dataset.taskId)
    );

    list.innerHTML = visibleTasks
      .map((task) => {
        const steps = Array.isArray(task.steps) ? task.steps : [];
        const overallStatus = String(task.status || "IN_PROGRESS");
        const overallStatusLabel = overallStatus === "IN_PROGRESS" ? "In Progress" : overallStatus;
        const overallStatusClass = overallStatus === "COMPLETED" ? "completed" : "in-progress";
        const stepRows = steps
          .map((step) => {
            const stepStatus = String(step.status || "PENDING");
            const stepStatusClass =
              stepStatus === "COMPLETED"
                ? "completed"
                : stepStatus === "IN PROGRESS"
                  ? "in-progress"
                  : "pending";
            const assignees = Array.isArray(step.assignees) ? step.assignees : [];
            const assigneeLabel = assignees.length
              ? assignees
                  .map((assignee) =>
                    `${escapeHtml(assignee.name || "Employee")}${
                      assignee.role ? ` (${escapeHtml(assignee.role)})` : ""
                    }`
                  )
                  .join(", ")
              : escapeHtml(step.assignee?.name || "Unassigned");
            const dependency =
              step.dependency && step.dependency !== "None" ? step.dependency : "None";

            return `
              <li class="activity-step-item">
                <div class="activity-step-heading">
                  <div class="activity-step-name">
                    <span class="mono-code">${escapeHtml(step.step_id)}</span>
                    <strong>${escapeHtml(step.step_name)}</strong>
                  </div>
                  <span class="status-badge ${stepStatusClass}">${escapeHtml(stepStatus)}</span>
                </div>
                <div class="activity-step-details">
                  <div><span>Duration</span><strong>${escapeHtml(formatStepDurationDetails(step))}</strong></div>
                  <div><span>Depends on</span><strong>${escapeHtml(dependency)}</strong></div>
                  <div><span>Assignee(s)</span><strong>${assigneeLabel}</strong></div>
                </div>
              </li>`;
          })
          .join("");

        return `
          <details
            class="activity-task-dropdown"
            data-task-id="${escapeHtml(task.db_task_id)}"
            ${openTaskIds.has(String(task.db_task_id)) ? "open" : ""}
          >
            <summary>
              <span class="activity-task-main">
                <span class="mono-code">Task ${escapeHtml(task.db_task_id)}</span>
                <strong class="activity-task-title">${escapeHtml(task.title)}</strong>
              </span>
              <span class="activity-task-summary-meta">
                <span class="status-badge ${overallStatusClass}">${escapeHtml(overallStatusLabel)}</span>
                <span class="activity-task-stage">${escapeHtml(task.stage)}</span>
              </span>
            </summary>
            <div class="activity-task-details">
              <div class="activity-task-meta">
                <div class="activity-task-meta-item">
                  <span>Task Code</span>
                  <strong>${escapeHtml(task.task_id)}</strong>
                </div>
                <div class="activity-task-meta-item">
                  <span>Lead</span>
                  <strong>${escapeHtml(task.ceo_name)}</strong>
                </div>
                <div class="activity-task-meta-item">
                  <span>PERT Duration</span>
                  <strong>${escapeHtml(task.pert?.project_duration_days ?? 0)} days</strong>
                </div>
              </div>
              <ol class="activity-step-list">
                ${stepRows || `<li class="card-meta">No steps available for this task.</li>`}
              </ol>
            </div>
          </details>`;
      })
      .join("");
  }

  /**
   * Render employee cards and their current workload.
   * @returns {void}
   */
  function renderAssignments() {
    const grid = getElementById("team-assignments-grid");
    if (!allEmployees.length) {
      grid.innerHTML = `<div class="panel-card"><div class="panel-body card-meta">No employees found in database.</div></div>`;
      return;
    }
    grid.innerHTML = allEmployees
      .map((employee) => {
        const assignedCount = allTasks.filter((task) =>
          (task.assignees || []).some((assignee) => Number(assignee.emp_id) === Number(employee.emp_id))
        ).length;
        return `
        <div class="member-card">
          <div class="member-header">
            <div class="member-avatar ${employee.create_task ? "amber" : ""}">${getInitials(employee.name)}</div>
            <div>
              <h3 class="member-name">${escapeHtml(employee.name)}</h3>
              <p class="member-role">${escapeHtml(employee.role)} • ${escapeHtml(employee.email)}</p>
            </div>
          </div>
          <div class="member-stats">
            <span>Employee #${employee.emp_id}</span>
            <span class="step-progress-pill ${assignedCount > 0 ? "emerald" : ""}">${assignedCount} active tasks</span>
          </div>
        </div>`;
      })
      .join("");
  }

  /* ========================================================================
     STEP BUILDER (MULTI-SELECT DEPENDENCIES, NO DEP ON STEP 1, SAVE TO DB)
     ======================================================================== */
  /**
   * Ensure a step card has the dependency select and its custom dropdown.
   * @param {HTMLElement} card
   * @param {number} stepIndex
   * @returns {HTMLSelectElement|null}
   */
  function ensureDependencySelectControl(card, stepIndex) {
    const row = card.querySelector(".dynamic-row") || card;
    let dependencyWrapper = card.querySelector(".bp-dep-wrapper");
    if (!dependencyWrapper) {
      dependencyWrapper = document.createElement("span");
      dependencyWrapper.className = "bp-dep-wrapper";
      const actions = row.querySelector(".bp-step-actions") || row.querySelector(".remove-bp-step-btn");
      if (actions) row.insertBefore(dependencyWrapper, actions);
      else row.appendChild(dependencyWrapper);
    }
    card.querySelector(".first-step-no-dep-label")?.remove();

    // Step 1: empty cell (keeps grid alignment), no dependency control
    if (stepIndex === 0) {
      dependencyWrapper.innerHTML = "";
      return null;
    }

    // Step 2+: dependency dropdown
    let dependencySelect = dependencyWrapper.querySelector("select.bp-step-dep");
    if (!dependencySelect) {
      dependencyWrapper.innerHTML = "";
      dependencySelect = document.createElement("select");
      dependencySelect.className = "form-control bp-step-dep";
      dependencySelect.multiple = true;
      dependencySelect.hidden = true;
      dependencyWrapper.appendChild(dependencySelect);
    }
    let dependencyDropdown = dependencyWrapper.querySelector(".bp-dep-dropdown");
    if (!dependencyDropdown) {
      dependencyDropdown = document.createElement("details");
      dependencyDropdown.className = "bp-dep-dropdown";
      dependencyDropdown.innerHTML = `
        <summary class="bp-dep-trigger">
          <span class="bp-dep-summary-text">None (No Dependency)</span>
          <span class="bp-dep-chevron" aria-hidden="true"></span>
        </summary>
        <div class="bp-dep-menu" role="group" aria-label="Select prerequisite steps"></div>
      `;
      dependencyWrapper.prepend(dependencyDropdown);
      dependencyDropdown.querySelector(".bp-dep-menu").addEventListener("change", (event) => {
        if (!event.target.matches(".bp-dep-checkbox")) return;
        const selectedValues = [
          ...dependencyDropdown.querySelectorAll(".bp-dep-checkbox:checked"),
        ].map((checkbox) => checkbox.value);
        setSelectedDependencies(dependencySelect, selectedValues);
      });
      dependencyDropdown.addEventListener("keydown", (event) => {
        if (event.key === "Escape") {
          dependencyDropdown.open = false;
          dependencyDropdown.querySelector("summary").focus();
        }
      });
      dependencyDropdown.addEventListener("toggle", () => {
        dependencyDropdown.classList.remove("is-open-up");
        if (!dependencyDropdown.open) return;

        const menu = dependencyDropdown.querySelector(".bp-dep-menu");
        const summary = dependencyDropdown.querySelector(".bp-dep-trigger");
        const menuRect = menu.getBoundingClientRect();
        const summaryRect = summary.getBoundingClientRect();
        let clippingParent = dependencyDropdown.parentElement;

        while (clippingParent) {
          const overflowY = getComputedStyle(clippingParent).overflowY;
          if (["auto", "scroll", "hidden", "clip"].includes(overflowY)) break;
          clippingParent = clippingParent.parentElement;
        }

        const clipTop = clippingParent ? clippingParent.getBoundingClientRect().top : 0;
        const clipBottom = clippingParent
          ? clippingParent.getBoundingClientRect().bottom
          : window.innerHeight;
        const clippedBelow = menuRect.bottom > clipBottom;
        const roomAbove = summaryRect.top - clipTop;
        const roomBelow = clipBottom - summaryRect.bottom;

        if (clippedBelow && roomAbove > roomBelow) {
          dependencyDropdown.classList.add("is-open-up");
        }
      });
    }
    return dependencySelect;
  }

  function getSelectedDependencies(select) {
    return select
      ? [...select.selectedOptions].map((option) => option.value).filter((value) => value !== "None")
      : [];
  }

  function setSelectedDependencies(select, dependencies) {
    if (!select) return;
    const selected = new Set(dependencies.filter((value) => value !== "None"));
    const hasValidSelection = [...select.options].some(
      (option) => option.value !== "None" && selected.has(option.value)
    );
    [...select.options].forEach((option) => {
      option.selected = hasValidSelection
        ? selected.has(option.value)
        : option.value === "None";
    });
    syncDependencyDropdown(select);
  }

  function renderDependencyDropdown(select) {
    const menu = select?.parentElement?.querySelector(".bp-dep-menu");
    if (!menu) return;
    menu.innerHTML = [...select.options]
      .map(
        (option) => `
          <label class="bp-dep-option">
            <input class="bp-dep-checkbox" type="checkbox" value="${escapeHtml(option.value)}" />
            <span>${escapeHtml(option.textContent)}</span>
          </label>`
      )
      .join("");
    syncDependencyDropdown(select);
  }

  function syncDependencyDropdown(select) {
    const dropdown = select?.parentElement?.querySelector(".bp-dep-dropdown");
    if (!dropdown) return;
    const selectedOptions = [...select.selectedOptions].filter(
      (option) => option.value !== "None"
    );
    const summaryText = dropdown.querySelector(".bp-dep-summary-text");
    summaryText.textContent =
      selectedOptions.length === 0
        ? "None (No Dependency)"
        : selectedOptions.length === 1
          ? selectedOptions[0].textContent
          : `${selectedOptions.length} dependencies selected`;
    const selectedValues = new Set([...select.selectedOptions].map((option) => option.value));
    dropdown.querySelectorAll(".bp-dep-checkbox").forEach((checkbox) => {
      checkbox.checked = selectedValues.has(checkbox.value);
    });
  }

  /**
   * Rebuild prerequisite choices after step names or ordering change.
   * @param {HTMLElement} containerEl
   * @returns {void}
   */
  function refreshStepDependencyDropdowns(containerEl) {
    if (!containerEl) return;
    const cards = [...containerEl.querySelectorAll(".step-builder-card")];
    const previousSteps = []; // [{ code, name }]

    cards.forEach((card, stepIndex) => {
      const stepCode = `STP-${String(stepIndex + 1).padStart(2, "0")}`;
      const stepName = card.querySelector(".bp-step-name")?.value.trim() || "";
      const codeSpan = card.querySelector(".bp-step-code") || card.querySelector(".mono-code");
      if (codeSpan) codeSpan.textContent = stepCode;

      const moveUpButton = card.querySelector(".move-bp-step-btn[data-direction='up']");
      const moveDownButton = card.querySelector(".move-bp-step-btn[data-direction='down']");
      if (moveUpButton) moveUpButton.disabled = stepIndex === 0;
      if (moveDownButton) moveDownButton.disabled = stepIndex === cards.length - 1;

      const dependencySelect = ensureDependencySelectControl(card, stepIndex);

      if (stepIndex > 0 && dependencySelect) {
        const selectedDependencyCodes = getSelectedDependencies(dependencySelect);
        dependencySelect.innerHTML = [
          `<option value="None">None (No Dependency)</option>`,
          ...previousSteps.map(
            (previousStep) =>
              `<option value="${previousStep.code}">${previousStep.code}${previousStep.name ? " — " + escapeHtml(previousStep.name) : ""}</option>`
          ),
        ].join("");
        const validDependencies = selectedDependencyCodes.filter((dependencyCode) =>
          previousSteps.some((previousStep) => previousStep.code === dependencyCode)
        );
        setSelectedDependencies(dependencySelect, validDependencies);
        renderDependencyDropdown(dependencySelect);
      }

      previousSteps.push({ code: stepCode, name: stepName });
    });
  }

  /**
   * Adds one editable step card to a blueprint or task step builder.
   * @param {HTMLElement} containerEl
   * @param {string} name
   * @param {number} days
   * @param {string} dep
   * @param {boolean} allowReorder
   * @returns {void}
   */
  function addBlueprintStepRowToContainer(containerEl, name = "", days = 1, dep = "None", allowReorder = false) {
    if (!containerEl) return;
    const idx = containerEl.children.length;
    const code = `STP-${String(idx + 1).padStart(2, "0")}`;
    const row = document.createElement("div");
    row.className = "step-builder-card";
    row.innerHTML = `
      <div class="dynamic-row">
        <span class="mono-code bp-step-code">${code}</span>
        <input type="text" class="form-control bp-step-name" placeholder="Step name" value="${escapeHtml(name)}" />
        <input type="number" min="1" step="1" required class="form-control bp-step-days" value="${escapeHtml(days)}" title="Duration in days" aria-label="Duration in days" />
        <span class="bp-dep-wrapper"></span>
        <span class="bp-step-actions">
          ${allowReorder ? `
            <button type="button" class="btn-secondary btn-sm move-bp-step-btn" data-direction="up" title="Move step up" aria-label="Move step up">Up</button>
            <button type="button" class="btn-secondary btn-sm move-bp-step-btn" data-direction="down" title="Move step down" aria-label="Move step down">Down</button>
          ` : ""}
          <button type="button" class="btn-danger-outline remove-bp-step-btn" title="Remove step" aria-label="Remove step">X</button>
        </span>
      </div>`;

    row.querySelector(".bp-step-name").addEventListener("input", () => refreshStepDependencyDropdowns(containerEl));
    if (allowReorder) {
      row.querySelectorAll(".move-bp-step-btn").forEach((button) => {
        button.addEventListener("click", () =>
          moveBlueprintStepRow(containerEl, row, button.dataset.direction)
        );
      });
    }
    row.querySelector(".remove-bp-step-btn").addEventListener("click", async () => {
      if (containerEl.children.length <= 1) {
        showAlert("At Least One Step", "A blueprint must contain at least one step.", true);
        return;
      }
      const stepName = row.querySelector(".bp-step-name")?.value.trim() || "This Step";
      const confirmed = await confirmDelete(
        `"${stepName}"`,
        "This removes the step from the current builder. Save the task or blueprint to apply the change.",
        "Remove"
      );
      if (!confirmed) return;
      const dependencyTargets = captureBlueprintStepDependencies(containerEl);
      row.remove();
      refreshStepDependencyDropdowns(containerEl);
      restoreBlueprintStepDependencies(containerEl, dependencyTargets);
    });

    containerEl.appendChild(row);
    refreshStepDependencyDropdowns(containerEl);

    const depSelect = row.querySelector(".bp-step-dep");
    const depTokens = String(dep || "None")
      .split(",")
      .map((token) => token.trim().toUpperCase())
      .filter((token) => token && token !== "NONE");
    if (idx > 0 && depSelect) {
      setSelectedDependencies(
        depSelect,
        depTokens.filter((token) => [...depSelect.options].some((option) => option.value === token))
      );
    }
  }

  function captureBlueprintStepDependencies(containerEl) {
    const cards = [...containerEl.querySelectorAll(".step-builder-card")];
    const dependencyTargets = new Map();
    cards.forEach((card) => {
      const selectedCodes = getSelectedDependencies(card.querySelector(".bp-step-dep"));
      dependencyTargets.set(
        card,
        cards.filter((candidate) => selectedCodes.includes(candidate.querySelector(".bp-step-code")?.textContent))
      );
    });
    return dependencyTargets;
  }

  function restoreBlueprintStepDependencies(containerEl, dependencyTargets) {
    const cards = [...containerEl.querySelectorAll(".step-builder-card")];
    cards.forEach((card, newIndex) => {
      const select = card.querySelector(".bp-step-dep");
      const validDependencies = (dependencyTargets.get(card) || [])
        .filter((target) => cards.indexOf(target) >= 0 && cards.indexOf(target) < newIndex)
        .map((target) => target.querySelector(".bp-step-code")?.textContent)
        .filter(Boolean);
      setSelectedDependencies(select, validDependencies);
    });
  }

  /**
   * Move a step card while preserving valid dependencies between cards.
   * @param {HTMLElement} containerEl
   * @param {HTMLElement} row
   * @param {string} direction
   * @returns {void}
   */
  function moveBlueprintStepRow(containerEl, row, direction) {
    const cards = [...containerEl.querySelectorAll(".step-builder-card")];
    const index = cards.indexOf(row);
    const targetIndex = direction === "up" ? index - 1 : index + 1;
    if (index < 0 || targetIndex < 0 || targetIndex >= cards.length) return;

    const dependencyTargets = captureBlueprintStepDependencies(containerEl);

    if (direction === "up") {
      containerEl.insertBefore(row, cards[targetIndex]);
    } else {
      containerEl.insertBefore(cards[targetIndex], row);
    }
    refreshStepDependencyDropdowns(containerEl);
    restoreBlueprintStepDependencies(containerEl, dependencyTargets);
  }

  /**
   * Reads named, valid steps from a blueprint step builder.
   * @param {HTMLElement} containerEl
   * @returns {Array<Object>}
   */
  function collectStepsFromContainer(containerEl) {
    if (!containerEl) return [];
    const cards = [...containerEl.querySelectorAll(".step-builder-card")];
    const validCards = cards.filter((card) => (card.querySelector(".bp-step-name")?.value.trim() || "").length > 0);
    const validCodes = validCards.map((_, idx) => `STP-${String(idx + 1).padStart(2, "0")}`);

    return validCards.map((card, idx) => {
      const stepName = card.querySelector(".bp-step-name")?.value.trim() || "";
      const duration = Number(card.querySelector(".bp-step-days")?.value);
      const dependencies = idx === 0
        ? []
        : getSelectedDependencies(card.querySelector(".bp-step-dep"))
            .filter((dependency) => validCodes.slice(0, idx).includes(dependency));
      return {
        step_name: stepName,
        duration,
        dependencies: dependencies.length ? dependencies.join(",") : "None",
      };
    });
  }

  function haveValidDurations(steps) {
    return steps.every(({ duration }) => Number.isInteger(duration) && duration >= 1);
  }

  /**
   * Sends a blueprint creation request to the API.
   * @param {{title: string, description: string, steps: Array<Object>}} payload
   * @returns {Promise<*>}
   */
  async function saveBlueprintPayload({ title, description, steps }) {
    if (!currentUser || !currentUser.emp_id) {
      throw new Error("You must be signed in to save a blueprint.");
    }
    return apiFetch("/factory/blueprints", {
      method: "POST",
      body: JSON.stringify({
        blueprint_name: title,
        description: description || "",
        steps,
      }),
    });
  }

  getElementById("add-bp-step-btn").addEventListener("click", () =>
    addBlueprintStepRowToContainer(getElementById("bp-steps-container"))
  );

  getElementById("save-blueprint-btn").addEventListener("click", async () => {
    const title = getElementById("bp-title-input").value.trim();
    const description = getElementById("bp-desc-input").value.trim();
    const steps = collectStepsFromContainer(getElementById("bp-steps-container"));

    if (!title || !steps.length) {
      showAlert("Missing Fields", "Enter a blueprint title and at least one named step.", true);
      return;
    }
    if (!haveValidDurations(steps)) {
      showAlert("Invalid Duration", "Enter a positive whole-number duration in days for every step.", true);
      return;
    }

    try {
      await saveBlueprintPayload({ title, description, steps });
      getElementById("bp-title-input").value = "";
      getElementById("bp-desc-input").value = "";
      getElementById("bp-steps-container").innerHTML = "";
      addBlueprintStepRowToContainer(getElementById("bp-steps-container"), "", 1, "None");
      await refreshAllData();
      showAlert("Blueprint Saved", `"${title}" has been saved to your blueprints.`);
    } catch (err) {
      showAlert("Blueprint Error", err instanceof Error ? err.message : extractErrorText(err), true);
    }
  });

  function openBlueprintEditor(blueprint) {
    const taskId = blueprint.task_id ?? blueprint.blueprint_id ?? blueprint.id;
    getElementById("edit-bp-task-id").value = String(taskId ?? "");
    getElementById("edit-bp-title-input").value = blueprint.task_name || blueprint.title || "";
    getElementById("edit-bp-description-input").value = blueprint.description || "";
    const container = getElementById("edit-bp-steps-container");
    container.innerHTML = "";
    (blueprint.steps || []).forEach((step, idx) => {
      addBlueprintStepRowToContainer(
        container,
        step.step_name || step.name || "",
        step.duration_days ?? step.duration ?? 1,
        idx === 0 ? "None" : (step.dependency || step.dependencies || "None"),
        true
      );
    });
    if (!container.children.length) {
      addBlueprintStepRowToContainer(container, "", 1, "None", true);
    }
    refreshStepDependencyDropdowns(container);
    getElementById("edit-blueprint-modal").showModal();
  }

  getElementById("edit-bp-add-step-btn").addEventListener("click", () =>
    addBlueprintStepRowToContainer(getElementById("edit-bp-steps-container"), "", 1, "None", true)
  );
  getElementById("close-edit-bp-modal").addEventListener("click", () =>
    getElementById("edit-blueprint-modal").close()
  );
  getElementById("cancel-edit-bp-btn").addEventListener("click", () =>
    getElementById("edit-blueprint-modal").close()
  );
  getElementById("edit-blueprint-modal").addEventListener("close", () => {
    getElementById("edit-blueprint-modal").returnValue = "";
  });
  getElementById("edit-blueprint-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const taskId = getElementById("edit-bp-task-id").value;
    const title = getElementById("edit-bp-title-input").value.trim();
    const description = getElementById("edit-bp-description-input").value.trim();
    const steps = collectStepsFromContainer(getElementById("edit-bp-steps-container"));
    if (!title || !steps.length) {
      showAlert("Missing Fields", "Enter a blueprint title and at least one named step.", true);
      getElementById("edit-bp-title-input").focus();
      return;
    }
    if (!haveValidDurations(steps)) {
      showAlert("Invalid Duration", "Enter a positive whole-number duration in days for every step.", true);
      return;
    }
    if (!currentUser || !currentUser.emp_id) {
      showAlert("Blueprint Error", "You must be signed in to edit a blueprint.", true);
      return;
    }

    const saveBtn = getElementById("save-edit-bp-btn");
    saveBtn.disabled = true;
    saveBtn.textContent = "Saving...";

    try {
      await apiFetch(`/factory/blueprints/${encodeURIComponent(taskId)}`, {
        method: "PUT",
        body: JSON.stringify({
          blueprint_name: title,
          description,
          steps,
        }),
      });
      getElementById("edit-blueprint-modal").close();
      await refreshAllData();
      showAlert("Blueprint Updated", `"${title}" has been updated.`);
    } catch (err) {
      showAlert("Blueprint Error", err instanceof Error ? err.message : extractErrorText(err), true);
    } finally {
      saveBtn.disabled = false;
      saveBtn.textContent = "Save Changes";
    }
  });

  function renderBlueprints() {
    const box = getElementById("saved-blueprints-list");
    if (!allBlueprints.length) {
      box.innerHTML = `<div class="card-meta">No blueprints saved yet.</div>`;
      return;
    }
    box.innerHTML = allBlueprints
      .map(
        (blueprint) => `
      <div class="step-item" style="justify-content:space-between;">
        <div>
          <strong>${escapeHtml(blueprint.task_name || blueprint.title || "Blueprint")}</strong>
          <div class="card-meta">${(blueprint.steps || []).length} steps</div>
        </div>
        <div style="display:flex; gap:8px;">
          <button type="button" class="btn-secondary btn-sm edit-bp-btn" data-bp-id="${escapeHtml(blueprint.task_id ?? blueprint.blueprint_id ?? blueprint.id)}">Edit</button>
          <button type="button" class="btn-danger-outline delete-bp-btn" data-bp-id="${escapeHtml(blueprint.task_id ?? blueprint.blueprint_id ?? blueprint.id)}">Delete</button>
        </div>
      </div>`
      )
      .join("");

    box.querySelectorAll(".edit-bp-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const blueprint = allBlueprints.find(
          (item) => String(item.task_id ?? item.blueprint_id ?? item.id) === btn.dataset.bpId
        );
        if (blueprint) openBlueprintEditor(blueprint);
      });
    });

    box.querySelectorAll(".delete-bp-btn").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const blueprint = allBlueprints.find(
          (item) => String(item.task_id ?? item.blueprint_id ?? item.id) === btn.dataset.bpId
        );
        if (!blueprint) return;
        const blueprintName = blueprint.task_name || blueprint.title || `Blueprint #${btn.dataset.bpId}`;
        const confirmed = await confirmDelete(
          `"${blueprintName}"`,
          "This permanently removes the blueprint and its steps. This action cannot be undone."
        );
        if (!confirmed) return;
        try {
          await apiFetch(`/factory/blueprints/${btn.dataset.bpId}`, { method: "DELETE" });
          await refreshAllData();
        } catch (err) {
          showAlert("Delete Failed", err instanceof Error ? err.message : extractErrorText(err), true);
        }
      });
    });
  }

  /* ========================================================================
     CREATE TASK MODAL — SEPARATE BLUEPRINT CREATION + EMPLOYEE ASSIGNMENTS
     ======================================================================== */
  /**
   * Loads the employee list once and reuses it for assignment controls.
   * @returns {Promise<Array<Object>>}
   */
  async function ensureEmployeesLoaded() {
    if (allEmployees.length > 0) return allEmployees;
    const employees = await apiFetch("/employees");
    allEmployees = Array.isArray(employees)
      ? employees.map((employee) => ({
          ...employee,
          emp_id: Number(employee.emp_id ?? employee.EMP_ID),
          name: employee.name ?? employee.EMP_Name ?? "Employee",
          email: employee.email ?? employee.EMP_Email ?? "",
          role: employee.role ?? employee.Job_Title ?? "Employee",
          create_task: Boolean(employee.create_task),
        }))
      : [];
    return allEmployees;
  }

  function populateModalBlueprintSelect(selectBpId = null) {
    const blueprintSelect = getElementById("modal-blueprint-select");
    if (!blueprintSelect) return;
    if (!allBlueprints.length) {
      blueprintSelect.innerHTML = `<option value="">No saved blueprints yet — create one first</option>`;
      return;
    }
    blueprintSelect.innerHTML = allBlueprints
      .map((blueprint) => {
        const id = blueprint.task_id ?? blueprint.blueprint_id ?? blueprint.id;
        const label = blueprint.task_name || blueprint.title || `Blueprint #${id}`;
        return `<option value="${id}">${escapeHtml(label)}</option>`;
      })
      .join("");

    if (selectBpId && [...blueprintSelect.options].some((option) =>
      String(option.value) === String(selectBpId)
    )) {
      blueprintSelect.value = String(selectBpId);
    }
  }

  function updateTaskFinishDatePreview() {
    const startDate = getElementById("modal-task-start-date").value;
    const finishDate = getElementById("modal-task-finish-date");
    const blueprintId = getElementById("modal-blueprint-select").value;
    const blueprint = allBlueprints.find((item) =>
      String(item.task_id ?? item.blueprint_id ?? item.id) === String(blueprintId)
    );
    const duration = Number(blueprint?.project_duration_days);
    if (!startDate || !Number.isInteger(duration) || duration < 1) {
      finishDate.value = "";
      return;
    }

    const calculatedFinish = new Date(`${startDate}T00:00:00Z`);
    calculatedFinish.setUTCDate(calculatedFinish.getUTCDate() + duration);
    finishDate.value = calculatedFinish.toISOString().slice(0, 10);
  }

  function assigneeSelectMarkup(scope, stepId, selectedEmployeeId = "", removable = false) {
    const emptyLabel = scope === "task" ? "No task-wide assignee" : "No assignee for this step";
    const stepAttribute = scope === "step" ? `data-step-id="${escapeHtml(stepId)}"` : "";
    const actionButton =
      scope !== "step"
        ? ""
        : removable
          ? `<button type="button" class="btn-secondary btn-sm assignee-remove-btn" data-remove-assignee aria-label="Remove this employee">Remove</button>`
          : `<button type="button" class="btn-secondary btn-sm assignee-add-btn" data-add-assignee aria-label="Add another employee" title="Add another employee">Add</button>`;
    return `
      <div class="assignee-select-row">
        <select class="form-control modal-assignee-select" data-assignee-scope="${scope}" ${stepAttribute}>
          <option value="">${emptyLabel}</option>
          ${allEmployees
            .map(
              (employee) =>
                `<option value="${Number(employee.emp_id)}"${Number(employee.emp_id) === Number(selectedEmployeeId) ? " selected" : ""}>${escapeHtml(employee.name)} (${escapeHtml(employee.role)})</option>`
            )
            .join("")}
        </select>
        <select class="form-control modal-assignee-role" data-assignee-role aria-label="Assignment role">
          <option value="Worker">Worker</option>
          <option value="Supervisor">Supervisor</option>
        </select>
        ${actionButton}
      </div>`;
  }

  function refreshAssigneeSelectGroup(group) {
    const selects = [...group.querySelectorAll(".modal-assignee-select")];
    const selectedIds = new Set(selects.map((select) => select.value).filter(Boolean));
    selects.forEach((select) => {
      select.querySelectorAll("option").forEach((option) => {
        if (option.value) option.disabled = selectedIds.has(option.value) && option.value !== select.value;
      });
    });

    const addButton = group.querySelector("[data-add-assignee]");
    if (addButton) {
      const hasOnlyInitialEmptyRow = selects.length === 1 && selectedIds.size === 0;
      addButton.disabled =
        !allEmployees.length ||
        selectedIds.size >= allEmployees.length ||
        (!hasOnlyInitialEmptyRow && selectedIds.size < selects.length);
    }
  }

  function addAssigneeSelectRow(group, selectedEmployeeId = "") {
    const scope = group.dataset.assigneeScope;
    const stepId = group.dataset.stepId || "";
    const list = group.querySelector(".assignee-select-list");
    list.insertAdjacentHTML("beforeend", assigneeSelectMarkup(scope, stepId, selectedEmployeeId, true));
    refreshAssigneeSelectGroup(group);
  }

  function populateModalTaskAssignees() {
    const group = getElementById("modal-task-assignee-group");
    group.querySelector(".assignee-select-list").innerHTML = "";
    addAssigneeSelectRow(group);
  }

  function populateModalStepAssignments(resetSelections = false) {
    const bpId = getElementById("modal-blueprint-select").value;
    const blueprint = allBlueprints.find((item) =>
      String(item.task_id ?? item.blueprint_id ?? item.id) === String(bpId)
    );
    const list = getElementById("modal-step-assignments");
    const selectedByStepId = new Map();
    if (!resetSelections) {
      list.querySelectorAll(".step-assignee-controls").forEach((group) => {
        const selectedEmployeeIds = [...group.querySelectorAll(".modal-assignee-select")]
          .map((select) => Number(select.value))
          .filter((employeeId) => Number.isInteger(employeeId) && employeeId > 0);
        if (selectedEmployeeIds.length) selectedByStepId.set(group.dataset.stepId, selectedEmployeeIds);
      });
    }

    if (!blueprint || !(blueprint.steps || []).length) {
      list.innerHTML = `<div class="card-meta">Select a blueprint to choose optional step assignees.</div>`;
      return;
    }

    if (!allEmployees.length) {
      list.innerHTML = `<div class="card-meta">No employees found in the database.</div>`;
      return;
    }

    list.innerHTML = blueprint.steps
      .map(
        (step, index) => {
          const stepId = String(step.db_step_id ?? "");
          const selectedEmployeeIds = selectedByStepId.get(stepId) || [""];
          return `
            <div class="step-assign-row">
              <span class="step-assign-label">Step ${index + 1}: ${escapeHtml(step.step_name || step.name || `Step ${index + 1}`)}</span>
              <div class="step-assignee-controls assignee-select-group" data-assignee-scope="step" data-step-id="${escapeHtml(stepId)}">
                <div class="assignee-select-list">
                  ${selectedEmployeeIds
                    .map((employeeId, employeeIndex) =>
                      assigneeSelectMarkup("step", stepId, employeeId, employeeIndex > 0)
                    )
                    .join("")}
                </div>
              </div>
            </div>`;
        }
      )
      .join("");
    list.querySelectorAll(".assignee-select-group").forEach(refreshAssigneeSelectGroup);
  }

  /**
   * Switch the create-task dialog between task launch and blueprint creation.
   * @param {string} mode
   * @returns {void}
   */
  function setModalMode(mode) {
    const isNewBp = mode === "new-blueprint";
    const tabLaunch = getElementById("modal-mode-launch-btn");
    const tabNewBp = getElementById("modal-mode-new-bp-btn");
    const launchSection = getElementById("modal-launch-task-section");
    const newBpSection = getElementById("modal-create-blueprint-section");
    const submitBtn = getElementById("confirm-create-task-btn");

    if (tabLaunch) tabLaunch.classList.toggle("active", !isNewBp);
    if (tabNewBp) tabNewBp.classList.toggle("active", isNewBp);
    if (launchSection) launchSection.style.display = isNewBp ? "none" : "flex";
    if (newBpSection) newBpSection.style.display = isNewBp ? "flex" : "none";
    if (submitBtn) {
      submitBtn.dataset.mode = isNewBp ? "new-blueprint" : "launch-task";
      submitBtn.textContent = isNewBp ? "Save Blueprint" : "Launch Task";
    }

    if (isNewBp) {
      const container = getElementById("modal-bp-steps-container");
      if (container && container.children.length === 0) {
        addBlueprintStepRowToContainer(container, "", 1, "None");
      } else {
        refreshStepDependencyDropdowns(container);
      }
    }
  }

  function ensureModalBlueprintCreatorUi() {
    const modalBody = getElementById("create-task-modal")?.querySelector(".modal-body");
    if (!modalBody || getElementById("modal-mode-switcher")) return;

    const switcher = document.createElement("div");
    switcher.id = "modal-mode-switcher";
    switcher.className = "modal-mode-tabs";
    switcher.innerHTML = `
      <button type="button" id="modal-mode-launch-btn" class="modal-tab-btn active">Use Saved Blueprint</button>
      <button type="button" id="modal-mode-new-bp-btn" class="modal-tab-btn">Create New Blueprint</button>
    `;

    const launchSection = document.createElement("div");
    launchSection.id = "modal-launch-task-section";
    launchSection.style.display = "flex";
    launchSection.style.flexDirection = "column";
    launchSection.style.gap = "14px";

    while (modalBody.firstChild) {
      launchSection.appendChild(modalBody.firstChild);
    }

    const newBpSection = document.createElement("div");
    newBpSection.id = "modal-create-blueprint-section";
    newBpSection.style.display = "none";
    newBpSection.style.flexDirection = "column";
    newBpSection.style.gap = "12px";
    newBpSection.innerHTML = `
      <div class="form-group">
        <label class="form-label" for="modal-new-bp-title">Blueprint Name</label>
        <input type="text" id="modal-new-bp-title" class="form-control" placeholder="Blueprint Name" />
      </div>
      <div class="form-group">
        <label class="form-label" for="modal-new-bp-desc">Description (Optional)</label>
        <input type="text" id="modal-new-bp-desc" class="form-control" placeholder="Saved directly to blueprints" />
      </div>
      <div class="form-group">
        <div style="display:flex; justify-content:space-between; align-items:center;">
          <label class="form-label">Blueprint Steps</label>
          <button type="button" id="modal-add-bp-step-btn" class="btn-secondary btn-sm">+ Add Step</button>
        </div>
        <div id="modal-bp-steps-container" class="dynamic-list-group"></div>
      </div>
    `;

    modalBody.appendChild(switcher);
    modalBody.appendChild(launchSection);
    modalBody.appendChild(newBpSection);

    getElementById("modal-mode-launch-btn").addEventListener("click", () => setModalMode("launch-task"));
    getElementById("modal-mode-new-bp-btn").addEventListener("click", () => setModalMode("new-blueprint"));
    getElementById("modal-add-bp-step-btn").addEventListener("click", () =>
      addBlueprintStepRowToContainer(getElementById("modal-bp-steps-container"))
    );
    addBlueprintStepRowToContainer(getElementById("modal-bp-steps-container"), "", 1, "None");
  }

  document.querySelectorAll(".open-create-task-btn").forEach((btn) => {
    btn.addEventListener("click", async () => {
      ensureModalBlueprintCreatorUi();
      await ensureEmployeesLoaded();
      populateModalBlueprintSelect();
      const startDateInput = getElementById("modal-task-start-date");
      startDateInput.min = localDateString();
      startDateInput.value = "";
      updateTaskFinishDatePreview();
      populateModalTaskAssignees();
      populateModalStepAssignments(true);
      setModalMode("launch-task");
      getElementById("create-task-modal").classList.add("open");
    });
  });

  const taskStartDateInput = getElementById("modal-task-start-date");
  taskStartDateInput.addEventListener("click", () => {
    if (typeof taskStartDateInput.showPicker === "function") {
      taskStartDateInput.showPicker();
    }
  });
  taskStartDateInput.addEventListener("change", (event) => {
    const startDateInput = event.currentTarget;
    startDateInput.min = localDateString();
    if (startDateInput.value && startDateInput.value < startDateInput.min) {
      startDateInput.value = "";
      showAlert("Invalid Start Date", "Choose today or a future date.", true);
    }
    updateTaskFinishDatePreview();
  });
  getElementById("modal-blueprint-select").addEventListener("change", () => {
    populateModalStepAssignments();
    updateTaskFinishDatePreview();
  });
  getElementById("create-task-modal").addEventListener("click", (event) => {
    const addButton = event.target.closest("[data-add-assignee]");
    if (addButton) {
      const group = addButton.closest(".assignee-select-group");
      if (group) addAssigneeSelectRow(group);
      return;
    }

    const removeButton = event.target.closest("[data-remove-assignee]");
    if (removeButton) {
      const group = removeButton.closest(".assignee-select-group");
      const assigneeRow = removeButton.closest(".assignee-select-row");
      const selectedOption = assigneeRow.querySelector(".modal-assignee-select")?.selectedOptions?.[0];
      const assigneeName = selectedOption?.textContent?.trim() || "This Assignee";
      void confirmDelete(
        assigneeName,
        "This removes the assignee from the current task or step assignment.",
        "Remove"
      ).then((confirmed) => {
        if (!confirmed) return;
        assigneeRow.remove();
        refreshAssigneeSelectGroup(group);
      });
    }
  });
  getElementById("create-task-modal").addEventListener("change", (event) => {
    if (event.target.matches(".modal-assignee-select")) {
      refreshAssigneeSelectGroup(event.target.closest(".assignee-select-group"));
    }
  });
  getElementById("close-create-task-modal").addEventListener("click", () => getElementById("create-task-modal").classList.remove("open"));
  getElementById("cancel-create-task-btn").addEventListener("click", () => getElementById("create-task-modal").classList.remove("open"));

  getElementById("confirm-create-task-btn").addEventListener("click", async () => {
    const mode = getElementById("confirm-create-task-btn").dataset.mode || "launch-task";

    if (mode === "new-blueprint") {
      const bpTitle = getElementById("modal-new-bp-title")?.value.trim() || "";
      const bpDesc = getElementById("modal-new-bp-desc")?.value.trim() || "";
      const steps = collectStepsFromContainer(getElementById("modal-bp-steps-container"));

      if (!bpTitle || !steps.length) {
        showAlert("Missing Fields", "Enter a blueprint name and at least one step.", true);
        return;
      }
      if (!haveValidDurations(steps)) {
        showAlert("Invalid Duration", "Enter a positive whole-number duration in days for every step.", true);
        return;
      }

      try {
        const created = await saveBlueprintPayload({
          title: bpTitle,
          description: bpDesc,
          steps,
        });
        getElementById("modal-new-bp-title").value = "";
        getElementById("modal-new-bp-desc").value = "";
        getElementById("modal-bp-steps-container").innerHTML = "";
        addBlueprintStepRowToContainer(getElementById("modal-bp-steps-container"), "", 1, "None");

        await refreshAllData();
        populateModalBlueprintSelect(created?.blueprint_id);
        populateModalStepAssignments();
        setModalMode("launch-task");
        showAlert(
          "Blueprint Saved",
          `"${bpTitle}" was saved as a blueprint. Select it to launch a task whenever ready.`
        );
      } catch (err) {
        showAlert("Blueprint Error", err instanceof Error ? err.message : extractErrorText(err), true);
      }
      return;
    }

    const bpId = Number(getElementById("modal-blueprint-select").value);
    const title = getElementById("modal-task-title").value.trim();
    const startDateInput = getElementById("modal-task-start-date");
    const startDate = startDateInput.value;
    if (!bpId || !title || !startDate) {
      showAlert("Missing Information", "Select a blueprint, enter a workflow title, and choose a start date.", true);
      return;
    }
    startDateInput.min = localDateString();
    if (startDate < startDateInput.min) {
      showAlert("Invalid Start Date", "Choose today or a future date.", true);
      return;
    }
    updateTaskFinishDatePreview();

    const taskEmployeeIds = [
      ...new Set(
        [...getElementById("modal-task-assignee-group").querySelectorAll(".modal-assignee-select")]
          .map((select) => Number(select.value))
          .filter((employeeId) => Number.isInteger(employeeId) && employeeId > 0)
      ),
    ];
    const taskAssignments = [
      ...getElementById("modal-task-assignee-group").querySelectorAll(".assignee-select-row")
    ].map((row) => {
      const employeeSelect = row.querySelector(".modal-assignee-select");
      const roleSelect = row.querySelector(".modal-assignee-role");
      return {
        employee_id: Number(employeeSelect?.value),
        role: roleSelect?.value === "Supervisor" ? "Supervisor" : "Worker",
      };
    }).filter((assignment) => Number.isInteger(assignment.employee_id) && assignment.employee_id > 0);

    const stepAssignments = [];
    getElementById("modal-step-assignments").querySelectorAll(".step-assignee-controls").forEach((group) => {
      const stepId = Number(group.dataset.stepId);
      const assignments = [...group.querySelectorAll(".assignee-select-row")].map((row) => {
        const employeeSelect = row.querySelector(".modal-assignee-select");
        const roleSelect = row.querySelector(".modal-assignee-role");
        return {
          employee_id: Number(employeeSelect?.value),
          role: roleSelect?.value === "Supervisor" ? "Supervisor" : "Worker",
        };
      }).filter((assignment) => Number.isInteger(assignment.employee_id) && assignment.employee_id > 0);
      if (!Number.isInteger(stepId) || stepId < 1 || !assignments.length) return;
      stepAssignments.push({ step_id: stepId, assignments });
    });

    if (!taskEmployeeIds.length && !stepAssignments.length) {
      showAlert(
        "No Employee Has Been Assigned",
        "Assign at least one employee to the task or one of its steps.",
        true
      );
      return;
    }

    try {
      await apiFetch("/activity/tasks/launch", {
        method: "POST",
        body: JSON.stringify({
          task_id: bpId,
          task_name: title,
          start_date: startDate,
          employee_ids: taskEmployeeIds,
          employee_assignments: taskAssignments,
          step_assignments: stepAssignments,
        }),
      });
      getElementById("modal-task-title").value = "";
      getElementById("create-task-modal").classList.remove("open");
      await refreshAllData();
      showAlert("Workflow Launched", `"${title}" has been initialized and assigned.`);
    } catch (err) {
      showAlert("Launch Error", err?.message || err, true);
    }
  });

  /* ========================================================================
     REPORTS
     ======================================================================== */
  /**
   * Return the loaded tasks assigned to the signed-in employee.
   * @returns {Array<Object>}
   */
  function getCurrentUserAssignedTasks() {
    const employeeId = Number(currentUser?.emp_id);
    if (!Number.isInteger(employeeId) || employeeId <= 0) return [];
    return allTasks.filter((task) =>
      (task.assignees || []).some((assignee) => Number(assignee.emp_id) === employeeId)
    );
  }

  /**
   * Return only reports belonging to tasks visible to the signed-in employee.
   * @returns {Array<Object>}
   */
  function getReportsForAssignedTasks() {
    const taskIds = new Set(
      getCurrentUserAssignedTasks().map((task) => String(task.db_task_id))
    );
    return allReports.filter((report) => {
      const taskId = report.db_task_id ?? String(report.task_id || "").replace(/^TSK-/i, "");
      return taskId != null && taskIds.has(String(taskId));
    });
  }

  function updateReportStepDisplay(taskDbId) {
    const stepDisplay = getElementById("report-step-display");
    const task = allTasks.find((t) => String(t.db_task_id) === String(taskDbId));
    if (!task || !task.steps?.length) {
      stepDisplay.value = "";
      return;
    }
    const currentIdx = Number(task.current_step_index);
    const currentStep = task.steps[currentIdx];
    if (currentStep) {
      stepDisplay.value = `${currentStep.step_id}: ${currentStep.step_name}`;
    } else {
      stepDisplay.value = "";
    }
  }

  function renderReportFormOptions() {
    const taskSelect = getElementById("report-task-select");
    const myTasks = getCurrentUserAssignedTasks();
    taskSelect.innerHTML = myTasks.length
      ? myTasks.map((task) => `<option value="${task.db_task_id}">${task.task_id} — ${escapeHtml(task.title)}</option>`).join("")
      : `<option value="">No assigned tasks available</option>`;
    if (myTasks.length) {
      updateReportStepDisplay(taskSelect.value);
    }
  }

  getElementById("report-task-select").addEventListener("change", () => {
    updateReportStepDisplay(getElementById("report-task-select").value);
  });

  /**
   * Show the Progress Update warning only while that report type is selected.
   * @returns {void}
   */
  function updateReportProgressHint() {
    const reportType = getElementById("report-type-select").value;
    getElementById("report-progress-hint").hidden = reportType !== "Progress Update";
  }

  getElementById("report-type-select").addEventListener("change", updateReportProgressHint);
  updateReportProgressHint();

  getElementById("submit-report-btn").addEventListener("click", async () => {
    const task_id = getElementById("report-task-select").value;
    const report_type = getElementById("report-type-select").value;
    const report_content = getElementById("report-content-input").value.trim();
    if (!task_id || !report_content) {
      showAlert("Cannot Submit", "Select an assigned workflow and enter report details.", true);
      return;
    }

    try {
      let alertMessage = "Your report has been saved.";
      if (report_type === "Progress Update") {
        // A Progress Update report completes the current step and moves the task
        // forward to its next step (same server-validated flow as the
        // "Complete Current Step" modal). On the final step it is recorded as a
        // Completion Sign-Off and the task is fully completed.
        const result = await apiFetch(
          `/tasks/${encodeURIComponent(task_id)}/advance?emp_id=${encodeURIComponent(currentUser.emp_id)}`,
          {
            method: "POST",
            body: JSON.stringify({ report_content }),
          }
        );
        const advancedType = result?.completion_report_type || report_type;
        alertMessage =
          advancedType === "Completion Sign-Off"
            ? "Completion Sign-Off submitted and the final step was completed."
            : "Progress Update submitted and the task moved to the next step.";
      } else {
        // Attach the current step so the report is tied to the correct step in the ledger.
        const task = allTasks.find((t) => String(t.db_task_id) === String(task_id));
        const currentStep = task?.steps?.[Number(task.current_step_index)];
        const step_id = currentStep?.db_step_id ?? null;

        await apiFetch("/reports/ledger", {
          method: "POST",
          body: JSON.stringify({
            task_id: Number(task_id),
            emp_id: Number(currentUser.emp_id),
            report_type,
            report_content,
            step_id,
          }),
        });
      }
      getElementById("report-content-input").value = "";
      await refreshAllData();
      showAlert("Report Submitted", alertMessage);
    } catch (err) {
      showAlert("Submission Error", err?.message || err, true);
    }
  });

  function renderReportLedger() {
    const isCeo = Boolean(currentUser && (currentUser.create_task || currentUser.role === "CEO"));
    const list = getElementById("report-ledger-list");
    const visibleReports = getReportsForAssignedTasks();
    if (!visibleReports.length) {
      list.innerHTML = `<div class="card-meta">No reports found for your assigned tasks.</div>`;
      return;
    }

    // Preserve which task dropdowns are open across periodic re-renders.
    const openTaskIds = new Set(
      [...list.querySelectorAll(".report-task-dropdown[open]")].map((d) => d.dataset.taskId)
    );

    // Group reports by their task, keeping the ledger's newest-first order.
    const groups = [];
    const groupByTaskId = new Map();
    visibleReports.forEach((report) => {
      const key = String(report.db_task_id ?? report.task_id ?? "unknown");
      if (!groupByTaskId.has(key)) {
        const group = {
          taskId: key,
          taskCode: report.task_id || "TSK-?",
          taskTitle: report.task_title || "General Report",
          reports: [],
        };
        groupByTaskId.set(key, group);
        groups.push(group);
      }
      groupByTaskId.get(key).reports.push(report);
    });

    const actionHeader = isCeo ? "<th>Action</th>" : `<th style="display:none;"></th>`;

    list.innerHTML = groups
      .map((group) => {
        const rows = group.reports
          .map(
            (r) => `
          <tr>
            <td><span class="mono-code">${r.record_id}</span></td>
            <td>${escapeHtml(r.step || "—")}</td>
            <td>${escapeHtml(r.report_type)}</td>
            <td>${escapeHtml(r.author_name)}</td>
            <td>${escapeHtml(r.content)}</td>
            <td>${escapeHtml(r.date)}</td>
            <td><span class="status-badge ${r.status === "VERIFIED" ? "completed" : "in-progress"}">${r.status}</span></td>
            ${
              isCeo
                ? `<td><button type="button" class="btn-danger-outline del-rpt-btn" data-rpt-id="${r.db_report_id}">Delete</button></td>`
                : `<td style="display:none;"></td>`
            }
          </tr>`
          )
          .join("");

        const reportWord = group.reports.length === 1 ? "report" : "reports";
        return `
        <details
          class="activity-task-dropdown report-task-dropdown"
          data-task-id="${escapeHtml(group.taskId)}"
          ${openTaskIds.has(group.taskId) ? "open" : ""}
        >
          <summary>
            <span class="activity-task-main">
              <span class="mono-code">${escapeHtml(group.taskCode)}</span>
              <strong class="activity-task-title">${escapeHtml(group.taskTitle)}</strong>
            </span>
            <span class="activity-task-summary-meta">
              <span class="step-progress-pill">${group.reports.length} ${reportWord}</span>
            </span>
          </summary>
          <div class="report-task-details">
            <table class="data-table">
              <thead>
                <tr>
                  <th>Record ID</th>
                  <th>Step</th>
                  <th>Type</th>
                  <th>Author</th>
                  <th>Content</th>
                  <th>Date</th>
                  <th>Status</th>
                  ${actionHeader}
                </tr>
              </thead>
              <tbody>${rows}</tbody>
            </table>
          </div>
        </details>`;
      })
      .join("");

    list.querySelectorAll(".del-rpt-btn").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const report = visibleReports.find(
          (item) => String(item.db_report_id) === String(btn.dataset.rptId)
        );
        const reportName = report
          ? `Report ${report.record_id || btn.dataset.rptId}`
          : `Report #${btn.dataset.rptId}`;
        const confirmed = await confirmDelete(
          reportName,
          "This permanently removes the report record. This action cannot be undone."
        );
        if (!confirmed) return;
        try {
          await apiFetch(`/reports/ledger/${btn.dataset.rptId}`, { method: "DELETE" });
          await refreshAllData();
        } catch (err) {
          showAlert("Delete Failed", err?.message || err, true);
        }
      });
    });
  }

  getElementById("export-reports-csv-btn").addEventListener("click", () => {
    const visibleReports = getReportsForAssignedTasks();
    if (!visibleReports.length) return;
    const headers = ["Record ID", "Task ID", "Task Title", "Type", "Step", "Author", "Content", "Date", "Status"];
    const lines = [
      headers.join(","),
      ...visibleReports.map((report) =>
        [report.record_id, report.task_id, report.task_title, report.report_type, report.step, report.author_name, report.content, report.date, report.status]
          .map((value) => `"${String(value ?? "").replace(/"/g, '""')}"`)
          .join(",")
      ),
    ];
    const blob = new Blob([lines.join("\n")], { type: "text/csv;charset=utf-8;" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = "workflow_reports.csv";
    a.click();
  });

  getElementById("refresh-all-btn").addEventListener("click", refreshAllData);
  getElementById("notification-bell-btn").addEventListener("click", async () => {
    const dd = getElementById("notifications-dropdown");
    const opening = dd.style.display === "none";
    dd.style.display = opening ? "block" : "none";
    getElementById("notification-bell-btn").setAttribute("aria-expanded", String(opening));
    if (opening) {
      if (await refreshNotifications()) await markNotificationsRead();
      else showAlert("Notifications Unavailable", "Could not load notifications. Please try again.", true);
    }
  });

  document.addEventListener("click", (event) => {
    const wrapper = document.querySelector(".notification-wrapper");
    if (wrapper.contains(event.target)) return;
    getElementById("notifications-dropdown").style.display = "none";
    getElementById("notification-bell-btn").setAttribute("aria-expanded", "false");
  });

  getElementById("clear-notifications-btn").addEventListener("click", async () => {
    if (!currentUser) return;
    const confirmed = await confirmDelete(
      "All Notifications",
      "This permanently clears every notification in your notification list.",
      "Clear All"
    );
    if (!confirmed) return;
    const previousNotifications = userNotifications;
    const previousUnreadCount = unreadNotificationCount;
    userNotifications = [];
    unreadNotificationCount = 0;
    renderNotifications();

    try {
      await apiFetch(`/notifications?emp_id=${encodeURIComponent(currentUser.emp_id)}`, {
        method: "DELETE",
      });
    } catch (err) {
      userNotifications = previousNotifications;
      unreadNotificationCount = previousUnreadCount;
      renderNotifications();
      showAlert("Notification Error", extractErrorText(err), true);
    }
  });

  /**
   * Render the notification badge and notification list.
   * @returns {void}
   */
  function renderNotifications() {
    const badge = getElementById("notification-badge");
    badge.textContent = unreadNotificationCount > 99 ? "99+" : String(unreadNotificationCount);
    badge.style.display = unreadNotificationCount > 0 ? "inline-block" : "none";

    const list = getElementById("notifications-list");
    list.classList.toggle("is-empty", userNotifications.length === 0);
    if (!userNotifications.length) {
      list.textContent = "No notifications yet.";
      return;
    }

    list.innerHTML = userNotifications
      .map((notification) => {
        const createdAt = notification.created_at ? new Date(notification.created_at) : null;
        const dateLabel =
          createdAt && !Number.isNaN(createdAt.getTime())
            ? createdAt.toLocaleString("en-GB")
            : "";
        return `
          <article class="notification-item${notification.is_read ? "" : " unread"}">
            <p>${escapeHtml(notification.message)}</p>
            ${dateLabel ? `<time>${escapeHtml(dateLabel)}</time>` : ""}
          </article>`;
      })
      .join("");
  }

  /**
   * Load notifications for the current employee and update the unread badge.
   * @returns {Promise<boolean>}
   */
  async function refreshNotifications() {
    if (!currentUser) return false;
    const employeeId = Number(currentUser.emp_id);
    try {
      const data = await apiFetch(`/notifications?emp_id=${encodeURIComponent(employeeId)}`);
      if (!currentUser || Number(currentUser.emp_id) !== employeeId) return false;
      userNotifications = Array.isArray(data.notifications) ? data.notifications : [];
      unreadNotificationCount = Number(data.unread_count) || 0;
      renderNotifications();
      return true;
    } catch (err) {
      console.error("Notification refresh failed:", err);
      return false;
    }
  }

  /**
   * Mark the current employee's notifications as read on the server.
   * @returns {Promise<boolean>}
   */
  async function markNotificationsRead() {
    if (!currentUser || unreadNotificationCount === 0) return true;
    try {
      await apiFetch(`/notifications/read?emp_id=${encodeURIComponent(currentUser.emp_id)}`, {
        method: "POST",
      });
      userNotifications = userNotifications.map((notification) => ({ ...notification, is_read: true }));
      unreadNotificationCount = 0;
      renderNotifications();
      return true;
    } catch (err) {
      showAlert("Notification Error", extractErrorText(err), true);
      return false;
    }
  }

  /**
   * Escapes text before inserting it into generated HTML.
   * @param {*} value
   * @returns {string}
   */
  function escapeHtml(value) {
    return String(value ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#039;");
  }

  /**
   * Builds a compact avatar label from a person's name.
   * @param {string} name
   * @returns {string}
   */
  function getInitials(name) {
    return String(name || "U")
      .split(/\s+/)
      .slice(0, 2)
      .map((part) => part[0]?.toUpperCase() || "")
      .join("");
  }

  /* ========================================================================
     BOOTSTRAP ON PAGE LOAD
     ======================================================================== */
  applyTheme(localStorage.getItem(THEME_KEY) === "dark");
  const initialContainer = getElementById("bp-steps-container");
  if (initialContainer) {
    if (initialContainer.querySelectorAll(".step-builder-card").length === 0) {
      addBlueprintStepRowToContainer(initialContainer, "", 1, "None");
    } else {
      refreshStepDependencyDropdowns(initialContainer);
    }
  }
})();