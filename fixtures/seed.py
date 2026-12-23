#!/usr/bin/env python3
"""
Seed script — bootstraps test users and fixture data.

Customize the endpoints, payloads, and logic below to match your
platform's API. This script is idempotent: re-running it skips
already-existing users.

Usage:
    python fixtures/seed.py
    # or with custom URL:
    APP_URL=http://localhost:9090 python fixtures/seed.py
"""

import json
import os
import sys

import httpx

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from envfile import load_env_file

load_env_file()

APP_URL = os.environ.get("APP_URL", "http://localhost:18080")
FIXTURES_DIR = os.path.dirname(os.path.abspath(__file__))


def load_users() -> dict:
    with open(os.path.join(FIXTURES_DIR, "users.json")) as f:
        return json.load(f)


def login(client: httpx.Client, username: str, password: str) -> str:
    """
    Log in and return an access token.
    >>> Customize the endpoint and payload for your platform. <<<
    """
    resp = client.post("/api/auth/login", json={
        "username": username,
        "password": password,
    })
    resp.raise_for_status()
    return resp.json()["access_token"]


def create_user(client: httpx.Client, token: str, user: dict) -> bool:
    """
    Create a test user. Returns True if created, False if already exists.
    >>> Customize the endpoint and payload for your platform. <<<
    """
    resp = client.post(
        "/api/auth/users",
        json=user,
        headers={"Authorization": f"Bearer {token}"},
    )
    if resp.status_code == 409:
        print(f"  User '{user['username']}' already exists — skipping")
        return False
    resp.raise_for_status()
    print(f"  Created user '{user['username']}' (role: {user['role']})")
    return True


def upload_documents(client: httpx.Client, token: str) -> None:
    """
    Upload fixture documents for RAG / retrieval testing.
    >>> Customize the endpoint for your platform. <<<
    """
    docs_dir = os.path.join(FIXTURES_DIR, "documents")
    if not os.path.isdir(docs_dir):
        print("  No documents directory — skipping uploads")
        return

    headers = {"Authorization": f"Bearer {token}"}
    for filename in os.listdir(docs_dir):
        filepath = os.path.join(docs_dir, filename)
        if filename.startswith(".") or not os.path.isfile(filepath):
            continue
        with open(filepath, "rb") as f:
            resp = client.post(
                "/api/documents",
                files={"file": (filename, f)},
                headers=headers,
            )
        if resp.status_code == 409:
            print(f"  Document '{filename}' already exists — skipping")
        elif resp.is_success:
            print(f"  Uploaded '{filename}'")
        else:
            raise RuntimeError(f"upload '{filename}' returned {resp.status_code}")


def main():
    print(f"Seeding against {APP_URL}")
    data = load_users()
    admin = data["bootstrap_admin"]

    with httpx.Client(base_url=APP_URL, timeout=30.0) as client:
        # 1. Login as bootstrap admin
        print("Logging in as bootstrap admin...")
        # docker-compose.test.yml passes this variable to the platform when it is set.
        password = os.environ.get("CUI_BOOTSTRAP_ADMIN_PASSWORD") or admin["password"]
        token = login(client, admin["username"], password)

        # 2. Create test users
        print("Creating test users...")
        for user in data["test_users"]:
            create_user(client, token, user)

        # 3. Upload fixture documents
        print("Uploading fixture documents...")
        upload_documents(client, token)

    print("Seeding complete.")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"Seed failed: {e}", file=sys.stderr)
        sys.exit(1)
