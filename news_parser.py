import feedparser
import requests
import logging
import re
from datetime import datetime
from typing import List, Dict
from database import Database

logger = logging.getLogger(__name__)

# ── RSS Feed Registry ────────────────────────────────────────────────────────
RSS_FEEDS = [
    # ── General Russian news ──────────────────────────────────────────────────
    {"url": "https://lenta.ru/rss/news",
     "source": "Lenta.ru", "lang": "ru", "tags": ["новости", "россия"]},

    {"url": "https://tass.ru/rss/v2.xml",
     "source": "TASS", "lang": "ru", "tags": ["новости", "политика"]},

    {"url": "https://www.vedomosti.ru/rss/news",
     "source": "Vedomosti", "lang": "ru", "tags": ["бизнес", "экономика", "финансы"]},

    {"url": "https://www.kommersant.ru/RSS/main.xml",
     "source": "Kommersant", "lang": "ru", "tags": ["бизнес", "экономика", "политика"]},

    {"url": "https://iz.ru/xml/rss/all.xml",
     "source": "Izvestia", "lang": "ru", "tags": ["новости", "политика"]},

    # ── RBC (corrected URL: 30 not 20) ────────────────────────────────────────
    {"url": "https://rssexport.rbc.ru/rbcnews/news/30/full.rss",
     "source": "RBC", "lang": "ru", "tags": ["бизнес", "экономика", "финансы"]},

    # ── Russian crypto / blockchain ───────────────────────────────────────────
    {"url": "https://bits.media/rss/news/",
     "source": "Bits.media", "lang": "ru",
     "tags": ["крипто", "биткоин", "блокчейн", "криптовалюта"]},

    {"url": "https://forklog.com/feed/",
     "source": "Forklog", "lang": "ru",
     "tags": ["крипто", "биткоин", "блокчейн", "криптовалюта", "web3"]},

    # ── International crypto ──────────────────────────────────────────────────
    {"url": "https://cointelegraph.com/rss",
     "source": "CoinTelegraph", "lang": "en",
     "tags": ["crypto", "bitcoin", "blockchain", "ethereum"]},

    {"url": "https://coindesk.com/arc/outgoing/rss/",
     "source": "CoinDesk", "lang": "en",
     "tags": ["crypto", "bitcoin", "ethereum", "defi", "blockchain"]},

    # ── AI / Tech ─────────────────────────────────────────────────────────────
    {"url": "https://feeds.feedburner.com/techcrunch/startups",
     "source": "TechCrunch", "lang": "en",
     "tags": ["технологии", "стартапы", "ии", "ai"]},

    {"url": "https://www.wired.com/feed/rss",
     "source": "Wired", "lang": "en",
     "tags": ["технологии", "наука", "ии", "ai"]},

    # ── Sports ────────────────────────────────────────────────────────────────
    {"url": "https://www.sport-express.ru/xml/export.xml",
     "source": "Sport-Express", "lang": "ru",
     "tags": ["спорт", "футбол", "хоккей"]},

    {"url": "https://rsport.ria.ru/export/rss2/index.xml",
     "source": "RIA Sport", "lang": "ru",
     "tags": ["спорт", "футбол", "олимпиада"]},
]

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept": "application/rss+xml, application/xml, text/xml, */*",
    "Accept-Language": "ru-RU,ru;q=0.9,en;q=0.8",
}

# ── Topic keyword dictionary for auto-tagging ────────────────────────────────
TOPIC_KEYWORDS: Dict[str, List[str]] = {
    "крипто": [
        "крипто", "биткоин", "bitcoin", "btc", "ethereum", "eth",
        "блокчейн", "blockchain", "криптовалюта", "cryptocurrency",
        "defi", "nft", "web3", "токен", "майнинг", "binance",
        "coinbase", "ripple", "xrp", "solana", "usdt", "stablecoin",
        "стейблкоин", "цифровая валюта", "альткоин", "altcoin",
        "цифровые активы", "digital asset",
    ],
    "ии": [
        "искусственный интеллект", "нейросеть", " ai ", "llm",
        "chatgpt", "gpt-", "claude", "gemini", "machine learning",
        "нейронная сеть", "машинное обучение", "deep learning",
        "openai", "anthropic", "яндекс gpt", "gigachat", "midjourney",
        "stable diffusion", "большая языковая модель",
    ],
    "спорт": [
        "футбол", "хоккей", "баскетбол", "теннис", "спорт",
        "олимпиада", "чемпионат", "кубок", "матч", "гол", "турнир",
        "formula 1", "формула-1", "нба", "уефа", "fifa", "uefa",
        "premier league", "лига чемпионов", "чемпиона мира",
    ],
    "финансы": [
        "биржа", "акции", "облигации", "рубль", "доллар", "евро",
        "инфляция", "цб рф", "ключевая ставка", "ипотека",
        "банк", "инвестиции", "nasdaq", "нефть", "газ", "фондовый",
    ],
    "политика": [
        "путин", "трамп", "президент", "правительство", "санкции",
        "нато", "оон", "выборы", "мид", "госдума", "минобороны",
        "украина", "сша", "евросоюз", "конгресс", "парламент",
    ],
    "технологии": [
        "apple", "google", "microsoft", "samsung", "tesla",
        "стартап", "startup", "смартфон", "процессор",
        "nvidia", "intel", "кибербезопасность", "хакер", "утечка данных",
    ],
    "наука": [
        "исследование", "учёные", "наса", "nasa", "космос",
        "физика", "биология", "медицина", "вакцина", "эксперимент",
        "открытие", "научный", "геном",
    ],
}


def clean_html(text: str) -> str:
    if not text:
        return ""
    text = re.sub(r'<[^>]+>', ' ', text)
    replacements = {
        '&amp;': '&', '&lt;': '<', '&gt;': '>', '&quot;': '"',
        '&#39;': "'", '&nbsp;': ' ', '&mdash;': '—',
        '&laquo;': '«', '&raquo;': '»', '&hellip;': '…',
    }
    for old, new in replacements.items():
        text = text.replace(old, new)
    return ' '.join(text.split()).strip()


def parse_date(entry) -> str:
    for attr in ('published', 'updated', 'created'):
        val = getattr(entry, attr, None)
        if val:
            try:
                from email.utils import parsedate_to_datetime
                dt = parsedate_to_datetime(val)
                return dt.strftime("%d.%m.%Y %H:%M")
            except Exception:
                return str(val)[:16]
    return ""


def auto_tag(title: str, description: str) -> List[str]:
    """Assign topic tags from keyword matching."""
    text = (title + " " + description).lower()
    matched = []
    for topic, keywords in TOPIC_KEYWORDS.items():
        for kw in keywords:
            if kw in text:
                matched.append(topic)
                break
    return matched


class NewsParser:
    def fetch_feed(self, feed_info: Dict) -> List[Dict]:
        url = feed_info["url"]
        try:
            resp = requests.get(url, headers=HEADERS, timeout=15)
            resp.raise_for_status()
            feed = feedparser.parse(resp.content)

            if not feed.entries:
                logger.warning(f"No entries: {feed_info['source']} ({url})")
                return []

            items = []
            for entry in feed.entries[:60]:
                title = clean_html(getattr(entry, 'title', ''))
                if not title or len(title) < 5:
                    continue

                link = getattr(entry, 'link', '').strip()
                if not link or not link.startswith('http'):
                    continue

                # Best available description
                description = ''
                for field in ('summary', 'description', 'content'):
                    val = getattr(entry, field, None)
                    if val:
                        if isinstance(val, list):
                            val = val[0].get('value', '') if val else ''
                        candidate = clean_html(str(val))
                        if len(candidate) > len(description):
                            description = candidate
                        if len(description) > 50:
                            break

                # Don't show a description that is just the title repeated
                if description.lower().strip() == title.lower().strip():
                    description = ''

                # Trim at word boundary
                if len(description) > 350:
                    description = description[:350].rsplit(' ', 1)[0] + '...'

                # Merge auto-detected tags + feed default tags
                content_tags = auto_tag(title, description)
                feed_tags = feed_info.get("tags", [])
                all_tags = list(set(content_tags + feed_tags))

                items.append({
                    'title': title,
                    'url': link,
                    'description': description,
                    'source': feed_info['source'],
                    'lang': feed_info.get('lang', 'ru'),
                    'pub_date': parse_date(entry),
                    'tags': ','.join(all_tags),
                    'embedding': None,
                })

            logger.info(f"✓ {feed_info['source']}: {len(items)} items")
            return items

        except requests.HTTPError as e:
            logger.warning(f"HTTP {e.response.status_code} – {feed_info['source']} ({url})")
        except requests.ConnectionError:
            logger.warning(f"Connection error – {feed_info['source']} ({url})")
        except requests.Timeout:
            logger.warning(f"Timeout – {feed_info['source']} ({url})")
        except Exception as e:
            logger.warning(f"Parse error – {feed_info['source']}: {e}")
        return []

    def fetch_and_store(self, db: Database) -> int:
        all_items = []
        for feed in RSS_FEEDS:
            items = self.fetch_feed(feed)
            all_items.extend(items)

        if not all_items:
            logger.warning("No items fetched from any feed")
            return 0

        logger.info(f"Total fetched: {len(all_items)} from {len(RSS_FEEDS)} feeds")
        return db.upsert(all_items)