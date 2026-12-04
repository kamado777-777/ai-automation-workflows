"""Turns a report into a Telegram message (HTML)."""
from html import escape

from metrics import Report

MAX_CAMPAIGNS = 10


def money(value: float | None, currency: str) -> str:
    return f"{value:.2f} {currency}" if value is not None else "—"


def render(report: Report, analysis: dict | None) -> str:
    now, before = report.current, report.previous
    lines = [
        f"📊 <b>Звіт {report.start:%d.%m} – {report.end:%d.%m.%Y}</b>",
        "",
        f"💸 Витрати: <b>{money(now.spend, report.currency)}</b>",
        f"🎯 Ліди: <b>{now.leads}</b>",
        f"📉 Ціна ліда: <b>{money(now.cpl, report.currency)}</b>",
    ]
    if before:
        change = f" ({report.cpl_change:+.0%})" if report.cpl_change is not None else ""
        lines.append(f"Попередній період: лідів {before.leads}, CPL {money(before.cpl, report.currency)}{change}")

    lines += ["", "<b>Кампанії</b>"]
    for name, stat in list(report.campaigns.items())[:MAX_CAMPAIGNS]:
        lines.append(f"• {escape(name[:60])}: {money(stat.spend, report.currency)}, лідів {stat.leads}, CPL {money(stat.cpl, report.currency)}")
    if len(report.campaigns) > MAX_CAMPAIGNS:
        lines.append(f"…і ще {len(report.campaigns) - MAX_CAMPAIGNS}")

    if report.alerts:
        lines += ["", "⚠️ <b>Зверніть увагу</b>"]
        lines += [f"• {escape(alert[:200])}" for alert in report.alerts[:5]]

    lines += ["", "🧠 <b>Висновок AI</b>"]
    if analysis:
        lines.append(escape(analysis["summary"][:600]))
        lines += [f"{i}. {escape(action[:300])}" for i, action in enumerate(analysis["actions"][:3], 1)]
    else:
        lines.append("Зараз недоступний. Цифри вище пораховані без AI.")
    return "\n".join(lines)
