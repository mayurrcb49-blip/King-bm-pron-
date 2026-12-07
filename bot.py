cat << 'EOF' > store_bot.py
import asyncio
import json
import os
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

BOT_TOKEN = "9148091051:AAG3JtLkS5Zl9XmjkWkOAdj7P5Tzr8NfRX4"
ADMIN_ID = 9087186983
DATA_FILE = "items.json"
ORDERS_FILE = "orders.json"
SETTINGS_FILE = "settings.json"
USERS_FILE = "users.json"
UPI_ID = "navaramreciver@fam"
DEMO_TTL_SECONDS = 120

DEFAULT_ITEMS = [
    {
        "id": "item_1",
        "title": "Starter Bundle • ₹199",
        "desc": "Starter pack details yahan aayengi.",
        "demo_videos": [],
        "delivery_link": "https://example.com/delivery/starter-bundle",
    },
    {
        "id": "item_2",
        "title": "Pro Toolkit • ₹299",
        "desc": "Pro toolkit pack details yahan aayengi.",
        "demo_videos": [],
        "delivery_link": "https://example.com/delivery/pro-toolkit",
    },
    {
        "id": "item_3",
        "title": "Creator Pack • ₹349",
        "desc": "Creator pack details yahan aayengi.",
        "demo_videos": [],
        "delivery_link": "https://example.com/delivery/creator-pack",
    },
    {
        "id": "item_4",
        "title": "Mega Archive • ₹499",
        "desc": "Mega archive details yahan aayengi.",
        "demo_videos": [],
        "delivery_link": "https://example.com/delivery/mega-archive",
    },
]

ITEMS_PER_PAGE = 4


def load_json(path: str, default):
    if not os.path.exists(path):
        save_json(path, default)
        return json.loads(json.dumps(default))
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def save_json(path: str, data) -> None:
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def load_items() -> list[dict]:
    items = load_json(DATA_FILE, DEFAULT_ITEMS)
    changed = False
    for it in items:
        if "demo_videos" not in it:
            it["demo_videos"] = []
            changed = True
        if "delivery_link" not in it:
            it["delivery_link"] = "https://example.com/delivery"
            changed = True
    if changed:
        save_json(DATA_FILE, items)
    return items


def save_items(items: list[dict]) -> None:
    save_json(DATA_FILE, items)


def load_orders() -> dict:
    return load_json(ORDERS_FILE, {})


def save_orders(orders: dict) -> None:
    save_json(ORDERS_FILE, orders)


def load_settings() -> dict:
    return load_json(SETTINGS_FILE, {"qr_photo_id": None})


def save_settings(settings: dict) -> None:
    save_json(SETTINGS_FILE, settings)


def load_users() -> list[int]:
    data = load_json(USERS_FILE, [])
    if isinstance(data, list):
        return [int(u) for u in data]
    return []


def save_users(users: list[int]) -> None:
    save_json(USERS_FILE, sorted(set(int(u) for u in users)))


def track_user(user_id: int | None) -> None:
    if not user_id:
        return
    users = load_users()
    if user_id not in users:
        users.append(user_id)
        save_users(users)


def get_all_known_users() -> list[int]:
    user_set = set(load_users())
    orders = load_orders()
    for o in orders.values():
        uid = o.get("user_id")
        if uid:
            user_set.add(int(uid))
    if ADMIN_ID:
        user_set.add(int(ADMIN_ID))
    return list(user_set)


def is_admin(user_id: int | None) -> bool:
    return user_id == ADMIN_ID


def build_store_keyboard(page: int = 0, admin_pick_mode: bool = False) -> InlineKeyboardMarkup:
    items = load_items()
    total_pages = max(1, (len(items) + ITEMS_PER_PAGE - 1) // ITEMS_PER_PAGE)
    page = max(0, min(page, total_pages - 1))

    start = page * ITEMS_PER_PAGE
    end = start + ITEMS_PER_PAGE
    page_items = items[start:end]

    prefix = "pickdemo" if admin_pick_mode else "buy"
    keyboard = [
        [
            InlineKeyboardButton("📂 Browse categories", callback_data="categories"),
            InlineKeyboardButton("🏠 Store menu", callback_data="menu:0"),
        ]
    ]

    for item in page_items:
        label = (
            f"{item['title']} ({len(item.get('demo_videos', []))})"
            if admin_pick_mode
            else item["title"]
        )
        keyboard.append([
            InlineKeyboardButton(label, callback_data=f"{prefix}:{item['id']}")
        ])

    nav_row = []
    if end < len(items):
        nav_row.append(InlineKeyboardButton("Next ›", callback_data=f"menu:{page + 1}"))
    elif page > 0:
        nav_row.append(InlineKeyboardButton("‹ Back", callback_data=f"menu:{page - 1}"))

    if nav_row:
        keyboard.append(nav_row)

    return InlineKeyboardMarkup(keyboard)


def build_admin_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("➕ Add New Item", callback_data="admin:add_help")],
        [InlineKeyboardButton("🎬 Select Item & Add Video", callback_data="admin:pick_demo_item")],
        [InlineKeyboardButton("🖼️ Set Payment QR", callback_data="admin:set_qr")],
        [InlineKeyboardButton("📢 Announcement", callback_data="admin:announce_help")],
        [InlineKeyboardButton("🗑️ Delete Item", callback_data="admin:del_list")],
        [InlineKeyboardButton("📊 Store Stats", callback_data="admin:stats")],
        [InlineKeyboardButton("🏠 View Store Menu", callback_data="menu:0")],
    ])


async def safe_edit_text(query, text: str, reply_markup=None) -> None:
    try:
        await query.edit_message_text(text=text, reply_markup=reply_markup)
    except Exception as e:
        if "There is no text in the message to edit" in str(e):
            if query.message:
                await query.message.reply_text(text=text, reply_markup=reply_markup)
        else:
            raise


async def delete_messages_after_delay(
    context: ContextTypes.DEFAULT_TYPE,
    chat_id: int,
    message_ids: list[int],
    delay: int = DEMO_TTL_SECONDS,
) -> None:
    await asyncio.sleep(delay)
    for mid in message_ids:
        try:
            await context.bot.delete_message(chat_id=chat_id, message_id=mid)
        except Exception:
            pass


async def broadcast_text(
    context: ContextTypes.DEFAULT_TYPE,
    text: str,
    exclude_user_ids: set[int] | None = None,
) -> tuple[int, int]:
    targets = get_all_known_users()
    sent = 0
    failed = 0
    excluded = exclude_user_ids or set()

    for uid in targets:
        if uid in excluded:
            continue
        try:
            await context.bot.send_message(chat_id=uid, text=text)
            sent += 1
            await asyncio.sleep(0.05)
        except Exception:
            failed += 1

    return sent, failed


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message:
        return
    track_user(update.effective_user.id if update.effective_user else None)
    context.user_data.pop("awaiting_demo_for", None)
    context.user_data.pop("awaiting_qr", None)
    context.user_data.pop("awaiting_payment_ss_order", None)
    context.user_data.pop("awaiting_announcement", None)
    await update.message.reply_text(
        "🛍️ Explore the store • kisi item par click karein.",
        reply_markup=build_store_keyboard(page=0),
    )


async def admin_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message:
        return
    uid = update.effective_user.id if update.effective_user else None
    track_user(uid)
    if not is_admin(uid):
        await update.message.reply_text("⛔ Ye command sirf admin ke liye hai.")
        return
    await update.message.reply_text(
        "🛠️ Admin Panel\n\nYahan se apne store ke items, videos, QR, announcements aur orders manage karo:",
        reply_markup=build_admin_keyboard(),
    )


async def announce_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message:
        return
    uid = update.effective_user.id if update.effective_user else None
    if not is_admin(uid):
        await update.message.reply_text("⛔ Ye command sirf admin ke liye hai.")
        return

    msg_text = update.message.text.replace("/announce", "", 1).strip()
    if not msg_text:
        context.user_data["awaiting_announcement"] = True
        await update.message.reply_text(
            "📢 Jo announcement sabhi users ko bhejni hai, wo message ab yahan likh kar bhejein (ya /done se cancel karein):"
        )
        return

    sent, failed = await broadcast_text(context, f"📢 Announcement:\n\n{msg_text}")
    await update.message.reply_text(
        f"✅ Announcement bhej diya gaya!\n• Sent: {sent}\n• Failed/Blocked: {failed}",
        reply_markup=build_admin_keyboard(),
    )


async def add_item_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message:
        return
    if not is_admin(update.effective_user.id if update.effective_user else None):
        await update.message.reply_text("⛔ Ye command sirf admin ke liye hai.")
        return

    raw = update.message.text.replace("/additem", "", 1).strip()
    parts = [p.strip() for p in raw.split("|")]
    if len(parts) < 3 or not parts[0] or not parts[1]:
        await update.message.reply_text(
            "⚠️ Format galat hai.\nUse karein:\n/additem Name | ₹Price | Description | DeliveryLink"
        )
        return

    name, price, desc = parts[0], parts[1], parts[2]
    delivery_link = parts[3] if len(parts) >= 4 and parts[3] else "https://example.com/delivery"
    if not price.startswith("₹"):
        price = f"₹{price}"

    items = load_items()
    new_id = f"item_{len(items) + 1}_{os.urandom(2).hex()}"
    new_item = {
        "id": new_id,
        "title": f"{name} • {price}",
        "desc": desc,
        "demo_videos": [],
        "delivery_link": delivery_link,
    }
    items.append(new_item)
    save_items(items)

    await update.message.reply_text(
        f"✅ Item add ho gaya:\n{new_item['title']}\nID: {new_id}\n\n"
        f"Video add karne ke liye /linkdemo {new_id} bhejo ya /admin se item select karo.",
        reply_markup=build_admin_keyboard(),
    )


async def link_demo_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message:
        return
    if not is_admin(update.effective_user.id if update.effective_user else None):
        await update.message.reply_text("⛔ Ye command sirf admin ke liye hai.")
        return

    item_id = update.message.text.replace("/linkdemo", "", 1).strip()
    items = load_items()
    target = next((it for it in items if it["id"] == item_id), None)
    if not target:
        id_list = "\n".join(f"• {it['id']} — {it['title']}" for it in items)
        await update.message.reply_text(f"⚠️ Sahi item_id bhejo:\n/linkdemo item_id\n\nAvailable IDs:\n{id_list}")
        return

    context.user_data["awaiting_demo_for"] = item_id
    await update.message.reply_text(
        f"🎬 {target['title']} select ho gaya hai.\n"
        f"Ab video forward karo—wo is item mein save ho jayega.\n"
        f"Khatam hone par /done bhej dena."
    )


async def done_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message:
        return
    if not is_admin(update.effective_user.id if update.effective_user else None):
        return
    item_id = context.user_data.pop("awaiting_demo_for", None)
    qr_mode = context.user_data.pop("awaiting_qr", None)
    ann_mode = context.user_data.pop("awaiting_announcement", None)
    if item_id or qr_mode or ann_mode:
        await update.message.reply_text("✅ Mode band kar diya gaya hai.", reply_markup=build_admin_keyboard())
    else:
        await update.message.reply_text("Koi active mode nahi chal raha.")


async def set_link_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message:
        return
    if not is_admin(update.effective_user.id if update.effective_user else None):
        await update.message.reply_text("⛔ Ye command sirf admin ke liye hai.")
        return

    raw = update.message.text.replace("/setlink", "", 1).strip()
    parts = [p.strip() for p in raw.split("|")]
    if len(parts) < 2 or not parts[0] or not parts[1]:
        await update.message.reply_text("⚠️ Format:\n/setlink item_id | https://delivery-link")
        return

    item_id, delivery_url = parts[0], parts[1]
    items = load_items()
    for it in items:
        if it["id"] == item_id:
            it["delivery_link"] = delivery_url
            save_items(items)
            await update.message.reply_text(f"✅ Delivery link update ho gaya {it['title']} ke liye.")
            return
    await update.message.reply_text("❌ Item ID nahi mila.")


async def handle_text_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message or not update.message.text:
        return
    uid = update.effective_user.id if update.effective_user else None
    track_user(uid)

    if is_admin(uid) and context.user_data.get("awaiting_announcement"):
        context.user_data.pop("awaiting_announcement", None)
        msg_text = update.message.text.strip()
        sent, failed = await broadcast_text(context, f"📢 Announcement:\n\n{msg_text}")
        await update.message.reply_text(
            f"✅ Announcement bhej diya gaya!\n• Sent: {sent}\n• Failed/Blocked: {failed}",
            reply_markup=build_admin_keyboard(),
        )


async def handle_video(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message or not update.message.video:
        return
    uid = update.effective_user.id if update.effective_user else None
    track_user(uid)
    if not is_admin(uid):
        return

    target_item_id = context.user_data.get("awaiting_demo_for")
    if not target_item_id:
        await update.message.reply_text("ℹ️ Pehle item select karo (ya /linkdemo item_id bhejo), phir video forward karo.")
        return

    file_id = update.message.video.file_id
    items = load_items()
    for it in items:
        if it["id"] == target_item_id:
            demos = it.setdefault("demo_videos", [])
            if file_id not in demos:
                demos.append(file_id)
            save_items(items)
            await update.message.reply_text(
                f"✅ Video save ho gaya {it['title']} mein! (Total videos: {len(demos)})\n"
                f"Aur video bhejni hai toh bhejte raho, warna /done bhejo."
            )
            return


async def handle_photo(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message or not update.message.photo:
        return
    user = update.effective_user
    user_id = user.id if user else None
    track_user(user_id)
    photo_file_id = update.message.photo[-1].file_id

    if is_admin(user_id) and context.user_data.get("awaiting_qr"):
        settings = load_settings()
        settings["qr_photo_id"] = photo_file_id
        save_settings(settings)
        context.user_data.pop("awaiting_qr", None)
        await update.message.reply_text(
            "✅ Payment QR code save ho gaya hai! Ab orders ke waqt ye QR show hoga.",
            reply_markup=build_admin_keyboard(),
        )
        return

    order_id = context.user_data.get("awaiting_payment_ss_order")
    if order_id:
        orders = load_orders()
        order = orders.get(order_id)
        if not order:
            context.user_data.pop("awaiting_payment_ss_order", None)
            await update.message.reply_text("⚠️ Order nahi mila. Kripya dobara try karein.")
            return

        order["status"] = "screenshot_submitted"
        order["screenshot_file_id"] = photo_file_id
        save_orders(orders)
        context.user_data.pop("awaiting_payment_ss_order", None)

        await update.message.reply_text(
            f"✅ Aapka payment screenshot order {order_id} ke liye admin ko bhej diya gaya hai.\n"
            f"Approval milte hi aapko access link mil jayega."
        )

        admin_kb = InlineKeyboardMarkup([
            [
                InlineKeyboardButton("✅ Approve & Send Link", callback_data=f"approve:{order_id}"),
                InlineKeyboardButton("❌ Reject", callback_data=f"reject:{order_id}"),
            ]
        ])
        username_str = f"@{user.username}" if user and user.username else "no_username"
        await context.bot.send_photo(
            chat_id=ADMIN_ID,
            photo=photo_file_id,
            caption=(
                f"🔔 New Payment Screenshot\n"
                f"Order ID: {order_id}\n"
                f"User: {user_id} ({username_str})\n"
                f"Item: {order['item_title']}"
            ),
            reply_markup=admin_kb,
        )


async def send_spoiler_videos_for_item(
    context: ContextTypes.DEFAULT_TYPE,
    item: dict,
    chat_id: int,
) -> tuple[int, int]:
    videos = item.get("demo_videos", [])
    if not videos:
        return 0, 0

    sent_ids: list[int] = []
    failed_count = 0
    for idx, vid_file_id in enumerate(videos, start=1):
        try:
            msg = await context.bot.send_video(
                chat_id=chat_id,
                video=vid_file_id,
                caption=f"🎬 {item['title']} (Video {idx})\n⏳ Ye video 2 minute baad apne aap delete ho jayega.",
                has_spoiler=True,
                protect_content=True,
            )
            sent_ids.append(msg.message_id)
        except Exception:
            failed_count += 1

    if sent_ids:
        asyncio.create_task(delete_messages_after_delay(context, chat_id, sent_ids, DEMO_TTL_SECONDS))
    return len(sent_ids), failed_count


async def handle_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if not query:
        return
    await query.answer()
    data = query.data or ""
    user = query.from_user
    user_id = user.id if user else None
    track_user(user_id)
    chat_id = query.message.chat_id if query.message else user_id

    if data.startswith("menu:"):
        page = int(data.split(":")[1])
        await safe_edit_text(
            query,
            text="🛍️ Explore the store • kisi item par click karein.",
            reply_markup=build_store_keyboard(page=page),
        )

    elif data == "categories":
        cat_keyboard = InlineKeyboardMarkup([
            [InlineKeyboardButton("⭐ Popular Packs", callback_data="menu:0")],
            [InlineKeyboardButton("🔥 All Items", callback_data="menu:1")],
            [InlineKeyboardButton("🏠 Back to Store menu", callback_data="menu:0")],
        ])
        await safe_edit_text(query, text="📂 Categories — ek category chuno:", reply_markup=cat_keyboard)

    elif data.startswith("pickdemo:"):
        if not is_admin(user_id):
            return
        item_id = data.split(":")[1]
        items = load_items()
        selected = next((x for x in items if x["id"] == item_id), None)
        if not selected:
            return
        context.user_data["awaiting_demo_for"] = item_id
        await safe_edit_text(
            query,
            text=(
                f"🎬 {selected['title']} select ho gaya hai.\n"
                f"Ab video forward karo—wo is item mein add ho jayega.\n"
                f"Poora hone par /done bhejein."
            ),
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Back to Admin", callback_data="admin:back")]]),
        )

    elif data.startswith("buy:"):
        item_id = data.split(":")[1]
        items = load_items()
        selected = next((x for x in items if x["id"] == item_id), None)
        if not selected or not chat_id:
            return

        sent_count, failed_count = await send_spoiler_videos_for_item(context, selected, chat_id)
        rows = [
            [InlineKeyboardButton("✅ Confirm Order", callback_data=f"confirm:{item_id}")],
            [InlineKeyboardButton("⬅️ Back to Store", callback_data="menu:0")],
        ]
        if sent_count > 0:
            info_text = (
                f"{selected['title']}\n\n{selected['desc']}\n\n"
                f"🎬 {sent_count} video(s) spoiler cover ke saath bhej diye gaye hain (2 minute mein delete honge)."
            )
        elif failed_count > 0:
            info_text = (
                f"{selected['title']}\n\n{selected['desc']}\n\n"
                f"⚠️ Saved video ID valid nahi hai. Admin is item mein nayi video dobara add kare."
            )
        else:
            info_text = f"{selected['title']}\n\n{selected['desc']}\n\nℹ️ Is item mein abhi koi video add nahi hai."

        await safe_edit_text(query, text=info_text, reply_markup=InlineKeyboardMarkup(rows))

    elif data.startswith("confirm:"):
        item_id = data.split(":")[1]
        items = load_items()
        selected = next((x for x in items if x["id"] == item_id), None)
        if not selected or not user_id or not chat_id:
            return

        orders = load_orders()
        order_id = f"ord_{os.urandom(3).hex()}"
        orders[order_id] = {
            "order_id": order_id,
            "user_id": user_id,
            "username": user.username if user else "",
            "item_id": selected["id"],
            "item_title": selected["title"],
            "delivery_link": selected.get("delivery_link", ""),
            "status": "pending",
        }
        save_orders(orders)

        pay_text = (
            f"🧾 Order Created: {order_id}\n"
            f"📦 Item: {selected['title']}\n\n"
            f"💳 UPI ID: {UPI_ID}\n"
            f"Payment karke neeche Payment Done dabayein, phir screenshot bhejein:"
        )
        pay_kb = InlineKeyboardMarkup([
            [InlineKeyboardButton("📤 Payment Done", callback_data=f"paid:{order_id}")],
            [InlineKeyboardButton("⬅️ Back to Item", callback_data=f"buy:{item_id}")],
        ])

        settings = load_settings()
        qr_photo_id = settings.get("qr_photo_id")

        if qr_photo_id:
            await context.bot.send_photo(
                chat_id=chat_id,
                photo=qr_photo_id,
                caption=pay_text,
                reply_markup=pay_kb,
            )
            await safe_edit_text(
                query,
                text=f"🧾 Order {order_id} ke liye QR aur UPI details neeche bhej diye gaye hain.",
            )
        else:
            await safe_edit_text(query, text=pay_text, reply_markup=pay_kb)

    elif data.startswith("paid:"):
        order_id = data.split(":")[1]
        orders = load_orders()
        order = orders.get(order_id)
        if not order:
            return

        order["status"] = "awaiting_screenshot"
        save_orders(orders)
        context.user_data["awaiting_payment_ss_order"] = order_id

        await safe_edit_text(
            query,
            text=(
                f"📸 Order {order_id} ke liye ab apna PAYMENT SCREENSHOT (photo) yahan bhejein.\n"
                f"Screenshot aate hi admin ko approval ke liye bhej diya jayega."
            ),
        )

    elif data.startswith("approve:"):
        if not is_admin(user_id):
            return
        order_id = data.split(":")[1]
        orders = load_orders()
        order = orders.get(order_id)
        if not order:
            return

        order["status"] = "approved"
        save_orders(orders)

        if query.message and query.message.photo:
            old_caption = query.message.caption or ""
            await query.edit_message_caption(caption=f"{old_caption}\n\n✅ Approved by Admin")
        else:
            await safe_edit_text(query, text=f"✅ Order {order_id} approved!")

        buyer_id = int(order["user_id"])
        await context.bot.send_message(
            chat_id=buyer_id,
            text=(
                f"🎉 Aapka order {order_id} ({order['item_title']}) approve ho gaya hai!\n"
                f"🔗 Access Link: {order.get('delivery_link', '')}"
            ),
        )

        notice_text = (
            f"💳 Payment Done!\n"
            f"📦 {order['item_title']} ke liye ek naya order payment approve ho gaya hai."
        )
        await broadcast_text(context, notice_text, exclude_user_ids={buyer_id, ADMIN_ID})

    elif data.startswith("reject:"):
        if not is_admin(user_id):
            return
        order_id = data.split(":")[1]
        orders = load_orders()
        order = orders.get(order_id)
        if not order:
            return

        order["status"] = "rejected"
        save_orders(orders)

        if query.message and query.message.photo:
            old_caption = query.message.caption or ""
            await query.edit_message_caption(caption=f"{old_caption}\n\n❌ Rejected by Admin")
        else:
            await safe_edit_text(query, text=f"❌ Order {order_id} rejected.")

        await context.bot.send_message(
            chat_id=order["user_id"],
            text=f"⚠️ Aapka order {order_id} reject kar diya gaya hai. Madad ke liye admin se sampark karein.",
        )

    elif data.startswith("admin:"):
        if not is_admin(user_id):
            return
        action = data.split(":")[1]

        if action == "back":
            context.user_data.pop("awaiting_qr", None)
            context.user_data.pop("awaiting_announcement", None)
            await safe_edit_text(
                query,
                text="🛠️ Admin Panel\n\nYahan se apne store ke items, videos, QR, announcements aur orders manage karo:",
                reply_markup=build_admin_keyboard(),
            )
        elif action == "add_help":
            await safe_edit_text(
                query,
                text="➕ Add New Item\n\nCommand bhejein:\n/additem Name | ₹Price | Description | DeliveryLink",
                reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Back to Admin", callback_data="admin:back")]]),
            )
        elif action == "pick_demo_item":
            await safe_edit_text(
                query,
                text="🎬 Kis item mein video add karni hai? Niche item par click karein:",
                reply_markup=build_store_keyboard(page=0, admin_pick_mode=True),
            )
        elif action == "set_qr":
            context.user_data["awaiting_qr"] = True
            settings = load_settings()
            qr_status = "Set hai ✅" if settings.get("qr_photo_id") else "Abhi set nahi hai ❌"
            await safe_edit_text(
                query,
                text=(
                    f"🖼️ Set Payment QR\n\n"
                    f"Current Status: {qr_status}\n"
                    f"UPI ID: {UPI_ID}\n\n"
                    f"Ab apni QR code photo yahan bhej dein."
                ),
                reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Back to Admin", callback_data="admin:back")]]),
            )
        elif action == "announce_help":
            context.user_data["awaiting_announcement"] = True
            total_users = len(get_all_known_users())
            await safe_edit_text(
                query,
                text=(
                    f"📢 Announcement\n\n"
                    f"Total known users: {total_users}\n"
                    f"Jo message sabko bhejna hai wo ab yahan likh kar bhejein (ya /announce Aapka message use karein)."
                ),
                reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Back to Admin", callback_data="admin:back")]]),
            )
        elif action == "del_list":
            items = load_items()
            rows = [
                [InlineKeyboardButton(f"🗑️ {it['title']}", callback_data=f"delitem:{it['id']}")]
                for it in items
            ]
            rows.append([InlineKeyboardButton("⬅️ Back to Admin", callback_data="admin:back")])
            await safe_edit_text(query, text="🗑️ Delete Item — jise hatana hai us par click karein:", reply_markup=InlineKeyboardMarkup(rows))
        elif action == "stats":
            items = load_items()
            orders = load_orders()
            users = get_all_known_users()
            total_videos = sum(len(it.get("demo_videos", [])) for it in items)
            approved = sum(1 for o in orders.values() if o.get("status") == "approved")
            await safe_edit_text(
                query,
                text=(
                    f"📊 Store Stats\n\n"
                    f"• Known Users: {len(users)}\n"
                    f"• Total Items: {len(items)}\n"
                    f"• Total Saved Videos: {total_videos}\n"
                    f"• Total Orders: {len(orders)}\n"
                    f"• Approved Orders: {approved}"
                ),
                reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Back to Admin", callback_data="admin:back")]]),
            )

    elif data.startswith("delitem:"):
        if not is_admin(user_id):
            return
        item_id = data.split(":")[1]
        items = load_items()
        save_items([it for it in items if it["id"] != item_id])
        await safe_edit_text(query, text="✅ Item delete ho gaya.", reply_markup=build_admin_keyboard())


def main() -> None:
    app = Application.builder().token(BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("admin", admin_cmd))
    app.add_handler(CommandHandler("announce", announce_cmd))
    app.add_handler(CommandHandler("additem", add_item_cmd))
    app.add_handler(CommandHandler("linkdemo", link_demo_cmd))
    app.add_handler(CommandHandler("setlink", set_link_cmd))
    app.add_handler(CommandHandler("done", done_cmd))
    app.add_handler(MessageHandler(filters.VIDEO, handle_video))
    app.add_handler(MessageHandler(filters.PHOTO, handle_photo))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text_message))
    app.add_handler(CallbackQueryHandler(handle_callback))

    print("Store bot chal raha hai...")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
EOF
