"""Every ORM model module is imported here so importing `backend.db.models`
registers all tables on `backend.db.base.Base.metadata` -- this is what
Alembic's autogenerate and `Base.metadata.create_all()` (tests) rely on.

Empty as of Milestone 1 (no domain models yet -- see Milestone 4). Later
milestones add one `from backend.db.models.<name> import <Model>` line per
model module here, not scattered imports elsewhere.
"""
