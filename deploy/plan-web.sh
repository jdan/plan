#!/bin/sh
# (Re)start the read-only HTTPS archive container behind kamal-proxy. Run as root.
set -eu
image=python:3.12-alpine
docker pull -q "$image" >/dev/null
docker rm -f plan-web >/dev/null 2>&1 || true
docker run -d --name plan-web --network kamal --restart unless-stopped \
    --read-only --cap-drop ALL --security-opt no-new-privileges --user 65534:65534 \
    --memory 64m --pids-limit 32 \
    -v /opt/plan/web.py:/app/web.py:ro -v /opt/plan/wrap.py:/app/wrap.py:ro -v /opt/plan/favicon.png:/app/favicon.png:ro -v /srv/plan/public:/data:ro \
    "$image" python -I -B /app/web.py /data 8000 >/dev/null
docker exec kamal-proxy kamal-proxy deploy plan-web \
    --host plan.jordanscales.com --target plan-web:8000 --tls --health-check-path /
