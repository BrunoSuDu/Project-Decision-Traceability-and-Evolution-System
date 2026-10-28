# Analysis pipeline image: extraction, change-set building and LLM analysis.
# Built by compose.analysis.yaml; its "tests" service mounts ./tests at /app/tests.
FROM python:3.12-slim

# git is the only system dependency
RUN apt-get update \
    && apt-get install -y --no-install-recommends git \
    && rm -rf /var/lib/apt/lists/*

# The analysed repo is mounted from the host, so its owner differs from the
# container user; without this, git refuses to read it ("dubious ownership").
RUN git config --system --add safe.directory '*'

# Compose runs the container as the host user's own uid/gid (HOST_UID/HOST_GID),
# so files written to the mounted output folder stay theirs. Nothing in the image
# depends on a home directory, so any uid works.
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HOME=/tmp

WORKDIR /app

# Dependencies first, so Docker caches this layer when only the code changes
COPY requirements.txt pipeline/
RUN pip install --no-cache-dir -r pipeline/requirements.txt

COPY *.py pipeline/

# Unprivileged default when no uid is supplied; it owns nothing on the host.
USER 10001:10001

# /repo: the git repository to analyse (mounted read-only)
# /data: where results are written (mounted from the host)
ENTRYPOINT ["python", "/app/pipeline/run_analysis.py"]
CMD ["run"]
