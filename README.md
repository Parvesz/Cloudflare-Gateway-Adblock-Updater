# Cloudflare Gateway Adblock Updater

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

This project updates a **Cloudflare Zero Trust Gateway DNS policy** using the [HaGeZi Pro++ only-domains blocklist](https://github.com/hagezi/dns-blocklists). It uses Cloudflare's built-in Gateway DNS policies and lists. It does not install a separate resolver, proxy, browser extension, or third-party DNS filtering service.

## How it fits your Cloudflare setup

The updater owns only:
- The exact DNS policy named **Hagezi Pro++**.
- Lists named with the `Hagezi_Pro++_List_` prefix and a matching updater/legacy ownership description.

It does not modify your other native Cloudflare policies or custom lists. In particular, the separate policies visible in your dashboard—**Block - Ads and Trackers**, **Russian**, **ya.ru**, **Block - Security Threats**, **Block - New Domains**, **Block - Anonymizer**, and **Block - Gambling**—are independent and are not managed by this script.

Cloudflare evaluates policies within a DNS policy builder by ascending precedence and stops at the first matching policy. Keep narrow exceptions and allow rules ahead of broad block rules. This updater retains its configured precedence (currently `10000`) and does not reorder other rules. Check your dashboard ordering after changing policy precedence.

## Features

- HaGeZi Pro++ source with fallback mirrors.
- Lowercase normalization and domain deduplication.
- 1,000-domain list chunks.
- Diff-based list synchronization rather than full rebuilds.
- Complete pagination checks when reading existing lists.
- Cloudflare API success checks for list and policy writes.
- Policy drift checks for enabled state, action, DNS filter, precedence, and list references.
- Empty/small/truncated-source protection.
- Projected list-capacity guard before resource writes.
- Best-effort rollback of successfully patched lists when another patch in the same batch fails.
- Serialized GitHub Actions resource writes.
- Safe, dry-run-first generic list-prefix deletion that skips lists still referenced by Gateway policies.
- Offline unit tests.

## Cloudflare account limits

Cloudflare's published account limits currently list **100 Gateway lists** and **1,000 entries per list for Standard accounts**; Enterprise accounts have a higher per-list entry allowance. Your existing updater has already reported 246 lists, so your account is evidently operating with a higher allowance, legacy quota, or account-specific entitlement. Do not assume the published default and do not lower your current ceiling without checking the actual quota in your Cloudflare dashboard or with Cloudflare support.

The workflow currently sets:
- `MAX_GATEWAY_LISTS=300`: maximum temporary total during an update.
- `MAX_LISTS_WARNING=270`: warning threshold.
- `MIN_DOMAIN_COUNT=100000`: reject unexpectedly small source files.
- `MAX_DOMAIN_SHRINK_PERCENT=50`: reject a reduction of over 50% against the current managed domain count.

These are script-side safeguards. They do not increase Cloudflare quotas. Change them only to match your actual account allowance and source behavior.

## Setup

1. Fork this repository.
2. Create a Cloudflare API token with Account / Zero Trust / Read and Edit permissions.
3. Add these GitHub Actions repository secrets:
   - `CLOUDFLARE_API_TOKEN`
   - `CLOUDFLARE_ACCOUNT_ID`
4. Review `.github/workflows/update-gateway.yml` and set the list/domain limits for your account.
5. Run **Cloudflare Gateway Adblock Updater** manually and inspect the workflow log.

Never commit Cloudflare tokens or account secrets.

## Optional environment variables

| Variable | Default | Purpose |
|---|---:|---|
| `MAX_GATEWAY_LISTS` | `300` | Maximum temporary total Gateway lists |
| `MAX_LISTS_WARNING` | `270` | Warning threshold |
| `MIN_DOMAIN_COUNT` | `100000` | Minimum valid source domains |
| `MAX_DOMAIN_SHRINK_PERCENT` | `50` | Maximum allowed reduction against current managed domains |
| `ALLOW_LARGE_SHRINK` | `false` | Explicit one-run override for a reviewed intentional reduction |
| `MAX_CONCURRENT_REQUESTS` | `5` | Concurrent API operations |
| `REQUEST_TIMEOUT` | `30` | HTTP timeout in seconds |
| `CHECK_VERSIONS` | `true` | Skip unchanged versions only after checking policy health |
| `FRESH_START` | `false` | Force a refresh using non-destructive diff synchronization |

If a legitimate upstream release drops below the minimum or crosses the shrink threshold, inspect the source first. Then adjust `MIN_DOMAIN_COUNT` or set `ALLOW_LARGE_SHRINK=true` for that specific run.

## GitHub Actions

- **Cloudflare Gateway Adblock Updater** runs every three hours and can also be started manually.
- **Cloudflare Gateway Cleanup** removes only the updater-owned HaGeZi policy and recognized lists that are not referenced by another Gateway policy. Use it only when you intentionally want to remove this updater.
- **Delete Gateway Lists by Prefix** defaults to dry-run. It rejects blank/short prefixes and wildcard characters, requires the exact prefix to be entered again before deletion, and skips lists still referenced by any Gateway policy.
- **Tests** runs an offline unit test suite on supported Python versions.

Updater, cleanup, and generic deletion workflows share a concurrency group so they do not write Gateway resources simultaneously.

## Local usage

Linux/macOS:

```bash
python -m pip install -r requirements.txt
export CLOUDFLARE_API_TOKEN="your-token"
export CLOUDFLARE_ACCOUNT_ID="your-account-id"
python update_gateway.py
```

Windows PowerShell:

```powershell
python -m pip install -r requirements.txt
$env:CLOUDFLARE_API_TOKEN = "your-token"
$env:CLOUDFLARE_ACCOUNT_ID = "your-account-id"
python update_gateway.py
```

## Tests

```bash
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
```

These tests do not contact Cloudflare or mutate account resources.

## Troubleshooting

- **Policy health check fails:** check the exact Hagezi Pro++ policy's enabled state, action, DNS filter, precedence, and list references.
- **Source rejected:** inspect the downloaded blocklist and domain count before overriding the guard.
- **List-capacity guard:** set `MAX_GATEWAY_LISTS` to the quota actually granted to your account.
- **API error:** verify token permissions, account ID, and Cloudflare API status. Failed reads or writes should fail the run rather than appear successful.

## License

MIT
