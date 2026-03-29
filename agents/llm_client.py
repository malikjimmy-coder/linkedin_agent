"""
agents/llm_client.py — Unified LLM wrapper.

Supports:
  - ollama  (FREE, local — recommended, no API key needed)
  - anthropic (paid, ~$0.01/job)
  - openai    (paid, ~$0.01/job)

Set LLM_PROVIDER in .env. Default is ollama.

To install Ollama (free, one-time):
  1. Download from https://ollama.com
  2. Run: ollama pull llama3.2
  3. Keep Ollama running in background (it auto-starts)
"""

import os
import json
import urllib.request
import urllib.error
import logging

logger = logging.getLogger(__name__)

LLM_PROVIDER = os.getenv("LLM_PROVIDER", "ollama").lower()
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3.2")
OLLAMA_HOST = os.getenv("OLLAMA_HOST", "http://localhost:11434")


def call_llm(prompt: str, system: str = "") -> str:
    """
    Call the configured LLM. Returns response text as string.
    """
    if LLM_PROVIDER == "ollama":
        return _call_ollama(prompt, system)
    elif LLM_PROVIDER == "anthropic":
        return _call_anthropic(prompt, system)
    elif LLM_PROVIDER == "openai":
        return _call_openai(prompt, system)
    else:
        raise ValueError(f"Unknown LLM_PROVIDER: {LLM_PROVIDER}. Use: ollama, anthropic, openai")


def _call_ollama(prompt: str, system: str) -> str:
    """
    Call local Ollama — 100% free, runs on your Mac.
    Ollama must be running: download from https://ollama.com
    Then run once: ollama pull llama3.2
    """
    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})

    payload = json.dumps({
        "model": OLLAMA_MODEL,
        "messages": messages,
        "stream": False,
        "options": {
            "temperature": 0.3,
            "num_predict": 1500
        }
    }).encode("utf-8")

    req = urllib.request.Request(
        f"{OLLAMA_HOST}/api/chat",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST"
    )

    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return data["message"]["content"]
    except urllib.error.URLError as e:
        raise RuntimeError(
            f"Ollama connection failed: {e}\n"
            f"Make sure Ollama is running: download from https://ollama.com\n"
            f"Then run: ollama pull {OLLAMA_MODEL}"
        )


def _call_anthropic(prompt: str, system: str) -> str:
    try:
        import anthropic
    except ImportError:
        raise ImportError("Run: pip install anthropic")

    client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))
    model = os.getenv("LLM_MODEL", "claude-haiku-4-5-20251001")  # cheapest model

    kwargs = {
        "model": model,
        "max_tokens": 1500,
        "messages": [{"role": "user", "content": prompt}]
    }
    if system:
        kwargs["system"] = system

    response = client.messages.create(**kwargs)
    return response.content[0].text


def _call_openai(prompt: str, system: str) -> str:
    try:
        from openai import OpenAI
    except ImportError:
        raise ImportError("Run: pip install openai")

    client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
    model = os.getenv("LLM_MODEL", "gpt-4o-mini")  # cheapest model

    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})

    response = client.chat.completions.create(
        model=model,
        messages=messages,
        max_tokens=1500
    )
    return response.choices[0].message.content