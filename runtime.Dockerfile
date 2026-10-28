# Member C: one image for the PoC runtime. The Web/API and the worker are the same code
# with different commands (python -m task_runtime web | worker). Built by compose.poc.yaml.
FROM python:3.12-slim

# git: the worker reads the mounted source repository (read-only).
RUN apt-get update \
    && apt-get install -y --no-install-recommends git \
    && rm -rf /var/lib/apt/lists/* \
    && git config --system --add safe.directory '*'

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HOME=/tmp
WORKDIR /app
COPY requirements.txt constraints.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY review_app ./review_app
COPY pipeline/*.py ./pipeline/
COPY task_runtime ./task_runtime

USER 10001:10001
ENTRYPOINT ["python", "-m", "task_runtime"]
CMD ["web", "--host", "0.0.0.0", "--port", "8000"]
