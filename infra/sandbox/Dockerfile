FROM python:3.13-slim AS gateway
COPY gateway.py /gateway.py
USER 65534:65534
CMD ["python3", "-I", "-B", "/gateway.py"]

FROM node:24-bookworm AS worker
ENV PLAYWRIGHT_BROWSERS_PATH=/opt/browsers
RUN apt-get update && apt-get install -y --no-install-recommends git python3 ripgrep \
 && npm install -g @openai/codex@0.180.0 @anthropic-ai/claude-code@2.1.358 t3@0.1.18 \
 && npm install --prefix /opt/check playwright@1.66.1 \
 && /opt/check/node_modules/.bin/playwright install --with-deps chromium \
 && chmod -R a+rX /opt/browsers && rm -rf /var/lib/apt/lists/*
COPY smoke.cjs test-browser.cjs /opt/check/
USER node
WORKDIR /home/node
RUN node /opt/check/test-browser.cjs && claude --help | grep -q -- '--dangerously-skip-permissions' \
 && codex exec --help | grep -q -- '--dangerously-bypass-approvals-and-sandbox' \
 && codex app-server --help >/dev/null && t3 --help | grep -q -- '--no-browser'
CMD ["sleep", "infinity"]
