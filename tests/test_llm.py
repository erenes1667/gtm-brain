

def test_missing_keys_fail_clearly(monkeypatch, tmp_path):
    import pytest
    from gtm_brain.llm import require_keys
    monkeypatch.setenv("GTM_ENV_FILE", str(tmp_path / "none"))
    monkeypatch.delenv("ANTHROPIC_API_KEY_PERSONAL", raising=False)
    monkeypatch.delenv("ANTHROPIC_WORKSPACE_ID_PERSONAL", raising=False)
    with pytest.raises(RuntimeError, match="see .env.example"):
        require_keys()


# ---- OPS-298: Sonnet 5.6 writer. 5.6 rejects thinking between_tools (a 400), so it gets adaptive thinking at effort
# low, with 1,024 tokens of room because thinking counts inside max_tokens. 5.5 stays sendable (the way back).
from types import SimpleNamespace as NS


class Spy:
    def __init__(self):
        self.kw = None
        self.messages = self

    def create(self, **kw):
        self.kw = kw
        return NS(usage=NS(input_tokens=1_000_000, output_tokens=1_000_000),
                  content=[NS(type="thinking", text=None), NS(type="text", text='{"a": 1}')])


def _call(tmp_path, model, max_tokens=400):
    from gtm_brain.llm import LLM
    spy = Spy()
    text = LLM(str(tmp_path / "l.jsonl"), budget=99, client=spy).call("x", model, "s", "u", max_tokens=max_tokens)
    return spy.kw, text


def test_writer_is_sonnet_5_6_with_adaptive_low_and_room(tmp_path):
    from gtm_brain.llm import WRITER
    assert WRITER == "claude-sonnet-5-6"
    kw, text = _call(tmp_path, WRITER)
    assert kw["thinking"] == {"type": "adaptive"} and kw["output_config"] == {"effort": "low"}
    assert kw["max_tokens"] == 1424
    assert text == '{"a": 1}'      # text by block type, the thinking block came first


def test_5_5_and_haiku_are_sent_as_before(tmp_path):
    kw, _ = _call(tmp_path, "claude-sonnet-5-5")
    assert kw["thinking"] == {"type": "between_tools"} and kw["max_tokens"] == 400 and "output_config" not in kw
    kw, _ = _call(tmp_path, "claude-haiku-5-5")
    assert kw["thinking"] == {"type": "disabled"} and kw["max_tokens"] == 400


def test_unknown_model_fails_loudly(tmp_path):
    import pytest
    with pytest.raises(KeyError):
        _call(tmp_path, "claude-sonnet-9")


def test_prices_are_list_price():
    from gtm_brain.llm import cost_usd
    for m in ("claude-sonnet-5-5", "claude-sonnet-5-6"):
        assert cost_usd(m, 1_000_000, 1_000_000) == 12.0      # $2 in + $10 out
    assert cost_usd("claude-opus-5-5", 1_000_000, 1_000_000) == 24.0   # $4 in + $20 out
    assert cost_usd("claude-opus-5-6", 1_000_000, 1_000_000) == 24.0
    assert cost_usd("claude-haiku-5-5", 1_000_000, 1_000_000) == 6.0
