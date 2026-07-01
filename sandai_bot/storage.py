from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

DEFAULT_RULES = (
    "ច្បាប់ក្រុម Sand AI Builder Project:\n"
    "1. កុំ spam ឬផ្សព្វផ្សាយមិនពាក់ព័ន្ធ។\n"
    "2. កុំផ្ញើ link មិនផ្លូវការ scam ឬ phishing។\n"
    "3. គោរពសមាជិកគ្រប់រូប។\n"
    "4. រក្សាការពិភាក្សាឱ្យពាក់ព័ន្ធនឹង AI, web tech និងការបង្កើត project។"
)

DEFAULT_WELCOME = (
    "សូមស្វាគមន៍ {name} មកកាន់ Sand AI Builder Project។\n\n"
    "គោលបំណងក្រុមនេះគឺជួយអ្នកអភិវឌ្ឍន៍ខ្មែរ រៀន បង្កើត និងចែករំលែកគម្រោង AI/Web Tech។"
)


@dataclass
class ManagedGroup:
    group_id: int
    title: str


@dataclass
class GroupSettings:
    rules: str = DEFAULT_RULES
    welcome_message: str = DEFAULT_WELCOME
    website_url: str = "https://yourdomain.com"
    rules_url: str = "https://yourdomain.com/rules"
    info_url: str = "https://yourdomain.com/sandai"
    gatekeeper_enabled: bool = False

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "GroupSettings":
        return cls(
            rules=data.get("rules") or DEFAULT_RULES,
            welcome_message=data.get("welcome_message") or DEFAULT_WELCOME,
            website_url=data.get("website_url") or "https://yourdomain.com",
            rules_url=data.get("rules_url") or data.get("website_url") or "https://yourdomain.com/rules",
            info_url=data.get("info_url") or "https://yourdomain.com/sandai",
            gatekeeper_enabled=bool(data.get("gatekeeper_enabled", False)),
        )

    def to_dict(self) -> dict[str, str]:
        return {
            "rules": self.rules,
            "welcome_message": self.welcome_message,
            "website_url": self.website_url,
            "rules_url": self.rules_url,
            "info_url": self.info_url,
            "gatekeeper_enabled": self.gatekeeper_enabled,
        }


@dataclass
class BotState:
    group_settings: dict[str, dict[str, str]] = field(default_factory=dict)
    managed_groups: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    warnings: dict[str, int] = field(default_factory=dict)
    reputation: dict[str, int] = field(default_factory=dict)
    helpful_messages: dict[str, int] = field(default_factory=dict)
    daily_topics: dict[str, list[str]] = field(default_factory=dict)
    upvotes: dict[str, list[int]] = field(default_factory=dict)
    thread_history: dict[str, list[dict[str, str]]] = field(default_factory=dict)
    blocked_spam: dict[str, int] = field(default_factory=dict)


class JsonStore:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.state = self._load()

    def _load(self) -> BotState:
        if not self.path.exists():
            return BotState()
        data = json.loads(self.path.read_text(encoding="utf-8"))
        return BotState(
            group_settings=data.get("group_settings", {}),
            managed_groups=data.get("managed_groups", {}),
            warnings=data.get("warnings", {}),
            reputation=data.get("reputation", {}),
            helpful_messages=data.get("helpful_messages", {}),
            daily_topics=data.get("daily_topics", {}),
            upvotes=data.get("upvotes", {}),
            thread_history=data.get("thread_history", {}),
            blocked_spam=data.get("blocked_spam", {}),
        )

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        data: dict[str, Any] = {
            "group_settings": self.state.group_settings,
            "managed_groups": self.state.managed_groups,
            "warnings": self.state.warnings,
            "reputation": self.state.reputation,
            "helpful_messages": self.state.helpful_messages,
            "daily_topics": self.state.daily_topics,
            "upvotes": self.state.upvotes,
            "thread_history": self.state.thread_history,
            "blocked_spam": self.state.blocked_spam,
        }
        self.path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    def get_user_managed_groups(self, user_id: int) -> list[ManagedGroup]:
        rows = self.state.managed_groups.get(str(user_id), [])
        return [ManagedGroup(group_id=int(row["group_id"]), title=str(row["title"])) for row in rows]

    def remember_group_admin(self, user_id: int, group_id: int, title: str) -> None:
        key = str(user_id)
        rows = self.state.managed_groups.setdefault(key, [])
        for row in rows:
            if int(row["group_id"]) == group_id:
                row["title"] = title
                self.save()
                return
        rows.append({"group_id": group_id, "title": title})
        self.save()

    def user_manages_group(self, user_id: int, group_id: int) -> bool:
        return any(group.group_id == group_id for group in self.get_user_managed_groups(user_id))

    def get_group_settings(self, group_id: int) -> GroupSettings:
        return GroupSettings.from_dict(self.state.group_settings.get(str(group_id), {}))

    def set_group_settings(self, group_id: int, settings: GroupSettings) -> None:
        self.state.group_settings[str(group_id)] = settings.to_dict()
        self.save()

    def update_group_rules(self, group_id: int, new_rules: str) -> GroupSettings:
        settings = self.get_group_settings(group_id)
        settings.rules = new_rules.strip()
        self.set_group_settings(group_id, settings)
        return settings

    def update_welcome_message(self, group_id: int, new_welcome_msg: str) -> GroupSettings:
        settings = self.get_group_settings(group_id)
        settings.welcome_message = new_welcome_msg.strip()
        self.set_group_settings(group_id, settings)
        return settings

    def update_group_url(self, group_id: int, new_url: str) -> GroupSettings:
        settings = self.get_group_settings(group_id)
        settings.website_url = new_url.strip()
        settings.rules_url = new_url.strip()
        self.set_group_settings(group_id, settings)
        return settings

    def update_group_config(self, group_id: int, field_name: str, data: str) -> GroupSettings:
        if field_name == "welcome":
            return self.update_welcome_message(group_id, data)
        if field_name == "rules":
            return self.update_group_rules(group_id, data)
        if field_name == "url":
            return self.update_group_url(group_id, data)
        if field_name == "gatekeeper":
            settings = self.get_group_settings(group_id)
            settings.gatekeeper_enabled = data.lower().strip() in {"1", "true", "on", "yes", "enabled"}
            self.set_group_settings(group_id, settings)
            return settings
        raise ValueError(f"Unknown config field: {field_name}")

    def add_warning(self, chat_id: int, user_id: int) -> int:
        key = f"{chat_id}:{user_id}"
        self.state.warnings[key] = self.state.warnings.get(key, 0) + 1
        self.save()
        return self.state.warnings[key]

    def increment_blocked_spam(self, chat_id: int) -> int:
        key = str(chat_id)
        self.state.blocked_spam[key] = self.state.blocked_spam.get(key, 0) + 1
        self.save()
        return self.state.blocked_spam[key]

    def track_topic(self, chat_id: int, text: str) -> None:
        key = str(chat_id)
        topics = self.state.daily_topics.setdefault(key, [])
        clean = " ".join(text.split())
        if clean and clean not in topics:
            topics.append(clean[:180])
            del topics[:-30]
            self.save()

    def get_group_analytics(self, group_id: int) -> dict[str, Any]:
        key = str(group_id)
        topics = self.state.daily_topics.get(key, [])
        return {
            "tracked_topics": len(topics),
            "recent_topics": topics[-5:],
            "blocked_spam": self.state.blocked_spam.get(key, 0),
        }

    def clear_topics(self, chat_id: int) -> list[str]:
        key = str(chat_id)
        topics = self.state.daily_topics.get(key, [])
        self.state.daily_topics[key] = []
        self.save()
        return topics

    def register_helpful_message(self, message_id: int, user_id: int) -> None:
        self.state.helpful_messages[str(message_id)] = user_id
        self.save()

    def add_upvote(self, message_id: int, voter_id: int) -> tuple[bool, int | None]:
        message_key = str(message_id)
        target_user = self.state.helpful_messages.get(message_key)
        if target_user is None or target_user == voter_id:
            return False, target_user

        voters = self.state.upvotes.setdefault(message_key, [])
        if voter_id in voters:
            return False, target_user

        voters.append(voter_id)
        user_key = str(target_user)
        self.state.reputation[user_key] = self.state.reputation.get(user_key, 0) + 1
        self.save()
        return True, target_user

    def top_contributors(self, limit: int = 5) -> list[tuple[int, int]]:
        rows = [(int(user_id), score) for user_id, score in self.state.reputation.items()]
        return sorted(rows, key=lambda item: item[1], reverse=True)[:limit]

    def append_thread_message(self, chat_id: int, role: str, text: str, limit: int = 10) -> list[dict[str, str]]:
        key = str(chat_id)
        messages = self.state.thread_history.setdefault(key, [])
        clean = " ".join(text.split())[:800]
        if clean:
            messages.append({"role": role, "content": clean})
            del messages[:-limit]
            self.save()
        return list(messages)
