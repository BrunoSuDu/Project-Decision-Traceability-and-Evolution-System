"""Only the owned PostgreSQL runner sets IACD_TEST_POSTGRES_URL."""

import os
from pathlib import Path
from uuid import uuid4

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url


def database_url(case, directory):
    admin_url = os.environ.get("IACD_TEST_POSTGRES_URL")
    if not admin_url:
        return "sqlite:///" + (Path(directory) / (uuid4().hex + ".sqlite3")).as_posix()
    url = make_url(admin_url)
    if url.host != "127.0.0.1" or url.username != "iacd_test" or url.database != "postgres":
        raise RuntimeError("Tests require the runner's disposable loopback PostgreSQL cluster")
    name = "iacd_test_" + uuid4().hex
    admin = create_engine(url, isolation_level="AUTOCOMMIT")
    with admin.connect() as connection:
        connection.execute(text('CREATE DATABASE "' + name + '"'))
    def cleanup():
        try:
            with admin.connect() as connection:
                connection.execute(text('DROP DATABASE "' + name + '" WITH (FORCE)'))
        finally:
            admin.dispose()
    case.addCleanup(cleanup)
    return url.set(database=name).render_as_string(hide_password=False)
