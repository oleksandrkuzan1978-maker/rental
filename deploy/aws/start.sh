#!/bin/bash
# Build and update the application on Amazon Linux 2023.
set -euo pipefail
cd "$(dirname "$0")/../.."
compose=(docker compose --project-directory "$PWD" --env-file .env.docker -f deploy/docker/docker-compose.yml)
"${compose[@]}" config --quiet
"${compose[@]}" build --pull
# Recreate containers, preserving all bind-mounted database and media directories.
"${compose[@]}" down --remove-orphans
"${compose[@]}" up -d --wait db
"${compose[@]}" run --rm --no-deps --user 0:0 web sh -ec '
    mkdir -p /rental/media /rental/staticfiles
    chown -R rental:rental /rental/media /rental/staticfiles
    exec gosu rental sh -ec "python manage.py migrate --noinput && python manage.py createcachetable && python manage.py collectstatic --noinput"
'
"${compose[@]}" up -d --wait
sudo install -m 644 deploy/aws/rental.cron /etc/cron.d/rental
sudo systemctl enable --now crond
"${compose[@]}" ps
