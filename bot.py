#!/usr/bin/env python3
import os
import json
import logging
import urllib.parse
import requests
from datetime import datetime
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    MessageHandler,
    ConversationHandler,
    ContextTypes,
    filters
)

# ======== КОНСТАНТЫ ========
TOKEN = os.environ.get("BOT_TOKEN", "")
MANAGER = "kryptexexecutive"
REVIEWS = "kryptexReviews"
NEWS = "Kryptexexchangecom"

CRYPTO_IDS = {
    "BTC": "bitcoin",
    "ETH": "ethereum",
    "USDT": "tether",
    "BNB": "binancecoin",
    "XRP": "ripple",
    "SOL": "solana",
    "ADA": "cardano",
    "DOGE": "dogecoin",
    "MATIC": "matic-network",
    "DOT": "polkadot"
}

TARGET_CURRENCIES = ["RUB", "USD", "EUR", "KZT", "BYN", "UZS", "AED", "GEL", "AMD", "KGS"]

COUNTRIES = {
    "RU": {"name": "Россия", "flag": "🇷🇺"},
    "KZ": {"name": "Казахстан", "flag": "🇰🇿"},
    "BY": {"name": "Беларусь", "flag": "🇧🇾"},
    "AE": {"name": "ОАЭ", "flag": "🇦🇪"},
    "UZ": {"name": "Узбекистан", "flag": "🇺🇿"},
    "KG": {"name": "Кыргызстан", "flag": "🇰🇬"},
    "GE": {"name": "Грузия", "flag": "🇬🇪"},
    "AM": {"name": "Армения", "flag": "🇦🇲"}
}

CITIES = {
    "RU": ["Москва", "Санкт-Петербург", "Казань", "Новосибирск", "Екатеринбург"],
    "KZ": ["Алматы", "Нур-Султан", "Шымкент", "Актобе"],
    "BY": ["Минск", "Гомель", "Витебск", "Гродно"],
    "AE": ["Дубай", "Абу-Даби", "Шарджа", "Аль-Айн"],
    "UZ": ["Ташкент", "Самарканд", "Бухара", "Наманган"],
    "KG": ["Бишкек", "Ош", "Джалал-Абад", "Кара-Балта"],
    "GE": ["Тбилиси", "Батуми", "Кутаиси", "Рустави"],
    "AM": ["Ереван", "Гюмри", "Ванадзор", "Абовян"]
}

METHODS = [
    ("cash", "💵 Наличные"),
    ("card", "💳 Перевод на карту"),
    ("account", "🏦 Расчетный счет (ИП/ООО)")
]

(START_ORDER, SELECT_COUNTRY, SELECT_CITY, INPUT_CITY,
 SELECT_METHOD, SELECT_CRYPTO_FROM, SELECT_CURRENCY_TO,
 INPUT_AMOUNT, CONFIRM_ORDER) = range(9)

logging.basicConfig(format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO)
logger = logging.getLogger(__name__)

# ======== КЭШ КУРСОВ ========
_rate_cache = {}

def get_crypto_rate(crypto_code: str, target_currency: str):
    cache_key = f"{crypto_code}_{target_currency}"
    now = datetime.now().timestamp()
    if cache_key in _rate_cache:
        rate, ts = _rate_cache[cache_key]
        if now - ts < 60:
            return rate
    try:
        url = "https://api.coingecko.com/api/v3/simple/price"
        params = {"ids": CRYPTO_IDS.get(crypto_code, "tether"), "vs_currencies": target_currency.lower()}
        headers = {"accept": "application/json"}
        resp = requests.get(url, params=params, headers=headers, timeout=15)
        resp.raise_for_status()
        data = resp.json()
        rate = data.get(CRYPTO_IDS.get(crypto_code), {}).get(target_currency.lower())
        if rate is not None:
            _rate_cache[cache_key] = (rate, now)
        return rate
    except Exception as e:
        logger.error(f"Ошибка курса {crypto_code}/{target_currency}: {e}")
        return None

def format_price(price) -> str:
    if price is None:
        return "N/A"
    if price >= 1000:
        return "{:,.0f}".format(price).replace(",", " ")
    elif price >= 1:
        return "{:,.2f}".format(price)
    return "{:.6f}".format(price)

def get_country_name(code: str) -> str:
    return f"{COUNTRIES[code]['flag']} {COUNTRIES[code]['name']}"

def main_keyboard():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🔄 Начать обмен", callback_data="start_order")],
        [InlineKeyboardButton("💰 Текущие курсы", callback_data="show_rates")],
        [InlineKeyboardButton("📍 Наши города", callback_data="show_cities")],
        [InlineKeyboardButton("⭐ Отзывы", url=f"https://t.me/{REVIEWS}"),
         InlineKeyboardButton("📰 Новости", url=f"https://t.me/{NEWS}")],
        [InlineKeyboardButton("👨‍💼 Написать менеджеру", url=f"https://t.me/{MANAGER}")]
    ])

MAIN_TEXT = (
    "🏦 *Kryptex Exchange*\n\n"
    "• 10+ криптовалют\n• 8 стран присутствия\n"
    "• VIP-обслуживание от $5 000\n• Курьеры во всех городах\n\n"
    "Выберите действие:"
)

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.clear()
    await update.message.reply_text(MAIN_TEXT, reply_markup=main_keyboard(), parse_mode="Markdown")
    return ConversationHandler.END

async def back_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    await query.edit_message_text(MAIN_TEXT, reply_markup=main_keyboard(), parse_mode="Markdown")

async def show_rates(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    keyboard = []
    row = []
    for i, crypto in enumerate(CRYPTO_IDS.keys()):
        row.append(InlineKeyboardButton(crypto, callback_data=f"rate_{crypto}"))
        if len(row) == 3:
            keyboard.append(row)
            row = []
    if row:
        keyboard.append(row)
    keyboard.append([InlineKeyboardButton("🏠 Назад", callback_data="back_menu")])
    await query.edit_message_text("💰 *Выберите криптовалюту:*", reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")

async def show_crypto_rates(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer("⏳ Загружаю курсы...")
    crypto = query.data.split("_")[1]
    lines = []
    try:
        url = "https://api.coingecko.com/api/v3/simple/price"
        all_currencies = ",".join([c.lower() for c in TARGET_CURRENCIES])
        params = {"ids": CRYPTO_IDS.get(crypto), "vs_currencies": all_currencies}
        resp = requests.get(url, params=params, timeout=15)
        data = resp.json()
        rates = data.get(CRYPTO_IDS.get(crypto), {})
        for currency in TARGET_CURRENCIES:
            rate = rates.get(currency.lower())
            if rate:
                lines.append(f"`1 {crypto}` ≈ `{format_price(rate)} {currency}`")
    except Exception as e:
        logger.error(f"Ошибка загрузки курсов: {e}")
    text = f"💰 *Актуальные курсы {crypto}:*\n\n"
    text += "\n".join(lines) if lines else "⚠️ Не удалось загрузить курсы"
    text += f"\n\n🕐 {datetime.now().strftime('%H:%M %d.%m.%Y')}\n📞 @{MANAGER}\n\n💎 VIP от $5 000"
    keyboard = [
        [InlineKeyboardButton("🔄 Другая крипта", callback_data="show_rates")],
        [InlineKeyboardButton("🔄 Начать обмен", callback_data="start_order")],
        [InlineKeyboardButton("🏠 В меню", callback_data="back_menu")]
    ]
    await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")

async def show_cities(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    lines = [f"{info['flag']} *{info['name']}:* {', '.join(CITIES.get(code, [])[:3])}" for code, info in COUNTRIES.items()]
    text = "📍 *Наши офисы и курьеры:*\n\n" + "\n".join(lines)
    text += f"\n\n📌 *Нет вашего города?* Курьер приедет в любое место!\n*Уточнить:* @{MANAGER}"
    keyboard = [
        [InlineKeyboardButton("📍 Проверить мой город", url=f"https://t.me/{MANAGER}")],
        [InlineKeyboardButton("🔄 Начать обмен", callback_data="start_order")],
        [InlineKeyboardButton("🏠 Назад", callback_data="back_menu")]
    ]
    await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")

async def start_order(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    context.user_data.clear()
    keyboard = []
    row = []
    for code, info in COUNTRIES.items():
        row.append(InlineKeyboardButton(f"{info['flag']} {info['name']}", callback_data=f"country_{code}"))
        if len(row) == 2:
            keyboard.append(row)
            row = []
    if row:
        keyboard.append(row)
    keyboard.append([InlineKeyboardButton("🏠 Отменить", callback_data="cancel_order")])
    await query.edit_message_text("🌍 *Шаг 1 из 6 — Выберите страну*", reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")
    return SELECT_COUNTRY

async def select_country(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    country_code = query.data.split("_")[1]
    context.user_data["country"] = country_code
    cities = CITIES.get(country_code, [])
    keyboard = [[InlineKeyboardButton(city, callback_data=f"city_{city}")] for city in cities]
    keyboard.append([InlineKeyboardButton("📍 Другой город", callback_data="other_city")])
    keyboard.append([InlineKeyboardButton("◀️ Назад", callback_data="back_to_country"), InlineKeyboardButton("🏠 Отменить", callback_data="cancel_order")])
    await query.edit_message_text(f"🏙 *Шаг 2 из 6 — Выберите город*\n\nСтрана: {get_country_name(country_code)}", reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")
    return SELECT_CITY

async def select_city(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    context.user_data["city"] = query.data.split("_", 1)[1]
    return await _show_method_step(update, context)

async def other_city(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    await query.edit_message_text("🏙 *Введите название вашего города:*", parse_mode="Markdown")
    return INPUT_CITY

async def input_city(update: Update, context: ContextTypes.DEFAULT_TYPE):
    city = update.message.text.strip()
    if len(city) < 2:
        await update.message.reply_text("❌ Слишком короткое название. Попробуйте ещё раз:")
        return INPUT_CITY
    context.user_data["city"] = city
    return await _show_method_step(update, context)

async def _show_method_step(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.callback_query.message if update.callback_query else update.message
    keyboard = [[InlineKeyboardButton(name, callback_data=f"method_{mid}")] for mid, name in METHODS]
    keyboard.append([InlineKeyboardButton("ℹ️ О наличных: офис или курьер", callback_data="info_cash")])
    keyboard.append([InlineKeyboardButton("◀️ Назад", callback_data="back_to_city"), InlineKeyboardButton("🏠 Отменить", callback_data="cancel_order")])
    await msg.reply_text("💳 *Шаг 3 из 6 — Способ получения средств*", reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")
    return SELECT_METHOD

async def select_method(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if query.data == "info_cash":
        await query.answer("Наличные: в офисе или через курьера. Уточните у менеджера.", show_alert=True)
        return SELECT_METHOD
    await query.answer()
    method_id = query.data.split("_", 1)[1]
    context.user_data["method"] = method_id
    context.user_data["method_name"] = dict(METHODS)[method_id]
    keyboard = []
    row = []
    for i, crypto in enumerate(CRYPTO_IDS.keys()):
        row.append(InlineKeyboardButton(crypto, callback_data=f"crypto_from_{crypto}"))
        if len(row) == 3 or i == len(CRYPTO_IDS) - 1:
            keyboard.append(row)
            row = []
    keyboard.append([InlineKeyboardButton("◀️ Назад", callback_data="back_to_method"), InlineKeyboardButton("🏠 Отменить", callback_data="cancel_order")])
    await query.edit_message_text("💱 *Шаг 4 из 6 — Выберите криптовалюту*", reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")
    return SELECT_CRYPTO_FROM

async def select_crypto_from(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    crypto_code = query.data.split("_")[2]
    context.user_data["crypto_from"] = crypto_code
    keyboard = []
    row = []
    for i, currency in enumerate(TARGET_CURRENCIES):
        row.append(InlineKeyboardButton(currency, callback_data=f"currency_to_{currency}"))
        if len(row) == 3:
            keyboard.append(row)
            row = []
    if row:
        keyboard.append(row)
    keyboard.append([InlineKeyboardButton("◀️ Назад", callback_data="back_to_crypto_from"), InlineKeyboardButton("🏠 Отменить", callback_data="cancel_order")])
    await query.edit_message_text(f"💱 *Шаг 5 из 6 — Валюта получения*\n\nКриптовалюта: *{crypto_code}*", reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")
    return SELECT_CURRENCY_TO

async def select_currency_to(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer("⏳ Загружаю курс...")
    currency = query.data.split("_")[2]
    context.user_data["currency_to"] = currency
    crypto_code = context.user_data.get("crypto_from")
    rate = get_crypto_rate(crypto_code, currency)
    context.user_data["rate"] = rate
    rate_text = format_price(rate) if rate else "уточните у менеджера"
    await query.edit_message_text(
        f"💎 *Шаг 6 из 6 — Введите сумму*\n\n"
        f"Обмен: *{crypto_code}* → *{currency}*\n"
        f"📊 Курс: `1 {crypto_code} ≈ {rate_text} {currency}`\n\n"
        f"Введите количество *{crypto_code}*:\n_Пример: 0.5 или 1.2_",
        parse_mode="Markdown"
    )
    return INPUT_AMOUNT

async def input_amount(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        amount = float(update.message.text.strip().replace(",", "."))
        if amount <= 0:
            raise ValueError
    except ValueError:
        await update.message.reply_text("❌ Введите корректное положительное число.\n_Пример: 0.5 или 1.2_", parse_mode="Markdown")
        return INPUT_AMOUNT

    context.user_data["amount"] = amount
    rate = context.user_data.get("rate")
    total = round(amount * rate, 2) if rate else None
    context.user_data["total"] = total

    crypto_code = context.user_data.get("crypto_from")
    currency_to = context.user_data.get("currency_to")
    country_name = get_country_name(context.user_data.get("country"))
    city = context.user_data.get("city")
    method_name = context.user_data.get("method_name")
    rate_text = format_price(rate) if rate else "уточнит менеджер"
    total_text = format_price(total) if total else "уточнит менеджер"

    vip_note = ""
    if rate:
        usd_rate = get_crypto_rate(crypto_code, "USD")
        if usd_rate and amount * usd_rate >= 5000:
            vip_note = "\n\n⭐ *ВАША ЗАЯВКА ПОЛУЧИТ VIP-ОБСЛУЖИВАНИЕ!*"

    order_text = (
        f"📋 *ПОДТВЕРЖДЕНИЕ ЗАЯВКИ*\n\n"
        f"🌍 Страна: {country_name}\n🏙 Город: {city}\n"
        f"💳 Способ: {method_name}\n"
        f"💱 Обмен: `{amount} {crypto_code}` → `{total_text} {currency_to}`\n"
        f"📊 Курс: `1 {crypto_code} = {rate_text} {currency_to}`"
        f"{vip_note}\n\nВсё верно?"
    )
    keyboard = [
        [InlineKeyboardButton("✅ Подтвердить и отправить", callback_data="confirm_order")],
        [InlineKeyboardButton("✏️ Изменить сумму", callback_data="back_to_amount"),
         InlineKeyboardButton("🏠 Отменить", callback_data="cancel_order")]
    ]
    await update.message.reply_text(order_text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")
    return CONFIRM_ORDER

async def confirm_order(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer("✅ Заявка создана!")
    ud = context.user_data
    order_id = f"KX{datetime.now().strftime('%Y%m%d%H%M%S')}"
    crypto_code = ud.get("crypto_from", "N/A")
    currency_to = ud.get("currency_to", "N/A")
    amount = ud.get("amount", 0)
    rate = ud.get("rate")
    total = ud.get("total")
    country_name = get_country_name(ud.get("country", "RU"))
    city = ud.get("city", "Не указан")
    method_name = ud.get("method_name", "Не указан")
    username = query.from_user.username or "Без username"
    user_id = query.from_user.id
    rate_text = format_price(rate) if rate else "уточнить"
    total_text = format_price(total) if total else "уточнить"

    plain_text = (
        f"НОВАЯ ЗАЯВКА #{order_id}\n\nПользователь: @{username}\nID: {user_id}\n"
        f"Страна: {country_name}\nГород: {city}\nСпособ: {method_name}\n"
        f"Обмен: {amount} {crypto_code} → {total_text} {currency_to}\n"
        f"Курс: 1 {crypto_code} = {rate_text} {currency_to}\n"
        f"Время: {datetime.now().strftime('%H:%M %d.%m.%Y')}"
    )
    manager_url = f"https://t.me/{MANAGER}?text={urllib.parse.quote(plain_text)}"

    os.makedirs("orders", exist_ok=True)
    try:
        with open(f"orders/{order_id}.json", "w", encoding="utf-8") as f:
            json.dump({"id": order_id, "user_id": user_id, "username": username,
                       "country": ud.get("country"), "city": city, "method": method_name,
                       "crypto": crypto_code, "currency_to": currency_to, "amount": amount,
                       "rate": rate, "total": total, "timestamp": datetime.now().isoformat()},
                      f, indent=2, ensure_ascii=False)
    except Exception as e:
        logger.error(f"Ошибка сохранения: {e}")

    keyboard = [
        [InlineKeyboardButton("📤 Отправить заявку менеджеру", url=manager_url)],
        [InlineKeyboardButton("💬 Написать напрямую", url=f"https://t.me/{MANAGER}")],
        [InlineKeyboardButton("🔄 Новая заявка", callback_data="start_order"),
         InlineKeyboardButton("🏠 В меню", callback_data="back_menu")]
    ]
    await query.edit_message_text(
        f"✅ *Заявка #{order_id} создана!*\n\nНажмите *«Отправить заявку менеджеру»*\n\n"
        f"Или напишите: @{MANAGER}\n⏱ Ответим в течение 5–15 минут",
        reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown"
    )
    context.user_data.clear()
    return ConversationHandler.END

# ======== НАВИГАЦИЯ НАЗАД ========
async def back_to_country(update: Update, context: ContextTypes.DEFAULT_TYPE):
    return await start_order(update, context)

async def back_to_city(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    country_code = context.user_data.get("country", "RU")
    cities = CITIES.get(country_code, [])
    keyboard = [[InlineKeyboardButton(city, callback_data=f"city_{city}")] for city in cities]
    keyboard.append([InlineKeyboardButton("📍 Другой город", callback_data="other_city")])
    keyboard.append([InlineKeyboardButton("◀️ Назад", callback_data="back_to_country"), InlineKeyboardButton("🏠 Отменить", callback_data="cancel_order")])
    await query.edit_message_text(f"🏙 *Шаг 2 из 6 — Выберите город*\n\nСтрана: {get_country_name(country_code)}", reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")
    return SELECT_CITY

async def back_to_method(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    keyboard = [[InlineKeyboardButton(name, callback_data=f"method_{mid}")] for mid, name in METHODS]
    keyboard.append([InlineKeyboardButton("ℹ️ О наличных", callback_data="info_cash")])
    keyboard.append([InlineKeyboardButton("◀️ Назад", callback_data="back_to_city"), InlineKeyboardButton("🏠 Отменить", callback_data="cancel_order")])
    await query.edit_message_text("💳 *Шаг 3 из 6 — Способ получения средств*", reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")
    return SELECT_METHOD

async def back_to_crypto_from(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    keyboard = []
    row = []
    for i, crypto in enumerate(CRYPTO_IDS.keys()):
        row.append(InlineKeyboardButton(crypto, callback_data=f"crypto_from_{crypto}"))
        if len(row) == 3 or i == len(CRYPTO_IDS) - 1:
            keyboard.append(row)
            row = []
    keyboard.append([InlineKeyboardButton("◀️ Назад", callback_data="back_to_method"), InlineKeyboardButton("🏠 Отменить", callback_data="cancel_order")])
    await query.edit_message_text("💱 *Шаг 4 из 6 — Выберите криптовалюту*", reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")
    return SELECT_CRYPTO_FROM

async def back_to_amount(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    crypto_code = context.user_data.get("crypto_from", "BTC")
    currency_to = context.user_data.get("currency_to", "USD")
    rate = context.user_data.get("rate")
    rate_text = format_price(rate) if rate else "уточните у менеджера"
    await query.edit_message_text(
        f"💎 *Шаг 6 из 6 — Введите сумму*\n\nОбмен: *{crypto_code}* → *{currency_to}*\n"
        f"📊 Курс: `1 {crypto_code} ≈ {rate_text} {currency_to}`\n\nВведите количество *{crypto_code}*:",
        parse_mode="Markdown"
    )
    return INPUT_AMOUNT

async def cancel_order(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    context.user_data.clear()
    await query.edit_message_text("❌ *Заявка отменена.*\n\nНажмите /start чтобы начать заново.", parse_mode="Markdown")
    return ConversationHandler.END

async def cancel_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.clear()
    await update.message.reply_text("❌ Действие отменено. Отправьте /start чтобы начать заново.")
    return ConversationHandler.END

# ======== ЗАПУСК ========
def main():
    if not TOKEN:
        raise ValueError("Переменная BOT_TOKEN не задана!")

    print("🤖 Запуск Kryptex Exchange Bot...")

    app = Application.builder().token(TOKEN).build()

    conv_handler = ConversationHandler(
        entry_points=[CallbackQueryHandler(start_order, pattern="^start_order$")],
        states={
            SELECT_COUNTRY: [
                CallbackQueryHandler(select_country, pattern="^country_"),
                CallbackQueryHandler(cancel_order, pattern="^cancel_order$")
            ],
            SELECT_CITY: [
                CallbackQueryHandler(select_city, pattern="^city_"),
                CallbackQueryHandler(other_city, pattern="^other_city$"),
                CallbackQueryHandler(back_to_country, pattern="^back_to_country$"),
                CallbackQueryHandler(cancel_order, pattern="^cancel_order$")
            ],
            INPUT_CITY: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, input_city),
                CommandHandler("cancel", cancel_command)
            ],
            SELECT_METHOD: [
                CallbackQueryHandler(select_method, pattern="^method_"),
                CallbackQueryHandler(select_method, pattern="^info_cash$"),
                CallbackQueryHandler(back_to_city, pattern="^back_to_city$"),
                CallbackQueryHandler(cancel_order, pattern="^cancel_order$")
            ],
            SELECT_CRYPTO_FROM: [
                CallbackQueryHandler(select_crypto_from, pattern="^crypto_from_"),
                CallbackQueryHandler(back_to_method, pattern="^back_to_method$"),
                CallbackQueryHandler(cancel_order, pattern="^cancel_order$")
            ],
            SELECT_CURRENCY_TO: [
                CallbackQueryHandler(select_currency_to, pattern="^currency_to_"),
                CallbackQueryHandler(back_to_crypto_from, pattern="^back_to_crypto_from$"),
                CallbackQueryHandler(cancel_order, pattern="^cancel_order$")
            ],
            INPUT_AMOUNT: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, input_amount),
                CommandHandler("cancel", cancel_command)
            ],
            CONFIRM_ORDER: [
                CallbackQueryHandler(confirm_order, pattern="^confirm_order$"),
                CallbackQueryHandler(back_to_amount, pattern="^back_to_amount$"),
                CallbackQueryHandler(cancel_order, pattern="^cancel_order$")
            ]
        },
        fallbacks=[CommandHandler("cancel", cancel_command), CommandHandler("start", start)],
        per_message=False
    )

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("cancel", cancel_command))
    app.add_handler(conv_handler)
    app.add_handler(CallbackQueryHandler(show_rates, pattern="^show_rates$"))
    app.add_handler(CallbackQueryHandler(show_crypto_rates, pattern="^rate_"))
    app.add_handler(CallbackQueryHandler(show_cities, pattern="^show_cities$"))
    app.add_handler(CallbackQueryHandler(back_menu, pattern="^back_menu$"))
    app.add_handler(CallbackQueryHandler(cancel_order, pattern="^cancel_order$"))

    print("✅ Бот запущен!")
    app.run_polling(drop_pending_updates=True)

if __name__ == "__main__":
    main()
