"""Init container: wait until PostgreSQL accepts connections, so Web/worker do not crash-loop at startup.

Prints no connection details (DATABASE_URL contains the password), only error types and fixed hints.
"""
import os
import sys
import time

from sqlalchemy import create_engine, text

WRONG_PASSWORD = ("wait-for-db: the database rejected the password. A database volume keeps the password it "
                  "was first created with; see 'Clean reset' in docs/runbooks/K8S_RUNTIME.md")


def main():
    try:
        engine = create_engine(os.environ["DATABASE_URL"], pool_pre_ping=True,
                               connect_args={"connect_timeout": 5})  # one attempt never blocks for long
    except Exception as exc:  # noqa: BLE001 - never echo the URL
        sys.exit(f"wait-for-db: DATABASE_URL is not usable ({type(exc).__name__})")
    deadline = time.monotonic() + int(os.environ.get("DB_WAIT_SECONDS", "180"))
    while True:
        try:
            with engine.connect() as connection:
                connection.execute(text("SELECT 1"))
            print("wait-for-db: database is reachable")
            return
        except Exception as exc:  # noqa: BLE001 - any failure means "not ready yet"
            # Text only: psycopg 3 sets no SQLSTATE for a failure while connecting. The match needs
            # PostgreSQL's English messages (the image default); with another lc_messages a wrong
            # password waits DB_WAIT_SECONDS and then fails with the generic message below.
            if "password authentication failed" in str(exc):
                sys.exit(WRONG_PASSWORD)  # the server is up, so waiting will not help
            if time.monotonic() > deadline:
                sys.exit(f"wait-for-db: database not reachable ({type(exc).__name__})")
            time.sleep(2)


if __name__ == "__main__":
    main()
