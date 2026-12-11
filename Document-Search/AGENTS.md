# Repository development standards

Read [requirements](docs/PROJECT.md), [architecture](docs/ARCHITECTURE.md), and the [phase plan](docs/PLAN.md) before changing behavior. Record decisions and verification results in [progress](docs/PROGRESS.md). The current milestone covers documentation. Start implementation phases when requested.

## Planned layout

```text
frontend/src/features/    Document library, search, and chat
backend/app/              API, ingestion, search, RAG, persistence, and adapters
backend/alembic/          Database migrations
backend/tests/            Python unit and integration checks
tests/fixtures/           Small shared PDF, DOCX, TXT, and evaluation fixtures
docs/                     Requirements, architecture, stack, plan, and progress
```

Place the future OpenSearch Compose file at the repository root. Keep frontend features organized by workflow and reusable UI local to the frontend. Keep HTTP handlers thin and move orchestration into the relevant backend module. Keep service-specific clients at the integration boundary. Reuse retrieval for search and RAG.

## Implementation conventions

- Use typed Python interfaces and request and response schemas. Use strict TypeScript and React function components. Validate input at the HTTP and file boundaries and return consistent actionable errors.
- Keep configuration in environment settings, with a documented example introduced during foundation work. Keep credentials, documents, model files, and local service data out of Git. Use synthetic, redistributable fixtures.
- Manage Python with uv and the frontend with npm. Commit lockfiles. Pin the OpenSearch image and record model versions. Review dependencies and licenses for local, no-paid-API operation.
- Make schema changes through Alembic. Preserve existing data and API behavior when adding phases. Document any index mapping change and its rebuild procedure. Keep ingestion, retry, and cleanup safe across interruptions.
- Use Ruff and pytest for Python and ESLint, TypeScript, and the Vite build for the frontend. Add targeted checks for failure and recovery paths. Rerun prior phase acceptance checks and record evidence before marking a phase complete.
