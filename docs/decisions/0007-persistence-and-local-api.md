# ADR 0007: Document Persistence and a Local-Only API

- **Status:** Accepted for V1 under the owner's delegated implementation authority (V1 build instruction, 2026-12-31). Open to owner review.
- **Date:** 2026-12-31
- **Decision owners:** Wanger GreenSite project owner (delegated for V1).

## Decision

1. **Storage:** SQLAlchemy Core with one table per entity. Each row has relational keys and one JSON document, which is validated by the domain when read. SQLite is the default; PostgreSQL also works.
2. **Migrations:** Alembic, applied at startup.
3. **API:** FastAPI under `/api/v1`. Requests use dedicated Pydantic schemas. Responses are generated from the domain dataclasses.
4. **Exposure:** the server listens only on the local computer, because there is no authentication.

## Consequences

- Entities can evolve quickly, but values inside documents cannot be queried efficiently in SQL.
- A change to a stored entity's shape needs a data migration, even if no table changes.
- Changing a domain field can change the API response. Separate response schemas are needed before the API has outside users.
- PostgreSQL needs a driver that is not included. psycopg is LGPL-3.0; review it before bundling.

## Revisit when

The API gets outside users, queries need values inside documents, or several people edit the same project.
