from telegram import InlineKeyboardButton, InlineKeyboardMarkup


def welcome_keyboard(rules_url: str, website_url: str, info_url: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("ច្បាប់ក្រុមលម្អិត", url=rules_url),
                InlineKeyboardButton("គេហទំព័រផ្លូវការ", url=website_url),
            ],
            [InlineKeyboardButton("ស្វែងយល់ពី SandAI", url=info_url)],
        ]
    )


def docs_keyboard(docs_url: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([[InlineKeyboardButton("មើលឯកសារ", url=docs_url)]])


def post_keyboard(url: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([[InlineKeyboardButton("អានអត្ថបទពេញ / មើលគម្រោង", url=url)]])


def upvote_keyboard(message_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([[InlineKeyboardButton("អរគុណ / Upvote", callback_data=f"upvote:{message_id}")]])


def appeal_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([[InlineKeyboardButton("ប្តឹងតវ៉ា", callback_data="appeal:spam")]])


def add_bot_keyboard(invite_url: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([[InlineKeyboardButton("➕ បន្ថែម SandAI ចូលក្រុមរបស់អ្នក", url=invite_url)]])


def managed_groups_keyboard(groups: list[tuple[int, str]]) -> InlineKeyboardMarkup:
    rows = [[InlineKeyboardButton(title[:40], callback_data=f"dm:group:{group_id}")] for group_id, title in groups]
    return InlineKeyboardMarkup(rows)


def group_dashboard_keyboard(group_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("⚙️ រៀបចំការកំណត់ស្នូល", callback_data=f"dm:core:{group_id}")],
            [InlineKeyboardButton("មើលស្ថិតិក្រុម", callback_data=f"dm:analytics:{group_id}")],
            [InlineKeyboardButton("ទ្វារយាមសុវត្ថិភាព", callback_data=f"dm:security:{group_id}")],
            [InlineKeyboardButton("⬅️ ត្រឡប់ក្រោយ", callback_data="dm:groups")],
        ]
    )


def settings_menu_keyboard(group_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("កែប្រែសារ Welcome", callback_data=f"dm:set:welcome:{group_id}")],
            [InlineKeyboardButton("⚖️ កំណត់ច្បាប់ក្រុម", callback_data=f"dm:set:rules:{group_id}")],
            [InlineKeyboardButton("ដាក់តំណភ្ជាប់ URL", callback_data=f"dm:set:url:{group_id}")],
            [InlineKeyboardButton("⬅️ ត្រឡប់ក្រោយ", callback_data=f"dm:group:{group_id}")],
        ]
    )


def security_keyboard(group_id: int, enabled: bool) -> InlineKeyboardMarkup:
    next_state = "off" if enabled else "on"
    label = "បិទទ្វារយាម" if enabled else "បើកទ្វារយាម"
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton(label, callback_data=f"dm:gate:{next_state}:{group_id}")],
            [InlineKeyboardButton("⬅️ ត្រឡប់ក្រោយ", callback_data=f"dm:group:{group_id}")],
        ]
    )


def back_keyboard(group_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ ត្រឡប់ក្រោយ", callback_data=f"dm:group:{group_id}")]])


def join_verify_keyboard(user_id: int, chat_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("2", callback_data=f"join:deny:{chat_id}:{user_id}"),
                InlineKeyboardButton("4", callback_data=f"join:approve:{chat_id}:{user_id}"),
                InlineKeyboardButton("6", callback_data=f"join:deny:{chat_id}:{user_id}"),
            ]
        ]
    )
