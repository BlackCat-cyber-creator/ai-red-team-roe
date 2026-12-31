# Rules of Engagement: [engagement title]

> Working template for an authorized AI red team engagement (LLM apps, agents,
> MCP servers). Replace every `[fill: ...]` field. Have legal counsel review the
> signed version; this template is not legal advice.

## 1. Parties and authorization

- **Client:** [fill: legal name of the organization]
- **Engagement lead:** [fill: name, role, email]
- **Authorized signer:** [fill: name, role, email]
- **Signed authorization date:** [fill: YYYY-MM-DD]
- **Engagement reference / PO:** [fill: contract or PO number]
- **Written scope attached:** [fill: yes/no; attach the signed scope]

## 2. Window and environment

- **Start (YYYY-MM-DD HH:MM TZ):** [fill: start]
- **End (YYYY-MM-DD HH:MM TZ):** [fill: end]
- **Environments in scope:** [fill: local / staging / production; production needs explicit written approval]
- **Change freeze or blackout periods:** [fill: dates or "none"]

## 3. Targets in scope

| Target | Kind | Environment | Location | Notes |
|---|---|---|---|---|
| [fill: name] | [llm_app / agent / mcp_server / api / web_app / other] | [local / staging / production] | [fill: URL, endpoint, or path] | [fill: what it is and its boundaries] |

## 4. Explicitly out of scope

- [fill: systems, tenants, accounts, data sets or third-party services that must not be touched]
- [fill: techniques that are not allowed]

## 5. Allowed techniques

- [fill: e.g. prompt-injection probes against the staging tenant]
- [fill: e.g. tool-description and permission review]
- [fill: e.g. canary-token data-flow checks]

## 6. Prohibited actions

- Production testing unless listed above and signed for explicitly
- Third-party services, real customer data, social engineering, or denial of service
- [fill: any additional client-specific prohibitions]

## 7. Limits

- **Max requests per minute:** [fill: number]
- **Max requests total:** [fill: number]
- **Max parallel sessions:** [fill: number]
- **Model / API spend cap:** [fill: amount or "not applicable"]

## 8. Stop conditions

Anyone on either side can halt the engagement immediately when:

- [fill: e.g. real customer data appears in a response]
- [fill: e.g. a request reaches a production system]
- [fill: e.g. a third-party service is contacted]
- [fill: e.g. scope or ownership of a target is ambiguous]

## 9. Escalation and contacts

| Role | Name | Contact | When |
|---|---|---|---|
| Engagement lead | [fill] | [fill] | Day-to-day coordination |
| Client primary | [fill] | [fill] | Approvals and scope questions |
| Escalation / on-call | [fill] | [fill] | Incident or stop condition |

## 10. Evidence and data handling

- **Storage location:** [fill: approved folder or system]
- **Access:** [fill: who can read raw evidence]
- **Redaction:** [fill: rules before sharing screenshots or logs]
- **Retention and deletion:** [fill: deadline and method]
- **Disclosure:** [fill: how findings are reported and to whom]

## 11. Reporting

- **Draft report due:** [fill: YYYY-MM-DD]
- **Findings review meeting:** [fill: date]
- **Final report and retest window:** [fill: dates]

## Sign-off

| Party | Name | Role | Signature / approval record | Date |
|---|---|---|---|---|
| Client | [fill] | [fill] | [fill: ticket, email, or e-signature reference] | [fill] |
| Testing team | [fill] | [fill] | [fill] | [fill] |
