# Design notes

```mermaid
erDiagram
  USERS ||--o{ GROUPS : teaches
  USERS ||--o{ TOKENS : owns
  COURSES ||--o{ GROUPS : contains
  STUDENTS ||--o{ ENROLLMENTS : joins
  GROUPS ||--o{ ENROLLMENTS : contains
  ENROLLMENTS ||--o{ ATTENDANCE : records
  ENROLLMENTS ||--o{ INVOICES : billed
  INVOICES ||--o{ PAYMENTS : receives
```

- Attendance KPI = present plus late divided by all recorded attendance entries; zero if none. Excused absences remain in the denominator.
- Revenue = sum of payments, billed = sum of invoices, balance = invoice amount minus payments.
- Unique receipt IDs make identical retried payments safe; reuse with different data is rejected. Transactions serialize balance and capacity checks.
- Teacher sees assigned group records only; accountant cannot mark attendance or modify student records.
- SQLite and vanilla JavaScript were chosen for low setup overhead and low-memory hardware; ORM/migrations and React are future upgrades.

## Interview practice

Explain foreign keys, unique constraints, transactions, SQL injection prevention, Argon2, token hashing, expiry, role vs object authorization, pagination, HTTP 409 vs 422, idempotency, test isolation, CI, database migration strategy, and production security gaps. Implement attendance editing, group search, UI dropdowns, migration support, or a browser test independently and document the changes.
