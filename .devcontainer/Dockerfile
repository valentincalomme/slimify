# Only mise is added here. It installs the other tools, with the versions in .config/mise.toml.
FROM jdxcode/mise:2026.12.21 AS mise

FROM mcr.microsoft.com/devcontainers/base:ubuntu26.04
COPY --from=mise /usr/local/bin/mise /usr/local/bin/mise

# A .venv from outside the container has programs that don't run in here
ENV UV_PROJECT_ENVIRONMENT=/home/vscode/.venv
