# VEXOR NETWORK

A Telegram-based VPN subscription store with a web admin dashboard.
Customer-facing interface is in Persian (RTL).

> **Status:** under active development. See the roadmap below.

## Highlights
- Async Telegram bot (aiogram 3) with inline-keyboard navigation
- Manual bank-transfer payment flow with admin receipt review
- Manual fulfillment workflow: no fake supplier APIs, designed so automatic provisioning can be plugged in later
- VPN configs encrypted at rest (Fernet); passwords hashed with Argon2
- PostgreSQL + SQLAlchemy 2 + Alembic migrations
- Money stored as integer Toman, Rial derived programmatically
- Dockerized (db, migrate, web, bot)

## Tech stack
Python 3.12 · aiogram 3 · FastAPI · SQLAlchemy 2 (async) · Alembic · PostgreSQL · Docker Compose

## Roadmap
- [x] Stage 1: database schema, config, Docker
- [ ] Stage 2: bot navigation and package selection
- [ ] Stage 3: orders and manual payment workflow
- [ ] Stage 4: admin dashboard and authentication
- [ ] Stage 5: procurement and configuration delivery
- [ ] Stage 6: feedback and testimonials
- [ ] Stage 7: support tickets and notifications
- [ ] Stage 8: financial reports and audit logs
- [ ] Stage 9: tests, security review, deployment docs

## Quick start
    cp .env.example .env   # fill in your own values (never commit .env)
    docker compose up --build
