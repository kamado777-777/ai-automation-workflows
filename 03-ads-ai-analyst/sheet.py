"""Reads daily campaign rows from a Google Sheet that a connector keeps up to date."""
import json
from datetime import date, timedelta

import gspread

from metrics import DataError, DayStat

COLUMNS = ["Date", "Campaign", "Spend", "Impressions", "Link clicks", "Leads", "Currency"]
SHEETS_EPOCH = date(1899, 12, 30)  # Google Sheets stores a date as a number of days since this day


def parse_table(table: list[list]) -> tuple[list[DayStat], str]:
    """Return daily rows and the account currency."""
    if not table or table[0][:len(COLUMNS)] != COLUMNS:
        raise DataError("Перший рядок таблиці має бути таким: " + " | ".join(COLUMNS))

    rows, currency = [], ""
    for number, line in enumerate(table[1:], start=2):
        if not line or line[0] == "":
            continue
        day, campaign, spend, impressions, clicks, leads, currency = (line + [""] * len(COLUMNS))[:len(COLUMNS)]
        try:
            rows.append(DayStat(
                day=date.fromisoformat(day) if isinstance(day, str) else SHEETS_EPOCH + timedelta(days=int(day)),
                campaign=str(campaign),
                spend=float(spend or 0),
                impressions=int(impressions or 0),
                clicks=int(clicks or 0),
                leads=int(leads or 0),
            ))
        except ValueError:
            raise DataError(f"Незрозуміле число або дата в рядку {number} таблиці.")
    return rows, currency


def read_sheet(sheet_id: str, key: str) -> tuple[list[DayStat], str]:
    """`key` is a path to the service account key file, or the text of that file (for hosting)."""
    if not key.lstrip().startswith("{"):
        with open(key, encoding="utf-8") as file:
            key = file.read()
    client = gspread.service_account_from_dict(json.loads(key), scopes=gspread.auth.READONLY_SCOPES)
    try:
        sheet = client.open_by_key(sheet_id).sheet1
        table = sheet.get_values(value_render_option="UNFORMATTED_VALUE", date_time_render_option="SERIAL_NUMBER")
    except (PermissionError, gspread.SpreadsheetNotFound):
        raise DataError("Немає доступу до таблиці. Відкрийте її для email сервісного акаунта.")
    return parse_table(table)
