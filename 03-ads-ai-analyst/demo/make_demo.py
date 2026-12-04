"""Creates two files with the same fictional account:
demo_ads.csv   - Ads Manager export format, for the /demo command
demo_sheet.csv - for import into Google Sheets. Dates are formulas, so the data always ends yesterday
"""
import csv
import random
from datetime import date, timedelta
from pathlib import Path

END = date(2026, 12, 3)
DAYS = 21
# name: (daily spend, CPL in the first two weeks, CPL in the last week; None = no leads)
CAMPAIGNS = {
    "Львів | Членство | Відео": (24, 4.2, 4.5),
    "Київ | Членство | Карусель": (20, 5.1, 12.0),
    "Стратегічна сесія | Ретаргет": (12, 6.0, 5.6),
    "Подія місяця | Холодна аудиторія": (9, 7.5, None),
}
HEADER = ["Reporting starts", "Reporting ends", "Campaign name", "Results", "Result indicator",
          "Amount spent (USD)", "Impressions", "Link clicks"]

SHEET_HEADER = ["Date", "Campaign", "Spend", "Impressions", "Link clicks", "Leads", "Currency"]


def new_file(name, header):
    writer = csv.writer(open(Path(__file__).parent / name, "w", encoding="utf-8", newline=""))
    writer.writerow(header)
    return writer


random.seed(3)
export, sheet = new_file("demo_ads.csv", HEADER), new_file("demo_sheet.csv", SHEET_HEADER)
for offset in range(DAYS):
    day = END - timedelta(days=offset)
    for name, (budget, old_cpl, new_cpl) in CAMPAIGNS.items():
        spend = round(budget * random.uniform(0.9, 1.1), 2)
        cpl = new_cpl if offset < 7 else old_cpl
        leads = round(spend / cpl * random.uniform(0.8, 1.2)) if cpl else 0
        impressions = int(spend * random.uniform(75, 95))
        clicks = int(impressions * random.uniform(0.010, 0.016))
        export.writerow([day, day, name, leads or "", "actions:leadgen.other" if leads else "", spend, impressions, clicks])
        # whole numbers: "24.5" turns into a date in some Google Sheets locales
        sheet.writerow([f"=TODAY()-{offset + 1}", name, round(spend), impressions, clicks, leads, "USD"])
