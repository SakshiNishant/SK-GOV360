from pathlib import Path
import secrets

env_file = Path(".env")
lines = env_file.read_text(encoding="utf-8").splitlines()

new_key = secrets.token_urlsafe(48)
found = False

for i, line in enumerate(lines):
    if line.startswith("JWT_SECRET_KEY="):
        lines[i] = f"JWT_SECRET_KEY={new_key}"
        found = True
        break

if not found:
    raise SystemExit("ERROR: JWT_SECRET_KEY not found. No change made.")

env_file.write_text("\n".join(lines) + "\n", encoding="utf-8")
print("JWT SECRET ROTATED SUCCESSFULLY")
