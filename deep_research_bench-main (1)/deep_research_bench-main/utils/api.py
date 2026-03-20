import logging
import os
from typing import Any, Dict, Optional

import requests


logging.basicConfig(level=logging.WARNING)
logger = logging.getLogger(__name__)


def _int_from_env(name: str, default: int) -> int:
    raw_value = os.environ.get(name)
    if raw_value is None or raw_value.strip() == "":
        return default

    try:
        return int(raw_value)
    except ValueError:
        logger.warning("Invalid integer value for %s=%r. Falling back to %s.", name, raw_value, default)
        return default


def _extract_message_text(content: Any) -> str:
    if isinstance(content, str):
        return content

    if isinstance(content, list):
        text_parts = []
        for part in content:
            if isinstance(part, dict) and part.get("type") == "text":
                text_parts.append(part.get("text", ""))
            elif isinstance(part, str):
                text_parts.append(part)
        return "".join(text_parts)

    return ""


def _format_error_response(response: requests.Response) -> str:
    try:
        payload = response.json()
    except ValueError:
        return response.text[:500]

    if isinstance(payload, dict):
        error = payload.get("error")
        if isinstance(error, dict):
            message = error.get("message") or error.get("metadata") or error
            return str(message)
        if error:
            return str(error)

    return str(payload)[:500]


OPENROUTER_BASE_URL = os.environ.get("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1").rstrip("/")
OPENROUTER_TIMEOUT_SECONDS = _int_from_env("OPENROUTER_TIMEOUT_SECONDS", 600)
OPENROUTER_REASONING_MAX_TOKENS = _int_from_env("OPENROUTER_REASONING_MAX_TOKENS", 16000)
OPENROUTER_HTTP_REFERER = os.environ.get("OPENROUTER_HTTP_REFERER", "")
OPENROUTER_X_TITLE = os.environ.get("OPENROUTER_X_TITLE", "DeepResearch Bench")

READ_API_KEY = os.environ.get("JINA_API_KEY", "")
FACT_MODEL = (
    os.environ.get("FACT_OPENROUTER_MODEL")
    or os.environ.get("FACT_MODEL")
    or os.environ.get("FACT_GEMINI_MODEL")
    or "google/gemini-2.5-flash"
)
MODEL = (
    os.environ.get("RACE_OPENROUTER_MODEL")
    or os.environ.get("RACE_MODEL")
    or os.environ.get("RACE_GEMINI_MODEL")
    or "google/gemini-2.5-pro"
)


class AIClient:
    def __init__(self, api_key: Optional[str] = None, model: str = MODEL):
        self.api_key = api_key or os.environ.get("OPENROUTER_API_KEY")
        if not self.api_key:
            raise ValueError(
                "OpenRouter API key not provided! Please set OPENROUTER_API_KEY environment variable."
            )

        self.base_url = OPENROUTER_BASE_URL
        self.timeout = OPENROUTER_TIMEOUT_SECONDS
        self.reasoning_max_tokens = OPENROUTER_REASONING_MAX_TOKENS
        self.http_referer = OPENROUTER_HTTP_REFERER
        self.x_title = OPENROUTER_X_TITLE
        self.model = model

    def _build_headers(self) -> Dict[str, str]:
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

        if self.http_referer:
            headers["HTTP-Referer"] = self.http_referer
        if self.x_title:
            headers["X-Title"] = self.x_title

        return headers

    def _build_payload(self, user_prompt: str, system_prompt: str, model_to_use: str) -> Dict[str, Any]:
        messages = []

        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})

        messages.append({"role": "user", "content": user_prompt})

        payload: Dict[str, Any] = {
            "model": model_to_use,
            "messages": messages,
        }

        if self.reasoning_max_tokens > 0:
            payload["reasoning"] = {
                "max_tokens": self.reasoning_max_tokens,
                "exclude": True,
            }

        return payload

    def generate(self, user_prompt: str, system_prompt: str = "", model: Optional[str] = None) -> str:
        model_to_use = model or self.model
        payload = self._build_payload(user_prompt, system_prompt, model_to_use)

        try:
            response = requests.post(
                f"{self.base_url}/chat/completions",
                headers=self._build_headers(),
                json=payload,
                timeout=self.timeout,
            )
        except requests.RequestException as exc:
            raise Exception(f"Failed to call OpenRouter: {exc}") from exc

        if response.status_code >= 400:
            raise Exception(
                f"OpenRouter request failed ({response.status_code}): {_format_error_response(response)}"
            )

        try:
            response_data = response.json()
        except ValueError as exc:
            raise Exception("OpenRouter returned a non-JSON response.") from exc

        try:
            choice = response_data["choices"][0]
        except (KeyError, IndexError, TypeError) as exc:
            raise Exception(f"Unexpected OpenRouter response format: {response_data}") from exc

        message = choice.get("message", {})
        text = _extract_message_text(message.get("content"))
        if not text:
            text = choice.get("text", "")

        if not text:
            raise Exception(f"OpenRouter returned empty content: {response_data}")

        return text


class WebScrapingJinaTool:
    def __init__(self, api_key: str = None):
        self.api_key = api_key or os.environ.get("JINA_API_KEY")
        if not self.api_key:
            raise ValueError("Jina API key not provided! Please set JINA_API_KEY environment variable.")

    def __call__(self, url: str) -> Dict[str, Any]:
        try:
            jina_url = f"https://r.jina.ai/{url}"
            headers = {
                "Accept": "application/json",
                "Authorization": self.api_key,
                "X-Timeout": "60000",
                "X-With-Generated-Alt": "true",
            }
            response = requests.get(jina_url, headers=headers)

            if response.status_code != 200:
                raise Exception(f"Jina AI Reader Failed for {url}: {response.status_code}")

            response_dict = response.json()

            return {
                "url": response_dict["data"]["url"],
                "title": response_dict["data"]["title"],
                "description": response_dict["data"]["description"],
                "content": response_dict["data"]["content"],
                "publish_time": response_dict["data"].get("publishedTime", "unknown"),
            }

        except Exception as exc:
            logger.error(str(exc))
            return {
                "url": url,
                "content": "",
                "error": str(exc),
            }


jina_tool: Optional[WebScrapingJinaTool] = None


def scrape_url(url: str) -> Dict[str, Any]:
    global jina_tool
    if jina_tool is None:
        jina_tool = WebScrapingJinaTool()
    return jina_tool(url)


def call_model(user_prompt: str) -> str:
    client = AIClient(model=FACT_MODEL)
    return client.generate(user_prompt)


if __name__ == "__main__":
    url = ""
    result = scrape_url(url)
    print(result)
