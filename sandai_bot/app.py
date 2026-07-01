from __future__ import annotations

import asyncio
import datetime as dt
import html
import logging
import os
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread

from telegram import ChatPermissions, Update
from telegram.constants import ParseMode
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    ChatJoinRequestHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from sandai_bot.ai import SandAIAssistant
from sandai_bot.config import Settings, load_settings
from sandai_bot.keyboards import (
    add_bot_keyboard,
    appeal_keyboard,
    back_keyboard,
    docs_keyboard,
    group_dashboard_keyboard,
    join_verify_keyboard,
    managed_groups_keyboard,
    security_keyboard,
    settings_menu_keyboard,
    upvote_keyboard,
    welcome_keyboard,
)
from sandai_bot.moderation import looks_helpful, looks_like_faq, should_delete_message
from sandai_bot.storage import JsonStore, ManagedGroup

logging.basicConfig(format="%(asctime)s %(levelname)s %(name)s: %(message)s", level=logging.INFO)
LOGGER = logging.getLogger("sandai")

STORE: JsonStore
SETTINGS: Settings
AI_ASSISTANT: SandAIAssistant | None = None

FAQ = {
    "setup": "សម្រាប់ setup សូមពិនិត្យ dependencies, `.env`, និងរបៀប run local ក្នុង docs ផ្លូវការ។",
    "api_key": "API key/token ត្រូវរក្សាទុកក្នុង `.env` ឬ secret manager ប៉ុណ្ណោះ។ កុំបង្ហោះ key ក្នុង chat ឬ public repo។",
    "deploy": "សម្រាប់ deploy សូមពិនិត្យ environment variables, build logs, persistent storage និង network access ទៅ Telegram/OpenAI។",
}


class HealthHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        if self.path not in {"/", "/healthz"}:
            self.send_response(404)
            self.end_headers()
            return
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.end_headers()
        self.wfile.write(b"ok\n")

    def log_message(self, format: str, *args: object) -> None:
        LOGGER.debug("Health check: " + format, *args)


def start_health_server() -> None:
    port = int(os.getenv("PORT", "0") or "0")
    if not port:
        return
    server = ThreadingHTTPServer(("0.0.0.0", port), HealthHandler)
    Thread(target=server.serve_forever, name="health-server", daemon=True).start()
    LOGGER.info("Health server is listening on port %s", port)


def rich_section(title: str, body: str) -> str:
    return f"<b>{html.escape(title)}</b>\n{body}"


def render_analytics(group_id: int) -> str:
    data = STORE.get_group_analytics(group_id)
    topics = data["recent_topics"] or ["មិនទាន់មានប្រធានបទគ្រប់គ្រាន់"]
    topic_rows = "\n".join(f"• {html.escape(topic)}" for topic in topics)
    return (
        "<b>Group Analytics</b>\n\n"
        f"<b>Blocked spam:</b> <code>{data['blocked_spam']}</code>\n"
        f"<b>Tracked topics:</b> <code>{data['tracked_topics']}</code>\n\n"
        "<b>Recent topic signals</b>\n"
        f"{topic_rows}"
    )


def parse_voice_command(text: str) -> tuple[str, str] | None:
    if not text.startswith("[VOICE_COMMAND]"):
        return None
    body = text.removeprefix("[VOICE_COMMAND]").strip()
    lower = body.lower()
    for marker in ("change welcome message to", "set welcome to", "welcome to"):
        if marker in lower:
            return "welcome", body[lower.index(marker) + len(marker) :].strip()
    for marker in ("change rules to", "set rules to", "rules to"):
        if marker in lower:
            return "rules", body[lower.index(marker) + len(marker) :].strip()
    for marker in ("change url to", "set url to", "url to", "website to"):
        if marker in lower:
            return "url", body[lower.index(marker) + len(marker) :].strip()
    return None


def extract_guest_query(text: str) -> str | None:
    if not text.startswith("[GUEST_QUERY"):
        return None
    _, _, body = text.partition("]")
    return body.strip() or None


def is_global_admin(user_id: int | None) -> bool:
    return bool(user_id and user_id in SETTINGS.admin_ids)


async def is_group_admin(update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
    user = update.effective_user
    chat = update.effective_chat
    if not user:
        return False
    if is_global_admin(user.id):
        return True
    if not chat or chat.type == "private":
        return False
    try:
        member = await context.bot.get_chat_member(chat.id, user.id)
    except Exception as exc:
        LOGGER.warning("Could not check chat admin: %s", exc)
        return False
    return member.status in {"creator", "administrator"}


def user_can_manage_dm(user_id: int, group_id: int) -> bool:
    return is_global_admin(user_id) or STORE.user_manages_group(user_id, group_id)


def should_call_ai(update: Update, context: ContextTypes.DEFAULT_TYPE, text: str) -> bool:
    if "sandai" in text.lower():
        return True
    message = update.effective_message
    if not message or not message.reply_to_message or not message.reply_to_message.from_user:
        return False
    return message.reply_to_message.from_user.id == context.bot.id


async def remember_current_group_admin(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    chat = update.effective_chat
    if not user or not chat or chat.type == "private":
        return
    if await is_group_admin(update, context):
        STORE.remember_group_admin(user.id, chat.id, chat.title or str(chat.id))


async def show_dm_groups(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.effective_message
    user = update.effective_user
    query = update.callback_query
    if not user:
        return

    groups = STORE.get_user_managed_groups(user.id)
    if not groups and is_global_admin(user.id):
        groups = [ManagedGroup(group_id=int(group_id), title=f"Group {group_id}") for group_id in STORE.state.group_settings]

    if not groups:
        text = (
            "មិនទាន់រកឃើញ group ដែលអ្នកគ្រប់គ្រងទេ។\n\n"
            "សូមបន្ថែម bot ទៅ group របស់អ្នក ហើយផ្ញើសារណាមួយក្នុង group ដើម្បីឱ្យ SandAI ផ្ទៀងផ្ទាត់សិទ្ធិ admin ដោយស្វ័យប្រវត្តិ។"
        )
        if query:
            await query.edit_message_text(text)
        elif message:
            await message.reply_text(text)
        return

    keyboard = managed_groups_keyboard([(group.group_id, group.title) for group in groups])
    text = "សូមជ្រើសរើស group ដែលអ្នកចង់កំណត់៖"
    if query:
        await query.edit_message_text(text, reply_markup=keyboard)
    elif message:
        await message.reply_text(text, reply_markup=keyboard)


async def dm_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    user = update.effective_user
    if not query or not query.data or not user:
        return
    await query.answer()

    parts = query.data.split(":")
    if query.data == "dm:groups":
        await show_dm_groups(update, context)
        return

    if len(parts) == 3 and parts[:2] == ["dm", "group"]:
        group_id = int(parts[2])
        if not user_can_manage_dm(user.id, group_id):
            await query.edit_message_text("សូមទោស អ្នកមិនមានសិទ្ធិកំណត់ group នេះទេ។")
            return
        settings = STORE.get_group_settings(group_id)
        await query.edit_message_text(
            f"<b>SandAI Control Panel</b>\n\nGroup ID: <code>{group_id}</code>\nURL: {html.escape(settings.website_url)}",
            parse_mode=ParseMode.HTML,
            reply_markup=group_dashboard_keyboard(group_id),
        )
        return

    if len(parts) == 3 and parts[:2] == ["dm", "core"]:
        group_id = int(parts[2])
        if not user_can_manage_dm(user.id, group_id):
            await query.edit_message_text("សូមទោស អ្នកមិនមានសិទ្ធិកំណត់ group នេះទេ។")
            return
        await query.edit_message_text("សូមជ្រើសរើស core setting ដែលអ្នកចង់កែ។", reply_markup=settings_menu_keyboard(group_id))
        return

    if len(parts) == 3 and parts[:2] == ["dm", "analytics"]:
        group_id = int(parts[2])
        if not user_can_manage_dm(user.id, group_id):
            await query.edit_message_text("សូមទោស អ្នកមិនមានសិទ្ធិមើល analytics group នេះទេ។")
            return
        await query.edit_message_text(render_analytics(group_id), parse_mode=ParseMode.HTML, reply_markup=back_keyboard(group_id))
        return

    if len(parts) == 3 and parts[:2] == ["dm", "security"]:
        group_id = int(parts[2])
        if not user_can_manage_dm(user.id, group_id):
            await query.edit_message_text("សូមទោស អ្នកមិនមានសិទ្ធិកំណត់ security group នេះទេ។")
            return
        settings = STORE.get_group_settings(group_id)
        status = "បើក" if settings.gatekeeper_enabled else "បិទ"
        await query.edit_message_text(
            f"<b>Security Gatekeeper</b>\n\nស្ថានភាព: <code>{status}</code>",
            parse_mode=ParseMode.HTML,
            reply_markup=security_keyboard(group_id, settings.gatekeeper_enabled),
        )
        return

    if len(parts) == 4 and parts[:2] == ["dm", "gate"]:
        state = parts[2]
        group_id = int(parts[3])
        if not user_can_manage_dm(user.id, group_id):
            await query.edit_message_text("សូមទោស អ្នកមិនមានសិទ្ធិកំណត់ security group នេះទេ។")
            return
        settings = STORE.update_group_config(group_id, "gatekeeper", "true" if state == "on" else "false")
        status = "បើក" if settings.gatekeeper_enabled else "បិទ"
        await query.edit_message_text(
            f"<b>Security Gatekeeper</b>\n\nបានកំណត់ស្ថានភាព: <code>{status}</code>",
            parse_mode=ParseMode.HTML,
            reply_markup=security_keyboard(group_id, settings.gatekeeper_enabled),
        )
        return

    if len(parts) == 4 and parts[:2] == ["dm", "set"]:
        field = parts[2]
        group_id = int(parts[3])
        if not user_can_manage_dm(user.id, group_id):
            await query.edit_message_text("សូមទោស អ្នកមិនមានសិទ្ធិកំណត់ group នេះទេ។")
            return
        context.user_data["pending_dm_config"] = {"field": field, "group_id": group_id}
        prompts = {
            "welcome": "សូមវាយបញ្ចូលសារ Welcome ថ្មីរបស់អ្នក។ អាចប្រើ {name} សម្រាប់ឈ្មោះសមាជិកថ្មី។",
            "rules": "សូមវាយបញ្ចូលអត្ថបទច្បាប់ថ្មីរបស់អ្នក...",
            "url": "សូមវាយបញ្ចូលតំណភ្ជាប់ URL ផ្លូវការរបស់ group នេះ។",
        }
        await query.edit_message_text(prompts.get(field, "សូមផ្ញើតម្លៃថ្មី។"), reply_markup=back_keyboard(group_id))


async def maybe_save_pending_dm_config(update: Update, context: ContextTypes.DEFAULT_TYPE, text: str) -> bool:
    chat = update.effective_chat
    user = update.effective_user
    message = update.effective_message
    pending = context.user_data.get("pending_dm_config")
    if not chat or chat.type != "private" or not user or not message or not pending:
        return False

    group_id = int(pending["group_id"])
    if not user_can_manage_dm(user.id, group_id):
        context.user_data.pop("pending_dm_config", None)
        await message.reply_text("សូមទោស អ្នកមិនមានសិទ្ធិកែ settings សម្រាប់ group នេះទេ។")
        return True

    field = pending["field"]
    if field == "welcome":
        STORE.update_group_config(group_id, "welcome", text)
        label = "សារ Welcome"
    elif field == "rules":
        STORE.update_group_config(group_id, "rules", text)
        label = "ច្បាប់ក្រុម"
    elif field == "url":
        if not text.startswith(("http://", "https://")):
            await message.reply_text("សូមផ្ញើ URL ពេញលេញ ដូចជា https://example.com", reply_markup=back_keyboard(group_id))
            return True
        STORE.update_group_config(group_id, "url", text)
        label = "URL ផ្លូវការ"
    else:
        await message.reply_text("មិនស្គាល់ setting នេះទេ។", reply_markup=back_keyboard(group_id))
        return True

    context.user_data.pop("pending_dm_config", None)
    await message.reply_text(f"បានរក្សាទុក {label} រួចហើយ។", reply_markup=back_keyboard(group_id))
    return True


async def maybe_handle_voice_command(update: Update, context: ContextTypes.DEFAULT_TYPE, text: str) -> bool:
    chat = update.effective_chat
    user = update.effective_user
    message = update.effective_message
    if not chat or chat.type != "private" or not user or not message:
        return False
    parsed = parse_voice_command(text)
    if not parsed:
        return False
    groups = STORE.get_user_managed_groups(user.id)
    if len(groups) != 1:
        await message.reply_text("សូមជ្រើស group ជាមុនសិន បន្ទាប់មកប្រើប៊ូតុងកំណត់ setting។")
        await show_dm_groups(update, context)
        return True
    group_id = groups[0].group_id
    if not user_can_manage_dm(user.id, group_id):
        await message.reply_text("សូមទោស អ្នកមិនមានសិទ្ធិកែ settings សម្រាប់ group នេះទេ។")
        return True
    field, value = parsed
    if not value:
        await message.reply_text("សូមបញ្ជាក់តម្លៃថ្មីក្នុង voice command។")
        return True
    if field == "url" and not value.startswith(("http://", "https://")):
        await message.reply_text("URL ត្រូវចាប់ផ្តើមដោយ https:// ឬ http://")
        return True
    STORE.update_group_config(group_id, field, value)
    await message.reply_text("បានកែតាម voice command រួចហើយ។", reply_markup=back_keyboard(group_id))
    return True


async def welcome_new_members(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.effective_message
    if not message or not message.new_chat_members:
        return

    settings = STORE.get_group_settings(message.chat_id)
    for member in message.new_chat_members:
        if member.is_bot:
            continue
        name = html.escape(member.full_name)
        welcome = settings.welcome_message.format(name=name)
        text = f"{welcome}\n\n{html.escape(settings.rules)}"
        await message.reply_html(text, reply_markup=welcome_keyboard(settings.rules_url, settings.website_url, settings.info_url))


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.effective_message
    user = update.effective_user
    chat = update.effective_chat
    if not message or not user or not chat or not message.text:
        return

    text = message.text.strip()
    if chat.type == "private":
        if await maybe_handle_voice_command(update, context, text):
            return
        if await maybe_save_pending_dm_config(update, context, text):
            return
        await show_dm_groups(update, context)
        return

    if text.startswith("/"):
        await remember_current_group_admin(update, context)
        return

    guest_query = extract_guest_query(text)
    if guest_query:
        if AI_ASSISTANT:
            await context.bot.send_chat_action(chat.id, "typing")
            ai_text, _ = await AI_ASSISTANT.reply([{"role": "user", "content": guest_query}])
            answer = ai_text or "សូមទោស ខ្ញុំមិនអាចឆ្លើយ guest query បានឥឡូវនេះទេ។"
        else:
            answer = "SandAI អាចជួយ moderation, welcome, anti-spam និងឆ្លើយសំណួរ AI/Web Tech ក្នុងក្រុម។"
        await message.reply_text(
            f"{answer}\n\nSandAI អាចគ្រប់គ្រង welcome, rules, spam protection និង analytics សម្រាប់ក្រុមអ្នក។",
            reply_markup=add_bot_keyboard(SETTINGS.bot_invite_url),
        )
        return

    await remember_current_group_admin(update, context)
    group_settings = STORE.get_group_settings(chat.id)

    if should_delete_message(text, group_settings.website_url) and not await is_group_admin(update, context):
        await delete_and_warn(update, context)
        return

    history = STORE.append_thread_message(chat.id, "user", f"អ្នកប្រើ {user.full_name}: {text}")
    faq_key = looks_like_faq(text)
    if faq_key and ("sandai" in text.lower() or message.reply_to_message):
        await message.reply_text(FAQ[faq_key], reply_markup=docs_keyboard(group_settings.website_url))
        return

    if AI_ASSISTANT and should_call_ai(update, context, text):
        await context.bot.send_chat_action(chat.id, "typing")
        ai_text, ai_error = await AI_ASSISTANT.reply(history)
        if ai_text:
            STORE.append_thread_message(chat.id, "assistant", ai_text)
            await message.reply_text(ai_text, reply_markup=docs_keyboard(group_settings.website_url))
            return
        error_note = f"\n\nAdmin note: OpenAI error = {ai_error or 'unknown'}" if is_global_admin(user.id) else ""
        await message.reply_text("សូមទោស ខ្ញុំមិនអាចភ្ជាប់ AI API បានឥឡូវនេះទេ។" + error_note)
        return

    if looks_helpful(text):
        STORE.track_topic(chat.id, text)
        STORE.register_helpful_message(message.message_id, user.id)
        await message.reply_text("អរគុណសម្រាប់ការចែករំលែក។ សមាជិកអាច upvote បានតាមប៊ូតុងខាងក្រោម។", reply_markup=upvote_keyboard(message.message_id))
    else:
        STORE.track_topic(chat.id, text)


async def delete_and_warn(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.effective_message
    user = update.effective_user
    chat = update.effective_chat
    if not message or not user or not chat:
        return

    try:
        await message.delete()
    except Exception as exc:
        LOGGER.warning("Could not delete message: %s", exc)

    STORE.increment_blocked_spam(chat.id)
    count = STORE.add_warning(chat.id, user.id)
    await context.bot.send_message(
        chat.id,
        f"{html.escape(user.full_name)} សូមកុំផ្ញើ link មិនផ្លូវការ scam ឬ spam ក្នុងក្រុម។\nការព្រមាន: {count}/{SETTINGS.warning_limit}",
        parse_mode=ParseMode.HTML,
        reply_markup=appeal_keyboard(),
    )

    if count < SETTINGS.warning_limit:
        return
    if SETTINGS.warning_action == "ban":
        await chat.ban_member(user.id)
        await context.bot.send_message(chat.id, "គណនីនេះត្រូវបាន ban ព្រោះមានការព្រមានច្រើនដង។")
        return

    until = dt.datetime.now(dt.timezone.utc) + dt.timedelta(minutes=SETTINGS.mute_minutes)
    await chat.restrict_member(user.id, permissions=ChatPermissions(can_send_messages=False), until_date=until)
    await context.bot.send_message(chat.id, f"គណនីនេះត្រូវបាន mute បណ្តោះអាសន្ន {SETTINGS.mute_minutes} នាទី។")


async def handle_join_request(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    request = update.chat_join_request
    if not request:
        return

    settings = STORE.get_group_settings(request.chat.id)
    if not settings.gatekeeper_enabled:
        await request.approve()
        return

    text = (
        "<b>SandAI Verification</b>\n\n"
        f"សូមបញ្ជាក់មុនចូលក្រុម <b>{html.escape(request.chat.title or str(request.chat.id))}</b>។\n"
        "សំណួរផ្ទៀងផ្ទាត់: 2 + 2 = ?"
    )
    try:
        await context.bot.send_message(
            request.from_user.id,
            text,
            parse_mode=ParseMode.HTML,
            reply_markup=join_verify_keyboard(request.from_user.id, request.chat.id),
        )
    except Exception as exc:
        LOGGER.warning("Could not DM join verification: %s", exc)


async def join_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    user = update.effective_user
    if not query or not query.data or not user:
        return
    await query.answer()
    parts = query.data.split(":")
    if len(parts) != 4 or parts[0] != "join":
        return

    action = parts[1]
    chat_id = int(parts[2])
    user_id = int(parts[3])
    if user.id != user_id:
        await query.edit_message_text("សូមទោស verification នេះមិនមែនសម្រាប់គណនីអ្នកទេ។")
        return

    if action == "approve":
        await context.bot.approve_chat_join_request(chat_id, user_id)
        await query.edit_message_text("បានផ្ទៀងផ្ទាត់រួច។ សូមស្វាគមន៍ចូលក្រុម។")
    else:
        await context.bot.decline_chat_join_request(chat_id, user_id)
        await query.edit_message_text("បានបដិសេធសំណើចូលក្រុម។")


async def appeal_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if not query:
        return
    await query.answer()
    await query.edit_message_text("បានទទួលការប្តឹងតវ៉ា។ Admin នឹងពិនិត្យបន្ថែម ប្រសិនបើ link នោះពាក់ព័ន្ធនឹងក្រុម។")


async def upvote(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if not query or not query.data or not query.from_user:
        return
    await query.answer()
    _, message_id = query.data.split(":", 1)
    ok, _ = STORE.add_upvote(int(message_id), query.from_user.id)
    await query.edit_message_text("បាន upvote រួច។" if ok else "មិនអាច upvote សារនេះបានទេ ឬអ្នកបាន upvote រួចហើយ។")


async def send_daily_summary(context: ContextTypes.DEFAULT_TYPE, chat_id: int) -> None:
    topics = STORE.clear_topics(chat_id)
    if not topics:
        text = "សង្ខេបប្រចាំថ្ងៃ: ថ្ងៃនេះមិនទាន់មានប្រធានបទសំខាន់ៗគ្រប់គ្រាន់ទេ។"
    else:
        text = "សេចក្តីសង្ខេបបច្ចេកវិទ្យាប្រចាំថ្ងៃ:\n" + "\n".join(f"- {html.escape(topic)}" for topic in topics[-3:])
    await context.bot.send_message(chat_id, text, parse_mode=ParseMode.HTML)


async def scheduled_summary(context: ContextTypes.DEFAULT_TYPE) -> None:
    for chat_id in list(STORE.state.daily_topics.keys()):
        await send_daily_summary(context, int(chat_id))


def main() -> None:
    global SETTINGS, AI_ASSISTANT, STORE
    SETTINGS = load_settings()
    STORE = JsonStore(Path(SETTINGS.state_file))
    start_health_server()

    if SETTINGS.openai_api_key:
        AI_ASSISTANT = SandAIAssistant(SETTINGS.openai_api_key, SETTINGS.openai_model, SETTINGS.openai_max_output_tokens)
    else:
        LOGGER.warning("OPENAI_API_KEY is not set; AI replies are disabled")

    app = Application.builder().token(SETTINGS.bot_token).build()
    app.add_handler(MessageHandler(filters.StatusUpdate.NEW_CHAT_MEMBERS, welcome_new_members))
    app.add_handler(CallbackQueryHandler(dm_callback, pattern=r"^dm:"))
    app.add_handler(CallbackQueryHandler(join_callback, pattern=r"^join:(approve|deny):-?\d+:\d+$"))
    app.add_handler(CallbackQueryHandler(appeal_callback, pattern=r"^appeal:spam$"))
    app.add_handler(CallbackQueryHandler(upvote, pattern=r"^upvote:\d+$"))
    app.add_handler(ChatJoinRequestHandler(handle_join_request))
    app.add_handler(MessageHandler(filters.TEXT, handle_message))

    run_at = dt.time(hour=SETTINGS.daily_summary_hour, tzinfo=SETTINGS.timezone)
    app.job_queue.run_daily(scheduled_summary, run_at)

    LOGGER.info("SandAI bot is running")
    try:
        asyncio.get_event_loop()
    except RuntimeError:
        asyncio.set_event_loop(asyncio.new_event_loop())
    app.run_polling(allowed_updates=Update.ALL_TYPES)
