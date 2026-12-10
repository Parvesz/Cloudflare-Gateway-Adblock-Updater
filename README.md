# Cloudflare Gateway Adblock Updater

Keeps the [HaGeZi Pro++ only-domains blocklist](https://github.com/hagezi/dns-blocklists) synchronized with Cloudflare Zero Trust Gateway DNS policies and custom lists.

The project uses Cloudflare Gateway as its filtering layer. It does not install or operate a separate DNS resolver, proxy, browser extension, or third-party filtering service.

The updater manages only its own **Hagezi Pro++** policy and custom lists. Other Gateway policies and manually created lists are not managed or reordered.

## Simple operation

Routine maintenance is handled by one GitHub Actions workflow: **Cloudflare Gateway Maintenance**.

| Task | Automatic schedule (UTC) | Bangladesh time (UTC+6) |
|---|---|---|
| Update HaGeZi Pro++ | Every 3 hours | 06:00, 09:00, 12:00, 15:00, 18:00, 21:00, 00:00, 03:00 |
| Read-only audit + list inventory | Every Monday, 08:30 | Every Monday, 14:30 |

To run something manually, open **Actions → Cloudflare Gateway Maintenance → Run workflow** and choose one task:

- **update** — synchronize the blocklist now.
- **audit** — inspect the managed policy, list references, and logging privacy settings.
- **inventory** — read the current Gateway list inventory. Keep `probe_count=0` for a read-only check.

The weekly audit and inventory jobs are read-only. The updater is the only task in the routine schedule that changes production Gateway configuration.

## Shared Cloudflare API client

All scripts use `cloudflare_api.py` for common API behavior:

- Bearer-token authentication and account-scoped Gateway URLs.
- Consistent response decoding and Cloudflare API error reporting.
- Bounded retries and capped `Retry-After` handling.
- No automatic retries for ambiguous write requests unless a caller explicitly opts in.
- Defensive pagination with repeated-page detection, overlap deduplication, and a hard page ceiling.

The updater retains its asynchronous concurrency for bulk list reads and writes, but delegates async request retries to the shared module. This keeps its efficient bulk synchronization while avoiding separate copies of retry logic.

## What the updater does

1. Downloads the HaGeZi Pro++ only-domains source using configured fallback mirrors.
2. Normalizes domains to lowercase and removes duplicates.
3. Splits domains into chunks of up to 1,000 per Cloudflare list.
4. Compares source domains with existing updater-owned lists.
5. Applies only required differences instead of rebuilding every list.
6. Verifies the managed Gateway policy and its list references.
7. Stops when source validation, quota checks, or Cloudflare API operations fail.

Safety features include source-size and domain-shrink protection, projected list-capacity checks, bounded pagination, ownership checks, and best-effort rollback if a batch of list patches fails.

## Repository tools

| File | Use |
|---|---|
| `update_gateway.py` | Main updater; routine job every 3 hours. |
| `cloudflare_api.py` | Shared synchronous/asynchronous Cloudflare API client. |
| `gateway_audit.py` | Read-only policy, list-reference, and logging audit. |
| `check_gateway_quota.py` | Read-only list inventory by default; optional active list-count probe. |
| `probe_gateway_list_entries.py` | Manual test of the maximum entries accepted in one list. |
| `cleanup_gateway.py` | Manual uninstall tool for updater-owned resources only. |

### Manual-only tools

**List-count probe:** `check_gateway_quota.py` defaults to read-only. A manual run may set `probe_count` from 1 to 50 to temporarily create empty lists, test the account's list-count boundary, and remove only those it created. Do not schedule active probing.

A probe on **2026-12-09** started with 247 lists and successfully created 50 temporary lists, showing support for at least 297 simultaneous lists. No quota rejection occurred, so 297 is a verified minimum, not the exact account maximum. The scheduled updater uses `MAX_GATEWAY_LISTS=297` as a conservative temporary-peak ceiling.

**List-entry probe:** The separate **Cloudflare Gateway List Entry Capacity Probe** workflow tests the entry limit using one temporary, unreferenced DOMAIN list and synthetic `.invalid` values. It verifies the item count and attempts cleanup in a `finally` block. Run it only when investigating list-entry capacity, and review the report's cleanup result.

**Cleanup:** The **Cloudflare Gateway Cleanup** workflow is for intentionally uninstalling this updater. It preserves unrelated policies and lists and skips lists referenced by another policy. It is not routine maintenance.

## Managed Cloudflare resources

The updater owns:

- The DNS policy named **Hagezi Pro++**.
- Lists with the `Hagezi_Pro++_List_` prefix and a recognized updater/legacy ownership description.

The configured policy precedence is currently `10000`. Keep narrow exceptions and allow rules ahead of broad block rules when that is the intended behavior.

## Setup

1. Fork this repository.
2. Create a Cloudflare API token with the minimum Account / Zero Trust permissions needed to read and edit Gateway policies and lists.
3. In **Settings → Secrets and variables → Actions**, add:
   - `CLOUDFLARE_API_TOKEN`
   - `CLOUDFLARE_ACCOUNT_ID`
4. Open **Actions → Cloudflare Gateway Maintenance** and run the `update` task manually once.
5. Review the workflow output and confirm the managed policy and lists are healthy.

Never commit credentials or a populated `.env` file. Revoke and replace a token if it is exposed.

## Configuration

The updater supports these environment variables:

| Variable | Default | Purpose |
|---|---:|---|
| `MAX_GATEWAY_LISTS` | `0` in script; `297` in scheduled workflow | Temporary peak list-count ceiling. Zero uses current account usage and prevents list growth. |
| `MAX_LISTS_WARNING` | `270` | Warning threshold; zero uses the effective list ceiling. |
| `MIN_DOMAIN_COUNT` | `100000` | Minimum accepted source-domain count. |
| `MAX_DOMAIN_SHRINK_PERCENT` | `50` | Maximum reduction accepted against the current managed domain count. |
| `ALLOW_LARGE_SHRINK` | `false` | One-run override for a reviewed, intentional large reduction. |
| `MAX_CONCURRENT_REQUESTS` | `5` | Maximum concurrent API operations. |
| `MAX_PAGINATION_PAGES` | `100` | Hard page limit for collection and list-item reads. |
| `REQUEST_TIMEOUT` | `30` | HTTP timeout in seconds. |
| `CHECK_VERSIONS` | `true` | Skip unchanged source versions only after policy health is checked. |
| `FRESH_START` | `false` | Force a source refresh while keeping diff-based synchronization. |

Do not raise the quota ceiling or disable source validation just to make a failed run pass. Inspect the source and verify account capacity first.

## Run locally

Install dependencies:

```bash
python -m pip install -r requirements.txt
```

Set `CLOUDFLARE_API_TOKEN` and `CLOUDFLARE_ACCOUNT_ID` as environment variables, then run the task you need:

```bash
python update_gateway.py
python gateway_audit.py
python check_gateway_quota.py
python probe_gateway_list_entries.py --max-entries 2000
```

The cleanup command is destructive and should be used only when intentionally uninstalling the updater:

```bash
python cleanup_gateway.py
```

## Tests

Run the offline unit tests:

```bash
python -m unittest discover -s tests -v
```

The tests do not contact Cloudflare or change account resources. GitHub Actions tests Python 3.12, 3.13, and 3.14.

## License

MIT. See [LICENSE](LICENSE).
