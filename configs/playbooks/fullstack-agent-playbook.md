# Full-stack agent playbook

Generalized conventions for AI-assisted full-stack work. Adapt paths to each repository; do not assume this monorepo layout.

## How to use

- Attach this skill when planning, implementing, or testing APIs.
- Prefer existing project patterns over importing new architecture.
- For long API test sessions, read [reference-api-http-testing.md](reference-api-http-testing.md).

## Core engineering standards

### Quality bar

- Production-ready code only: no demo stubs, samples, or mocks left in place.
- SoC, DRY, KISS: small modules, clear boundaries, no cleverness for its own sake.
- Match local and production: externalize config (env, settings files), never hardcode secrets or environment-specific URLs in source.
- Implement only what the user authorized; propose plans before large or ambiguous work.
- **No hardcoded intelligence**: no "smart" behavior implemented as hidden constants, vendor-specific assumptions, brittle keyword maps, or magic thresholds. If business logic needs tuning, make it explicit and configurable (settings, feature flags) and document the decision policy.
- **Real intelligence**: for any decision that depends on inference, ranking, or intent detection, define inputs, outputs, confidence/uncertainty handling, safe fallback behavior, and how correctness is evaluated (tests, examples, metrics).
- **No duplication**: do not copy/paste logic across layers or services. Extract shared policies and utilities once; keep a single source of truth for validation, mapping, and domain rules.
- **Right-sized solutions**: build only what is required. Introduce queues, caches, or eventing only when a concrete production constraint demands it — no speculative frameworks or architecture for its own sake.

### Architecture principles

- **Layering**: UI/components never own domain rules; services coordinate; domain contains business policy; persistence is isolated behind repositories/clients.
- **Contracts**: do not break existing API contracts silently; version or deprecate intentionally; keep error shapes stable.
- **Coupling**: do not leak infrastructure concerns (DB, HTTP clients, env) into domain logic; depend on abstractions at boundaries.
- **Duplication rule**: shared business rules live once. Duplication across endpoints, workers, or hooks is a bug unless explicitly justified.

### Performance and scalability

- **Bounded work**: avoid unbounded reads/writes; enforce pagination and limits; design complexity to be linear in request size where practical.
- **Data access**: prevent N+1 queries; add indexes when queries grow; prefer bulk operations; keep payload sizes under control.
- **Concurrency and backpressure**: use timeouts, rate limits, and concurrency caps; prefer async jobs or queues for long-running work; ensure idempotency for retries.
- **Caching (only when justified)**: introduce caching only with a clear invalidation strategy and measurable benefit; never cache secrets or PII unsafely.
- **Operational readiness**: logs carry request/trace context where the stack supports it; errors use stable codes; outbound calls have timeouts.

### Types and contracts

- Full typing at API boundaries (TypeScript types, Pydantic/DTOs, etc.): no `any` for public contracts.
- Validate inputs at edges; return consistent error shapes and HTTP semantics.
- Keep OpenAPI/GraphQL schema (or equivalent) current when endpoints change.

### Errors, logging, resilience

- Structured logging with context; never log secrets or raw PII.
- Timeouts, retries with backoff, and rate-limit handling for outbound HTTP.
- Graceful degradation when dependencies fail; circuit breakers when appropriate.

### Security and ops

- OWASP-minded validation, authz checks, parameterized data access, CORS and HTTPS in production.
- Migrations safe and reversible per framework norms.
- Secure-by-default: least privilege, safe defaults, rollback-friendly changes compatible with staged rollout.

### Documentation

- JSDoc/docstrings on public surfaces where the project already does so; avoid comment noise.
- Create or update markdown only when the user asked or when a feature requires setup/runbook/env documentation.
- Research current docs and practices when uncertainty is high (prefer authoritative sources).

## Frontend layering (SPA / App Router style)

Adjust directory names to the project. Typical layers:

| Concern | Place (example) |
|--------|------------------|
| Routes/pages | `<app>/` or `<src>/app/` |
| Design system | `<components>/ui/` |
| Feature UI | `<components>/features/<feature>/` |
| Env API base | central env module (e.g. `config/env.ts`) |
| Path constants | `api/endpoints.ts` or equivalent |
| HTTP client | shared client with auth interceptors |
| Domain API | `<services>/<domain>.service.ts` (or `api/` modules) |
| Shared types | `<types>/<domain>.types.ts` |
| Data hooks | `hooks/use-<name>.ts` |

### REST changes

1. Register the path in the central endpoints map.
2. Add/extend typed request/response models aligned with the backend.
3. Add a service method using the shared client and endpoints.
4. Consume from hooks/components via the service, not ad hoc fetches from UI.

### Realtime

- Derive socket/realtime URLs from the same env base as HTTP.
- Isolate connection logic in hooks or small modules; components subscribe through those hooks.

### UI consistency

- Reuse the existing design system; avoid one-off libraries for single screens.
- Match quote style, import order, and Tailwind/class patterns of neighboring files in the same feature folder.
- Preserve props and behaviors of shared components unless all call sites are updated.

## Token-efficient workflows (prompt templates)

Replace bracketed placeholders and `@` paths with the current repo's files.

**R&D / architecture (plan-first)**  
Research `[TECH]` for `[STACK]`. Inspect `[services-dir]` and `[api-dir]`. Produce an implementation plan doc; no production code until the plan is accepted.

**Feature implementation**  
Implement `[FEATURE]` per `[PLAN.md]`. Follow team rules; use the shared API client pattern; match UI patterns in `[feature-components-dir]`.

**New REST surface on the client**  
For `[METHOD] [PATH]`: add endpoint constant, types, service method using the shared client, consistent error handling.

**Surgical fix**  
In `[file]`, only change `[function]` to fix `[BUG]`; no drive-by refactors; mirror local style.

**Production readiness review**  
Before claiming `[FEATURE]` complete: no hardcoded intelligence or duplicated business logic; bounded queries and pagination; idempotency where retries apply; contracts and error shapes stable; no stubs or speculative infra.

**Context reset**  
Summarize progress on `[TASK]`: done, touched files, exact next step for a fresh thread.

**Untrusted spec / client snippets**  
From attached docs: extract intent (flows, data model, routes), separate from snippet syntax, map to repo layout, produce a roadmap without pasting raw snippets; implement from scratch using project patterns.

## HTTP API testing (summary)

- Analyze routes and auth first; build or refresh a ordered test-flow doc.
- Automate happy paths with curl (or project CLI); pause for OTP/tokens.
- Update docs with real request/response examples (redact secrets).
- See [reference-api-http-testing.md](reference-api-http-testing.md) for the full checklist and report shape.

## Checklists

**Before claiming backend work complete**

- Config externalized; errors and logging consistent; types/DTOs validated.
- No duplicated business logic; migrations/scripts follow project norms.
- Performance sanity: no unbounded queries; no N+1; pagination/limits in place; idempotency where retries can happen.
- Operational readiness: logs have request/trace context where supported; errors have stable codes; timeouts on outbound calls.
- No hardcoded intelligence: decision policies are explicit, configurable, and testable.
- Lints/tests the user expects have been considered or run.

**Before claiming frontend work complete**

- Endpoint, types, and service updated; no hardcoded API base URLs.
- UI matches neighboring patterns; no unintended breaking prop changes.
- Permissions/routes follow existing constants/guards.
- No logic leaks: domain/business rules are not duplicated in UI; components consume typed service methods.

---

This playbook intentionally omits project-specific tooling (exact test runners, Docker policy, language-specific commands). Follow the repository's AGENTS/README and user instructions when they conflict with generic guidance.
