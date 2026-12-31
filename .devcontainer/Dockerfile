# syntax=docker/dockerfile:1
#
# Development container.
#
# Copied from the develop-template repository and owned by this project: add
# whatever this project needs, remove what it does not. There is no shared
# registry image behind it - the only copy that matters is this file.
#
# Toolchain versions are build args (see .devcontainer/compose.yaml).
# Edit the defaults there to pin them for the project.
#
ARG NODE_VERSION=22
ARG DEBIAN_VARIANT=bookworm

FROM node:${NODE_VERSION}-${DEBIAN_VARIANT}

# Re-declare args needed after FROM (args before FROM are out of scope in the stage).
ARG NODE_VERSION
ARG DEBIAN_VARIANT

ARG TZ
ENV TZ="$TZ"

ARG USERNAME=developer

# ---------------------------------------------------------------------------
# Toolchain versions
# ---------------------------------------------------------------------------
# Python is provided by uv (not by apt), so any CPython release can be selected.
ARG PYTHON_VERSION=3.13
ARG GIT_DELTA_VERSION=0.18.2
ARG ZSH_IN_DOCKER_VERSION=1.2.0
ARG CLAUDE_CODE_VERSION=latest
ARG PLAYWRIGHT_VERSION=1.66.1

SHELL ["/bin/bash", "-o", "pipefail", "-c"]

# ---------------------------------------------------------------------------
# Base OS packages
# ---------------------------------------------------------------------------
RUN apt-get update && apt-get install -y --no-install-recommends \
  ca-certificates \
  curl \
  less \
  git \
  procps \
  sudo \
  fzf \
  zsh \
  man-db \
  unzip \
  zip \
  wget \
  gnupg2 \
  iptables \
  ipset \
  iproute2 \
  dnsutils \
  aggregate \
  jq \
  nano \
  vim \
  make \
  build-essential \
  sqlite3 \
  shellcheck \
  && apt-get clean && rm -rf /var/lib/apt/lists/*

# ---------------------------------------------------------------------------
# GitHub CLI (official repository; Debian's package lags behind)
#
# Cloud CLIs (gcloud / az / aws) and terraform are intentionally not installed:
# this template talks to Gemini with an API key. Add them here when a project
# needs them (and add their hosts to firewall-allowlist.txt).
# ---------------------------------------------------------------------------
RUN install -d -m 0755 /usr/share/keyrings && \
  ARCH="$(dpkg --print-architecture)" && \
  curl -fsSL https://cli.github.com/packages/githubcli-archive-keyring.gpg \
    -o /usr/share/keyrings/githubcli-archive-keyring.gpg && \
  chmod 0644 /usr/share/keyrings/githubcli-archive-keyring.gpg && \
  echo "deb [arch=${ARCH} signed-by=/usr/share/keyrings/githubcli-archive-keyring.gpg] https://cli.github.com/packages stable main" \
    > /etc/apt/sources.list.d/github-cli.list && \
  apt-get update && apt-get install -y --no-install-recommends gh \
  && apt-get clean && rm -rf /var/lib/apt/lists/*

# ---------------------------------------------------------------------------
# git-delta (nicer diffs for git / gh)
# ---------------------------------------------------------------------------
RUN ARCH="$(dpkg --print-architecture)" && \
  curl -fsSL -o /tmp/git-delta.deb \
    "https://github.com/dandavison/delta/releases/download/${GIT_DELTA_VERSION}/git-delta_${GIT_DELTA_VERSION}_${ARCH}.deb" && \
  dpkg -i /tmp/git-delta.deb && \
  rm /tmp/git-delta.deb

# ---------------------------------------------------------------------------
# Python toolchain via uv
#
# uv itself, the managed CPython build and uv-installed tools all live outside
# $HOME so they survive a bind-mounted home and are shared by every user.
# ---------------------------------------------------------------------------
# The uv-managed interpreter, its shims and uv-installed tools all live under
# /opt/uv rather than in $HOME, and /opt/uv/bin comes first on PATH. That tree
# is writable by the container user (see the User setup section), so
# `uv tool install` and `uv python install` work without sudo at runtime too.
ENV UV_PYTHON_INSTALL_DIR=/opt/uv/python \
  UV_PYTHON_BIN_DIR=/opt/uv/bin \
  UV_TOOL_DIR=/opt/uv/tools \
  UV_TOOL_BIN_DIR=/opt/uv/bin \
  PATH=/opt/uv/bin:$PATH

RUN curl -LsSf https://astral.sh/uv/install.sh \
    | env UV_INSTALL_DIR=/usr/local/bin INSTALLER_NO_MODIFY_PATH=1 sh && \
  uv --version

# `--default` also creates the bare `python` / `python3` shims in UV_PYTHON_BIN_DIR.
RUN uv python install --default "${PYTHON_VERSION}" && \
  python --version

# Python-based lint / hook tooling, each in its own isolated environment.
RUN uv tool install --python "${PYTHON_VERSION}" pre-commit && \
  uv tool install --python "${PYTHON_VERSION}" ruff && \
  uv tool install --python "${PYTHON_VERSION}" yamllint

# ---------------------------------------------------------------------------
# User setup
# ---------------------------------------------------------------------------
# Rename the image's default `node` user to a language-neutral name.
#
# sudo is limited to the egress firewall script. Unrestricted sudo would let
# anything running as this user (Claude Code included) simply flush the
# firewall, so system packages go in this Dockerfile instead of `sudo apt-get`.
COPY --chmod=0755 init-firewall.sh /usr/local/bin/init-firewall.sh
COPY --chmod=0644 firewall-allowlist.txt /usr/local/etc/firewall-allowlist.txt
RUN usermod -l ${USERNAME} -d /home/${USERNAME} -m node && \
  groupmod -n ${USERNAME} node && \
  echo "${USERNAME} ALL=(root) NOPASSWD: /usr/local/bin/init-firewall.sh" > /etc/sudoers.d/${USERNAME} && \
  chmod 0440 /etc/sudoers.d/${USERNAME}

# Ensure the non-root user owns the shared npm prefix.
#
# The /node_modules symlink is what makes the globally installed packages
# resolvable from an ESM config such as eslint.config.mjs: NODE_PATH only
# applies to CommonJS `require`, while ESM resolution walks `node_modules`
# directories up to the filesystem root. A project's own /workspace/node_modules
# still takes precedence.
RUN mkdir -p /usr/local/share/npm-global/lib/node_modules && \
  chown -R ${USERNAME}:${USERNAME} /usr/local/share && \
  ln -s /usr/local/share/npm-global/lib/node_modules /node_modules

# /opt/uv is owned by the container user so that `uv python install` and
# `uv tool install` work without sudo.
RUN chown -R ${USERNAME}:${USERNAME} /opt/uv

# Persist shell history across container rebuilds (see the mount in devcontainer.json).
RUN mkdir -p /commandhistory && \
  touch /commandhistory/.bash_history && \
  chown -R ${USERNAME}:${USERNAME} /commandhistory

# Workspace and per-user config directories.
#
# .claude is created here on purpose: compose.yaml mounts a named volume over it,
# and Docker seeds a fresh volume with the ownership of the directory that
# already exists in the image. Without this it would be root-owned and
# `claude` could not save its login.
RUN mkdir -p \
    /workspace \
    /home/${USERNAME}/.claude \
    /home/${USERNAME}/.cache && \
  chown -R ${USERNAME}:${USERNAME} /workspace /home/${USERNAME}

# Debian's /etc/profile hard-resets PATH for login shells (and /etc/zsh/zprofile
# sources it), which would drop the npm global bin dir set below. Re-add it for
# every shell flavour.
RUN printf '%s\n' \
    'export PATH="/opt/uv/bin:/usr/local/share/npm-global/bin:$HOME/.local/bin:$PATH"' \
    > /etc/profile.d/10-devcontainer-path.sh && \
  chmod 0644 /etc/profile.d/10-devcontainer-path.sh

# Help tooling detect that it is running inside the dev container.
ENV DEVCONTAINER=true
WORKDIR /workspace

USER ${USERNAME}

# ---------------------------------------------------------------------------
# Node global tooling
#
# NODE_PATH lets a project resolve these globally installed packages (e.g. a
# flat eslint.config.mjs importing @eslint/js) before it has its own node_modules.
# ---------------------------------------------------------------------------
ENV NPM_CONFIG_PREFIX=/usr/local/share/npm-global \
  NODE_PATH=/usr/local/share/npm-global/lib/node_modules \
  PATH=/usr/local/share/npm-global/bin:/home/${USERNAME}/.local/bin:$PATH

RUN npm install -g \
    @anthropic-ai/claude-code@${CLAUDE_CODE_VERSION} \
    eslint \
    @eslint/js \
    globals \
    typescript-eslint \
    prettier \
    playwright@${PLAYWRIGHT_VERSION} \
  && npm cache clean --force

# ---------------------------------------------------------------------------
# Browser for end-to-end checks (verify skill: scripts/verify/e2e-smoke.cjs)
#
# The system libraries Chromium needs are installed as root; the browser itself
# goes into the user's cache. Both happen at build time, when the egress
# firewall is not yet active.
# ---------------------------------------------------------------------------
USER root
RUN /usr/local/share/npm-global/bin/playwright install-deps chromium \
  && apt-get clean && rm -rf /var/lib/apt/lists/*
USER ${USERNAME}
RUN playwright install chromium

# ---------------------------------------------------------------------------
# Shell
# ---------------------------------------------------------------------------
ENV SHELL=/bin/zsh \
  EDITOR=nano \
  VISUAL=nano

RUN sh -c "$(wget -O- https://github.com/deluan/zsh-in-docker/releases/download/v${ZSH_IN_DOCKER_VERSION}/zsh-in-docker.sh)" -- \
  -p git \
  -p fzf \
  -a "source /usr/share/doc/fzf/examples/key-bindings.zsh" \
  -a "source /usr/share/doc/fzf/examples/completion.zsh" \
  -a "export PROMPT_COMMAND='history -a' && export HISTFILE=/commandhistory/.bash_history" \
  -x

# Same history persistence for bash.
RUN echo "export PROMPT_COMMAND='history -a' && export HISTFILE=/commandhistory/.bash_history" \
  >> /home/${USERNAME}/.bashrc
