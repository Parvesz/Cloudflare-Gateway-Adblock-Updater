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

## Cloudflare account limits and fail-closed quota protection

The live account inspection found **246 Gateway lists**, including 246 HaGeZi Pro++ lists. The Cloudflare API endpoints inspected do not expose a confirmed account-specific Gateway list quota. Therefore, the project does not guess the quota or assume that a published plan default applies to this account.

By default, `MAX_GATEWAY_LISTS=0` means **use the current account list count as the temporary ceiling**. This allows normal diff updates that fit into the existing lists, but refuses any update that would need to create extra lists. The guard runs before the first list mutation. It is intentionally fail-closed so an upstream list expansion cannot silently grow account usage.

Only set `MAX_GATEWAY_LISTS` to a higher explicit value after confirming the account's actual allowance in the Cloudflare dashboard or with Cloudflare Support. This is a script-side guard, not a way to increase Cloudflare quota.

Other source safeguards:
- `MIN_DOMAIN_COUNT=100000`: reject unexpectedly small source files.
- `MAX_DOMAIN_SHRINK_PERCENT=50`: reject a reduction of over 50% against the current managed domain count.
- `ALLOW_LARGE_SHRINK=false`: require a reviewed one-run override for an intentional large reduction.

The live audit also found stale chunk-description denominators (the list descriptions say `/277` while 246 managed lists exist). This is metadata drift; the audit reports it but does not rewrite Cloudflare lists.

## Metadata-only list description repair

The live inspection found 246 updater-owned HaGeZi Pro++ lists numbered 1 through 246. Of these, 240 descriptions still use the stale denominator `/277`; six already use `/246`. This is description metadata drift, not evidence of missing domains.

A repair utility is included, but it is **dry-run by default**. It validates the exact managed policy, the complete list-reference set, contiguous list numbering, ownership descriptions, and absence of references from other policies. It plans description-only updates; it does not rebuild lists, upload domains, append/remove items, rename lists, or change policies.

Run a preview:

```bash
python repair_list_descriptions.py
```

Only after reviewing the preview, an operator can explicitly apply the exact reviewed number of changes:

```bash
python repair_list_descriptions.py --apply --expected-change-count 240
```

The apply mode sends only each list's existing `name` and corrected `description` to Cloudflare's list-update endpoint (no `items` field), rechecks each description before writing, and verifies the list item count afterward. Do not run apply if the fresh preview no longer reports the reviewed change count. The utility is not scheduled and is not part of the automatic updater workflow.

## Setup

1. Fork this repository.
2. Create a Cloudflare API token with Account / Zero Trust / Read and Edit permissions.
3. Add these GitHub Actions repository secrets:
   - `CLOUDFLARE_API_TOKEN`
   - `CLOUDFLARE_ACCOUNT_ID`
4. Keep `MAX_GATEWAY_LISTS` unset (or 0) until you have verified the account's actual list allowance. Review source-size safeguards before the first run.
5. Run **Cloudflare Gateway Adblock Updater** manually and inspect the workflow log.

Never commit Cloudflare tokens or account secrets.

## Optional environment variables

| Variable | Default | Purpose |
|---|---:|---|
| `MAX_GATEWAY_LISTS` | `0` | Maximum temporary Gateway lists; 0 means current account usage (no growth) |
| `MAX_LISTS_WARNING` | `0` | Warning threshold; 0 uses the effective list ceiling |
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
- **Cloudflare Gateway Read-only Audit** runs weekly and on demand. It checks policy/list references, stale chunk metadata, and logging privacy recommendations without changing Cloudflare.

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

## Logging privacy recommendations

The read-only audit reports the current Cloudflare logging settings and makes recommendations; it never changes them. Cloudflare's logging API documents that `redact_pii=true` redacts source IP, user email, user ID, device ID, URL, referrer, and user agent from activity logs.

For a privacy-first setup that still retains useful block-event diagnostics, consider:
- `redact_pii=true`
- `log_all=false` and `log_blocks=true` for DNS, HTTP, and L4 rule types where blocked-event records are useful.

This is a recommendation, not an automatic change. Review your troubleshooting and retention needs before applying it in the Cloudflare dashboard.

## Troubleshooting

- **Policy health check fails:** check the exact Hagezi Pro++ policy's enabled state, action, DNS filter, precedence, and list references.
- **Source rejected:** inspect the downloaded blocklist and domain count before overriding the guard.
- **List-capacity guard:** the default ceiling equals current list usage. Set `MAX_GATEWAY_LISTS` higher only after verifying the account-specific allowance.
- **API error:** verify token permissions, account ID, and Cloudflare API status. Failed reads or writes should fail the run rather than appear successful.

## License

MIT
