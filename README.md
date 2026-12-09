# Cloudflare Gateway Adblock Updater

A Python updater that synchronizes the [HaGeZi Pro++ only-domains blocklist](https://github.com/hagezi/dns-blocklists) into **Cloudflare Zero Trust Gateway DNS** using Cloudflare's native DNS policies and custom lists.

This project uses Cloudflare Gateway as the filtering layer. It does not install or operate a separate DNS resolver, proxy, browser extension, or third-party filtering service.

> **Scope:** The updater manages only the HaGeZi Pro++ policy and the custom lists it owns. It does not manage, reorder, or rewrite your other Gateway policies.

## Contents

- [How it works](#how-it-works)
- [Managed Cloudflare resources](#managed-cloudflare-resources)
- [Safety and reliability](#safety-and-reliability)
- [Quota protection](#quota-protection)
- [List description repair](#list-description-repair)
- [Auditing and logging privacy](#auditing-and-logging-privacy)
- [GitHub Actions workflows](#github-actions-workflows)
- [Setup](#setup)
- [Configuration](#configuration)
- [Run locally](#run-locally)
- [Tests](#tests)
- [Operational notes](#operational-notes)
- [Maintenance changes](#maintenance-changes)
- [License](#license)

## How it works

1. Downloads the HaGeZi Pro++ only-domains source, with configured fallback mirrors.
2. Normalizes domains to lowercase and removes duplicates.
3. Splits the domain set into chunks of up to 1,000 domains per Cloudflare list.
4. Reads the existing managed lists and compares their contents with the source.
5. Applies only the required differences instead of deleting and recreating every list.
6. Checks that the HaGeZi Pro++ Gateway policy is healthy and references the expected managed lists.
7. Fails the run when source validation, quota checks, or Cloudflare API operations fail.

The updater is designed to avoid unnecessary Cloudflare writes and to stop rather than silently proceed when an important safety check fails. Gateway collection reads detect when the API repeats the same page (for example, when a collection endpoint ignores `page` and omits `result_info`) and stop instead of looping indefinitely. Distinct pages are deduplicated by resource ID, and pagination aborts after `MAX_PAGINATION_PAGES` rather than accepting an incomplete snapshot.

## Managed Cloudflare resources

The updater owns:

- The DNS policy named **Hagezi Pro++**.
- Custom lists with the `Hagezi_Pro++_List_` naming prefix and a matching updater/legacy ownership description.

It does **not** manage other policies or unrelated custom lists. For example, policies such as Ads and Trackers, Malware, Security Threats, New Domains, Anonymizer, Gambling, country/domain-specific blocks, and user-created allow rules remain independent of this updater.

### Policy ordering

Cloudflare evaluates Gateway policies according to their precedence. A matching earlier policy can determine the outcome before a later policy is evaluated. Keep narrow exceptions and allow rules ahead of broad block rules when that is the intended behavior.

The updater retains its configured HaGeZi policy precedence (currently `10000`) and does not reorder unrelated rules. Review policy order in the Cloudflare dashboard after making any manual precedence changes.

## Safety and reliability

The updater includes the following safeguards:

- **Domain normalization and deduplication** before synchronization.
- **Chunked lists** with a 1,000-domain target per list.
- **Diff-based synchronization** to avoid full rebuilds when only a small number of domains change.
- **Bounded pagination** with duplicate-page detection, overlapping-item deduplication, and a hard page limit when reading Gateway collections and list items.
- **Cloudflare API response checks** for list and policy operations.
- **Policy drift checks** for enabled state, action, DNS filter, precedence, and list references.
- **Source-size protection** to reject unexpectedly small downloads.
- **Domain-shrink protection** to catch suspicious upstream reductions.
- **Projected list-capacity checks** before the first list mutation.
- **Best-effort rollback** of successfully patched lists if another patch in the same batch fails.
- **Serialized resource-writing workflows** to prevent updater, cleanup, and deletion jobs from writing Gateway resources simultaneously.
- **Offline unit tests** that do not contact Cloudflare or change account resources.

A failed read, invalid source, failed validation, or unsuccessful API write should fail the run. Do not interpret a failed workflow as a successful update.

## Quota protection

Cloudflare's Gateway list inventory API does not expose an account-specific maximum. A live probe on **2026-12-09** began with 247 lists, successfully created 50 additional temporary empty DOMAIN lists, and verified their cleanup with the original inventory unchanged. This demonstrates support for **at least 297 simultaneous Gateway lists**. No quota rejection occurred, so the exact account maximum remains unknown.

The Python script itself remains fail-closed by default:

- `MAX_GATEWAY_LISTS=0` uses the current account list count as the temporary ceiling, so local runs do not grow the inventory unless explicitly configured.
- The repository's scheduled and manually triggered **Cloudflare Gateway Adblock Updater** workflow sets `MAX_GATEWAY_LISTS=297`, the verified minimum demonstrated by the 50-list probe.
- The updater checks the temporary peak before making list changes. A run that would exceed 297 is refused before the first list mutation.

**297 is a verified minimum, not a statement that the account's exact quota is 297.** It is a conservative local ceiling: it allows growth only up to a count Cloudflare has already accepted. Raise it only after a larger successful probe or direct confirmation from Cloudflare. This variable cannot increase Cloudflare's account quota.

### Automated quota check

Run **Cloudflare Gateway List Quota Check** from the Actions tab. It is manual-only and defaults to `probe_count=0`, which performs a read-only inventory check and saves a JSON report as a 90-day workflow artifact.

An optional active probe accepts `1`–`50`. It temporarily creates uniquely named empty DOMAIN lists one at a time, stops when Cloudflare returns an explicit quota/limit error, and deletes only the temporary lists created by that run. It verifies cleanup and reports an inferred boundary only when a quota rejection was observed and all probe lists were removed. If all requested probes succeed, it reports only a proven minimum based on the starting inventory plus the successful creates, not an account maximum. API permission errors, throttling, timeouts, or ambiguous writes are reported as inconclusive rather than being mislabelled as quota limits.

**Caution:** active probing temporarily consumes list slots and performs create/delete API operations. The quota-check workflow defaults to zero (read-only); only run an active probe intentionally. Never use the probe workflow as part of the scheduled updater.

## List description repair

The project includes `repair_list_descriptions.py` for correcting stale chunk-description metadata.

The repair utility:

- Is **dry-run by default**.
- Verifies the exact managed policy and its complete list-reference set.
- Checks list ownership descriptions and contiguous list numbering.
- Checks that managed lists are not shared with other Gateway policies.
- Plans description-only updates.
- Does not rebuild lists, upload domains, add or remove list items, rename lists, or change Gateway policies.
- Rechecks the existing description before each write and verifies the item count afterward.

Preview a repair:

```bash
python repair_list_descriptions.py
```

After reviewing the preview, apply only the exact reviewed number of changes:

```bash
python repair_list_descriptions.py --apply --expected-change-count 240
```

Replace `240` with the exact change count reported by your own fresh dry run. Do not reuse an old count if the preview has changed. The apply mode is manual; it is not part of the scheduled updater.

**Maintenance history:** An earlier live audit found 246 updater-owned lists numbered 1–246, with 240 descriptions using the old `/277` denominator and six already using `/246`. The metadata-only repair was subsequently applied to the 240 stale descriptions. The live audit then confirmed all 246 descriptions used `/246`. This was a description correction; it did not change the domain contents or item counts.

## Auditing and logging privacy

The repository includes `gateway_audit.py` and a scheduled read-only audit workflow.

The audit is intended to inspect and report on Gateway configuration, including:

- Managed policy and list references.
- List numbering and description metadata.
- Potential ownership/reference inconsistencies.
- Gateway logging settings and privacy recommendations.

The audit does not change Cloudflare resources.

### Recommended logging posture

For a privacy-conscious setup that still retains useful block-event diagnostics, the project recommends reviewing these settings in Cloudflare:

- PII redaction enabled (`redact_pii=true`).
- Log all events disabled (`log_all=false`).
- Blocked events enabled (`log_blocks=true`) for DNS, HTTP, and L4 rule types where blocked-event records are useful.

These are recommendations and account-level settings, not settings automatically changed by the updater or audit script. Review your troubleshooting needs and Cloudflare retention options before changing them.

Cloudflare documents PII redaction for activity logs as covering fields such as source IP, user email, user ID, device ID, URL, referrer, and user agent. Redaction behavior depends on the relevant Cloudflare logging product and configuration; do not assume that every analytics dataset contains the same fields.

## GitHub Actions workflows

The repository includes these workflows:

| Workflow | Purpose |
|---|---|
| **Cloudflare Gateway Adblock Updater** | Runs the updater on a schedule and can be started manually. |
| **Cloudflare Gateway Cleanup** | Removes the updater-owned HaGeZi policy and recognized lists when intentionally uninstalling the updater. |
| **Delete Gateway Lists by Prefix** | Provides a guarded, dry-run-first way to delete lists matching an exact prefix. |
| **Cloudflare Gateway Read-only Audit** | Runs a scheduled and manually triggered read-only configuration audit. |
| **Tests** | Runs the offline unit test suite on supported Python versions. |

### Cleanup and deletion safeguards

- The cleanup workflow is intended for intentional removal of this updater, not routine maintenance.
- Cleanup recognizes updater-owned resources and skips lists still referenced by another Gateway policy.
- Generic prefix deletion defaults to dry-run.
- The deletion tool rejects blank or short prefixes and wildcard characters.
- Applying a deletion requires entering the exact prefix again.
- Lists referenced by any Gateway policy are skipped.
- Updater, cleanup, and generic deletion workflows share a concurrency group to prevent overlapping Gateway writes.

Read the workflow inputs and inspect the dry-run output before applying any destructive operation.

## Setup

### 1. Fork the repository

Fork this repository to your GitHub account.

### 2. Create a Cloudflare API token

Create an API token with the Account / Zero Trust permissions required to read and edit Gateway policies and lists. Use the narrowest permissions that allow the workflows to operate.

### 3. Add GitHub Actions secrets

In your fork, open **Settings → Secrets and variables → Actions** and add:

| Secret | Value |
|---|---|
| `CLOUDFLARE_API_TOKEN` | Your Cloudflare API token |
| `CLOUDFLARE_ACCOUNT_ID` | Your Cloudflare account ID |

Do not put tokens, account secrets, or credential-bearing clone URLs in source files, workflow logs, screenshots, or public issues. If a token is exposed, revoke it and create a replacement.

### 4. Review the safety limits

The repository's updater workflow already sets `MAX_GATEWAY_LISTS=297`, based on the verified minimum described above. Local executions still default to `0` (no list growth) unless you explicitly set the environment variable. Do not raise the workflow ceiling above 297 without new capacity evidence. Review the source-size and shrink safeguards before the first run.

### 5. Run the updater

Open **Actions → Cloudflare Gateway Adblock Updater**, start it manually, and inspect the workflow output. Confirm that the policy and list checks pass.

## Configuration

The updater supports these environment variables:

| Variable | Default | Purpose |
|---|---:|---|
| `MAX_GATEWAY_LISTS` | `0` in the Python script; `297` in the repository updater workflow | Maximum temporary Gateway list ceiling. Zero uses the current account list count and prevents growth. The workflow value of 297 is the verified minimum, not the exact account maximum. |
| `MAX_LISTS_WARNING` | `270` | Warning threshold. Zero uses the effective list ceiling. |
| `MIN_DOMAIN_COUNT` | `100000` | Minimum accepted source-domain count. |
| `MAX_DOMAIN_SHRINK_PERCENT` | `50` | Maximum allowed reduction against the current managed domain count. |
| `ALLOW_LARGE_SHRINK` | `false` | Explicit one-run override for a reviewed, intentional large reduction. |
| `MAX_CONCURRENT_REQUESTS` | `5` | Maximum concurrent API operations, including list-item reads. |
| `MAX_PAGINATION_PAGES` | `100` | Hard limit for page requests per collection/list read; aborts rather than trusting a potentially incomplete result. |
| `REQUEST_TIMEOUT` | `30` | HTTP timeout in seconds. |
| `CHECK_VERSIONS` | `true` | Skip unchanged source versions only after checking policy health. |
| `FRESH_START` | `false` | Force a source refresh while retaining non-destructive diff synchronization. |

If an upstream release legitimately falls below the minimum domain count or crosses the shrink threshold, inspect the downloaded source first. Only then adjust `MIN_DOMAIN_COUNT` or use `ALLOW_LARGE_SHRINK=true` for that specific reviewed run.

Do not raise quota limits or disable source safeguards just to make a failed workflow pass.

## Run locally

### Linux / macOS

```bash
python -m pip install -r requirements.txt
export CLOUDFLARE_API_TOKEN="your-token"
export CLOUDFLARE_ACCOUNT_ID="your-account-id"
python update_gateway.py
```

### Windows PowerShell

```powershell
python -m pip install -r requirements.txt
$env:CLOUDFLARE_API_TOKEN = "your-token"
$env:CLOUDFLARE_ACCOUNT_ID = "your-account-id"
python update_gateway.py
```

Keep credentials in environment variables or a secure secret manager. Never commit a populated `.env` file or paste a live token into a command that may be saved in shell history.

## Tests

Install the dependencies and run:

```bash
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
```

The unit tests are offline. They do not contact Cloudflare and do not mutate account resources.

## Operational notes

- **Policy health check fails:** Verify that the exact HaGeZi policy is enabled, uses the intended block action and DNS filter, has the expected precedence, and references the expected managed lists.
- **Source rejected:** Inspect the downloaded source, domain count, and any upstream format changes before overriding a safeguard.
- **List-capacity guard triggered:** Confirm the account's actual allowance before setting a higher `MAX_GATEWAY_LISTS` value.
- **Description repair proposes unexpected changes:** Do not apply. Check policy references, list ownership descriptions, numbering, and the fresh expected change count.
- **API error:** Verify the token permissions, account ID, and Cloudflare API status. A failed API operation should not be treated as a successful update.
- **App or website stops working:** Identify the exact blocked domain and the policy that matched it. Test a narrow, temporary exception only after confirming the domain is required and trustworthy. Do not disable the whole blocklist as a first response.
- **A list is shared by another policy:** Do not delete it through cleanup or prefix deletion. The safety checks are designed to skip shared references.

## Maintenance changes

This section records the major reliability and maintenance work added to the project.

### 1. Fail-closed list-capacity protection

- Added a projected list-capacity check before resource writes.
- Made `MAX_GATEWAY_LISTS=0` use the current account list count as a temporary ceiling.
- Prevented automatic list growth unless an operator explicitly configures a verified higher ceiling.
- Added protection so a source expansion cannot begin a partial update that exceeds the configured ceiling.

### 2. Read-only Gateway audit

- Added `gateway_audit.py`.
- Added a scheduled and manually triggered GitHub Actions audit.
- Added checks for managed policy/list references and stale list-description metadata.
- Added reporting for logging privacy settings and recommendations.
- Kept the audit read-only: it does not rewrite policies, lists, or logging settings.

### 3. List-description repair utility

- Added `repair_list_descriptions.py`.
- Made dry-run the default.
- Added strict checks for the managed policy, complete list references, contiguous numbering, ownership metadata, and cross-policy sharing.
- Added guarded manual apply with an expected-change-count confirmation.
- Limited writes to list name/description metadata and verified item counts after updates.

### 4. Tests and workflow safety

- Added or expanded offline unit tests for the updater's safety behavior.
- Added/maintained a dedicated GitHub Actions test workflow.
- Serialized updater, cleanup, and generic deletion workflows to avoid concurrent resource writes.
- Retained dry-run-first behavior and reference checks for deletion tools.

### 5. Verified Gateway list capacity

- On 2026-12-09, the account inventory contained 247 lists.
- Cloudflare accepted 50 additional temporary empty DOMAIN lists, demonstrating support for at least 297 simultaneous lists.
- All temporary probe lists were deleted and cleanup was verified; the non-probe inventory remained unchanged.
- No quota rejection occurred, so 297 is recorded as a proven minimum rather than an exact maximum.
- The scheduled/manual updater workflow uses `MAX_GATEWAY_LISTS=297` as its temporary-peak safety ceiling.

### 6. Live account maintenance

The live account maintenance associated with this project also included:

- Correcting 240 stale HaGeZi list descriptions from the old `/277` denominator to `/246`; all 246 managed descriptions were then verified as `/246`.
- Reviewing Gateway logging configuration. The account was observed with PII redaction enabled, `log_all=false`, and `log_blocks=true`.
- Disabling EDNS Client Subnet support (`ecs_support=false`) and DNS64 (`dns64_enabled=false`) in the Gateway DNS location configuration.

These are account-level maintenance actions, not behavior performed by the repository's scheduled updater. ECS and DNS64 settings should be revisited if your network requirements change; disabling ECS can reduce client-subnet exposure to authoritative DNS providers but may affect CDN geographic optimization, while DNS64 is generally needed only for specific IPv6-only/NAT64 environments.

## License

This project is licensed under the MIT License. See [LICENSE](LICENSE).
