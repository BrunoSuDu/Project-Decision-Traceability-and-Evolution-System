# Pipeline image for the decision-traceability project.
# Step 1 (extraction) only needs Python and git; later steps will add packages
# through requirements.txt without changing the structure of this file.
FROM python:3.12-slim

# git is the only system dependency for now
RUN apt-get update \
    && apt-get install -y --no-install-recommends git \
    && rm -rf /var/lib/apt/lists/*

# The analysed repo is mounted from the host, so its owner differs from the
# container user; without this, git refuses to read it ("dubious ownership").
RUN git config --system --add safe.directory '*'

# Run as a normal user, not root. UID 1000 matches the default user on most
# Linux machines, so files written to the mounted /data folder stay yours.
RUN useradd --create-home --uid 1000 pipeline

WORKDIR /app

# Dependencies first, so Docker caches this layer when only the code changes
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY extract_commits.py .

USER pipeline

# /repo: the git repository to analyse (mounted read-only)
# /data: where results are written (mounted from the host)
ENTRYPOINT ["python", "extract_commits.py"]
CMD ["/repo", "-o", "/data/commits.json"]
