from agent.config import ROOT, load_config


def test_paths_are_absolute_and_env_overrides(monkeypatch):
    monkeypatch.setenv("OLLAMA_URL", "http://host.docker.internal:11434/")
    monkeypatch.setenv("TTS_PORT", "12345")
    monkeypatch.setenv("ALLOWED_HOSTS", "may.vi-du.ts.net")
    cfg = load_config()
    assert cfg.server.allowed_hosts == ("localhost", "127.0.0.1", "may.vi-du.ts.net")
    assert cfg.vad.model == ROOT / "models/silero_vad.onnx"
    assert cfg.llm.url == "http://host.docker.internal:11434"
    assert cfg.tts.port == 12345
    assert cfg.llm.modes[cfg.llm.default_mode] == "qwen3:1.7b"
