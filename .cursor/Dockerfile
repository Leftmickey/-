FROM ubuntu:24.04

ENV DEBIAN_FRONTEND=noninteractive \
    LANG=C.UTF-8 \
    LC_ALL=C.UTF-8 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# System packages:
# - python3 / python3-venv / python3-dev / python3-pip: runtime + venv (ensurepip)
# - python3-tk: Tkinter, required by the desktop GUI (app/gui.py)
# - xvfb: virtual X display so the GUI can run and be tested headlessly
# - fonts-wqy-microhei: CJK font the GUI selects on non-Windows (WenQuanYi Micro Hei)
# - git / curl / ca-certificates: source control and package downloads
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        python3 \
        python3-venv \
        python3-dev \
        python3-pip \
        python3-tk \
        xvfb \
        fonts-wqy-microhei \
        git \
        curl \
        ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# ubuntu:24.04 ships a default non-root "ubuntu" user (uid 1000).
USER ubuntu
