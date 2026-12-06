#!/bin/bash
# Run as EC2 user data or: sudo bash deploy/aws/aws_bootstrap.sh
# Amazon Linux 2023 only. Does not clone repositories, format disks or start apps.
set -euo pipefail
if [[ $EUID -ne 0 ]]; then echo "Run this script with sudo." >&2; exit 1; fi
source /etc/os-release
if [[ "$ID" != amzn || "$VERSION_ID" != 2023 ]]; then
  echo "This script supports Amazon Linux 2023 only." >&2; exit 1
fi
dnf install -y docker git python3 tar gzip util-linux cronie
systemctl enable --now docker
systemctl enable --now crond
usermod -aG docker ec2-user
timedatectl set-timezone Europe/Berlin

case "$(uname -m)" in
  x86_64) compose_arch=x86_64; buildx_arch=amd64 ;;
  aarch64) compose_arch=aarch64; buildx_arch=arm64 ;;
  *) echo "Unsupported architecture." >&2; exit 1 ;;
esac
compose_version=v5.6.0
buildx_version=v0.37.1
plugins=/usr/local/lib/docker/cli-plugins
install -d -m 755 "$plugins"
scratch=$(mktemp -d)
trap 'rm -rf -- "$scratch"' EXIT
cd "$scratch"
compose_asset="docker-compose-linux-$compose_arch"
curl --fail --location --retry 3 "https://github.com/docker/compose/releases/download/$compose_version/$compose_asset" -o "$compose_asset"
curl --fail --location --retry 3 "https://github.com/docker/compose/releases/download/$compose_version/$compose_asset.sha256" -o compose.sha256
sha256sum --check compose.sha256
install -m 755 "$compose_asset" "$plugins/docker-compose"

buildx_asset="buildx-$buildx_version.linux-$buildx_arch"
curl --fail --location --retry 3 "https://github.com/docker/buildx/releases/download/$buildx_version/$buildx_asset" -o "$buildx_asset"
curl --fail --location --retry 3 "https://github.com/docker/buildx/releases/download/$buildx_version/checksums.txt" -o buildx.sha256
awk -v asset="$buildx_asset" '$2 == asset {print}' buildx.sha256 > selected.sha256
test -s selected.sha256
sha256sum --check selected.sha256
install -m 755 "$buildx_asset" "$plugins/docker-buildx"
install -d -o ec2-user -g ec2-user /home/ec2-user/rental /home/ec2-user/rental-frontend
docker compose version
docker buildx version
echo "Docker is ready. Reconnect SSH before running Docker without sudo."
echo "Next: copy both projects, configure .env.docker, import your database if needed, then run bash deploy/aws/start.sh."
