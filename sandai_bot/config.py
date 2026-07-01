from __future__ import annotations

import os
from dataclasses import dataclass
from zoneinfo import ZoneInfo

from dotenv import load_dotenv


def _csv_ints(value: str) -> set[int]:
    items = [item.strip() for item in value.split(",") if item.strip()]
    return {int(item) for item in items}


@dataclass(frozen=True)
class Settings:
    bot_token: str
    admin_ids: set[int]
    state_file: str
    openai_api_key: str
    openai_model: str
    openai_max_output_tokens: int
    official_domain: str
    official_website: str
    project_info_url: str
    rules_url: str
    docs_url: str
    bot_invite_url: str
    warning_action: str
    warning_limit: int
    mute_minutes: int
    daily_summary_hour: int
    timezone: ZoneInfo


def load_settings() -> Settings:
    load_dotenv()
    bot_token = os.getenv("BOT_TOKEN", "").strip()
    if not bot_token:
        raise RuntimeError("BOT_TOKEN is required")
    warning_action = os.getenv("WARNING_ACTION", "mute").lower().strip()
    if warning_action not in {"mute", "ban"}:
        raise RuntimeError("WARNING_ACTION must be mute or ban")

    return Settings(
        bot_token=bot_token,
        admin_ids=_csv_ints(os.getenv("ADMIN_IDS", "")),
        state_file=os.getenv("STATE_FILE", "data/sandai_state.json").strip(),
        openai_api_key=os.getenv("OPENAI_API_KEY", "").strip(),
        openai_model=os.getenv("OPENAI_MODEL", "gpt-4.1-mini").strip(),
        openai_max_output_tokens=int(os.getenv("OPENAI_MAX_OUTPUT_TOKENS", "180")),
        official_domain=os.getenv("OFFICIAL_DOMAIN", "yourdomain.com").lower().strip(),
        official_website=os.getenv("OFFICIAL_WEBSITE", "https://yourdomain.com").strip(),
        project_info_url=os.getenv("PROJECT_INFO_URL", "https://yourdomain.com/sandai").strip(),
        rules_url=os.getenv("RULES_URL", "https://yourdomain.com/rules").strip(),
        docs_url=os.getenv("DOCS_URL", "https://yourdomain.com/docs").strip(),
        bot_invite_url=os.getenv("BOT_INVITE_URL", "https://t.me/your_bot?startgroup=true").strip(),
        warning_action=warning_action,
        warning_limit=int(os.getenv("WARNING_LIMIT", "3")),
        mute_minutes=int(os.getenv("MUTE_MINUTES", "60")),
        daily_summary_hour=int(os.getenv("DAILY_SUMMARY_HOUR", "21")),
        timezone=ZoneInfo(os.getenv("TIMEZONE", "Asia/Phnom_Penh")),
    )
