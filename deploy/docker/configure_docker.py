"""Generate private Docker environment settings without overwriting existing ones."""
from pathlib import Path
import secrets
import os

root = Path(__file__).resolve().parents[2]
destination = root / ".env.docker"
text = Path(__file__).with_name(".env.docker.example").read_text(encoding="utf-8")
for placeholder in ("replace-with-a-long-random-secret", "replace-with-a-random-password", "replace-with-another-random-password"):
    text = text.replace(placeholder, secrets.token_urlsafe(48), 1)
with destination.open("x", encoding="utf-8", newline="\n") as stream:
    stream.write(text)
if os.name != "nt":
    destination.chmod(0o600)
print("Created .env.docker. Set the public host, storage path and SMTP before deployment.")
