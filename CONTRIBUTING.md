# Contributing to ULMS

## Development Standards
- **Python (`backend/` and `sdk/python/`)**: Follow PEP 8, use complete type hints, run `ruff` and `pytest`, and create Alembic migrations for all schema changes.
- **Frontend (`frontend/`)**: Use TypeScript strict mode, Tailwind CSS, reusable components, and explicit loading, empty, and error states.
- **Security**: Never commit private keys, secrets, or `.env` files. Never bypass authorization or state-machine checks.

## Running Checks
- Backend tests: `cd backend && pytest`
- SDK tests: `cd sdk/python && pytest`
- Frontend lint/build: `cd frontend && npm run lint && npm run build`