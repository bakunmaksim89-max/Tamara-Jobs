import os
import sys
import json
import hashlib
import asyncio
import logging
import feedparser
from datetime import datetime, timezone
from telegram import Bot
from telegram.constants import ParseMode

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", stream=sys.stdout)
log = logging.getLogger(__name__)

BOT_TOKEN = os.environ.get("BOT_TOKEN")
CHAT_ID   = os.environ.get("CHAT_ID")

if not BOT_TOKEN or not CHAT_ID:
    log.error("BOT_TOKEN and CHAT_ID must be set in Railway Variables")
    sys.exit(1)

SEEN_FILE   = "seen_jobs.json"
CHECK_HOURS = 24

SOURCES = [
    {"label": "1 Erasmus/EU",            "emoji": "🎓", "url": "https://www.indeed.com/rss?q=Erasmus+Coordinator+English&l=Europe&sort=date"},
    {"label": "1 Erasmus/EU",            "emoji": "🎓", "url": "https://reliefweb.int/jobs/rss.xml?search=education+coordinator+english"},
    {"label": "1 Erasmus/EU",            "emoji": "🎓", "url": "https://www.idealist.org/en/jobs/rss?q=education+coordinator+europe"},
    {"label": "2 Relocation",            "emoji": "✈️", "url": "https://www.indeed.com/rss?q=relocation+consultant+English&l=Europe&sort=date"},
    {"label": "2 Relocation",            "emoji": "✈️", "url": "https://www.indeed.com/rss?q=global+mobility+coordinator+English&l=Europe&sort=date"},
    {"label": "2 Relocation",            "emoji": "✈️", "url": "https://www.indeed.com/rss?q=global+assignment+consultant&sort=date"},
    {"label": "4 Programme Coordinator", "emoji": "🌍", "url": "https://www.idealist.org/en/jobs/rss?q=international+programme+coordinator"},
    {"label": "4 Programme Coordinator", "emoji": "🌍", "url": "https://reliefweb.int/jobs/rss.xml?search=programme+coordinator+english"},
    {"label": "4 Programme Coordinator", "emoji": "🌍", "url": "https://www.indeed.com/rss?q=international+project+coordinator+English&l=Europe&sort=date"},
    {"label": "6 Mystery Shopping",      "emoji": "🕵️", "url": "https://www.indeed.com/rss?q=mystery+shopper+international&sort=date"},
    {"label": "6 Mystery Shopping",      "emoji": "🕵️", "url": "https://www.indeed.com/rss?q=CX+evaluator+luxury&l=Europe&sort=date"},
    {"label": "7 Field Research",        "emoji": "📊", "url": "https://www.indeed.com/rss?q=field+research+coordinator&l=Europe&sort=date"},
    {"label": "7 Field Research",        "emoji": "📊", "url": "https://reliefweb.int/jobs/rss.xml?search=research+coordinator+english"},
]

SKIP_WORDS = ["deutsch", "german required", "french required", "dutch required", "sprachkenntnisse", "néerlandais"]

def load_seen():
    try:
        if os.path.exists(SEEN_FILE):
            with open(SEEN_FILE) as f:
                return set(json.load(f))
    except Exception:
        pass
    return set()

def save_seen(seen):
    try:
        with open(SEEN_FILE, "w") as f:
            json.dump(list(seen), f)
    except Exception as e:
        log.warning(f"Could not save seen file: {e}")

def job_id(title, link):
    return hashlib.md5(f"{title}{link}".encode()).hexdigest()

def fetch_rss(url):
    try:
        feed = feedparser.parse(url)
        jobs = []
        for entry in feed.entries[:10]:
            jobs.append({
                "title":   entry.get("title", "No title"),
                "link":    entry.get("link", ""),
                "summary": entry.get("summary", "")[:300],
            })
        return jobs
    except Exception as e:
        log.warning(f"RSS error {url}: {e}")
        return []

def is_relevant(job):
    text = (job["title"] + " " + job["summary"]).lower()
    for word in SKIP_WORDS:
        if word in text:
            return False
    return True

def format_job(job, source):
    title = job["title"].replace("<", "&lt;").replace(">", "&gt;")[:120]
    return (
        f"{source['emoji']} <b>{title}</b>\n"
        f"📂 {source['label']}\n"
        f'<a href="{job["link"]}">Открыть вакансию →</a>'
    )

async def check_and_send():
    bot  = Bot(token=BOT_TOKEN)
    seen = load_seen()
    new_jobs = []

    for source in SOURCES:
        log.info(f"Checking: {source['label']}")
        for job in fetch_rss(source["url"]):
            if not job["link"]:
                continue
            jid = job_id(job["title"], job["link"])
            if jid in seen:
                continue
            if not is_relevant(job):
                continue
            seen.add(jid)
            new_jobs.append((job, source))

    save_seen(seen)
    now_str = datetime.now(timezone.utc).strftime("%d %b %Y %H:%M UTC")

    if not new_jobs:
        log.info("No new jobs.")
        await bot.send_message(chat_id=CHAT_ID, text=f"🤖 Проверка {now_str} — новых вакансий нет. Следующая через 24ч.", parse_mode=ParseMode.HTML)
        return

    await bot.send_message(chat_id=CHAT_ID, text=f"🔔 <b>Новые вакансии — {now_str}</b>\nНайдено: {len(new_jobs)} 👇", parse_mode=ParseMode.HTML)
    await asyncio.sleep(1)

    for job, source in new_jobs:
        try:
            await bot.send_message(chat_id=CHAT_ID, text=format_job(job, source), parse_mode=ParseMode.HTML, disable_web_page_preview=True)
            await asyncio.sleep(0.4)
        except Exception as e:
            log.error(f"Send error: {e}")

    log.info(f"Sent {len(new_jobs)} jobs.")

async def main():
    log.info(f"Bot starting. CHAT_ID={CHAT_ID}, sources={len(SOURCES)}")
    await asyncio.sleep(15)
    while True:
        try:
            await check_and_send()
        except Exception as e:
            log.error(f"Check failed: {e}")
        log.info(f"Sleeping {CHECK_HOURS}h")
        await asyncio.sleep(CHECK_HOURS * 3600)

if __name__ == "__main__":
    asyncio.run(main())
