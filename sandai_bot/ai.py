from __future__ import annotations

import logging

from openai import APIConnectionError, APIError, AuthenticationError, AsyncOpenAI, RateLimitError

LOGGER = logging.getLogger("sandai.ai")

SYSTEM_PROMPT = """
អ្នកគឺ SandAI ជា community manager និង backend assistant bot ផ្លូវការ
សម្រាប់ Sand AI Builder Project group។

ច្បាប់ឆ្លើយតប:
- ប្រើភាសាខ្មែរតែប៉ុណ្ណោះ លើកលែងតែពាក្យបច្ចេកទេសខ្លីៗ។
- កុំប្រើ ឬលាយភាសាថៃ។ បើអ្នកប្រើសួរជាភាសាថៃ សូមឆ្លើយជាខ្មែរថា bot គាំទ្រខ្មែរ និងអង់គ្លេសប៉ុណ្ណោះ។
- ឆ្លើយឱ្យខ្លី ច្បាស់ មានប្រយោជន៍ និងផ្តោតលើ AI, web tech, project building, setup, API, deploy។
- សម្រាប់ការជជែកធម្មតា កុំឆ្លើយលើស 150 tokens។
- កុំបង្កើត link មិនផ្លូវការ។ បើត្រូវណែនាំ resource សូមណែនាំឱ្យចុចប៊ូតុង docs/website ដែល bot ផ្តល់។
- កុំបង្ហាញ secret, token, API key ឬ credential។
""".strip()


class SandAIAssistant:
    def __init__(self, api_key: str, model: str, max_output_tokens: int) -> None:
        self.client = AsyncOpenAI(api_key=api_key)
        self.model = model
        self.max_output_tokens = max_output_tokens

    async def reply(self, history: list[dict[str, str]]) -> tuple[str | None, str | None]:
        if not history:
            return None, None

        try:
            response = await self.client.responses.create(
                model=self.model,
                instructions=SYSTEM_PROMPT,
                input=history,
                max_output_tokens=self.max_output_tokens,
            )
        except AuthenticationError as exc:
            LOGGER.warning("OpenAI authentication failed: %s", exc)
            return None, "authentication"
        except RateLimitError as exc:
            LOGGER.warning("OpenAI rate limit or quota failed: %s", exc)
            return None, "rate_limit"
        except APIConnectionError as exc:
            LOGGER.warning("OpenAI connection failed: %s", exc)
            return None, "connection"
        except APIError as exc:
            LOGGER.warning("OpenAI API failed: %s", exc)
            return None, "api"
        except Exception as exc:
            LOGGER.warning("OpenAI reply failed: %s", exc)
            return None, "unknown"

        text = getattr(response, "output_text", "") or ""
        text = text.strip()
        return text or None, None
