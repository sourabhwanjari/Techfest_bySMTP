"""
Generate a bcrypt hash for ADMIN_PASSWORD_HASH in backend/.env.

Usage (from backend/):
    .venv\\Scripts\\python.exe scripts/hash_password.py
"""

import getpass
import sys

import bcrypt


def main() -> None:
    if len(sys.argv) > 1:
        password = sys.argv[1]
    else:
        password = getpass.getpass("Enter new admin password (hidden): ")
        confirm = getpass.getpass("Confirm admin password: ")
        if password != confirm:
            print("Passwords did not match. Aborting.")
            sys.exit(1)

    if len(password) < 8:
        print("Use a strong password of at least 8 characters.")
        sys.exit(1)

    hashed = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(rounds=12)).decode("utf-8")
    print("\nCopy this line into tech-fest/backend/.env (NEVER commit .env to Git!):")
    print(f"ADMIN_PASSWORD_HASH={hashed}")


if __name__ == "__main__":
    main()
