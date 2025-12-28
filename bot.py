import asyncio
import json
import logging
import os
from pathlib import Path

from aiogram import Bot, Dispatcher, types
from aiogram.filters import Command
from openai import OpenAI
from docx import Document

# ================= НАСТРОЙКИ =================
TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN")
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY")

MODEL = "deepseek/deepseek-r1-0528:free"

if not TELEGRAM_TOKEN or not OPENROUTER_API_KEY:
    raise RuntimeError("❌ Не заданы TELEGRAM_TOKEN или OPENROUTER_API_KEY")

# ================= ЛОГИ =================
logging.basicConfig(level=logging.INFO)

# ================= OpenRouter =================
client = OpenAI(
    base_url="https://openrouter.ai/api/v1",
    api_key=OPENROUTER_API_KEY,
)

# ================= TELEGRAM =================
bot = Bot(token=TELEGRAM_TOKEN)
dp = Dispatcher()

# ================= ПАМЯТЬ =================
MEMORY_DIR = Path("memory")
MEMORY_DIR.mkdir(exist_ok=True)


def memory_path(chat_id: int) -> Path:
    return MEMORY_DIR / f"chat_{chat_id}.json"


def load_memory(chat_id: int) -> dict:
    path = memory_path(chat_id)
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return {
        "title": "Моя книга",
        "summary": "",
        "chapters": []
    }


def save_memory(chat_id: int, data: dict):
    memory_path(chat_id).write_text(
        json.dumps(data, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )


# ================= AI =================
def ask_ai(prompt: str) -> str:
    response = client.chat.completions.create(
        model=MODEL,
        messages=[
            {
                "role": "system",
                "content": (
                    "Ты профессиональный писатель мирового уровня. "
                    "Ты пишешь художественную книгу с цельным сюжетом, "
                    "глубокими персонажами и богатым стилем. "
                    "Ты ОБЯЗАН помнить предыдущий текст и не противоречить ему."
                )
            },
            {
                "role": "user",
                "content": prompt
            }
        ],
    )
    return response.choices[0].message.content.strip()


def summarize_book(full_text: str) -> str:
    prompt = f"""
Сделай краткое, но ёмкое резюме книги (до 300 слов),
чтобы по нему можно было продолжать сюжет без потерь.

ТЕКСТ КНИГИ:
{full_text}
"""
    return ask_ai(prompt)


# ================= WORD =================
def create_word_file(title: str, chapters: list, chat_id: int) -> Path:
    doc = Document()
    doc.add_heading(title, level=1)

    for i, chapter in enumerate(chapters, start=1):
        doc.add_heading(f"Глава {i}", level=2)
        doc.add_paragraph(chapter)

    path = MEMORY_DIR / f"book_{chat_id}.docx"
    doc.save(path)
    return path


# ================= КОМАНДЫ =================
@dp.message(Command("start"))
async def start(message: types.Message):
    await message.answer(
        "📚 Я AI-писатель.\n\n"
        "Команды:\n"
        "/book_start — начать новую книгу\n"
        "/book_continue — продолжить книгу\n"
        "/book_export — скачать Word\n"
        "/book_reset — удалить книгу\n\n"
        "После команды просто пиши текст ✍️"
    )


@dp.message(Command("book_start"))
async def book_start(message: types.Message):
    save_memory(message.chat.id, {
        "title": "Моя книга",
        "summary": "",
        "chapters": []
    })
    await message.answer("✍️ Напиши идею книги или первую главу.")


@dp.message(Command("book_continue"))
async def book_continue(message: types.Message):
    await message.answer("✍️ Напиши, что должно произойти дальше.")


@dp.message(Command("book_export"))
async def book_export(message: types.Message):
    data = load_memory(message.chat.id)

    if not data["chapters"]:
        await message.answer("❌ Книга пуста.")
        return

    path = create_word_file(
        data["title"],
        data["chapters"],
        message.chat.id
    )

    await message.answer_document(types.FSInputFile(path))


@dp.message(Command("book_reset"))
async def book_reset(message: types.Message):
    path = memory_path(message.chat.id)
    if path.exists():
        path.unlink()
    await message.answer("🗑 Книга удалена.")


# ================= ОБРАБОТКА ТЕКСТА =================
@dp.message()
async def handle_text(message: types.Message):
    await bot.send_chat_action(message.chat.id, "typing")

    data = load_memory(message.chat.id)

    last_chapters = "\n\n".join(data["chapters"][-3:])

    prompt = f"""
КРАТКОЕ РЕЗЮМЕ КНИГИ:
{data["summary"]}

ПОСЛЕДНИЕ ГЛАВЫ:
{last_chapters}

НОВОЕ ЗАДАНИЕ:
{message.text}

Продолжай книгу логично, красиво и без повторов.
"""

    answer = await asyncio.to_thread(ask_ai, prompt)
    data["chapters"].append(answer)

    # обновляем резюме каждые 3 главы
    if len(data["chapters"]) % 3 == 0:
        full_text = "\n\n".join(data["chapters"])
        data["summary"] = await asyncio.to_thread(
            summarize_book, full_text
        )

    save_memory(message.chat.id, data)

    path = create_word_file(
        data["title"],
        data["chapters"],
        message.chat.id
    )

    await message.answer_document(types.FSInputFile(path))


# ================= ЗАПУСК =================
async def main():
    logging.info("🤖 AI КНИЖНЫЙ БОТ ЗАПУЩЕН")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
