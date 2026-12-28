"""Đọc config.toml; vài giá trị được ghi đè bằng biến môi trường khi chạy trong container."""

import os
import tomllib
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class ServerConfig:
    allowed_hosts: tuple[str, ...]
    timing_log: Path
    history_turns: int


@dataclass(frozen=True)
class VadConfig:
    model: Path
    threshold: float
    min_silence: float
    early_silence: float
    min_speech: float
    max_speech: float
    pre_roll: float


@dataclass(frozen=True)
class AsrConfig:
    model_dir: Path
    num_threads: int


@dataclass(frozen=True)
class LlmConfig:
    url: str
    num_ctx: int
    num_predict: int
    temperature: float
    keep_alive: str
    default_mode: str
    modes: dict[str, str]


@dataclass(frozen=True)
class RagConfig:
    folder: Path
    model_dir: Path
    cache: Path
    top_k: int
    min_score: float


@dataclass(frozen=True)
class TtsConfig:
    host: str
    port: int
    voice: str


@dataclass(frozen=True)
class Config:
    server: ServerConfig
    vad: VadConfig
    asr: AsrConfig
    llm: LlmConfig
    rag: RagConfig
    tts: TtsConfig


def load_config(path: Path = ROOT / "config.toml") -> Config:
    raw = tomllib.loads(path.read_text(encoding="utf-8"))
    server, vad, asr, llm, rag, tts = (raw[k] for k in ("server", "vad", "asr", "llm", "rag", "tts"))
    extra = [h.strip() for h in os.environ.get("ALLOWED_HOSTS", "").split(",") if h.strip()]
    server["allowed_hosts"] = (*server["allowed_hosts"], *extra)
    server["timing_log"] = ROOT / server["timing_log"]
    vad["model"] = ROOT / vad["model"]
    asr["model_dir"] = ROOT / asr["model_dir"]
    llm["url"] = os.environ.get("OLLAMA_URL", llm["url"]).rstrip("/")
    rag["folder"] = ROOT / os.environ.get("RAG_FOLDER", rag["folder"])
    rag["model_dir"] = ROOT / rag["model_dir"]
    rag["cache"] = ROOT / rag["cache"]
    tts["host"] = os.environ.get("TTS_HOST", tts["host"])
    tts["port"] = int(os.environ.get("TTS_PORT", tts["port"]))
    if llm["default_mode"] not in llm["modes"]:
        raise ValueError(f"default_mode '{llm['default_mode']}' không có trong [llm.modes]")
    return Config(ServerConfig(**server), VadConfig(**vad), AsrConfig(**asr), LlmConfig(**llm), RagConfig(**rag),
                  TtsConfig(**tts))
