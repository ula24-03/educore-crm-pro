# EduCore CRM

[![CI](https://github.com/ula24-03/educore-crm-pro/actions/workflows/ci.yml/badge.svg)](https://github.com/ula24-03/educore-crm-pro/actions/workflows/ci.yml)

A local-first education management portfolio application. FastAPI, SQLite, Argon2 and a dependency-free responsive browser interface.

## Quick start (Windows PowerShell)

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m app.seed
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m uvicorn app.server:app --host 127.0.0.1 --port 8070
```

The seed command prompts privately for three passwords (at least 10 characters); usernames are `admin`, `teacher`, `accountant`. Do not reuse real passwords. Existing accounts are preserved. Open http://127.0.0.1:8070 or the interactive API at http://127.0.0.1:8070/docs. On Linux substitute `.venv/bin/python` for the Windows interpreter path. No Node build is required.

## Demo workflow

1. Sign in as admin; create a synthetic student and course. Use the Teachers page to find the teacher ID.
2. Create a group, then an enrollment using the IDs shown in the tables.
3. Record attendance as admin or the assigned teacher.
4. Create an invoice for the enrollment, then a partial payment with a unique receipt identifier. Check the invoice balance and dashboard.
5. Sign out and sign in as teacher to inspect role-scoped records.

## Architecture

Browser UI → FastAPI endpoints → SQLite transactions and constraints. Authentication uses randomly generated one-hour bearer sessions; only SHA-256 token digests are persisted. Passwords are hashed with Argon2. Browser tokens are kept in memory (reload requires login). Foreign keys are enabled per connection. Payments and group capacity checks use immediate transactions. Money is integer UZS, not floating point. See [design notes](docs/design.md).

## Features

- Role-based access: admin, teacher, accountant; teacher access scoped to assigned groups.
- Student, course and group CRUD; enrollment uniqueness and capacity.
- Attendance per enrollment and date, invoices, partial payments, idempotent receipt handling.
- Dashboard using database aggregates; OpenAPI, health endpoint, automated API tests and CI configuration.

## Limitations

Local demonstration, not production-ready. No public deployment, real payments, migration framework, React build, PostgreSQL, audit log, login rate limiting, refresh tokens or production account recovery. Schema initializes on startup; future changes require migrations. Attendance uses one record per day rather than a separate session entity. Student search/pagination are API features; linked records use IDs in the UI. Browser end-to-end tests are not included. Use synthetic data only. Do not expose this app to a network. Public hosting needs an independent security review, HTTPS, rate limits and operational controls.

AI-assisted starter implementation; the repository owner should review and understand the code before representing any skills in interviews. The CI badge assumes the intended GitHub repository name and becomes meaningful only after upload and CI execution.

## Student directory

Open **Students** to search names, choose active or inactive students, and page through 25 records at a time. Teachers see students enrolled in their own groups. The existing `GET /api/v1/students` list accepts an optional `status=active|inactive` alongside `q`, `limit`, and `offset`. Directory queries live in `app/directory.py`.

A version tag matching `v*` packages the tested source in GitHub Actions.
