"""Dry-run-first metadata repair for HaGeZi Pro++ Gateway list descriptions.

Only the list description is updated. The list name and list items are not sent
in the update payload. Dry-run is the default; --apply and an exact expected
change count are both required to write.
"""
import argparse
import json
import os
import re
import sys
import time
from typing import Dict, List, Tuple

import requests

ACCOUNT_ID = os.environ.get("CLOUDFLARE_ACCOUNT_ID", "").strip()
API_TOKEN = os.environ.get("CLOUDFLARE_API_TOKEN", "").strip()
BASE = f"https://api.cloudflare.com/client/v4/accounts/{ACCOUNT_ID}/gateway"
HEADERS = {"Authorization": f"Bearer {API_TOKEN}", "Content-Type": "application/json"}
POLICY_NAME = "Hagezi Pro++"
LIST_PREFIX = "Hagezi_Pro++_List_"
DESCRIPTION_RE = re.compile(r"^Hagezi Pro\+\+ Chunk (\d+)/(\d+)$", re.I)
NAME_RE = re.compile(r"^Hagezi_Pro\+\+_List_(\d+)$")


def build_repair_plan(lists: List[Dict], policy: Dict, rules: List[Dict]) -> List[Dict]:
    """Validate ownership and numbering, then return description-only changes."""
    managed = [
        item for item in lists
        if (item.get("name") or "").startswith(LIST_PREFIX)
        and (
            "cloudflare-gateway-adblock-updater" in (item.get("description") or "").lower()
            or "hagezi pro++ chunk" in (item.get("description") or "").lower()
        )
    ]
    if not managed:
        raise ValueError("No updater-owned HaGeZi Pro++ lists were found.")
    if not policy or policy.get("name") != POLICY_NAME:
        raise ValueError("The exact managed Hagezi Pro++ policy was not found.")

    ids = {item.get("id") for item in managed}
    refs = set(re.findall(r"\$([0-9a-fA-F-]{36})", policy.get("traffic") or ""))
    if ids != refs:
        raise ValueError(
            f"Policy/list ownership mismatch: {len(ids)} managed list IDs, "
            f"{len(refs)} policy references. Refusing to guess."
        )

    numbers = []
    for item in managed:
        match = NAME_RE.fullmatch(item.get("name") or "")
        if not match:
            raise ValueError(f"Unexpected managed list name: {item.get('name')!r}")
        numbers.append(int(match.group(1)))
    expected = list(range(1, len(managed) + 1))
    if sorted(numbers) != expected:
        raise ValueError("Managed list numbering is not contiguous; refusing metadata repair.")

    # Do not repair a list that is referenced by any other policy.
    managed_policy_id = policy.get("id")
    other_refs = set()
    for rule in rules:
        if rule.get("id") == managed_policy_id or rule.get("name") == POLICY_NAME:
            continue
        other_refs.update(re.findall(r"\$([0-9a-fA-F-]{36})", rule.get("traffic") or ""))
    shared = ids & other_refs
    if shared:
        raise ValueError(
            f"{len(shared)} managed lists are referenced by other policies; "
            "refusing to modify metadata."
        )

    plan = []
    for item in managed:
        name_match = NAME_RE.fullmatch(item["name"])
        chunk_number = int(name_match.group(1))
        old_description = item.get("description") or ""
        desc_match = DESCRIPTION_RE.fullmatch(old_description)
        if not desc_match:
            # Do not overwrite descriptions with unrecognized ownership metadata.
            raise ValueError(
                f"Unrecognized description on {item['name']}: {old_description!r}"
            )
        if int(desc_match.group(1)) != chunk_number:
            raise ValueError(
                f"Chunk number mismatch for {item['name']}: {old_description!r}"
            )
        new_description = f"Hagezi Pro++ Chunk {chunk_number}/{len(managed)}"
        if old_description != new_description:
            plan.append({
                "id": item["id"],
                "name": item["name"],
                "old_description": old_description,
                "new_description": new_description,
                "item_count": item.get("count"),
            })
    return sorted(plan, key=lambda row: int(NAME_RE.fullmatch(row["name"]).group(1)))


def api_request(method: str, path: str, payload=None):
    response = requests.request(
        method, BASE + path, headers=HEADERS, json=payload, timeout=60
    )
    response.raise_for_status()
    body = response.json()
    if body.get("success") is not True:
        raise RuntimeError(f"Cloudflare API error for {path}: {body.get('errors', [])}")
    return body.get("result")


def get_all(path: str) -> List[Dict]:
    rows = []
    page = 1
    while True:
        response = requests.get(
            BASE + path,
            headers=HEADERS,
            params={"page": page, "per_page": 100},
            timeout=60,
        )
        response.raise_for_status()
        body = response.json()
        if body.get("success") is not True:
            raise RuntimeError(f"Cloudflare API error for {path}: {body.get('errors', [])}")
        batch = body.get("result") or []
        rows.extend(batch)
        info = body.get("result_info") or {}
        if not batch or page >= info.get("total_pages", page):
            return rows
        page += 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--apply", action="store_true",
        help="Apply description-only updates. Without this flag, the script is read-only.",
    )
    parser.add_argument(
        "--expected-change-count", type=int,
        help="Required with --apply; must exactly match the dry-run plan size.",
    )
    args = parser.parse_args()

    if not ACCOUNT_ID or not API_TOKEN:
        raise RuntimeError("Missing CLOUDFLARE_ACCOUNT_ID or CLOUDFLARE_API_TOKEN.")
    if args.apply and args.expected_change_count is None:
        parser.error("--apply requires --expected-change-count from a reviewed dry run.")
    if not args.apply and args.expected_change_count is not None:
        parser.error("--expected-change-count is only valid with --apply.")

    lists = get_all("/lists")
    rules = get_all("/rules")
    policy = next((rule for rule in rules if rule.get("name") == POLICY_NAME), None)
    plan = build_repair_plan(lists, policy, rules)

    print(json.dumps({
        "mode": "APPLY" if args.apply else "DRY RUN (read-only)",
        "account_list_count": len(lists),
        "managed_list_count": sum(
            1 for item in lists
            if (item.get("name") or "").startswith(LIST_PREFIX)
            and (
                "cloudflare-gateway-adblock-updater" in (item.get("description") or "").lower()
                or "hagezi pro++ chunk" in (item.get("description") or "").lower()
            )
        ),
        "planned_changes": len(plan),
        "changes": plan,
        "write_payload_fields": ["name", "description"],
        "list_items_in_update_payload": False,
    }, indent=2))

    if not args.apply:
        print("No Cloudflare resources were changed. Review the plan before applying.")
        return 0
    if args.expected_change_count != len(plan):
        raise ValueError(
            f"Expected {args.expected_change_count} changes, but fresh preflight found "
            f"{len(plan)}. No writes were started."
        )

    # Recheck list metadata immediately before writes and send no item data.
    for index, change in enumerate(plan, start=1):
        current = api_request("GET", f"/lists/{change['id']}")
        if not current or current.get("name") != change["name"]:
            raise RuntimeError(f"List identity changed before update: {change['name']}")
        if current.get("description") != change["old_description"]:
            raise RuntimeError(f"List description changed since plan: {change['name']}")
        before_count = current.get("count")
        updated = api_request("PUT", f"/lists/{change['id']}", {
            "name": change["name"],
            "description": change["new_description"],
        })
        verified = api_request("GET", f"/lists/{change['id']}")
        if not verified or verified.get("description") != change["new_description"]:
            raise RuntimeError(f"Description verification failed: {change['name']}")
        if before_count is not None and verified.get("count") != before_count:
            raise RuntimeError(
                f"List item count changed for {change['name']}: "
                f"{before_count} -> {verified.get('count')}. Stop and investigate."
            )
        print(f"[{index}/{len(plan)}] Updated description only: {change['name']}")
        time.sleep(0.15)

    print(f"Completed {len(plan)} description-only updates; list item counts verified unchanged.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"REPAIR FAILED: {exc}", file=sys.stderr)
        raise SystemExit(1)
