# Reference: HTTP API integration testing (curl)

Technology-agnostic companion to the main skill. Use when running manual or agent-driven API passes against a running backend.

## Principles

1. Non-invasive: update test-flow docs and reports only; do not change application source unless the user explicitly asked for fixes.
2. Dependency-aware: discover auth and entity-creation order; stop if a critical dependency fails.
3. Failure-resilient: continue after non-critical failures; stop on auth failure, DB outage, or broken core setup.
4. Documentation-first: maintain or create a test-flow document with endpoints, placeholders for IDs, and expected status codes.

## Pre-flight

- Map routes (framework-specific: decorators, routers, OpenAPI, etc.).
- Identify auth: JWT, refresh, API key, OAuth, OTP.
- Confirm base URL, test credentials, and whether OTP/user input is required.

## Auth session

- Obtain token; store in session; on 401, refresh or re-login if supported.
- Pause and ask the user for OTP or token when automation cannot proceed.

## Execution loop (per endpoint)

1. Substitute IDs from prior responses into path/body.
2. Send request (example shape):

```bash
curl -sS -X METHOD \
  -H "Authorization: Bearer ${TOKEN}" \
  -H "Content-Type: application/json" \
  -d '{"key":"value"}' \
  "${BASE_URL}/api/v1/resource"
```

3. Record status, body, timing if useful; validate against expected code and schema.
4. Extract new IDs for downstream calls.
5. Update the test-flow doc with real examples (redact secrets).

## Error-case sampling

When the test plan calls for it: missing fields, invalid types, 404, 401/403, validation errors. Do not fuzz production.

## Report

Use a short markdown report: environment, base URL, counts, pass/fail per module, failures with status and next action. Filename pattern: `API_TEST_REPORT_YYYYMMDD_HHMMSS.md`.

## Multi-environment

Never run destructive flows against production without explicit approval. Prefer isolated test accounts per environment.
