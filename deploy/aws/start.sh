#!/bin/bash
# Build and update the application on Amazon Linux 2023.
set -euo pipefail
cd "$(dirname "$0")/../.."
compose=(docker compose --project-directory "$PWD" --env-file .env -f deploy/docker/docker-compose.yml)
test -f .env || { echo 'The .env file is missing from the project root.' >&2; exit 1; }
"${compose[@]}" config --quiet
case "${1:-}" in
  --config-only)
    # Change only Django configuration; do not touch MySQL or user files.
    "${compose[@]}" build web
    "${compose[@]}" up -d --no-deps web
    sudo install -m 644 deploy/aws/rental.cron /etc/cron.d/rental
    "${compose[@]}" ps
    exit 0
    ;;
  "") "${compose[@]}" build --pull ;;
  --no-build)
    # Images loaded with docker load must exist before any containers are stopped.
    while IFS= read -r image; do
      docker image inspect "$image" >/dev/null
    done < <("${compose[@]}" config --images)
    ;;
  *) echo "Usage: bash deploy/aws/start.sh [--no-build|--config-only]" >&2; exit 1 ;;
esac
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
