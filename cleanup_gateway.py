# Cloudflare Gateway Adblock Updater - Cleanup Script
# Description: 
# Deletes only the Cloudflare Gateway policies and lists created by update_gateway.py. 
# Manually created policies are not affected.
#
# GitHub: https://github.com/SeriousHoax
# License: MIT

import asyncio
import logging
import aiohttp
import sys

# Import shared configuration and helpers from the main script
from update_gateway import (
    blocklists, 
    headers, 
    base_url, 
    get_all_paginated, 
    async_delete_lists_batch,
    api_request,
    check_api_response,
    is_managed_list,
    is_managed_policy,
    ensure_credentials
)

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(message)s'
)async def main():
    ensure_credentials()
    logger.info("🎬 Starting Cloudflare Gateway Adblock Cleanup...")
    logger.warning(
        "Only updater-owned HaGeZi lists and its exact policy will be removed. "
        "Other Gateway policies and manually-created lists are preserved."
    )
    try:
        all_policies = get_all_paginated(f"{base_url}/rules")
        all_lists = get_all_paginated(f"{base_url}/lists")
    except Exception as e:
        logger.error("🚫 Failed to fetch Gateway state: %s", e)
        return False

    errors = []
    total_deleted = 0
    for bl in blocklists:
        filter_name = bl['name']
        policy = next((p for p in all_policies if p.get('name') == filter_name), None)
        logger.info("🧵 Processing cleanup for: %s", filter_name)

        if policy and is_managed_policy(policy, filter_name):
            try:
                response = api_request('DELETE', f"{base_url}/rules/{policy['id']}")
                check_api_response(response, f"deleting policy {filter_name}")
                logger.info("  🧹 Deleted updater-owned policy: %s", filter_name)
            except Exception as e:
                logger.error("  🚫 Failed to delete policy %s: %s", filter_name, e)
                errors.append(f"policy:{filter_name}")
                # Keep lists if the rule may still reference them.
                continue
        elif policy:
            logger.warning(
                "  ⚠️ Policy '%s' is not updater-owned; leaving it and its lists untouched.",
                filter_name
            )
            continue

        lists_to_delete = [item for item in all_lists if is_managed_list(item, filter_name)]
        if lists_to_delete:
            deleted = await async_delete_lists_batch(lists_to_delete)
            total_deleted += deleted
            if deleted != len(lists_to_delete):
                logger.error(
                    "  🚫 Deleted %s/%s owned lists for %s",
                    deleted, len(lists_to_delete), filter_name
                )
                errors.append(f"lists:{filter_name}")
        else:
            logger.info("  ℹ️ No updater-owned lists found.")

    if errors:
        logger.error("🚫 Cleanup incomplete: %s", ", ".join(errors))
        return False

    logger.info("✨ Cleanup completed. Deleted %s updater-owned list(s).", total_deleted)
    return True


("✨ Cleanup completed successfully!")

if __name__ == "__main__":
    try:
        success = asyncio.run(main())
        if not success:
            sys.exit(1)
    except KeyboardInterrupt:
        logger.info("\n🛑 Cleanup cancelled by user.")
    except Exception as e:
        logger.error(f"🚫 Unexpected error: {e}", exc_info=True)
