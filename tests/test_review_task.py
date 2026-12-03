"""复核任务：检查点重放、取消、幂等、并发与预算。"""

from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor

from test_review import FakeReviewModel, _dirty_view

from cue_sheet.app import review as review_mod
from cue_sheet.app import review_task
from cue_sheet.ports.model_client import ModelError

CONFIG = {"base_url": "https://api.example.com/v1", "model": "fake-model", "api_key": "sk-test"}


class FlakyModel(FakeReviewModel):
    def __init__(self, fail_times: int = 1) -> None:
        self.fail_times = fail_times
        self.plan_calls = 0

    def plan_trace(self, context, history):
        self.plan_calls += 1
        if self.plan_calls <= self.fail_times:
            raise ModelError("timeout", "模型请求超时")
        return super().plan_trace(context, history)


class CountingModel(FakeReviewModel):
    def __init__(self) -> None:
        self.calls = 0

    def plan_trace(self, context, history):
        self.calls += 1
        return super().plan_trace(context, history)

    def judge_trace(self, context, history):
        self.calls += 1
        return super().judge_trace(context, history)

    def explain_trace(self, context, history, judgment):
        self.calls += 1
        return super().explain_trace(context, history, judgment)

    def generate_memo(self, context, history, judgment, explanation):
        self.calls += 1
        return super().generate_memo(context, history, judgment, explanation)


def _drive(state: dict, view: dict, client) -> dict:
    state = review_task.drive(state, view, client, CONFIG,
                              lambda st, expected: review_task.save_task(st, expected))
    expected = int(state["version"])
    state["version"] = expected + 1
    review_task.save_task(state, expected)
    return state


def _task(key: str) -> dict:
    state = review_task.new_task({"id": "v-test", "created_at": "1"}, CONFIG, key, "1")
    created, _ = review_task.create_task(state)
    return created


def test_failure_resumes_without_replaying_finished_tool(monkeypatch):
    view = _dirty_view()
    executed: list[str] = []
    real = review_mod.execute_tool

    def spy(name, args, context):
        executed.append(name)
        return real(name, args, context)

    monkeypatch.setattr(review_mod, "execute_tool", spy)
    model = FlakyModel(fail_times=1)
    state = _task("resume-key")
    state = _drive(state, view, model)
    assert state["status"] == "paused"
    assert executed == ["version_context"]

    state["status"] = "running"
    state["last_error"] = ""
    state = _drive(state, view, model)
    assert state["status"] == "done"
    assert executed == ["version_context", "issues", "cue_context", "lock_basis"]
    assert model.plan_calls == 5


def test_cancel_stops_before_next_call():
    view = _dirty_view()
    state = _task("cancel-key")
    state = _drive(state, view, FlakyModel(fail_times=1))
    cancelled = review_task.cancel_task(state, int(state["version"]))
    model = CountingModel()
    after = _drive(cancelled, view, model)
    assert after["status"] == "cancelled"
    assert model.calls == 0


def test_idempotency_key_reuses_task():
    first = _task("same-key")
    again, is_new = review_task.create_task(
        review_task.new_task({"id": "v-test", "created_at": "1"}, CONFIG, "same-key", "1")
    )
    assert is_new is False
    assert again["task_id"] == first["task_id"]


def test_concurrent_checkpoint_single_writer():
    view = _dirty_view()
    state = _task("concurrent-key")
    state = review_task.drive(state, view, FlakyModel(fail_times=1), CONFIG,
                              lambda st, expected: review_task.save_task(st, expected))
    expected = int(state["version"])

    def write(mark: str):
        copy = json.loads(json.dumps(state))
        copy["last_error"] = mark
        copy["version"] = expected + 1
        try:
            review_task.save_task(copy, expected)
            return "ok"
        except review_task.TaskConflict:
            return "conflict"

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(write, ["a", "b"])) == ["conflict", "ok"]


def test_budget_stops_before_model_call():
    view = _dirty_view()
    state = _task("budget-key")
    state["model_calls"] = review_task.MAX_MODEL_CALLS
    model = CountingModel()
    state = _drive(state, view, model)
    assert state["status"] == "paused"
    assert model.calls == 0


def test_tool_trace_capped_at_five_steps():
    view = _dirty_view()
    state = _drive(_task("cap-key"), view, FakeReviewModel())
    assert state["status"] == "done"
    assert len(state["result"]["tool_trace"]) <= 5
    assert max(step["step"] for step in state["result"]["tool_trace"]) == 5
