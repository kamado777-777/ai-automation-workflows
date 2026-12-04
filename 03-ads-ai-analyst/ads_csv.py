"""Reads a campaign table exported from Ads Manager (English interface, breakdown by day)."""
import csv
import io
import re
from datetime import date

from metrics import DataError, DayStat

REQUIRED = ["Reporting starts", "Reporting ends", "Campaign name", "Results", "Result indicator", "Impressions", "Link clicks"]


def parse_csv(content: bytes) -> tuple[list[DayStat], str]:
    """Return daily rows and the account currency."""
    try:
        reader = csv.DictReader(io.StringIO(content.decode("utf-8-sig")))
        columns = reader.fieldnames or []
        source = list(reader)
    except (UnicodeDecodeError, csv.Error):
        raise DataError("Не вдалося прочитати файл. Експортуйте таблицю з Ads Manager у форматі .csv.")

    spend_column = next((c for c in columns if re.fullmatch(r"Amount spent \([A-Z]{3}\)", c)), None)
    missing = [c for c in REQUIRED if c not in columns]
    if not spend_column:
        missing.append("Amount spent")
    if missing:
        raise DataError("У файлі бракує колонок: " + ", ".join(missing) + ". Потрібен експорт з англійського інтерфейсу Ads Manager.")

    rows = []
    for item in source:
        if not item["Campaign name"]:
            continue  # total row
        if item["Reporting starts"] != item["Reporting ends"]:
            raise DataError("Потрібна розбивка по днях: Breakdown → By time → Day.")
        try:
            # "Results" can also be purchases or messages, so only lead results are counted
            is_lead = "lead" in (item["Result indicator"] or "")
            rows.append(DayStat(
                day=date.fromisoformat(item["Reporting starts"]),
                campaign=item["Campaign name"],
                spend=float(item[spend_column] or 0),
                impressions=int(item["Impressions"] or 0),
                clicks=int(item["Link clicks"] or 0),
                leads=int(item["Results"] or 0) if is_lead else 0,
            ))
        except ValueError:
            raise DataError(f"Незрозуміле число або дата в рядку кампанії «{item['Campaign name']}».")
    return rows, spend_column[-4:-1]
