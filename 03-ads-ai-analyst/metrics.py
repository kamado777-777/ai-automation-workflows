"""All numbers are calculated here. The LLM only explains them."""
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta

CPL_GROWTH_ALERT = 0.30   # account CPL grew by 30% or more
EXPENSIVE_CAMPAIGN = 1.5  # campaign CPL is 1.5x the account CPL
ENOUGH_SPEND = 2          # judge a campaign only after it spent 2x the account CPL


class DataError(Exception):
    """A problem the user can fix. The text is shown in the chat."""


@dataclass(frozen=True)
class DayStat:
    day: date
    campaign: str
    spend: float
    impressions: int
    clicks: int
    leads: int


@dataclass(frozen=True)
class Totals:
    spend: float
    impressions: int
    clicks: int
    leads: int

    @property
    def cpl(self) -> float | None:
        return self.spend / self.leads if self.leads else None

    @property
    def ctr(self) -> float | None:
        return self.clicks / self.impressions * 100 if self.impressions else None


@dataclass(frozen=True)
class Report:
    currency: str
    start: date
    end: date
    current: Totals
    previous: Totals | None
    campaigns: dict[str, Totals]
    previous_campaigns: dict[str, Totals]
    alerts: list[str]

    @property
    def cpl_change(self) -> float | None:
        if not (self.previous and self.previous.cpl and self.current.cpl):
            return None
        return self.current.cpl / self.previous.cpl - 1


def total(rows: list[DayStat]) -> Totals:
    return Totals(
        spend=round(sum(r.spend for r in rows), 2),
        impressions=sum(r.impressions for r in rows),
        clicks=sum(r.clicks for r in rows),
        leads=sum(r.leads for r in rows),
    )


def total_by_campaign(rows: list[DayStat]) -> dict[str, Totals]:
    groups = defaultdict(list)
    for row in rows:
        groups[row.campaign].append(row)
    campaigns = {name: total(items) for name, items in groups.items()}
    return dict(sorted(campaigns.items(), key=lambda item: -item[1].spend))


def build_report(rows: list[DayStat], currency: str, days: int = 7) -> Report:
    """Compare the last `days` days of delivery with the same number of days before them."""
    active = [r for r in rows if r.spend > 0]
    if not active:
        raise DataError("У даних немає витрат на рекламу. Виберіть період, коли реклама працювала.")

    end = max(r.day for r in active)
    start = end - timedelta(days=days - 1)
    current_rows = [r for r in active if r.day >= start]
    previous_rows = [r for r in active if start - timedelta(days=days) <= r.day < start]

    report = Report(
        currency=currency,
        start=start,
        end=end,
        current=total(current_rows),
        previous=total(previous_rows) if previous_rows else None,
        campaigns=total_by_campaign(current_rows),
        previous_campaigns=total_by_campaign(previous_rows),
        alerts=[],
    )
    report.alerts.extend(find_alerts(report, last_day=max(r.day for r in rows)))
    return report


def find_alerts(report: Report, last_day: date) -> list[str]:
    alerts = []
    if last_day > report.end:
        alerts.append(f"Реклама не витрачає бюджет з {report.end + timedelta(days=1):%d.%m.%Y}.")

    change = report.cpl_change
    if change is not None and change >= CPL_GROWTH_ALERT:
        alerts.append(f"CPL виріс на {change:.0%} порівняно з попереднім періодом.")

    cpl = report.current.cpl
    if cpl is None:
        alerts.append("За період немає жодного ліда.")
        return alerts

    for name, stat in report.campaigns.items():
        if stat.spend < cpl * ENOUGH_SPEND:
            continue  # too little data to judge
        if stat.leads == 0:
            alerts.append(f"«{name}»: витрачено {stat.spend:.2f} {report.currency}, лідів немає.")
        elif stat.cpl >= cpl * EXPENSIVE_CAMPAIGN:
            alerts.append(f"«{name}»: лід коштує {stat.cpl:.2f} {report.currency}, середній — {cpl:.2f}.")
    return alerts
