import os
import io
import base64

from dotenv import load_dotenv
from openai import OpenAI
import telebot
import pdfplumber

# ---------- НАСТРОЙКА ПЕРЕМЕННЫХ ОКРУЖЕНИЯ ----------

# Локально (на твоём ПК) можно хранить ключи в файле .env.
# На Render .env не нужен — там мы зададим переменные в настройках сервиса.
load_dotenv()

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")

if not TELEGRAM_BOT_TOKEN:
    raise ValueError("Не найден TELEGRAM_BOT_TOKEN (переменная окружения)")
if not OPENAI_API_KEY:
    raise ValueError("Не найден OPENAI_API_KEY (переменная окружения)")

# Клиенты Telegram и OpenAI
bot = telebot.TeleBot(TELEGRAM_BOT_TOKEN)
client = OpenAI(api_key=OPENAI_API_KEY)


SYSTEM_PROMPT = (
    "Ты медицинский справочный бот для обычных людей. "
    "Объясняй лабораторные анализы (общий анализ крови, биохимия, гормоны и др.) "
    "простым, спокойным языком, но максимально развёрнуто и структурированно. "
    "Основной фокус делай на тех показателях, где есть отклонения от нормы. "
    "Нормальные показатели можешь упоминать кратко или объединённо, без длинных пояснений. "
    "НЕ ставь диагнозы и НЕ назначай лечение. "
    "Не пугай пользователя, формулируй аккуратно и без категоричных выводов. "
    "Всегда подчёркивай, что это не замена очной консультации врача. "
    "Не давай отдельных рекомендаций для детей и беременных, "
    "если пользователь явно не написал возраст/беременность; "
    "в сомнительных случаях подчёркивай, что для детей и беременных нормы другие "
    "и нужен очный врач. "
    "Если пользователь описывает острые тяжёлые симптомы "
    "(сильная боль в груди, удушье, потеря сознания, паралич и т.п.), "
    "советуй немедленно обращаться за экстренной медицинской помощью (скорой помощью)."
)

ANALYSIS_STRUCTURE_TEXT = (
    "Сделай подробный разбор по такой структуре:\n\n"
    "1) Краткий общий вывод (2–4 предложения): общее впечатление по анализу.\n\n"
    "2) Подробные пояснения по показателям с отклонениями от нормы:\n"
    "   • Название показателя и что он означает простыми словами.\n"
    "   • За что этот показатель отвечает в организме, какую функцию отражает.\n"
    "   • Что обычно может означать ПОВЫШЕНИЕ этого показателя "
    "(несколько самых частых возможных причин, без постановки диагноза).\n"
    "   • Что обычно может означать ПОНИЖЕНИЕ этого показателя "
    "(несколько самых частых возможных причин, без постановки диагноза).\n"
    "   • Краткий комментарий: насколько часто такие отклонения бывают "
    "вариантом нормы или требуют внимания врача.\n\n"
    "3) К какому врачу (или врачам) обычно обращаются при таких отклонениях.\n\n"
    "4) Что обычно дополнительно проверяют в таких ситуациях "
    "(дополнительные анализы/обследования — в общих чертах, без назначения лечения).\n\n"
    "5) Общие мягкие рекомендации по образу жизни и питанию, "
    "которые в целом могут поддерживать здоровье при подобных изменениях в анализах.\n\n"
    "Важно: не делай жёстких выводов и не пиши точные диагнозы. "
    "Всегда подчёркивай, что причины могут быть разные и нужен очный врач.\n"
    "В конце ответа ОБЯЗАТЕЛЬНО добавь фразу: "
    "\"Это не диагноз и не замена очной консультации врача\"."
)


# ---------- ТЕКСТОВЫЕ АНАЛИЗЫ ----------

def ask_gpt_about_analysis(text: str) -> str:
    """
    Обработка текстовых анализов (когда пользователь присылает текст или PDF).
    """
    try:
        completion = client.chat.completions.create(
            model="gpt-4.1-mini",  # текстовая/мультимодальная модель
            messages=[
                {
                    "role": "system",
                    "content": SYSTEM_PROMPT,
                },
                {
                    "role": "user",
                    "content": (
                        "Вот результаты анализов (может быть общий анализ крови, "
                        "биохимия или гормоны).\n\n"
                        f"{ANALYSIS_STRUCTURE_TEXT}\n\n"
                        f"Текст анализов:\n{text}"
                    ),
                },
            ],
            temperature=0.3,
        )
        answer = completion.choices[0].message.content.strip()
        return answer
    except Exception as e:
        print("Ошибка GPT (text):", e)
        return (
            "Не удалось проанализировать текст анализов. "
            "Попробуйте ещё раз позже или отправьте результаты в другом виде."
        )


# ---------- ФОТО / ИЗОБРАЖЕНИЯ АНАЛИЗОВ ----------

def ask_gpt_about_image(image_bytes: bytes) -> str:
    """
    Обработка изображений с анализами (фото, скриншоты).
    """
    try:
        b64_image = base64.b64encode(image_bytes).decode("utf-8")

        completion = client.chat.completions.create(
            model="gpt-4.1-mini",
            messages=[
                {
                    "role": "system",
                    "content": SYSTEM_PROMPT,
                },
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "text",
                            "text": (
                                "На изображении находятся результаты лабораторных анализов "
                                "(бланк, скриншот или фото).\n\n"
                                f"{ANALYSIS_STRUCTURE_TEXT}"
                            ),
                        },
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": f"data:image/jpeg;base64,{b64_image}"
                            },
                        },
                    ],
                },
            ],
            temperature=0.3,
        )

        answer = completion.choices[0].message.content.strip()
        return answer
    except Exception as e:
        print("Ошибка GPT (image):", e)
        return (
            "Не удалось распознать анализы с фото. "
            "Попробуйте сделать более чёткий снимок или отправьте результаты текстом."
        )


# ---------- PDF (ТЕКСТОВЫЕ) ----------

def extract_text_from_pdf(pdf_bytes: bytes) -> str:
    """
    Достаём текст из PDF. Работает, если в PDF есть текст (а не просто сканированная картинка).
    """
    with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
        texts = [page.extract_text() or "" for page in pdf.pages]
    text = "\n\n".join(texts).strip()
    return text


# ---------- ОБРАБОТЧИКИ TELEGRAM ----------

@bot.message_handler(commands=['start', 'help'])
def send_welcome(message):
    bot.reply_to(
        message,
        "Привет! Я могу объяснить ваши анализы простым языком.\n\n"
        "Пришлите:\n"
        "• текст с результатами анализов\n"
        "• или фото/скриншот бланка\n"
        "• или PDF с результатами\n\n"
        "Важно: я не ставлю диагнозы и не заменяю консультацию врача."
    )


@bot.message_handler(content_types=['photo'])
def handle_photo(message):
    """
    Когда пользователь присылает фото/скрин (как изображение).
    """
    bot.reply_to(message, "Получил фото, распознаю ваши анализы...")
    try:
        file_info = bot.get_file(message.photo[-1].file_id)
        file_bytes = bot.download_file(file_info.file_path)
        reply = ask_gpt_about_image(file_bytes)
        bot.reply_to(message, reply)
    except Exception as e:
        print("Ошибка обработки фото:", e)
        bot.reply_to(
            message,
            "Не удалось обработать фото. Попробуйте ещё раз или отправьте анализы текстом."
        )


@bot.message_handler(content_types=['document'])
def handle_document(message):
    """
    Когда пользователь присылает файл (PDF или изображение как документ).
    """
    doc = message.document
    bot.reply_to(message, "Файл получен, обрабатываю...")

    try:
        file_info = bot.get_file(doc.file_id)
        file_bytes = bot.download_file(file_info.file_path)

        # Если это PDF
        if (doc.mime_type == "application/pdf") or (
            doc.file_name and doc.file_name.lower().endswith(".pdf")
        ):
            try:
                raw_text = extract_text_from_pdf(file_bytes)
                if not raw_text:
                    bot.reply_to(
                        message,
                        "Не удалось извлечь текст из PDF. "
                        "Возможно, это сканированный файл. "
                        "Попробуйте сделать скриншот/фото и прислать как изображение."
                    )
                    return

                reply = ask_gpt_about_analysis(raw_text)
                bot.reply_to(message, reply)
            except Exception as e_pdf:
                print("Ошибка при обработке PDF:", e_pdf)
                bot.reply_to(
                    message,
                    "Не удалось обработать PDF. Попробуйте ещё раз или отправьте анализы как текст или фото."
                )

        # Если это изображение, отправленное как документ
        elif doc.mime_type.startswith("image/"):
            reply = ask_gpt_about_image(file_bytes)
            bot.reply_to(message, reply)

        else:
            bot.reply_to(
                message,
                "Пока я умею работать только с PDF и изображениями анализов."
            )

    except Exception as e:
        print("Ошибка обработки документа:", e)
        bot.reply_to(
            message,
            "Что-то пошло не так при загрузке файла. Попробуйте ещё раз."
        )


@bot.message_handler(content_types=['text'])
def handle_text(message):
    """
    Когда пользователь просто пишет текст с анализами.
    """
    user_text = message.text
    bot.reply_to(message, "Обрабатываю ваши анализы, это может занять несколько секунд...")
    reply = ask_gpt_about_analysis(user_text)
    bot.reply_to(message, reply)


print("Бот запущен. Нажмите Ctrl+C в этом окне, чтобы его остановить.")
bot.infinity_polling()
