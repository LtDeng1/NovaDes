# -*- coding: utf-8 -*-
"""Large tool results are saved locally; the model gets a summary + reference."""
from __future__ import annotations

import json
from pathlib import Path

from cq_editor.agent.artifacts import ArtifactStore, build_artifact_envelope
from cq_editor.agent.context_tool_digest import compact_tool_content
from cq_editor.agent.contracts import (
    ToolCall,
    ToolContext,
    ToolResult,
    ToolRisk,
    ToolSpec,
)
from cq_editor.agent.retry import RepeatGuard
from cq_editor.agent.revisions import revision_from_result
from cq_editor.agent.tools.base import FunctionTool, registry_with
from cq_editor.agent.tools.registry import build_default_registry
from tool_contract_support import FakeHost, make_call, make_ctx, text_result


def _big_tool(name, content, is_error=False, limit=4_000):
    def run(arguments, context):
        return ToolResult(
            call_id="", name="", content=content, is_error=is_error
        )

    return FunctionTool(
        ToolSpec(
            name=name,
            description="d",
            parameters={},
            max_output_chars=limit,
        ),
        run,
    )


def test_oversized_json_becomes_a_valid_envelope_with_key_fields(tmp_path):
    objects = [{"name": "object_{}".format(index)} for index in range(300)]
    payload = {
        "ok": True,
        "volume": 1234.5,
        "objects": objects,
        "traceback": "trace line\n" * 2_000,
        "revision": "abcd1234",
        "truncated": False,
        "error": {
            "summary": "ValueError: bad geometry",
            "line": 7,
            "traceback": "nested\n" * 1_000,
        },
    }
    content = json.dumps(payload, ensure_ascii=False)
    store = ArtifactStore(tmp_path / "artifacts")
    result = registry_with(_big_tool("inspect", content)).execute(
        make_call("inspect"), make_ctx(tmp_path, artifacts=store)
    )

    data = json.loads(result.content)
    assert result.is_error is False
    assert data["ok"] is True and data["status"] == "ok"
    assert data["truncated"] is True
    assert data["source_truncated"] is False
    assert data["result_chars"] == len(content)
    assert data["volume"] == 1234.5
    assert data["revision"] == "abcd1234"
    assert data["objects"] == {"count": 300}
    assert data["traceback"].endswith("…")
    assert data["error"]["summary"] == "ValueError: bad geometry"
    assert data["error"]["line"] == 7
    assert data["error"]["traceback"].endswith("…")
    assert len(result.content) <= 4_000
    assert data["artifact"]["chars"] == len(content)
    assert data["artifact"]["complete"] is True
    stored = Path(data["artifact"]["path"])
    assert stored.read_text(encoding="utf-8") == content


def test_oversized_plain_text_keeps_its_error_status(tmp_path):
    content = "Traceback (most recent call last):\n" + "  File x.py, line 1\n" * 3_000
    store = ArtifactStore(tmp_path / "artifacts")
    result = registry_with(
        _big_tool("run_current_script", content, is_error=True, limit=1_000)
    ).execute(make_call("run_current_script"), make_ctx(tmp_path, artifacts=store))

    data = json.loads(result.content)
    assert result.is_error is True
    assert data["ok"] is False and data["status"] == "error"
    assert data["preview"].startswith("Traceback")
    assert data["artifact"]["chars"] == len(content)
    assert len(result.content) <= 1_000


def test_artifact_reads_are_chunked_and_scoped_to_the_session(tmp_path):
    store = ArtifactStore(tmp_path / "artifacts")
    content = "".join(chr(65 + index % 26) for index in range(1_000))
    reference = store.save("sess_a", "big", content)

    first = store.load("sess_a", reference["id"], 10, 20)
    assert first["content"] == content[10:30]
    assert first["next_offset"] == 30
    assert first["total_chars"] == 1_000
    assert first["eof"] is False

    end = store.load("sess_a", reference["id"], 990, 20)
    assert end["content"] == content[990:1_000]
    assert end["eof"] is True

    assert store.load("sess_b", reference["id"]) is None
    assert store.load("sess_a", "../" + reference["id"]) is None
    assert store.load("sess_a", "art_doesnotexist") is None

    # The store is plain files: a new instance (a restarted process) reads it.
    reopened = ArtifactStore(tmp_path / "artifacts")
    assert reopened.load("sess_a", reference["id"], 0, 5)["content"] == content[:5]

    # A lost sidecar must not make the saved content unreadable.
    meta = tmp_path / "artifacts" / "sess_a" / (reference["id"] + ".json")
    meta.unlink()
    fallback = store.load("sess_a", reference["id"], 0, 5)
    assert fallback["content"] == content[:5]
    assert fallback["total_chars"] == 1_000


def test_read_artifact_tool_returns_a_chunk_or_an_explicit_error(tmp_path):
    store = ArtifactStore(tmp_path / "artifacts")
    content = "0123456789" * 100
    reference = store.save("sess_a", "big", content)
    context = ToolContext(
        FakeHost(tmp_path),
        str(tmp_path),
        meta={"session_id": "sess_a"},
        artifact_store=store,
    )
    registry = build_default_registry()

    result = registry.execute(
        make_call(
            "read_artifact",
            artifact_id=reference["id"],
            offset=5,
            limit=10,
        ),
        context,
    )
    data = json.loads(result.content)
    assert data["ok"] is True
    assert data["content"] == content[5:15]
    assert data["next_offset"] == 15
    assert data["total_chars"] == 1_000

    missing = registry.execute(
        make_call("read_artifact", artifact_id="art_missing"), context
    )
    assert missing.is_error is True
    assert json.loads(missing.content)["error"] == "artifact_not_found"


def test_small_results_are_returned_unchanged_and_not_stored(tmp_path):
    content = json.dumps({"ok": True, "value": 1})
    store = ArtifactStore(tmp_path / "artifacts")
    result = registry_with(
        _big_tool("small", content, limit=1_000)
    ).execute(make_call("small"), make_ctx(tmp_path, artifacts=store))

    assert result.content == content
    assert not (tmp_path / "artifacts").exists()


def test_envelope_stays_valid_json_and_within_a_tight_budget(tmp_path):
    content = '"\\\n\t' * 2_000
    store = ArtifactStore(tmp_path / "artifacts")
    result = registry_with(
        _big_tool("big", content, limit=1_000)
    ).execute(make_call("big"), make_ctx(tmp_path, artifacts=store))

    data = json.loads(result.content)
    assert data["truncated"] is True
    assert data["artifact"]["chars"] == len(content)
    assert len(result.content) <= 1_000


def test_artifact_failure_is_explicit_but_the_result_stays_json(tmp_path):
    class BrokenStore:
        def save(self, *args, **kwargs):
            raise OSError("disk full")

    result = registry_with(
        _big_tool("big", "x" * 5_000, limit=1_000)
    ).execute(make_call("big"), make_ctx(tmp_path, artifacts=BrokenStore()))

    data = json.loads(result.content)
    assert result.is_error is True
    assert data["ok"] is False and data["status"] == "error"
    assert "disk full" in data["artifact_error"]
    assert data["truncated"] is True
    assert len(result.content) <= 1_000


def test_read_file_archives_the_full_result(tmp_path):
    code = "from build123d import *\n" + "#" * 70_000

    class CodeHost:
        def get_code(self):
            return {"filename": "main.py", "code": code}

    context = ToolContext(
        CodeHost(),
        str(tmp_path),
        artifact_store=ArtifactStore(tmp_path / "artifacts"),
    )
    result = build_default_registry().execute(
        make_call("get_editor_code"), context
    )
    data = json.loads(result.content)
    assert data["truncated"] is True
    assert data["filename"] == "main.py"
    assert data["code"].endswith("…")
    assert data["artifact"]["chars"] > 70_000


def test_revision_survives_archiving(tmp_path):
    content = json.dumps(
        {"ok": True, "revision": "rev123", "code": "x" * 5_000}
    )
    envelope = build_artifact_envelope(
        content,
        tool="get_workspace_state",
        is_error=False,
        limit=2_000,
        artifact={
            "id": "art_abcdef123456",
            "chars": len(content),
            "complete": True,
        },
    )
    assert revision_from_result(envelope) == "rev123"


def test_compaction_keeps_the_artifact_reference(tmp_path):
    content = json.dumps(
        {
            "ok": False,
            "error": "stale_revision",
            "message": "文件已被修改",
            "current_revision": "rev1",
            "detail": "x" * 5_000,
        }
    )
    envelope = build_artifact_envelope(
        content,
        tool="write_code",
        is_error=True,
        limit=2_000,
        artifact={
            "id": "art_abcdef123456",
            "chars": len(content),
            "complete": True,
        },
    )
    rendered, _ = compact_tool_content(envelope, "write_code")
    assert "art_abcdef123456" in rendered
    assert "read_artifact" in rendered


def test_artifact_id_does_not_defeat_repeat_detection(tmp_path):
    store = ArtifactStore(tmp_path / "artifacts")
    content = json.dumps(
        {
            "ok": False,
            "error": "stale_revision",
            "message": "文件已被修改",
            "current_revision": "rev1",
            "detail": "x" * 5_000,
        }
    )
    registry = registry_with(
        _big_tool("write_code", content, is_error=True, limit=2_000)
    )
    guard = RepeatGuard(warn_at=2, stop_at=3)
    verdicts = []
    for index in range(2):
        call = ToolCall(
            id="c{}".format(index),
            name="write_code",
            arguments={"code": "Box(1,1,1)"},
        )
        result = registry.execute(
            call, make_ctx(tmp_path, artifacts=store)
        )
        verdicts.append(guard.observe(call, result, ToolRisk.WRITE))

    assert verdicts[-1].warn is True
    assert verdicts[-1].count == 2
    assert verdicts[-1].signature == verdicts[0].signature