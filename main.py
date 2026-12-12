import os
import logging
from datetime import datetime

from telegram import (
    Update, InlineKeyboardButton, InlineKeyboardMarkup,
    ReplyKeyboardMarkup, KeyboardButton, ReplyKeyboardRemove
)
from telegram.ext import (
    Application, CommandHandler, CallbackQueryHandler, MessageHandler,
    ContextTypes, filters
)

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO
)
log = logging.getLogger(__name__)

BOT_TOKEN = os.getenv("BOT_TOKEN")
GROUP_CHAT_ID = os.getenv("GROUP_CHAT_ID")

# Prices are starting prices where the original price list gives a range.
PRODUCTS = [
    ("double_staff", "Дабл стафф", 360, False),
    ("double_staff_bows", "Дабл стафф с бантиками", 400, False),
    ("latex_plain", "Шар латекс однотон", 330, False),
    ("latex_confetti", "Шар латекс с конфетти", 360, False),
    ("bubble", "Бабл", 3000, False),
    ("inscription", "Надпись (от)", 500, True),
    ("heart_90", "Сердце 90 см", 3000, False),
    ("foil_round_75", "Круг фольга 75 см", 2800, False),
    ("foil_star_75", "Звезда фольга 75 см", 2800, False),
    ("heart_75", "Сердце 75 см", 2800, False),
    ("photo", "Фото (от)", 150, True),
    ("foil_figures", "Фигурки фольга (от)", 800, True),
    ("number", "Цифра", 1500, False),
]
PRODUCT_BY_ID = {p[0]: p for p in PRODUCTS}

WELCOME = (
    "🎈 Добро пожаловать в студию воздушных шаров «ШАРИМ»!\n\n"
    "Здесь можно собрать заказ и отправить его нам. "
    "Итоговую стоимость позиций с пометкой «от» мы подтвердим после уточнения деталей."
)

def cart_text(cart):
    if not cart:
        return "Корзина пока пустая."
    lines = ["🛒 Ваш заказ:"]
    total = 0
    has_variable = False
    for pid, qty in cart.items():
        _, name, price, variable = PRODUCT_BY_ID[pid]
        lines.append(f"• {name} × {qty} — {'от ' if variable else ''}{price:,} ₽".replace(",", " "))
        total += price * qty
        has_variable = has_variable or variable
    lines.append(f"\nПредварительная сумма: {'от ' if has_variable else ''}{total:,} ₽".replace(",", " "))
    if has_variable:
        lines.append("Стоимость позиций с пометкой «от» уточняется при подтверждении.")
    return "\n".join(lines)

def catalog_keyboard():
    rows = []
    for pid, name, price, variable in PRODUCTS:
        price_label = f"от {price} ₽" if variable else f"{price} ₽"
        rows.append([InlineKeyboardButton(f"{name} — {price_label}", callback_data=f"add:{pid}")])
    rows.append([InlineKeyboardButton("🛒 Перейти в корзину", callback_data="cart")])
    return InlineKeyboardMarkup(rows)

def cart_keyboard(cart):
    rows = []
    for pid, qty in cart.items():
        name = PRODUCT_BY_ID[pid][1]
        rows.append([
            InlineKeyboardButton(f"➖ {name}", callback_data=f"minus:{pid}"),
            InlineKeyboardButton(f"{qty} шт.", callback_data="noop"),
            InlineKeyboardButton("➕", callback_data=f"add:{pid}")
        ])
    rows.append([InlineKeyboardButton("➕ Добавить товары", callback_data="catalog")])
    rows.append([InlineKeyboardButton("✅ Оформить заказ", callback_data="checkout")])
    rows.append([InlineKeyboardButton("🗑 Очистить корзину", callback_data="clear")])
    return InlineKeyboardMarkup(rows)

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["cart"] = {}
    await update.message.reply_text(WELCOME, reply_markup=ReplyKeyboardRemove())
    await update.message.reply_text("Выберите товары:", reply_markup=catalog_keyboard())

async def chatid(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat = update.effective_chat
    await update.effective_message.reply_text(f"ID этой группы: `{chat.id}`", parse_mode="Markdown")

async def button(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data
    cart = context.user_data.setdefault("cart", {})

    if data.startswith("add:"):
        pid = data.split(":", 1)[1]
        if pid in PRODUCT_BY_ID:
            cart[pid] = cart.get(pid, 0) + 1
        await query.edit_message_text(cart_text(cart), reply_markup=cart_keyboard(cart))
    elif data.startswith("minus:"):
        pid = data.split(":", 1)[1]
        if pid in cart:
            cart[pid] -= 1
            if cart[pid] <= 0:
                del cart[pid]
        await query.edit_message_text(cart_text(cart), reply_markup=cart_keyboard(cart))
    elif data == "catalog":
        await query.edit_message_text("Выберите товары:", reply_markup=catalog_keyboard())
    elif data == "cart":
        await query.edit_message_text(cart_text(cart), reply_markup=cart_keyboard(cart))
    elif data == "clear":
        cart.clear()
        await query.edit_message_text(cart_text(cart), reply_markup=cart_keyboard(cart))
    elif data == "checkout":
        if not cart:
            await query.edit_message_text("Корзина пустая. Сначала выберите товары.", reply_markup=catalog_keyboard())
            return
        context.user_data["checkout_step"] = "name"
        await query.edit_message_text(cart_text(cart))
        await query.message.reply_text("Как вас зовут?")
    elif data == "noop":
        pass

async def collect_details(update: Update, context: ContextTypes.DEFAULT_TYPE):
    step = context.user_data.get("checkout_step")
    if not step:
        return
    value = update.message.text.strip()
    if step == "name":
        context.user_data["customer_name"] = value
        context.user_data["checkout_step"] = "phone"
        keyboard = ReplyKeyboardMarkup(
            [[KeyboardButton("📱 Отправить номер телефона", request_contact=True)]],
            resize_keyboard=True, one_time_keyboard=True
        )
        await update.message.reply_text(
            "Укажите номер телефона или нажмите кнопку, чтобы отправить контакт.",
            reply_markup=keyboard
        )
    elif step == "phone":
        context.user_data["customer_phone"] = value
        context.user_data["checkout_step"] = "date"
        await update.message.reply_text("На какую дату нужен заказ?", reply_markup=ReplyKeyboardRemove())
    elif step == "date":
        context.user_data["delivery_date"] = value
        context.user_data["checkout_step"] = "address"
        await update.message.reply_text("Укажите адрес доставки или напишите «Самовывоз».")
    elif step == "address":
        context.user_data["delivery_address"] = value
        context.user_data["checkout_step"] = "comment"
        await update.message.reply_text("Комментарий к заказу (надпись на шаре, цвет, пожелания). Если комментариев нет, напишите «Нет».")
    elif step == "comment":
        context.user_data["comment"] = value
        await submit_order(update, context)

async def collect_contact(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if context.user_data.get("checkout_step") != "phone":
        return
    contact = update.message.contact
    context.user_data["customer_phone"] = contact.phone_number
    context.user_data["checkout_step"] = "date"
    await update.message.reply_text("На какую дату нужен заказ?", reply_markup=ReplyKeyboardRemove())

async def submit_order(update: Update, context: ContextTypes.DEFAULT_TYPE):
    cart = context.user_data.get("cart", {})
    user = update.effective_user
    order_no = datetime.now().strftime("%y%m%d-%H%M%S")
    lines = [
        f"🎈 НОВЫЙ ЗАКАЗ «ШАРИМ» #{order_no}",
        "",
        cart_text(cart),
        "",
        f"👤 Имя: {context.user_data.get('customer_name', '-')}",
        f"📞 Телефон: {context.user_data.get('customer_phone', '-')}",
        f"📅 Дата: {context.user_data.get('delivery_date', '-')}",
        f"📍 Адрес: {context.user_data.get('delivery_address', '-')}",
        f"💬 Комментарий: {context.user_data.get('comment', '-')}",
        "",
        f"Telegram: @{user.username}" if user.username else f"Telegram ID: {user.id}",
    ]
    message = "\n".join(lines)
    if not GROUP_CHAT_ID:
        await update.message.reply_text(
            "Заказ собран, но группа ещё не подключена. Администратору нужно задать GROUP_CHAT_ID.",
            reply_markup=ReplyKeyboardRemove()
        )
        log.warning("Order created but GROUP_CHAT_ID is not configured:\n%s", message)
    else:
        try:
            await context.bot.send_message(chat_id=int(GROUP_CHAT_ID), text=message)
            await update.message.reply_text(
                "✅ Спасибо! Ваш заказ отправлен в студию «ШАРИМ».\n"
                "Мы свяжемся с вами для подтверждения деталей и окончательной стоимости.",
                reply_markup=ReplyKeyboardRemove()
            )
        except Exception:
            log.exception("Failed to send order to group")
            await update.message.reply_text(
                "Не удалось отправить заказ автоматически. Пожалуйста, попробуйте позже или свяжитесь с нами по телефону.",
                reply_markup=ReplyKeyboardRemove()
            )
    context.user_data.clear()

async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.clear()
    await update.message.reply_text("Оформление отменено. Чтобы начать заново, нажмите /start.", reply_markup=ReplyKeyboardRemove())

def main():
    if not BOT_TOKEN:
        raise RuntimeError("Set BOT_TOKEN environment variable.")
    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("chatid", chatid))
    app.add_handler(CommandHandler("cancel", cancel))
    app.add_handler(CallbackQueryHandler(button))
    app.add_handler(MessageHandler(filters.CONTACT, collect_contact))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, collect_details))
    app.run_polling()

if __name__ == "__main__":
    main()
