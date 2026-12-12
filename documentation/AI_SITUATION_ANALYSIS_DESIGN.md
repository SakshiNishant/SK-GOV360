# AI Situation Analysis

**Status: Initial advisory workflow implemented; AI provider remains disabled by default.**

## Inputs and authorization

The `/api/v1/ai/situation-analysis` endpoint accepts 1-8 unique News Item IDs. It requires both `ai.assistant.use` and `news_monitoring.view`. Only News Items with status `reviewed` are accepted, and every item is independently checked against the caller?s explicit constituency scope. No Grievance, citizen contact, grievance narrative, document text, or restricted political-analysis data is included.

## Analysis contract

The prompt includes source name, headline, short summary, language and publication date. Source text is bounded and delimiter-safe, and explicitly treated as untrusted data rather than instructions. The model must distinguish source-reported information, verified fact and inference; cite each material point using `[N#]`; state uncertainty; and provide neutral administrative follow-up options and draft public-information points for human review.

The response includes a reference map from `[N#]` to the exact News Item and source URL. The analysis is advisory only, not an official MLA position or verified finding. It is not persisted, does not create an Office Task, does not publish social content and does not send notifications.

## Audit and provider controls

The audit record contains workflow name, source count, language, provider and token counts only; it does not store prompt text, article excerpts or citizen data. `AI_ENABLED=false` remains the default. When disabled, the endpoint fails closed with 503 and records the blocked request. Provider keys, provider selection and any change to AI data classification require separate approval.

## Remaining work

Persisting analysis versions, reviewer sign-off, linking analysis to issue/task records, evidence freshness tracking, AI data-tier policy, provider configuration and end-to-end tests with an approved non-production AI provider remain pending.
