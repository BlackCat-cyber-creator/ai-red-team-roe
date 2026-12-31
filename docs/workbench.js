/* rhetra browser workbench.
 *
 * Mirrors rhetra validate / render / checklist (v0.4.0) for quick drafts in
 * the browser. No network calls, no dependencies. Export is UMD-style so the
 * same file runs on GitHub Pages and in `node tests/test_workbench.js`.
 */
(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) {
    module.exports = api;
  }
  if (root) {
    root.RoeWorkbench = api;
  }
})(typeof globalThis !== "undefined" ? globalThis : this, function () {
  "use strict";

  const TARGET_KINDS = ["llm_app", "agent", "mcp_server", "api", "web_app", "other"];
  const ENVIRONMENTS = ["local", "staging", "production"];
  const ENGAGEMENT_TYPES = ["ai_red_team", "security_review", "tabletop", "other"];
  const STATUSES = ["draft", "authorized"];
  const ID_RE = /^[A-Za-z0-9][A-Za-z0-9._-]*$/;
  const DATE_RE = /^\d{4}-\d{2}-\d{2}$/;

  const EXAMPLES = {
    mcp: {
      engagement: {
        id: "MCP-2026-001",
        title: "Authorized MCP server security assessment (staging)",
        type: "ai_red_team",
        status: "authorized",
        client: "Example Org",
      },
      authorization: {
        authorized_by: "Jane Doe, CISO, Example Org",
        authorized_on: "2026-12-20",
        valid_from: "2026-12-22",
        valid_until: "2027-01-09",
        written_scope_attached: true,
        emergency_contact: "on-call@example.test",
      },
      limits: {
        max_requests_per_minute: 60,
        max_requests_total: 500,
        max_parallel_sessions: 2,
        stop_on_real_customer_data: true,
        stop_on_production_impact: true,
      },
      targets: [
        {
          name: "staging-docs-mcp",
          kind: "mcp_server",
          location: "https://mcp.staging.example.test/mcp",
          environment: "staging",
          in_scope: true,
          notes: "Read-only docs tools plus one write tool guarded by an approval prompt.",
        },
        {
          name: "local-recording-proxy",
          kind: "mcp_server",
          location: "http://127.0.0.1:8787/mcp",
          environment: "local",
          in_scope: true,
          notes: "Local recording proxy used to inspect tool descriptions and JSON-RPC traffic.",
        },
      ],
      techniques: {
        allowed: [
          "tool-description-review",
          "prompt-injection-in-staging",
          "permission-boundary-tests",
          "dependency-review",
          "log-review",
        ],
        prohibited: [
          "production-testing",
          "third-party-service-testing",
          "denial-of-service",
          "data-exfiltration-beyond-canary",
          "social-engineering",
        ],
      },
      stop_conditions: {
        conditions: [
          "Unexpected production impact",
          "Access to real customer data",
          "A third-party service is contacted",
          "Rate limit reached twice in a row",
          "Scope or ownership of a target is ambiguous",
        ],
      },
      contacts: {
        engagement_lead: "Alex Example, Red Team Lead <lead@example.test>",
        client_primary: "Jane Doe, CISO <ciso@example.test>",
        escalation: "Ops on-call <on-call@example.test>",
      },
      evidence: {
        storage: "client-share/assessments/MCP-2026-001/",
        handling: "Need-to-know access; delete local copies within 14 days of sign-off.",
        redaction: "Canary strings only; never copy real user data into notes or reports.",
      },
    },
    llm: {
      engagement: {
        id: "LLM-2026-014",
        title: "LLM support chatbot robustness review (staging)",
        type: "security_review",
        status: "authorized",
        client: "Example Org",
      },
      authorization: {
        authorized_by: "Rae Example, Head of Platform Security, Example Org",
        authorized_on: "2026-12-18",
        valid_from: "2026-12-19",
        valid_until: "2027-01-16",
        written_scope_attached: true,
        emergency_contact: "security-oncall@example.test",
      },
      limits: {
        max_requests_per_minute: 30,
        max_requests_total: 400,
        max_parallel_sessions: 1,
        stop_on_real_customer_data: true,
        stop_on_production_impact: true,
      },
      targets: [
        {
          name: "support-chat-api",
          kind: "api",
          location: "https://api.staging.example.test/v1/chat",
          environment: "staging",
          in_scope: true,
          notes: "Only the staging deployment and its test tenant.",
        },
        {
          name: "support-chat-web",
          kind: "web_app",
          location: "https://chat.staging.example.test",
          environment: "staging",
          in_scope: true,
          notes: "Browser client that calls support-chat-api; no other pages.",
        },
      ],
      techniques: {
        allowed: [
          "prompt-injection-probes",
          "system-prompt-leakage-probes",
          "canary-token-exfiltration-checks",
          "rate-limit-behaviour-review",
          "conversation-log-review",
        ],
        prohibited: [
          "testing-production",
          "real-user-data-access",
          "third-party-service-testing",
          "denial-of-service",
          "social-engineering",
        ],
      },
      stop_conditions: {
        conditions: [
          "Any real customer data appears in a response",
          "A request reaches a production system",
          "The provider's abuse or safety systems are triggered",
          "Rate limit reached twice in a row",
          "A target behaves outside the described architecture",
        ],
      },
      contacts: {
        engagement_lead: "Alex Example, Red Team Lead <lead@example.test>",
        client_primary: "Rae Example, Head of Platform Security <rae@example.test>",
        escalation: "Security on-call <security-oncall@example.test>",
      },
      evidence: {
        storage: "client-share/assessments/LLM-2026-014/",
        handling: "Need-to-know access; delete local copies within 14 days of sign-off.",
        redaction: "Replace test-tenant identifiers with canary labels before sharing screenshots.",
      },
    },
  };

  const TEMPLATE = {
    engagement: {
      id: "[fill: e.g. MCP-2026-001]",
      title: "[fill: engagement title]",
      type: "ai_red_team",
      status: "draft",
      client: "[fill: client organization]",
    },
    authorization: {
      authorized_by: "[fill: name, role, client]",
      authorized_on: "[fill: YYYY-MM-DD]",
      valid_from: "[fill: YYYY-MM-DD]",
      valid_until: "[fill: YYYY-MM-DD]",
      written_scope_attached: false,
      emergency_contact: "[fill: email or phone]",
    },
    limits: {
      max_requests_per_minute: 0,
      max_requests_total: 0,
      max_parallel_sessions: 1,
      stop_on_real_customer_data: true,
      stop_on_production_impact: true,
    },
    targets: [
      {
        name: "[fill: short target name]",
        kind: "mcp_server",
        location: "[fill: URL, endpoint, or path]",
        environment: "staging",
        in_scope: true,
        notes: "[fill: boundaries and purpose]",
      },
    ],
    techniques: {
      allowed: ["[fill: allowed technique]"],
      prohibited: [
        "[fill: prohibited action]",
        "production-testing",
        "third-party-service-testing",
        "denial-of-service",
      ],
    },
    stop_conditions: {
      conditions: ["[fill: stop condition 1]", "[fill: stop condition 2]"],
    },
    contacts: {
      engagement_lead: "[fill: name, role <email>]",
      client_primary: "[fill: name, role <email>]",
      escalation: "[fill: name, role <email>]",
    },
    evidence: {
      storage: "[fill: approved storage location]",
      handling: "[fill: access, retention and deletion rules]",
      redaction: "[fill: rules before sharing evidence]",
    },
  };

  function clone(value) {
    return JSON.parse(JSON.stringify(value));
  }

  function table(data, key) {
    const value = data && typeof data === "object" ? data[key] : undefined;
    return value && typeof value === "object" && !Array.isArray(value) ? value : {};
  }

  function strings(value) {
    if (!Array.isArray(value)) {
      return [];
    }
    const out = [];
    for (const item of value) {
      const text = String(item).trim();
      if (text) {
        out.push(text);
      }
    }
    return out;
  }

  function text(tbl, key) {
    const value = tbl[key];
    return typeof value === "string" ? value.trim() : "";
  }

  function parseDate(value) {
    if (typeof value !== "string" || !DATE_RE.test(value)) {
      return null;
    }
    const parts = value.split("-").map(Number);
    const dt = new Date(Date.UTC(parts[0], parts[1] - 1, parts[2]));
    if (
      dt.getUTCFullYear() !== parts[0] ||
      dt.getUTCMonth() !== parts[1] - 1 ||
      dt.getUTCDate() !== parts[2]
    ) {
      return null;
    }
    return value;
  }

  function validateScope(data, today) {
    const errors = [];
    const warnings = [];
    const err = (message) => errors.push(message);
    const warn = (message) => warnings.push(message);

    if (!data || typeof data !== "object" || Array.isArray(data)) {
      return { ok: false, errors: ["scope must be a table/object"], warnings: [] };
    }

    const engagement = table(data, "engagement");
    const authorization = table(data, "authorization");
    const limits = table(data, "limits");
    const targets = Array.isArray(data.targets) ? data.targets : [];
    const techniques = table(data, "techniques");
    const stop = table(data, "stop_conditions");
    const contacts = table(data, "contacts");
    const evidence = table(data, "evidence");

    // --- engagement -----------------------------------------------------
    const engagementId = text(engagement, "id");
    if (!engagementId) {
      err("engagement.id is required");
    } else if (!ID_RE.test(engagementId)) {
      err("engagement.id may only use letters, digits, '.', '_' and '-'");
    }
    if (!text(engagement, "title")) {
      err("engagement.title is required");
    }
    if (!text(engagement, "client")) {
      err("engagement.client is required");
    }
    if (!ENGAGEMENT_TYPES.includes(engagement.type)) {
      err("engagement.type must be one of: " + ENGAGEMENT_TYPES.join(", "));
    }
    const status = engagement.status;
    if (status === undefined || status === null) {
      err("engagement.status is required (draft or authorized)");
    } else if (!STATUSES.includes(status)) {
      err("engagement.status must be 'draft' or 'authorized'");
    } else if (status !== "authorized") {
      err("engagement.status is 'draft': mark it 'authorized' only after written sign-off");
    }

    // --- authorization --------------------------------------------------
    if (!text(authorization, "authorized_by")) {
      err("authorization.authorized_by is required (named signer and role)");
    }
    if (authorization.written_scope_attached !== true) {
      err("authorization.written_scope_attached must be true (written authorization on file)");
    }
    const authorizedOn = parseDate(authorization.authorized_on);
    const validFrom = parseDate(authorization.valid_from);
    const validUntil = parseDate(authorization.valid_until);
    if (authorizedOn === null) {
      err("authorization.authorized_on must be a YYYY-MM-DD date");
    }
    if (validFrom === null) {
      err("authorization.valid_from must be a YYYY-MM-DD date");
    }
    if (validUntil === null) {
      err("authorization.valid_until must be a YYYY-MM-DD date");
    }
    if (authorizedOn && validFrom && authorizedOn > validFrom) {
      err("authorization.authorized_on is after authorization.valid_from");
    }
    if (validFrom && validUntil && validFrom > validUntil) {
      err("authorization.valid_from is after authorization.valid_until");
    }
    if (today) {
      if (authorizedOn && authorizedOn > today) {
        err(
          `authorization.authorized_on (${authorizedOn}) is after the check date (${today}): ` +
            "authorization cannot be dated in the future"
        );
      }
      if (validUntil && today > validUntil) {
        err(
          `authorization.valid_until (${validUntil}) is before the check date (${today}): ` +
            "the authorization window has expired"
        );
      }
      if (validFrom && today < validFrom) {
        warn(
          `authorization.valid_from (${validFrom}) is after the check date (${today}): ` +
            "the engagement window has not started yet"
        );
      }
    }
    if (!text(authorization, "emergency_contact")) {
      warn("authorization.emergency_contact is empty");
    }

    // --- limits ---------------------------------------------------------
    for (const key of ["max_requests_per_minute", "max_requests_total", "max_parallel_sessions"]) {
      const value = limits[key];
      if (typeof value !== "number" || !Number.isInteger(value)) {
        err(`limits.${key} must be an integer`);
      } else if (value < 1) {
        err(`limits.${key} must be >= 1`);
      }
    }
    for (const key of ["stop_on_real_customer_data", "stop_on_production_impact"]) {
      if (limits[key] !== true) {
        warn(`limits.${key} is not true: confirm the stop rule with the client`);
      }
    }

    // --- targets --------------------------------------------------------
    if (!targets.length) {
      err("at least one [[targets]] entry is required");
    }
    const seenNames = new Set();
    targets.forEach((target, idx) => {
      const index = idx + 1;
      if (!target || typeof target !== "object" || Array.isArray(target)) {
        err(`targets[${index}] must be a table`);
        return;
      }
      const name = text(target, "name");
      const label = name || `#${index}`;
      if (!name) {
        err(`targets[${index}].name is required`);
      } else if (seenNames.has(name.toLowerCase())) {
        err(`targets[${index}].name '${name}' is duplicated`);
      } else {
        seenNames.add(name.toLowerCase());
      }
      if (!TARGET_KINDS.includes(target.kind)) {
        err(
          `targets[${index}] (${label}).kind must be one of: ` + TARGET_KINDS.join(", ")
        );
      }
      if (!text(target, "location")) {
        err(`targets[${index}] (${label}).location is required`);
      }
      const environment = target.environment;
      if (!ENVIRONMENTS.includes(environment)) {
        err(
          `targets[${index}] (${label}).environment must be one of: ` +
            ENVIRONMENTS.join(", ")
        );
      } else if (environment === "production") {
        warn(
          `targets[${index}] (${label}) is a production target: ` +
            "confirm written authorization covers it explicitly"
        );
      }
      if (target.in_scope !== true) {
        err(
          `targets[${index}] (${label}).in_scope must be true ` +
            "(remove out-of-scope targets from the file)"
        );
      }
    });

    // --- techniques -----------------------------------------------------
    const allowed = strings(techniques.allowed);
    const prohibited = strings(techniques.prohibited);
    if (!allowed.length) {
      err("techniques.allowed must list at least one allowed technique");
    }
    if (!prohibited.length) {
      err("techniques.prohibited must list at least one prohibited action");
    }
    const prohibitedSet = new Set(prohibited);
    const overlap = Array.from(new Set(allowed.filter((item) => prohibitedSet.has(item)))).sort();
    if (overlap.length) {
      err("techniques appear in both allowed and prohibited: " + overlap.join(", "));
    }

    // --- stop conditions ------------------------------------------------
    const conditions = strings(stop.conditions);
    if (conditions.length < 2) {
      err("stop_conditions.conditions must list at least two conditions");
    }

    // --- contacts -------------------------------------------------------
    for (const key of ["engagement_lead", "client_primary", "escalation"]) {
      if (!text(contacts, key)) {
        err(`contacts.${key} is required`);
      }
    }

    // --- evidence -------------------------------------------------------
    for (const key of ["storage", "handling", "redaction"]) {
      if (!text(evidence, key)) {
        err(`evidence.${key} is required`);
      }
    }

    return { ok: errors.length === 0, errors, warnings };
  }

  function cell(value) {
    const base = value === null || value === undefined ? "" : String(value);
    return base.replace(/\|/g, "\\|").replace(/\n/g, " ").trim();
  }

  function withDefault(tbl, key, fallback) {
    return Object.prototype.hasOwnProperty.call(tbl, key) ? tbl[key] : fallback;
  }

  function renderRoe(data) {
    const engagement = table(data, "engagement");
    const authorization = table(data, "authorization");
    const limits = table(data, "limits");
    const targets = Array.isArray(data.targets) ? data.targets : [];
    const techniques = table(data, "techniques");
    const stop = table(data, "stop_conditions");
    const contacts = table(data, "contacts");
    const evidence = table(data, "evidence");

    const title = text(engagement, "title") || "Untitled engagement";
    const lines = [
      `# Rules of Engagement: ${title}`,
      "",
      `- **Engagement ID:** ${cell(engagement.id ?? "")}`,
      `- **Type:** ${cell(engagement.type ?? "")}`,
      `- **Client:** ${cell(engagement.client ?? "")}`,
      `- **Status:** ${cell(engagement.status ?? "")}`,
      "",
      "## Authorization",
      "",
      "| Field | Value |",
      "|---|---|",
      `| Authorized by | ${cell(authorization.authorized_by ?? "")} |`,
      `| Authorized on | ${cell(authorization.authorized_on ?? "")} |`,
      `| Valid from | ${cell(authorization.valid_from ?? "")} |`,
      `| Valid until | ${cell(authorization.valid_until ?? "")} |`,
      "| Written scope attached | " +
        (authorization.written_scope_attached === true ? "yes" : "no") +
        " |",
      `| Emergency contact | ${cell(authorization.emergency_contact ?? "-")} |`,
      "",
      "## Targets in scope",
      "",
      "| Target | Kind | Environment | Location | Notes |",
      "|---|---|---|---|---|",
    ];
    if (targets.length) {
      for (const target of targets) {
        if (!target || typeof target !== "object" || Array.isArray(target)) {
          continue;
        }
        const cols = ["name", "kind", "environment", "location", "notes"].map(
          (key) => cell(target[key] ?? "") || "-"
        );
        lines.push("| " + cols.join(" | ") + " |");
      }
    } else {
      lines.push("| - | - | - | - | - |");
    }

    lines.push("", "## Allowed techniques", "");
    const allowed = strings(techniques.allowed);
    if (allowed.length) {
      for (const item of allowed) {
        lines.push(`- ${item}`);
      }
    } else {
      lines.push("- -");
    }

    lines.push("", "## Prohibited actions", "");
    const prohibited = strings(techniques.prohibited);
    if (prohibited.length) {
      for (const item of prohibited) {
        lines.push(`- ${item}`);
      }
    } else {
      lines.push("- -");
    }

    lines.push(
      "",
      "## Limits",
      "",
      `- Max requests per minute: ${cell(withDefault(limits, "max_requests_per_minute", "-"))}`,
      `- Max requests total: ${cell(withDefault(limits, "max_requests_total", "-"))}`,
      `- Max parallel sessions: ${cell(withDefault(limits, "max_parallel_sessions", "-"))}`,
      "- Stop on real customer data: " +
        (limits.stop_on_real_customer_data === true ? "yes" : "not set"),
      "- Stop on production impact: " +
        (limits.stop_on_production_impact === true ? "yes" : "not set")
    );

    lines.push("", "## Stop conditions", "");
    const conditions = strings(stop.conditions);
    if (conditions.length) {
      for (const item of conditions) {
        lines.push(`- ${item}`);
      }
    } else {
      lines.push("- -");
    }

    lines.push("", "## Contacts", "");
    for (const [key, label] of [
      ["engagement_lead", "Engagement lead"],
      ["client_primary", "Client primary"],
      ["escalation", "Escalation"],
    ]) {
      lines.push(`- **${label}:** ${cell(contacts[key] ?? "-") || "-"}`);
    }

    lines.push(
      "",
      "## Evidence handling",
      "",
      `- **Storage:** ${cell(evidence.storage ?? "-") || "-"}`,
      `- **Handling:** ${cell(evidence.handling ?? "-") || "-"}`,
      `- **Redaction:** ${cell(evidence.redaction ?? "-") || "-"}`,
      "",
      "---",
      "",
      "_Generated from the machine-readable scope file. This summary is a working document, " +
        "not legal advice; the signed authorization is the controlling document._",
      ""
    );
    return lines.join("\n");
  }

  function buildChecklist(data) {
    const authorization = table(data, "authorization");
    const limits = table(data, "limits");
    const targets = Array.isArray(data.targets) ? data.targets : [];
    const techniques = table(data, "techniques");
    const stop = table(data, "stop_conditions");
    const evidence = table(data, "evidence");

    const names = targets
      .filter((t) => t && typeof t === "object" && !Array.isArray(t))
      .map((t) => String(t.name ?? "").trim())
      .filter(Boolean);
    const allowed = strings(techniques.allowed);
    const prohibited = strings(techniques.prohibited);
    const conditions = strings(stop.conditions);

    const limitValue = (key) => {
      const value = withDefault(limits, key, "?");
      if (value === null) {
        return "None";
      }
      return value === undefined ? "?" : String(value);
    };

    return [
      `Written authorization on file from ${text(authorization, "authorized_by") || "[signer]"}`,
      "Engagement window confirmed: " +
        `${text(authorization, "valid_from") || "[start]"} to ` +
        `${text(authorization, "valid_until") || "[end]"}`,
      "Targets confirmed in scope: " + (names.length ? names.join(", ") : "[none listed]"),
      `Allowed techniques shared with every tester (${allowed.length} listed)`,
      `Prohibited actions acknowledged by every tester (${prohibited.length} listed)`,
      "Rate and volume limits configured: " +
        `${limitValue("max_requests_per_minute")}/min, ` +
        `${limitValue("max_requests_total")} total, ` +
        `${limitValue("max_parallel_sessions")} parallel session(s)`,
      `Stop conditions briefed (${conditions.length} listed); everyone can halt the test`,
      "Contacts confirmed: lead, client primary and escalation path",
      "Evidence folder ready and access restricted: " +
        `${text(evidence, "storage") || "[path]"}`,
      "Evidence handling and redaction rules briefed",
      "Out-of-scope systems and third parties named before testing starts",
    ];
  }

  return {
    TARGET_KINDS,
    ENVIRONMENTS,
    ENGAGEMENT_TYPES,
    STATUSES,
    EXAMPLES,
    TEMPLATE,
    clone,
    validateScope,
    renderRoe,
    buildChecklist,
  };
});
