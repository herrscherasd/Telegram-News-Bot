import math
import re
import logging
from datetime import datetime
from typing import List, Dict, Set

from database import Database

logger = logging.getLogger(__name__)

# ── Stopwords (Russian + English) ───────────────────────────────────────────
STOPWORDS = {
    'и','в','во','не','что','он','на','я','с','со','как','а','то','все','она',
    'так','его','но','да','ты','к','у','же','вы','за','бы','по','только','ее',
    'мне','было','вот','от','меня','еще','нет','о','из','ему','теперь','когда',
    'даже','ну','вдруг','ли','если','уже','или','ни','быть','был','него','до',
    'вас','нибудь','опять','уж','вам','ведь','там','потом','себя','ничего','ей',
    'может','они','тут','где','есть','надо','ней','для','мы','тебя','их','чем',
    'была','сам','чтоб','без','будто','чего','раз','тоже','себе','под','будет',
    'ж','тогда','кто','этот','того','потому','этого','какой','совсем','ним',
    'здесь','этом','один','почти','мой','тем','чтобы','нее','сейчас','были',
    'куда','зачем','всех','никогда','можно','при','наконец','два','об','другой',
    'хоть','после','над','больше','тот','через','эти','нас','про','всего','них',
    'какая','много','разве','три','эту','моя','впрочем','хорошо','свою','этой',
    'перед','иногда','лучше','чуть','том','нельзя','такой','им','более','всегда',
    'конечно','всю','между',
    'the','a','an','and','or','but','in','on','at','to','for','of','with','by',
    'from','as','is','was','are','were','be','been','being','have','has','had',
    'do','does','did','will','would','could','should','may','might','can','not',
    'no','so','that','this','these','those','it','its','he','she','they','we',
    'you','i','my','your','his','her','our','their','what','which','who','when',
    'where','why','how','all','each','every','some','such','than','too','very',
    'just','also','into','about','after','before',
}

# ── Topic synonym map: user query words → internal tag names ─────────────────
# The bot checks if any of these query terms match a tag stored in the DB.
TOPIC_SYNONYMS: Dict[str, List[str]] = {
    "крипто": [
        "крипто", "криптовалют", "биткоин", "биток", "bitcoin", "btc",
        "ethereum", "eth", "блокчейн", "blockchain", "crypto", "токен",
        "майнинг", "defi", "nft", "web3", "binance", "coindesk", "altcoin",
        "альткоин", "стейблкоин", "цифровая валюта",
    ],
    "ии": [
        "ии", "искусственный интеллект", "нейросеть", "нейросети",
        "ai", "artificial intelligence", "chatgpt", "gpt", "llm",
        "машинное обучение", "нейронн", "openai", "claude", "gemini",
        "deep learning", "нейронная",
    ],
    "спорт": [
        "спорт", "футбол", "хоккей", "баскетбол", "теннис", "олимпиада",
        "чемпионат", "турнир", "sport", "football", "hockey", "basketball",
        "tennis", "formula", "формула", "нба", "уефа", "fifa",
    ],
    "финансы": [
        "финансы", "акции", "биржа", "инвестиции", "рубль", "доллар",
        "ипотека", "банк", "кредит", "облигации", "нефть", "газ",
        "экономика", "finance", "stock", "market",
    ],
    "политика": [
        "политика", "выборы", "санкции", "правительство", "президент",
        "нато", "оон", "война", "конфликт", "politics", "election",
        "government",
    ],
    "технологии": [
        "технологии", "tech", "apple", "google", "microsoft", "samsung",
        "tesla", "стартап", "startup", "смартфон", "процессор", "nvidia",
        "кибербезопасность",
    ],
    "наука": [
        "наука", "исследование", "учёные", "космос", "nasa", "наса",
        "медицина", "физика", "биология", "science",
    ],
}


def tokenize(text: str) -> List[str]:
    text = text.lower()
    tokens = re.findall(r'\b[а-яёa-z]{3,}\b', text)
    return [t for t in tokens if t not in STOPWORDS]


def tfidf_vector(tokens: List[str], idf: Dict[str, float]) -> Dict[str, float]:
    if not tokens:
        return {}
    tf: Dict[str, int] = {}
    for t in tokens:
        tf[t] = tf.get(t, 0) + 1
    n = len(tokens)
    return {t: (cnt / n) * idf.get(t, 1.0) for t, cnt in tf.items()}


def cosine(v1: Dict[str, float], v2: Dict[str, float]) -> float:
    common = set(v1) & set(v2)
    if not common:
        return 0.0
    dot = sum(v1[k] * v2[k] for k in common)
    mag1 = math.sqrt(sum(x * x for x in v1.values()))
    mag2 = math.sqrt(sum(x * x for x in v2.values()))
    return dot / (mag1 * mag2) if mag1 and mag2 else 0.0


def recency_score(pub_date: str) -> float:
    if not pub_date:
        return 0.3
    try:
        dt = datetime.strptime(pub_date, "%d.%m.%Y %H:%M")
        diff_h = (datetime.utcnow() - dt).total_seconds() / 3600
        return max(0.0, 1.0 - diff_h / 72.0)
    except Exception:
        return 0.3


def resolve_query_tags(query: str) -> Set[str]:
    """Map free-text query to known topic tag names."""
    q = query.lower()
    matched: Set[str] = set()
    for tag, synonyms in TOPIC_SYNONYMS.items():
        for syn in synonyms:
            if syn in q:
                matched.add(tag)
                break
    return matched


class EmbeddingEngine:
    """
    Two-stage relevance ranking:
      1. Tag match  – articles whose stored tags overlap with the query topic
                      get a strong boost (0.6).
      2. TF-IDF     – cosine similarity on title + description text.
      3. Recency    – freshness bonus, only applied when there is some match.

    An article is returned only if its final score exceeds MIN_SCORE.
    """

    MIN_SCORE = 0.12

    def find_similar(self, query: str, db: Database, top_k: int = 5) -> List[Dict]:
        news_items = db.get_all()
        if not news_items:
            return []

        # ── Stage 1: resolve query to known topic tags ────────────────────────
        query_tags = resolve_query_tags(query)
        logger.debug(f"Query '{query}' → tags: {query_tags}")

        # ── Stage 2: build TF-IDF corpus ─────────────────────────────────────
        corpus_tokens = []
        for item in news_items:
            text = f"{item['title']} {item.get('description', '')}"
            corpus_tokens.append(tokenize(text))

        query_tokens = tokenize(query)
        idf = self._build_idf(corpus_tokens + [query_tokens])
        query_vec = tfidf_vector(query_tokens, idf)

        # ── Stage 3: score each article ───────────────────────────────────────
        scored = []
        for i, item in enumerate(news_items):
            # Tag overlap score
            item_tags: Set[str] = set(
                t.strip() for t in (item.get('tags') or '').split(',') if t.strip()
            )
            tag_score = 0.0
            if query_tags and item_tags:
                overlap = len(query_tags & item_tags)
                tag_score = min(overlap / max(len(query_tags), 1), 1.0)

            # TF-IDF cosine score
            doc_vec = tfidf_vector(corpus_tokens[i], idf)
            tfidf_score = cosine(query_vec, doc_vec)

            # Keyword exact-match in title/description
            full_text = (item['title'] + ' ' + (item.get('description') or '')).lower()
            kw_boost = 0.0
            for kw in query_tokens:
                if kw in full_text:
                    kw_boost += 0.15 if kw in item['title'].lower() else 0.05
            kw_boost = min(kw_boost, 0.4)

            # Gate: require at least a tag hit OR meaningful semantic similarity
            has_signal = tag_score > 0 or tfidf_score > 0.05 or kw_boost > 0.05
            if not has_signal:
                continue

            rec = recency_score(item.get('pub_date', ''))

            # Weighted combination
            final = (
                0.45 * tag_score +
                0.25 * tfidf_score +
                0.20 * kw_boost +
                0.10 * rec
            )

            if final >= self.MIN_SCORE:
                scored.append((final, item))

        scored.sort(key=lambda x: x[0], reverse=True)

        results = []
        for score, item in scored[:top_k]:
            row = dict(item)
            row['score'] = round(score, 3)
            row.pop('embedding', None)
            results.append(row)

        return results

    @staticmethod
    def _build_idf(docs: List[List[str]]) -> Dict[str, float]:
        N = len(docs)
        df: Dict[str, int] = {}
        for tokens in docs:
            for t in set(tokens):
                df[t] = df.get(t, 0) + 1
        return {t: math.log((N + 1) / (cnt + 1)) + 1 for t, cnt in df.items()}