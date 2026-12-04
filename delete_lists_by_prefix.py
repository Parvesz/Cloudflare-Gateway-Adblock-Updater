"""Safely preview or delete Cloudflare Gateway lists by a confirmed literal prefix."""
import os
import re
import sys
import time
import requests

ACCOUNT_ID = os.environ.get("CLOUDFLARE_ACCOUNT_ID", "").strip()
API_TOKEN = os.environ.get("CLOUDFLARE_API_TOKEN", "").strip()
PREFIX = os.environ.get("PREFIX", "")
DRY_RUN = os.environ.get("DRY_RUN", "true").lower() == "true"
CONFIRM_PREFIX = os.environ.get("CONFIRM_PREFIX", "")


def main() -> int:
    if not ACCOUNT_ID or not API_TOKEN:
        raise RuntimeError("Missing CLOUDFLARE_ACCOUNT_ID or CLOUDFLARE_API_TOKEN.")
    if len(PREFIX.strip()) < 3:
        raise RuntimeError("PREFIX must contain at least 3 non-space characters.")
    if PREFIX != PREFIX.strip() or any(char in PREFIX for char in "*?[]"):
        raise RuntimeError("PREFIX must be a trimmed literal prefix; wildcards are forbidden.")
    if not DRY_RUN and CONFIRM_PREFIX != PREFIX:
        raise RuntimeError("Deletion requires CONFIRM_PREFIX to exactly match PREFIX.")

    base = f"https://api.cloudflare.com/client/v4/accounts/{ACCOUNT_ID}/gateway/lists"
    headers = {
        "Authorization": f"Bearer {API_TOKEN}",
        "Content-Type": "application/json",
    }
    client = requests.Session()

    def fetch_all(endpoint: str) -> list:
        results = []
        page = 1
        per_page = 100
        while True:
            response = client.get(
                endpoint,
                headers=headers,
                params={"page": page, "per_page": per_page},
                timeout=60,
            )
            if response.status_code == 429:
                time.sleep(int(response.headers.get("Retry-After", "5")))
                continue
            response.raise_for_status()
            payload = response.json()
            if payload.get("success") is not True:
                raise RuntimeError(f"Cloudflare query failed: {payload.get('errors', [])}")
            batch = payload.get("result") or []
            results.extend(batch)
            info = payload.get("result_info") or {}
            total = info.get("total_count")
            actual_per_page = info.get("per_page", per_page)
            if not batch or (total is not None and page * actual_per_page >= total):
                break
            page += 1
        return results

    all_lists = fetch_all(base)
    rules_url = base.rsplit("/lists", 1)[0] + "/rules"
    all_rules = fetch_all(rules_url)
    referenced_ids = set()
    for rule in all_rules:
        referenced_ids.update(re.findall(r"\$([0-9a-fA-F-]{32,36})", rule.get("traffic") or ""))

    while False:
        response = client.get(
            base,
            headers=headers,
            params={"page": page, "per_page": per_page},
            timeout=60,
        )
        if response.status_code == 429:
            time.sleep(int(response.headers.get("Retry-After", "5")))
            continue
        response.raise_for_status()
        payload = response.json()
        if payload.get("success") is not True:
            raise RuntimeError(f"Cloudflare list query failed: {payload.get('errors', [])}")

    targets = [
        item for item in all_lists
        if item.get("name", "").startswith(PREFIX)
    ]
    protected = [item for item in targets if item.get("id") in referenced_ids]
    targets = [item for item in targets if item.get("id") not in referenced_ids]
    print(
        f"Total Gateway lists: {len(all_lists)} | Matching {PREFIX!r}: "
        f"{len(targets) + len(protected)} | Protected (referenced): {len(protected)}"
    )
    for item in protected:
        print("SKIP (referenced by a Gateway policy):", item.get("name"))
    if not targets:
        print("No matching lists found.")
        return 0

    failures = []
    for item in targets:
        if DRY_RUN:
            print("WOULD DELETE:", item.get("name"))
            continue

        deleted = False
        for attempt in range(3):
            response = client.delete(
                f"{base}/{item['id']}",
                headers=headers,
                timeout=60,
            )
            if response.status_code == 429:
                time.sleep(int(response.headers.get("Retry-After", "5")))
                continue
            response.raise_for_status()
            body = response.json()
            deleted = body.get("success") is True
            if not deleted:
                print("FAILED:", item.get("name"), body.get("errors", []))
            break

        if deleted:
            print("Deleted:", item.get("name"))
        else:
            failures.append(item.get("name", item.get("id", "unknown")))

    if failures:
        print("Deletion failed for: " + ", ".join(failures), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)
