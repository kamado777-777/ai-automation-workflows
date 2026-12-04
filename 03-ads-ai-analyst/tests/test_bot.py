import json
import sys
import unittest
from datetime import date, datetime, time, timedelta
from pathlib import Path
from unittest.mock import AsyncMock, patch

from aiohttp import ClientResponseError, web
from aiohttp.test_utils import TestServer

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

import main
from ads_csv import parse_csv
from analyst import analyze, facts, invented_numbers
from meta_api import count_leads, fetch_stats
from metrics import DataError, DayStat, build_report
from sheet import COLUMNS, parse_table
from telegram_text import render

HEADER = "Reporting starts,Reporting ends,Campaign name,Results,Result indicator,Amount spent (USD),Impressions,Link clicks\n"


def row(day, campaign="A", spend=10.0, leads=2):
    return DayStat(date(2026, 12, day), campaign, spend, 1000, 10, leads)


def demo_report():
    return build_report(*parse_csv((ROOT / "demo" / "demo_ads.csv").read_bytes()))


class CsvTest(unittest.TestCase):
    def test_counts_only_leads(self):
        rows, currency = parse_csv((HEADER
            + "2026-12-01,2026-12-01,A,3,actions:leadgen.other,9.5,100,5\n"
            + "2026-12-01,2026-12-01,B,7,actions:link_click,1,100,7\n"
            + "2026-12-01,2026-12-01,C,,,0,,\n").encode())
        self.assertEqual([r.leads for r in rows], [3, 0, 0])
        self.assertEqual(currency, "USD")

    def test_explains_what_is_wrong(self):
        cases = {
            b"a,b\n1,2\n": "бракує колонок",
            (HEADER + "2026-12-01,2026-12-07,A,3,lead,9,100,5\n").encode(): "розбивка по днях",
            (HEADER + "2026-12-01,2026-12-01,A,x,lead,9,100,5\n").encode(): "Незрозуміле число",
            b"\xff\xfe\x00": "Не вдалося прочитати",
            b"": "бракує колонок",
        }
        for content, text in cases.items():
            with self.subTest(text), self.assertRaisesRegex(DataError, text):
                parse_csv(content)


class SheetTest(unittest.TestCase):
    def test_reads_sheet_dates_and_empty_cells(self):
        rows, currency = parse_table([COLUMNS, [46357, "A", 12.5, 900, 11, 3, "UAH"], ["2026-12-02", "B", 0, "", "", "", "UAH"], []])
        self.assertEqual([r.day for r in rows], [date(2026, 12, 1), date(2026, 12, 2)])
        self.assertEqual((rows[0].spend, rows[1].leads, currency), (12.5, 0, "UAH"))

    def test_explains_what_is_wrong(self):
        for table, text in [([], "Перший рядок"), ([["Day"]], "Перший рядок"), ([COLUMNS, [46357, "A", "abc"]], "рядку 2")]:
            with self.subTest(text), self.assertRaisesRegex(DataError, text):
                parse_table(table)


class DailyReportTest(unittest.IsolatedAsyncioTestCase):
    def test_waits_until_the_next_report_time(self):
        def hours(*now):
            return main.seconds_until(time(9, 0), datetime(*now, tzinfo=main.TIMEZONE)) / 3600

        self.assertEqual(hours(2026, 12, 4, 8, 0), 1)
        self.assertEqual(hours(2026, 12, 4, 9, 0), 24)
        self.assertEqual(hours(2026, 3, 28, 9, 0), 23)  # the night clocks go forward

    async def test_sheet_report_goes_to_the_owner(self):
        for age, messages in [(1, 1), (10, 2)]:  # old data adds a warning
            settings = main.Settings(_env_file=None, bot_token="1:a", gemini_api_key="x", owner_id=7, sheet_id="s")
            stat = DayStat(date.today() - timedelta(days=age), "A", 10, 100, 5, 2)
            bot = AsyncMock()
            with patch("main.read_sheet", return_value=([stat], "USD")), patch("main.analyze", AsyncMock(return_value=None)):
                await main.send_live_report(bot, settings)
            self.assertEqual([c.args[0] for c in bot.send_message.call_args_list], [7] * messages)

    async def test_failure_is_reported_and_the_loop_continues(self):
        settings = main.Settings(_env_file=None, bot_token="1:a", gemini_api_key="x", owner_id=7, sheet_id="s")
        bot = AsyncMock()
        sleep = AsyncMock(side_effect=[None, None, KeyboardInterrupt])
        with patch("main.asyncio.sleep", sleep), patch("main.read_sheet", side_effect=DataError("Немає доступу")),                 self.assertLogs(level="ERROR"), self.assertRaises(KeyboardInterrupt):
            await main.daily_reports(bot, settings)
        self.assertEqual(bot.send_message.call_count, 2)
        self.assertIn("Немає доступу", bot.send_message.call_args.args[1])


class MetricsTest(unittest.TestCase):
    def test_compares_two_periods(self):
        report = build_report([row(d, leads=4) for d in range(1, 8)] + [row(d, leads=2) for d in range(8, 15)], "USD")
        self.assertEqual((report.current.cpl, report.previous.cpl, report.cpl_change), (5.0, 2.5, 1.0))
        self.assertIn("CPL виріс на 100%", report.alerts[0])

    def test_campaign_alerts_need_enough_spend(self):
        rows = [row(d) for d in range(1, 8)] + [row(7, "No leads", 30, 0), row(7, "Too early", 3, 0)]
        text = " ".join(build_report(rows, "USD").alerts)
        self.assertIn("No leads", text)
        self.assertNotIn("Too early", text)

    def test_no_spend_and_no_leads(self):
        with self.assertRaises(DataError):
            build_report([row(1, spend=0)], "USD")
        report = build_report([row(1, leads=0)], "USD")
        self.assertIn("немає жодного ліда", report.alerts[0])
        self.assertIn("—", render(report, None))


class MetaApiTest(unittest.IsolatedAsyncioTestCase):
    def test_lead_total_is_not_counted_twice(self):
        parts = [{"action_type": "offsite_conversion.fb_pixel_lead", "value": "2"},
                 {"action_type": "onsite_conversion.lead_grouped", "value": "3"}]
        self.assertEqual(count_leads(parts + [{"action_type": "lead", "value": "5"}]), 5)
        self.assertEqual(count_leads(parts), 5)

    async def fetch(self, handler):
        app = web.Application()
        app.router.add_get("/act_1/insights", handler)
        async with TestServer(app) as server:
            return await fetch_stats("act_1", "secret", api_url=str(server.make_url("")).rstrip("/"))

    async def test_reads_all_pages(self):
        async def handler(request):
            self.assertEqual(request.headers["Authorization"], "Bearer secret")
            item = {"date_start": "2026-12-01", "campaign_name": "A", "account_currency": "UAH", "spend": "5.5", "impressions": "10"}
            page = {"data": [item]}
            if "after" not in request.query:
                page["paging"] = {"next": "url", "cursors": {"after": "x"}}
            return web.json_response(page)

        rows, currency = await self.fetch(handler)
        self.assertEqual((len(rows), currency, rows[0].spend), (2, "UAH", 5.5))

    async def test_shows_the_real_error(self):
        async def handler(request):
            return web.json_response({"error": {"code": 190, "message": "Token expired"}}, status=400)

        with self.assertRaisesRegex(DataError, "190: Token expired"):
            await self.fetch(handler)


class AnalystTest(unittest.IsolatedAsyncioTestCase):
    def test_finds_invented_numbers(self):
        self.assertEqual(invented_numbers("CPL 5,50 і 99 лідів", '{"cpl": 5.5}'), {99.0})

    async def ask(self, *summaries):
        report, calls = demo_report(), []

        async def handler(request):
            calls.append(await request.json())
            summary = summaries[len(calls) - 1]
            if isinstance(summary, int):
                return web.Response(status=summary)
            text = json.dumps({"summary": summary, "actions": ["Перевірте форму."]})
            return web.json_response({"candidates": [{"content": {"parts": [{"text": text}]}}]})

        app = web.Application()
        app.router.add_post("/{model}", handler)
        async with TestServer(app) as server:
            return await analyze(report, "key", "m", api_url=str(server.make_url("")).rstrip("/")), len(calls)

    async def test_retries_and_then_gives_up(self):
        self.assertEqual((await self.ask("Лідів 98765", "Ціна ліда зросла."))[0]["summary"], "Ціна ліда зросла.")
        self.assertEqual(await self.ask("Лідів 98765", "Лідів 98765"), (None, 2))

    async def test_waits_when_gemini_is_overloaded(self):
        with patch("analyst.RETRY_DELAYS", (0, 0)), self.assertLogs(level="WARNING") as logs:
            answer, calls = await self.ask(503, 429, "Ціна ліда зросла.")
            self.assertEqual((answer["summary"], calls), ("Ціна ліда зросла.", 3))
            for statuses in ((503, 503, 503), (400,)):  # gives up after the last delay; a bad request is not repeated
                with self.assertRaises(ClientResponseError):
                    await self.ask(*statuses)
        self.assertNotIn("api-key", "".join(logs.output))


class TextTest(unittest.TestCase):
    def test_escapes_names_and_fits_telegram(self):
        rows = [row(1, f"<b>{i}" + "x" * 300, 10, 1) for i in range(40)]
        text = render(build_report(rows, "USD"), {"summary": "y" * 5000, "actions": ["z" * 5000] * 9})
        self.assertNotIn("<b>1x", text)
        self.assertLess(len(text), 4096)


if __name__ == "__main__":
    unittest.main()
