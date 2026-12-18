"""Unit tests for the non-visual parts of EdgeMind NPU."""
import json
import re
import sys
import threading
import time
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


# ── settings ────────────────────────────────────────────────────

def test_settings_survive_old_and_broken_files(tmp_path):
    from src.utils.settings import SettingsManager
    sm = SettingsManager()
    sm.settings_file.parent.mkdir(parents=True, exist_ok=True)
    # v1.0 file: has 'theme': 'dark', no OLED / new keys, plus junk
    sm.settings_file.write_text(json.dumps({
        "ui": {"theme": "dark", "language": "en", "font_size": "huge", "unknown": 1},
        "ai": {"temperature": 9.0, "selected_backend": "llamacpp"},
    }), encoding="utf-8")
    s = sm.load()
    assert s.ui.theme == "dark" and s.ui.language == "en"
    assert s.ui.font_size == 14                      # wrong type -> default
    assert s.ai.temperature == 2.0                   # clamped
    assert s.ui.check_updates is True                # new key defaults
    sm.settings_file.write_text("{not json", encoding="utf-8")
    assert sm.load().ui.theme == "system"            # corrupt file -> defaults


def test_oled_theme_is_valid():
    from src.utils.settings import SettingsManager, Theme
    assert "oled" in [t.value for t in Theme]
    sm = SettingsManager()
    sm.settings.ui.theme = "oled"
    sm.save()
    assert sm.load().ui.theme == "oled"
    sm.settings.ui.theme = "neon"
    sm.save()
    assert sm.load().ui.theme == "system"


# ── conversation trimming ───────────────────────────────────────

def test_trim_messages_keeps_system_and_newest():
    from src.ai_engine.base import trim_messages
    msgs = [{"role": "system", "content": "sys"}]
    for i in range(60):
        msgs.append({"role": "user" if i % 2 == 0 else "assistant", "content": f"m{i} " + "word " * 80})
    msgs.append({"role": "user", "content": "LAST QUESTION"})
    out = trim_messages(msgs, 1200)
    assert out[0]["role"] == "system"
    assert out[-1]["content"] == "LAST QUESTION"
    assert len(out) < len(msgs)
    assert out[1]["role"] == "user"


def test_trim_messages_truncates_single_huge_message():
    from src.ai_engine.base import trim_messages
    out = trim_messages([{"role": "user", "content": "x" * 200000}], 1000)
    assert len(out[0]["content"]) < 5000


def test_stop_sequences_do_not_cut_at_literal_user_prefix():
    from src.ai_engine.base import stop_sequences_for
    for template in ("chatml", "gemma", "phi3"):
        assert "User:" not in stop_sequences_for(template)


# ── model registry ──────────────────────────────────────────────

def test_registry_is_consistent():
    from src.config import AVAILABLE_MODELS
    for mid, m in AVAILABLE_MODELS.items():
        assert m["format"] in ("gguf", "openvino"), mid
        assert "/" in m["huggingface_id"], mid
        if m["format"] == "gguf":
            assert m["filename"].endswith(".gguf"), mid
            assert not re.search(r"-0000\d-of-", m["filename"]), f"{mid} is a split file"
    assert any(m["format"] == "openvino" for m in AVAILABLE_MODELS.values())


# ── translations ────────────────────────────────────────────────

def test_every_translation_key_used_in_code_exists_in_both_languages():
    from src.ui.i18n import STRINGS
    used = set()
    for path in (ROOT / "src").rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        used.update(re.findall(r'\btr\(\s*"([a-z_]+\.[a-z0-9_]+)"', text))
        used.update(re.findall(r'tr\(\s*f"([a-z_]+\.[a-z0-9_]*)\{', text))   # prefixes
    missing = [k for k in used if k not in STRINGS and not any(s.startswith(k) for s in STRINGS)]
    assert not missing, f"missing translations: {missing}"
    for key, entry in STRINGS.items():
        assert entry.get("en") and entry.get("fa"), key


def test_format_placeholders_match_between_languages():
    from src.ui.i18n import STRINGS
    for key, entry in STRINGS.items():
        fa = set(re.findall(r"\{(\w+)", entry["fa"]))
        en = set(re.findall(r"\{(\w+)", entry["en"]))
        assert fa == en, key


# ── updater ─────────────────────────────────────────────────────

def test_version_comparison():
    from src.utils.updater import is_newer
    assert is_newer("v1.1.1", "1.1.0")
    assert is_newer("1.10.0", "1.9.9")
    assert is_newer("v2", "1.9")
    assert not is_newer("v1.1.0", "1.1.0")
    assert not is_newer("1.0.9", "1.1.0")
    assert not is_newer("garbage", "1.1.0")


# ── database ────────────────────────────────────────────────────

def test_database_import_validation_and_counts():
    from src.database.db_manager import DatabaseManager
    db = DatabaseManager()
    assert db.import_conversation([1, 2]) is None
    assert db.import_conversation({"conversation": {}, "messages": "x"}) is None
    cid = db.import_conversation({
        "conversation": {"title": "T"},
        "messages": [{"role": "user", "content": "a"}, {"role": "robot", "content": "b"},
                     {"role": "assistant", "content": 5}, {"role": "assistant", "content": "ok"}],
    })
    convs = {c.id: c for c in db.get_all_conversations()}
    assert convs[cid].message_count == 2
    assert [m.role for m in db.get_messages(cid)] == ["user", "assistant"]
    # LIKE wildcards are literal
    db.update_conversation(cid, title="100% sure")
    assert [c.id for c in db.search_conversations("%")] == [cid]
    assert db.search_conversations("zzz") == []
    db.delete_conversation(cid)


# ── markdown ────────────────────────────────────────────────────

def test_segment_splitting_handles_unclosed_fence():
    pytest.importorskip("PySide6")
    from src.ui.widgets.chat_bubble import split_segments
    segs = split_segments("intro\n```python\nprint(1)\n```\nmid\n```js\nlet x")
    assert [s[0] for s in segs] == ["text", "code", "text", "code"]
    assert segs[1][1] == "python" and segs[1][3] is True
    assert segs[3][3] is False                       # still streaming


def test_markdown_html_is_sanitised():
    pytest.importorskip("PySide6")
    pytest.importorskip("markdown")
    from src.ui.widgets.chat_bubble import markdown_to_html
    out = markdown_to_html('<script>alert(1)</script> <img src="http://x/y.png"> [a](javascript:alert(1)) '
                           '[ok](https://example.com) `<b>` **bold**')
    assert "<script" not in out and "<img" not in out
    assert "javascript:" not in out
    assert 'href="https://example.com"' in out
    assert "<strong>bold</strong>" in out


# ── engines (with fake backends) ────────────────────────────────

class _FakeLlama:
    def __init__(self, **kw):
        self.kw = kw
    def tokenize(self, data, add_bos=True, special=False):
        return list(range(max(1, len(data) // 4)))
    def __call__(self, prompt, max_tokens, stream, **kw):
        def gen():
            for i in range(200):
                time.sleep(0.002)
                yield {"choices": [{"text": f"t{i} "}]}
        return gen()
    def close(self):
        pass


@pytest.fixture
def llama_engine(tmp_path, monkeypatch):
    mod = types.ModuleType("llama_cpp")
    mod.Llama = _FakeLlama
    monkeypatch.setitem(sys.modules, "llama_cpp", mod)
    model = tmp_path / "qwen.gguf"
    model.write_bytes(b"x" * 64)
    from src.ai_engine.llama_engine import LlamaCppEngine
    eng = LlamaCppEngine()
    assert eng.load_model(str(model), "qwen2.5-1.5b", context_length=2048)
    return eng


def test_llama_stop_returns_engine_to_ready(llama_engine):
    from src.ai_engine.base import EngineState
    got = []
    gen = llama_engine.generate_stream([{"role": "user", "content": "hi"}])
    for piece in gen:
        got.append(piece)
        if len(got) == 5:
            llama_engine.stop_generation()
    assert 5 <= len(got) < 50
    # Old bug: the engine stayed in GENERATING and looked "not loaded"
    assert llama_engine.get_status().state == EngineState.READY
    assert "".join(llama_engine.generate_stream([{"role": "user", "content": "again"}]))


def test_llama_abandoned_generator_releases_lock(llama_engine):
    gen = llama_engine.generate_stream([{"role": "user", "content": "hi"}])
    next(gen)
    gen.close()
    assert llama_engine.is_ready
    assert "".join(llama_engine.generate_stream([{"role": "user", "content": "x"}]))


def test_llama_errors_are_raised_not_yielded(llama_engine):
    from src.ai_engine.base import EngineError
    huge = [{"role": "user", "content": "word " * 20000}]
    with pytest.raises(EngineError):
        list(llama_engine.generate_stream(huge))
    assert llama_engine.is_ready                      # still usable afterwards


def _install_fake_openvino(monkeypatch, devices, fail_devices=()):
    ov = types.ModuleType("openvino")
    class Core:
        available_devices = devices
    ov.Core = Core
    genai = types.ModuleType("openvino_genai")

    class StreamingStatus:
        RUNNING = "RUNNING"; STOP = "STOP"; CANCEL = "CANCEL"
    class GenerationConfig:
        pass
    class LLMPipeline:
        def __init__(self, path, device, **props):
            if device in fail_devices:
                raise RuntimeError(f"cannot compile on {device}")
            self.device = device
        def generate(self, prompt, config, streamer):
            for i in range(300):
                time.sleep(0.002)
                if streamer(f"w{i} ") == StreamingStatus.STOP:
                    break
            return ""
    genai.StreamingStatus = StreamingStatus
    genai.GenerationConfig = GenerationConfig
    genai.LLMPipeline = LLMPipeline
    monkeypatch.setitem(sys.modules, "openvino", ov)
    monkeypatch.setitem(sys.modules, "openvino_genai", genai)


def test_openvino_device_fallback_streaming_and_stop(tmp_path, monkeypatch):
    _install_fake_openvino(monkeypatch, ["CPU", "GPU", "NPU"], fail_devices=("NPU",))
    model_dir = tmp_path / "ov"
    model_dir.mkdir()
    (model_dir / "openvino_model.xml").write_text("<x/>")
    from src.ai_engine.openvino_engine import OpenVINOEngine
    eng = OpenVINOEngine()
    assert eng.load_model(str(model_dir), "qwen2.5-1.5b-ov", device="NPU")
    assert eng.get_status().device == "GPU"           # NPU failed -> next best

    seen = []
    t0 = time.time()
    for piece in eng.generate_stream([{"role": "user", "content": "hi"}]):
        seen.append(piece)
        if len(seen) == 3:
            eng.stop_generation()
    assert len(seen) < 50                              # really cancelled
    assert time.time() - t0 < 5
    assert eng.is_ready


def test_openvino_streams_incrementally(tmp_path, monkeypatch):
    _install_fake_openvino(monkeypatch, ["CPU"])
    model_dir = tmp_path / "ov"
    model_dir.mkdir()
    (model_dir / "openvino_model.xml").write_text("<x/>")
    from src.ai_engine.openvino_engine import OpenVINOEngine
    eng = OpenVINOEngine()
    assert eng.load_model(str(model_dir), "m", device="AUTO")
    gen = eng.generate_stream([{"role": "user", "content": "hi"}])
    first = next(gen)                                  # arrives before generation ends
    assert first.startswith("w0")
    gen.close()


def test_engine_manager_routes_by_model_format(tmp_path):
    from src.ai_engine.engine_manager import EngineManager
    em = EngineManager()
    gguf = tmp_path / "a.gguf"; gguf.write_bytes(b"1")
    ovdir = tmp_path / "ov"; ovdir.mkdir(); (ovdir / "openvino_model.xml").write_text("<x/>")
    assert em.detect_model_backend(str(gguf)) == "llamacpp"
    assert em.detect_model_backend(str(ovdir)) == "openvino"
    assert em.detect_model_backend(str(tmp_path / "nope.bin")) == "unsupported"


# ── downloader ──────────────────────────────────────────────────

def test_downloader_resumes_and_verifies(tmp_path, monkeypatch):
    import src.model_manager.downloader as dl
    monkeypatch.setattr(dl, "get_models_dir", lambda: tmp_path)
    payload = bytes(range(256)) * 400

    class Resp:
        def __init__(self, start):
            self.status_code = 206 if start else 200
            self._data = payload[start:]
            self.headers = {}
        def __enter__(self): return self
        def __exit__(self, *a): pass
        def raise_for_status(self): pass
        def iter_content(self, chunk_size):
            for i in range(0, len(self._data), 5000):
                yield self._data[i:i + 5000]

    calls = []
    def fake_get(url, headers=None, **kw):
        start = int((headers or {}).get("Range", "bytes=0-").split("=")[1].rstrip("-"))
        calls.append(start)
        return Resp(start)
    monkeypatch.setattr(dl.requests, "get", fake_get)

    d = dl.ModelDownloader()
    dest = tmp_path / "m" / "f.gguf"
    dest.parent.mkdir()
    (dest.parent / "f.gguf.part").write_bytes(payload[:30000])        # earlier partial download
    done = d._download_file("m", "http://x", dest, len(payload), 0, len(payload), time.time())
    assert done == len(payload)
    assert dest.read_bytes() == payload
    assert calls == [30000]                                            # resumed, not restarted
    assert not (dest.parent / "f.gguf.part").exists()

    # size mismatch is detected
    dest2 = tmp_path / "m" / "g.gguf"
    with pytest.raises(RuntimeError):
        d._download_file("m", "http://x", dest2, len(payload) + 10, 0, 1, time.time())
