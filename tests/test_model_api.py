import json

import httpx
import pytest

from cue_sheet.adapters.model_api import OpenAICompatibleClient
from cue_sheet.ports.model_client import ModelError


class FakeResponse:
    def __init__(self, payload=None, status=200, text=""):
        self.payload = payload
        self.status_code = status
        self.text = text

    def raise_for_status(self):
        if self.status_code >= 400:
            request = httpx.Request("POST", "https://example.com/chat/completions")
            response = httpx.Response(self.status_code, request=request)
            raise httpx.HTTPStatusError("bad", request=request, response=response)

    def json(self):
        if isinstance(self.payload, Exception):
            raise self.payload
        return self.payload


def _client():
    return OpenAICompatibleClient("https://example.com/v1/", "fake-model", "sk-test",
                                  prompt_path=None)


def test_propose_fields_parses_openai_json(monkeypatch):
    payload = {"choices": [{"message": {"content": '{"cues": [{"cue_no": "Q01"}]}'}}]}
    monkeypatch.setattr(httpx, "post", lambda *args, **kwargs: FakeResponse(payload))
    result = _client().propose_fields("Q01 | 第一幕")
    assert result["cues"][0]["cue_no"] == "Q01"


def test_propose_fields_strips_json_fence(monkeypatch):
    content = "```json\n{\"cues\": []}\n```"
    payload = {"choices": [{"message": {"content": content}}]}
    monkeypatch.setattr(httpx, "post", lambda *args, **kwargs: FakeResponse(payload))
    assert _client().propose_fields("原文") == {"cues": []}


def test_timeout_and_auth_errors_are_explained(monkeypatch):
    def timeout(*args, **kwargs):
        raise httpx.TimeoutException("slow")

    monkeypatch.setattr(httpx, "post", timeout)
    with pytest.raises(ModelError, match="超过"):
        _client().propose_fields("原文")

    monkeypatch.setattr(httpx, "post", lambda *args, **kwargs: FakeResponse({}, status=401))
    with pytest.raises(ModelError, match="Key 无效"):
        _client().propose_fields("原文")


def test_protocol_and_json_errors_are_explained(monkeypatch):
    monkeypatch.setattr(httpx, "post", lambda *args, **kwargs: FakeResponse({"nope": 1}))
    with pytest.raises(ModelError, match="OpenAI 兼容格式"):
        _client().propose_fields("原文")

    payload = {"choices": [{"message": {"content": "not json"}}]}
    monkeypatch.setattr(httpx, "post", lambda *args, **kwargs: FakeResponse(payload))
    with pytest.raises(ModelError, match="合法 JSON"):
        _client().propose_fields("原文")


def test_missing_prompt_is_explained(tmp_path):
    client = OpenAICompatibleClient("https://example.com/v1", "fake", "key", tmp_path / "missing.md")
    with pytest.raises(ModelError, match="提示词"):
        client.propose_fields("原文")


def test_test_connection_returns_without_body(monkeypatch):
    called = {}

    def post(url, **kwargs):
        called["url"] = url
        called["json"] = kwargs["json"]
        return FakeResponse({"choices": [{"message": {"content": "ok"}}]})

    monkeypatch.setattr(httpx, "post", post)
    _client().test_connection()
    assert called["url"] == "https://example.com/v1/chat/completions"
    assert called["json"]["model"] == "fake-model"
    assert json.dumps(called["json"], ensure_ascii=False)
