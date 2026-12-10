# Cloudflare Gateway Adblock Updater

Synchronizes the [HaGeZi Pro++ only-domains blocklist](https://github.com/hagezi/dns-blocklists) with Cloudflare Zero Trust Gateway DNS policies and custom lists.

This project uses Cloudflare Gateway as the filtering layer. It does not install or operate a separate DNS resolver, proxy, browser extension, or third-party filtering service.

The updater manages only its own **Hagezi Pro++** policy and custom lists. It does not manage, reorder, or rewrite unrelated Gateway policies or lists.

## What the updater does

1. Downloads the HaGeZi Pro++ only-domains source, using configured fallback mirrors.
2. Normalizes domains to lowercase and removes duplicates.
3. Splits the domain set into chunks of up to 1,000 domains per Gateway list.
4. Reads existing managed lists and compares their contents with the source.
5. Applies only the required differences instead of rebuilding every list.
6. Verifies that the managed Gateway policy is enabled and references the expected lists.
7. Stops when source validation, quota checks, or Cloudflare API operations fail.

The updater also uses bounded pagination, duplicate-page detection, source-size and domain-shrink safeguards, projected list-capacity checks, and best-effort rollback when a batch of list patches fails.

## Managed Cloudflare resources

The updater owns:

- The DNS policy named **Hagezi Pro++**.
- Lists with the `Hagezi_Pro++_List_` prefix and a recognized updater/legacy ownership description.

Other Gateway policies and manually created lists remain untouched.

The updater currently uses policy precedence `10000`. Cloudflare evaluates rules by precedence, so keep narrow exceptions and allow rules ahead of broad block rules when that is the intended behavior.

## GitHub Actions workflows

| Workflow | When to use it |
|---|---|
| **Cloudflare Gateway Adblock Updater** | Runs every three hours; can also be started manually. |
| **Cloudflare Gateway List Quota Check** | Manually checks current list usage. Defaults to read-only; optional active probing creates and then removes temporary empty lists. |
| **Cloudflare Gateway List Entry Capacity Probe** | Manually tests how many items Cloudflare accepts in one temporary list. It uses synthetic reserved-domain values and does not touch production lists or policies. |
| **Cloudflare Gateway Read-only Audit** | Runs weekly and can be started manually to inspect policy/list references and logging privacy settings. |
| **Cloudflare Gateway Cleanup** | Manual-only uninstall tool. Removes only recognized updater-owned resources and skips lists referenced by another policy. |
| **Tests** | Runs offline unit tests on Python 3.12, 3.13, and 3.14 for pushes to supported branches and pull requests. |

### Capacity checks

**List count:** Run **Cloudflare Gateway List Quota Check** from the Actions tab. The default `probe_count=0` is read-only. An active probe can create 1–50 uniquely named temporary empty lists, then deletes and verifies cleanup of only the lists created by that run. A successful probe proves a minimum supported count; it does not prove the account's exact maximum unless Cloudflare returns an explicit quota rejection.

The repository's updater workflow currently sets `MAX_GATEWAY_LISTS=297`. A probe on **2026-12-09** started with 247 lists and successfully created 50 temporary lists, demonstrating support for at least 297 simultaneous lists. No quota rejection occurred, so 297 is a verified minimum, not the account's exact limit. Do not raise the workflow ceiling without new capacity evidence.

**Items per list:** Run **Cloudflare Gateway List Entry Capacity Probe** to test the item limit separately from the account's total list count. It creates one unreferenced temporary DOMAIN list, appends synthetic reserved-domain values in batches, verifies the remote item count, and attempts to remove the temporary list even after a failed probe. Review the report and cleanup status before assuming the temporary resource was removed.

Both capacity probes are manual maintenance tools. Do not add them to the scheduled updater.

### Cleanup safeguards

The cleanup workflow is for intentionally uninstalling this updater, not routine maintenance. It identifies updater-owned resources, preserves unrelated policies/lists, and skips lists still referenced by another Gateway policy. The updater, cleanup, and capacity-probe workflows share a concurrency group to avoid overlapping Cloudflare writes.

## Setup

### 1. Fork the repository

Fork this repository to your GitHub account.

### 2. Create a Cloudflare API token

Create a token with the minimum Account / Zero Trust permissions needed to read and edit Gateway policies and lists.

### 3. Add GitHub Actions secrets

In **Settings → Secrets and variables → Actions**, add:

| Secret | Value |
|---|---|
| `CLOUDFLARE_API_TOKEN` | Your Cloudflare API token |
| `CLOUDFLARE_ACCOUNT_ID` | Your Cloudflare account ID |

Never commit credentials or a populated `.env` file. If a token is exposed, revoke it and create a replacement.

### 4. Run the updater

Open **Actions → Cloudflare Gateway Adblock Updater**, start it manually, and review the run summary. Do not treat a failed workflow as a successful update.

## Configuration

The updater supports these environment variables:

| Variable | Default | Purpose |
|---|---:|---|
| `MAX_GATEWAY_LISTS` | `0` in the script; `297` in the workflow | Temporary peak list-count ceiling. Zero uses current account usage and prevents list growth. |
| `MAX_LISTS_WARNING` | `270` | Warning threshold; zero uses the effective list ceiling. |
| `MIN_DOMAIN_COUNT` | `100000` | Minimum accepted source-domain count. |
| `MAX_DOMAIN_SHRINK_PERCENT` | `50` | Maximum reduction accepted against the current managed domain count. |
| `ALLOW_LARGE_SHRINK` | `false` | One-run override for a reviewed, intentional large reduction. |
| `MAX_CONCURRENT_REQUESTS` | `5` | Maximum concurrent API operations. |
| `MAX_PAGINATION_PAGES` | `100` | Hard cap for pages read from a collection or list. |
| `REQUEST_TIMEOUT` | `30` | HTTP timeout in seconds. |
| `CHECK_VERSIONS` | `true` | Skip unchanged source versions only after checking policy health. |
| `FRESH_START` | `false` | Force a source refresh while retaining non-destructive diff synchronization. |

If an upstream release legitimately falls below the minimum count or crosses the shrink threshold, inspect the downloaded source before changing a safeguard. Do not increase quota limits or disable source validation merely to make a failed run pass.

## Run locally

Install dependencies:

```bash
python -m pip install -r requirements.txt
```

Set credentials as environment variables, then run:

```bash
python update_gateway.py
```

To run the read-only list inventory/quota check:

```bash
python check_gateway_quota.py
```

The optional active list-count probe is explicit:

```bash
python check_gateway_quota.py --probe-count 10
```

The list-entry probe is a separate manual tool:

```bash
python probe_gateway_list_entries.py --max-entries 2000
```

The audit is read-only:

```bash
python gateway_audit.py
```

The cleanup script is destructive and should be used only when intentionally uninstalling the updater:

```bash
python cleanup_gateway.py
```

## Tests

Install dependencies and run the offline unit tests:

```bash
python -m unittest discover -s tests -v
```

The tests do not contact Cloudflare or change account resources.

## Operational notes

- **Policy health check fails:** Verify that the exact Hagezi Pro++ policy is enabled, uses the intended block action and DNS filter, has the expected precedence, and references the expected managed lists.
- **Source rejected:** Inspect the downloaded source, domain count, and upstream format before overriding a safeguard.
- **List-capacity guard triggers:** Confirm the account's actual allowance before increasing `MAX_GATEWAY_LISTS`.
- **A capacity probe reports cleanup failure:** Inspect the report and remove the specifically named temporary list only after verifying its name and ID.
- **API error:** Check token permissions, account ID, and Cloudflare API status. A failed API operation must not be treated as success.
- **An app or website stops working:** Identify the blocked domain and matching policy. Test a narrow, temporary exception only after confirming the domain is required and trustworthy.
- **A list is shared by another policy:** Do not force-delete it. The cleanup safeguards intentionally preserve shared lists.

## License

This project is licensed under the MIT License. See [LICENSE](LICENSE).
