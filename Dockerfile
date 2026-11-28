# syntax=docker/dockerfile:1
# Runtime only. The repo is bind-mounted at /app by scripts/mininet-studio,
# so code edits never need a rebuild. Rebuild only when requirements.txt changes.
FROM python:3.11-slim-bookworm
ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONUNBUFFERED=1

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    ca-certificates \
    ethtool \
    git \
    iperf \
    iperf3 \
    iproute2 \
    iputils-ping \
    telnet \
    net-tools \
    openvswitch-switch \
    openvswitch-testcontroller \
    procps \
    socat \
    sudo \
    tcpdump \
    tshark \
    && rm -rf /var/lib/apt/lists/*

RUN ln -sf /usr/bin/ovs-testcontroller /usr/local/bin/controller \
    && ln -sf /usr/bin/ovs-testcontroller /usr/local/bin/ovs-controller \
    && ln -sf /usr/bin/ovs-testcontroller /usr/local/bin/test-controller

RUN git clone --depth 1 https://github.com/mininet/mininet /opt/mininet \
    && cd /opt/mininet \
    && make mnexec \
    && install -m 0755 /opt/mininet/mnexec /usr/local/bin/mnexec \
    && pip install --no-cache-dir . \
    && rm -rf /opt/mininet

COPY mininet-gui-backend/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt

WORKDIR /app/mininet-gui-backend
EXPOSE 8000
CMD ["sh", "-c", "mn -c >/dev/null 2>&1; exec uvicorn mininet_gui_backend.api:app --host ${HOST:-127.0.0.1} --port ${PORT:-8000}"]
