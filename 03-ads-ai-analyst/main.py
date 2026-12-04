"""Telegram bot: ad statistics in, report with AI conclusions out. Sends a daily report by itself."""
import asyncio
import logging
from datetime import date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from aiogram import Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.filters import Command, CommandStart
from aiogram.types import Message
from pydantic_settings import BaseSettings, SettingsConfigDict

from ads_csv import parse_csv
from analyst import analyze
from meta_api import fetch_stats
from metrics import DataError, DayStat, build_report
from sheet import read_sheet
from telegram_text import render

DEMO_FILE = Path(__file__).parent / "demo" / "demo_ads.csv"
MAX_FILE_SIZE = 5 * 1024 * 1024
TIMEZONE = ZoneInfo("Europe/Kyiv")

START_TEXT = """Вітаю! Я аналізую рекламу у Facebook.

Надішліть мені CSV з Ads Manager, і я порахую витрати, ліди та CPL, знайду проблемні кампанії й підкажу, що робити.

<b>Як отримати файл:</b>
1. Виберіть період від 14 днів.
2. Breakdown → By time → Day.
3. Export table data → .csv.

/demo — приклад звіту на вигаданих даних"""


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=Path(__file__).parent / ".env", extra="ignore")

    bot_token: str
    gemini_api_key: str
    gemini_model: str = "gemini-3.5-flash-lite"
    # Automatic reports, sent only to the owner. Data comes from a Google Sheet or from the Meta Marketing API
    owner_id: int = 0
    report_time: time = time(9, 0)
    sheet_id: str = ""
    google_key: str = ""
    meta_token: str = ""
    meta_account_id: str = ""


router = Router()


async def send_report(bot: Bot, chat_id: int, settings: Settings, rows: list[DayStat], currency: str) -> None:
    report = build_report(rows, currency)
    await bot.send_chat_action(chat_id, "typing")
    try:
        analysis = await analyze(report, settings.gemini_api_key, settings.gemini_model)
    except Exception:
        logging.exception("AI analysis failed")
        analysis = None  # the client still gets the numbers
    await bot.send_message(chat_id, render(report, analysis))


async def send_live_report(bot: Bot, settings: Settings) -> None:
    if settings.sheet_id:
        rows, currency = await asyncio.to_thread(read_sheet, settings.sheet_id, settings.google_key)
    elif settings.meta_token:
        rows, currency = await fetch_stats(settings.meta_account_id, settings.meta_token)
    else:
        raise DataError("Автоматичні дані не підключені. Надішліть CSV або спробуйте /demo.")

    last_day = max((r.day for r in rows), default=None)
    if last_day and last_day < date.today() - timedelta(days=2):
        await bot.send_message(settings.owner_id, f"⚠️ Дані не оновлювалися з {last_day:%d.%m.%Y}. Перевірте джерело.")
    await send_report(bot, settings.owner_id, settings, rows, currency)


def seconds_until(report_time: time, now: datetime) -> float:
    target = datetime.combine(now.date(), report_time, now.tzinfo)
    if target <= now:
        target += timedelta(days=1)
    return target.timestamp() - now.timestamp()


async def daily_reports(bot: Bot, settings: Settings) -> None:
    while True:
        await asyncio.sleep(seconds_until(settings.report_time, datetime.now(TIMEZONE)))
        try:
            await send_live_report(bot, settings)
        except Exception as error:
            logging.exception("Daily report failed")
            reason = str(error) if isinstance(error, DataError) else "технічна помилка, деталі в логах."
            try:
                await bot.send_message(settings.owner_id, f"⚠️ Щоденний звіт не сформовано: {reason}", parse_mode=None)
            except Exception:
                logging.exception("Could not report the failure")


@router.message(CommandStart())
async def start(message: Message) -> None:
    await message.answer(START_TEXT)


@router.message(Command("demo"))
async def demo(message: Message, settings: Settings) -> None:
    await send_report(message.bot, message.chat.id, settings, *parse_csv(DEMO_FILE.read_bytes()))


@router.message(Command("report"))
async def live_report(message: Message, settings: Settings) -> None:
    if message.from_user.id != settings.owner_id:
        raise DataError("Ця команда доступна лише власнику бота. Надішліть CSV або спробуйте /demo.")
    await send_live_report(message.bot, settings)


@router.message(F.document)
async def csv_report(message: Message, settings: Settings) -> None:
    if not (message.document.file_name or "").lower().endswith(".csv"):
        raise DataError("Потрібен файл .csv з Ads Manager.")
    if (message.document.file_size or 0) > MAX_FILE_SIZE:
        raise DataError("Файл завеликий. Виберіть коротший період.")
    file = await message.bot.download(message.document)
    await send_report(message.bot, message.chat.id, settings, *parse_csv(file.read()))


@router.message()
async def other(message: Message) -> None:
    await message.answer("Надішліть CSV з Ads Manager або спробуйте /demo.")


@router.error()
async def on_error(event) -> None:
    message = event.update.message
    if isinstance(event.exception, DataError):
        text = str(event.exception)
    else:
        logging.error("Update failed", exc_info=event.exception)
        text = "Сталася технічна помилка. Спробуйте ще раз за кілька хвилин."
    if message:
        await message.answer(text, parse_mode=None)


async def main() -> None:
    logging.basicConfig(level=logging.INFO)
    settings = Settings()
    bot = Bot(settings.bot_token, default=DefaultBotProperties(parse_mode="HTML"))
    dispatcher = Dispatcher(settings=settings)
    dispatcher.include_router(router)
    if settings.owner_id and (settings.sheet_id or settings.meta_token):
        daily = asyncio.create_task(daily_reports(bot, settings))  # keep a reference so the task is not lost
        logging.info("Daily report at %s, %s", settings.report_time, TIMEZONE)
    await dispatcher.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
