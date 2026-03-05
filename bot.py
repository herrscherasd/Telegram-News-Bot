import os
import asyncio
import logging
from dotenv import load_dotenv
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes, CallbackQueryHandler
from database import Database
from news_parser import NewsParser
from embeddings import EmbeddingEngine

logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

db = Database()
parser = NewsParser()
embedder = EmbeddingEngine()
load_dotenv()


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "👋 Привет! Я — новостной сортировщик.\n\n"
        "Напиши свои интересы, например:\n"
        "• *спорт футбол*\n"
        "• *криптовалюты биткоин*\n"
        "• *искусственный интеллект ИИ*\n\n"
        "Команды:\n"
        "/update — обновить базу новостей\n"
        "/help — помощь\n\n"
        "Просто напиши свои интересы и получи топ-5 новостей! 🔥",
        parse_mode='Markdown'
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "📖 *Как пользоваться ботом:*\n\n"
        "1️⃣ Напиши свои интересы на русском или английском\n"
        "   Пример: `ИИ нейросети` или `football champions`\n\n"
        "2️⃣ Бот найдёт топ-5 похожих новостей\n\n"
        "3️⃣ Используй /update для обновления базы\n\n"
        "*Источники:* Lenta.ru, RBC.ru",
        parse_mode='Markdown'
    )


async def update_news(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = await update.message.reply_text("🔄 Обновляю базу новостей...")

    try:
        count = await asyncio.get_event_loop().run_in_executor(
            None, parser.fetch_and_store, db
        )
        await msg.edit_text(
            f"✅ База обновлена!\n"
            f"📰 Добавлено/обновлено: {count} новостей\n"
            f"📊 Всего в базе: {db.count()} новостей"
        )
    except Exception as e:
        logger.error(f"Update error: {e}")
        await msg.edit_text(f"❌ Ошибка при обновлении: {str(e)[:100]}")


async def handle_interests(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.message.text.strip()

    if len(query) < 2:
        await update.message.reply_text("Напиши хотя бы одно слово для поиска!")
        return

    msg = await update.message.reply_text("🔍 Ищу подходящие новости...")

    try:
        total = db.count()
        if total == 0:
            await msg.edit_text(
                "📭 База новостей пуста.\n"
                "Используй /update для загрузки новостей."
            )
            return

        results = embedder.find_similar(query, db, top_k=5)

        if not results:
            await msg.edit_text(
                f"😔 По запросу *{query}* подходящих новостей не найдено.\n\n"
                f"📊 В базе: {total} новостей\n\n"
                f"💡 Попробуй тематические запросы:\n"
                f"• `криптовалюта биткоин` — крипто\n"
                f"• `искусственный интеллект нейросети` — ИИ\n"
                f"• `футбол спорт` — спорт\n"
                f"• `экономика финансы акции` — финансы\n\n"
                f"Или используй /update для обновления базы.",
                parse_mode='Markdown'
            )
            return

        response = f"📰 *Топ-{len(results)} новостей по запросу:* _{query}_\n\n"

        for i, news in enumerate(results, 1):
            title = news['title'][:80] + ('...' if len(news['title']) > 80 else '')
            desc = news['description'][:120] + ('...' if len(news['description']) > 120 else '') if news[
                'description'] else ''
            source = news.get('source', '')
            pub_date = news.get('pub_date', '')
            score = news.get('score', 0)
            url = news['url']

            date_str = f" • {pub_date}" if pub_date else ""
            source_str = f"[{source}]" if source else ""

            response += (
                f"*{i}. {title}*\n"
                f"{desc}\n"
                f"🔗 {source_str}{date_str} • [Читать]({url})\n\n"
            )

        await msg.edit_text(response, parse_mode='Markdown', disable_web_page_preview=True)

    except Exception as e:
        logger.error(f"Search error: {e}")
        await msg.edit_text(f"❌ Ошибка при поиске: {str(e)[:100]}")


def main():
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    if not token:
        raise ValueError("TELEGRAM_BOT_TOKEN environment variable not set!")

    # Initial news fetch
    logger.info("Fetching initial news...")
    try:
        count = parser.fetch_and_store(db)
        logger.info(f"Initial fetch: {count} news items")
    except Exception as e:
        logger.warning(f"Initial fetch failed: {e}")

    app = Application.builder().token(token).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("update", update_news))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_interests))

    logger.info("Bot started!")
    app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()