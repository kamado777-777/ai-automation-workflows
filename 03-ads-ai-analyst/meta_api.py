"""Reads the same daily campaign rows from the Meta Marketing API."""
import json
from datetime import date, timedelta

import aiohttp

from metrics import DataError, DayStat

API_URL = "https://graph.facebook.com/v27.0"
FIELDS = "campaign_name,account_currency,spend,impressions,inline_link_clicks,actions"


def count_leads(actions: list[dict]) -> int:
    """`lead` is already the total, so website and form leads are added up only when it is missing."""
    values = {a["action_type"]: int(float(a["value"])) for a in actions}
    if "lead" in values:
        return values["lead"]
    return values.get("offsite_conversion.fb_pixel_lead", 0) + values.get("onsite_conversion.lead_grouped", 0)


async def fetch_stats(account_id: str, token: str, days: int = 14, api_url: str = API_URL) -> tuple[list[DayStat], str]:
    """Return daily rows for the last `days` full days and the account currency."""
    until = date.today() - timedelta(days=1)
    params = {
        "level": "campaign",
        "time_increment": "1",
        "time_range": json.dumps({"since": str(until - timedelta(days=days - 1)), "until": str(until)}),
        "fields": FIELDS,
        "limit": "500",
    }
    rows, currency = [], ""
    timeout = aiohttp.ClientTimeout(total=60)
    async with aiohttp.ClientSession(headers={"Authorization": f"Bearer {token}"}, timeout=timeout) as session:
        while True:
            async with session.get(f"{api_url}/{account_id}/insights", params=params) as response:
                data = await response.json()
            if "error" in data:
                error = data["error"]
                raise DataError(f"Facebook API, помилка {error.get('code')}: {error.get('message')}")

            for item in data.get("data", []):
                currency = item["account_currency"]
                rows.append(DayStat(
                    day=date.fromisoformat(item["date_start"]),
                    campaign=item["campaign_name"],
                    spend=float(item.get("spend", 0)),
                    impressions=int(item.get("impressions", 0)),
                    clicks=int(item.get("inline_link_clicks", 0)),
                    leads=count_leads(item.get("actions", [])),
                ))

            paging = data.get("paging", {})
            if "next" not in paging:
                return rows, currency
            params["after"] = paging["cursors"]["after"]
