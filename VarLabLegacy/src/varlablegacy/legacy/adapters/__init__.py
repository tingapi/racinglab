"""I/O adapters: MySQL (read-only sessions, SELECT/SHOW only) and the aggregate state store.

Calculations never do I/O themselves; they take data from these adapters so parity tests can run from fixtures.
Credentials are loaded from the file named by ``NEWCALC_DB_CREDS_FILE`` (CLAUDE.md) inside code only.
"""
