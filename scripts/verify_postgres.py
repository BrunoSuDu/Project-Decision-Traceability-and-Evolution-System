"""Run acceptance against an owned temporary PostgreSQL cluster, without Docker.

Windows prerequisites (project-local, ignored):
npm install --prefix .local/pg-tools --ignore-scripts --no-save --package-lock=false @embedded-postgres/windows-x64@17.10.0-beta.17
On other platforms set POSTGRES_BIN to an installed PostgreSQL bin directory.
No Windows service, GUI, default port, persistent database or system install.
"""

import os
from pathlib import Path
import socket
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import psycopg


def main():
    binary = Path(os.environ.get("POSTGRES_BIN", ROOT / ".local/pg-tools/node_modules/@embedded-postgres/windows-x64/native/bin"))
    suffix = ".exe" if os.name == "nt" else ""
    executables = {name: binary / (name + suffix) for name in ["initdb", "postgres", "pg_ctl"]}
    if any(not path.is_file() for path in executables.values()):
        raise SystemExit("Install the pinned project-local test binaries or set POSTGRES_BIN; see this script's docstring.")
    hidden = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
    prior_url = os.environ.get("IACD_TEST_POSTGRES_URL")
    with tempfile.TemporaryDirectory(prefix="iacd-pg-") as temporary:
        # PostgreSQL's native Windows init scripts can misencode a Unicode
        # installation path. Keep this disposable binary copy on an ASCII path.
        if os.name == "nt" and not str(binary.resolve()).isascii():
            copied = Path(temporary) / "native"
            shutil.copytree(binary.parent, copied)
            binary = copied / "bin"
            executables = {name: binary / (name + suffix) for name in executables}
        data = Path(temporary) / "data"
        initialized = subprocess.run([str(executables["initdb"]), "-D", str(data), "-U", "iacd_test", "--encoding=UTF8", "--locale=C", "--auth=trust"],
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, cwd=temporary, **hidden)
        if initialized.returncode:
            raise RuntimeError("PostgreSQL initdb failed: " + initialized.stdout.decode("utf-8", errors="replace"))
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        server = None
        with (Path(temporary) / "postgres.log").open("w", encoding="utf-8") as log:
            try:
                server = subprocess.Popen([str(executables["postgres"]), "-D", str(data), "-h", "127.0.0.1", "-p", str(port),
                    "-c", "fsync=on", "-c", "max_connections=25"], stdout=log, stderr=subprocess.STDOUT, cwd=temporary, **hidden)
                for _ in range(100):
                    if server.poll() is not None:
                        raise RuntimeError("Owned PostgreSQL process exited during startup")
                    try:
                        with psycopg.connect(host="127.0.0.1", port=port, user="iacd_test", dbname="postgres", connect_timeout=1) as connection:
                            version = connection.execute("SHOW server_version").fetchone()[0]
                        break
                    except psycopg.OperationalError:
                        time.sleep(.1)
                else:
                    raise RuntimeError("Owned PostgreSQL cluster did not become ready")
                os.environ["IACD_TEST_POSTGRES_URL"] = f"postgresql+psycopg://iacd_test@127.0.0.1:{port}/postgres"
                print("Disposable PostgreSQL server:", version, flush=True)
                suite = unittest.defaultTestLoader.discover(str(ROOT / "tests"), top_level_dir=str(ROOT))
                result = unittest.TextTestRunner(verbosity=2).run(suite)
            finally:
                if prior_url is None:
                    os.environ.pop("IACD_TEST_POSTGRES_URL", None)
                else:
                    os.environ["IACD_TEST_POSTGRES_URL"] = prior_url
                if server is not None:
                    if server.poll() is None:
                        stopped = subprocess.run([str(executables["pg_ctl"]), "-D", str(data), "-m", "fast", "-w", "stop"],
                                                 stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=20, **hidden)
                        if stopped.returncode != 0:
                            server.terminate()
                    server.wait(timeout=15)
        print("Owned PostgreSQL cluster stopped; temporary data removed.", flush=True)
        return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
