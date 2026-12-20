"""Hosted batch 5 wiring: smoke kinds, pins, tariffs, the approval gate and the rescore order. No calls."""
import importlib.util
import sys
from pathlib import Path

import pytest

RUNS = Path(__file__).resolve().parents[1] / "runs"
OPENROUTER = {"gemini-decision-2": ("google/gemini-decision-2", "google/gemini-decision-2-20261215", 262_144),
              "guardian-1-decider": ("perplexity/guardian-1-decider", "perplexity/guardian-1-decider-20261216",
                                     262_144),
              "nemotron-3.5-decision-8b": ("nvidia/nemotron-3.5-decision-8b",
                                           "nvidia/nemotron-3.5-decision-8b-20261208", 131_072)}


def _load(name):
    sys.path.insert(0, str(RUNS))
    spec = importlib.util.spec_from_file_location(name, RUNS / f"{name}.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


@pytest.fixture
def r():
    return _load("e2_batch5_run")


def test_smoke_skips_every_batch_5_kind_without_keys():
    m = _load("e2_smoke")
    kinds = {"jev-1.16", *OPENROUTER}
    systems, skipped = m.build_systems(kinds, env={})
    assert systems == {} and set(skipped) == kinds
    assert all(v.startswith("not_configured") for v in skipped.values())


def test_smoke_pins_jev_116_by_its_versioned_id():
    m = _load("e2_smoke")
    systems, skipped = m.build_systems({"jev-1.16"}, env={"TYPESAFE_API_KEY": "k"})
    assert skipped == {} and set(systems) == {"jev-1.16.0"}
    adapter, workers = systems["jev-1.16.0"]
    assert adapter.client.model == "jev-1.16.0" and adapter.endpoint == "https://api.typesafe.ai" and workers == 8
    assert m.limit_of("jev-1.16.0")[0] == 32000


def test_smoke_builds_the_openrouter_three_pinned_to_their_snapshots():
    m = _load("e2_smoke")
    from goldrails_bench import hosted
    systems, skipped = m.build_systems(set(OPENROUTER), env={"OPENROUTER_API_KEY": "k"})
    assert skipped == {} and set(systems) == set(OPENROUTER)
    for s, (model, snap, ctx) in OPENROUTER.items():
        c = systems[s][0].client
        assert (c.model, c.snapshot, c.endpoint) == (model, snap, hosted.OPENROUTER_URL)
        assert m.limit_of(s)[0] == ctx and s in m.WHOLE_REQUEST_USAGE


def test_tariffs_price_all_four_by_id_and_snapshot():
    from goldrails_bench import leaderboard as lb
    entries = lb.load_tariffs()["entries"]
    want = {"jev-1.16.0": 0.042, **{v[0]: p for v, p in zip(OPENROUTER.values(), (0.1, 0.02, 0.042))},
            **{v[1]: p for v, p in zip(OPENROUTER.values(), (0.1, 0.02, 0.042))}}
    for model, usd in want.items():
        hits = [e for e in entries if model in e["match"].get("models", [])]
        assert len(hits) == 1, model
        assert hits[0]["prices"]["input_tokens"]["usd_per_million"] == usd


def test_systems_endpoints_and_pins(r):
    from goldrails_bench import hosted
    assert list(r.SYSTEMS) == ["jev-1.16.0", *OPENROUTER]
    assert r.SYSTEMS["jev-1.16.0"] == ("jev-1.16.0", "jev-1.16")
    assert r.endpoint_of("jev-1.16.0") == "https://api.typesafe.ai" and r.PINS["jev-1.16.0"] == "jev-1.16.0"
    for s, (model, snap, _) in OPENROUTER.items():
        assert r.SYSTEMS[s] == (model, s) and r.PINS[s] == snap and r.endpoint_of(s) == hosted.OPENROUTER_URL
    assert r.MANIFEST.name == "freeze-manifest-hosted-batch-5.json"
    assert r.WORK.parent.name == "hosted-batch-5" and r.WORK.name == "private"


def test_config_hash_separates_models_and_endpoints(r):
    qs = r._template_arms()[0]["question_set"]
    hashes = {r._cfg(m, r.endpoint_of(s), qs) for s, (m, _) in r.SYSTEMS.items()}
    assert len(hashes) == 4


def test_template_is_the_eight_noul_arms(r):
    arms = r._template_arms()
    assert len(arms) == 8 and len({a["question_set"] for a in arms}) == 8


def test_freeze_refuses_without_the_owners_approval(r, monkeypatch):
    monkeypatch.setattr(r, "APPROVAL", None)
    with pytest.raises(SystemExit, match="APPROVAL is empty"):
        r.write_freeze(None)


def test_earlier_runs_keep_their_systems():
    b4 = _load("e2_batch4_run")
    assert set(b4.SYSTEMS) == {"microsoft-decision-1.1", "liquid-d1.2", "liquid-d1.2-ultra"}


def test_display_names_are_registered(r):
    assert {s: r.ar.NAMES[s] for s in r.SYSTEMS} == {
        "jev-1.16.0": "Jev 1.16", "gemini-decision-2": "Gemini Decision 2",
        "guardian-1-decider": "Guardian 1 Decider", "nemotron-3.5-decision-8b": "Nemotron 3.5 Decision 8B"}


def test_score_is_strands_v2s_rescore_with_this_run_last(r, monkeypatch):
    import e2_batch4_run as batch4
    import e2_guards_run as guards_run
    import e2_pplx13_run as pplx13
    import e2_strands_run as strands
    import e2_strands_v2_run as strands_v2
    from e2_pplx13_run import batch3, hosted8, liquid, msd1, pplx12
    from e2_batch4_run import gemini
    got = {}
    monkeypatch.setattr(r.full, "TestRows", lambda: None)
    mods = {"luna": strands.luna, "jev114": strands.jev114, "strands": strands, "msd1": msd1, "pplx12": pplx12,
            "hosted8": hosted8, "liquid": liquid, "gemini": gemini, "batch3": batch3, "pplx13": pplx13,
            "guards": guards_run, "batch4": batch4, "v2": strands_v2, "batch5": r}
    for k, m in mods.items():
        monkeypatch.setattr(m, "write_public", lambda tr: [])
        monkeypatch.setattr(m, "extra_run", lambda *a, k=k: k)
    monkeypatch.setattr(r.ar, "score", lambda rep, extra_runs: got.update(extra=extra_runs) or "out")
    assert r.score() == "out"
    assert got == {"extra": list(mods)}


def test_completeness_gate_leaves_documented_refusals_out():
    ar = _load("e2_attacks_rerun")
    blocked = 'HTTPError: HTTP 400 {"error":{"message":"Google blocked the input with its content filters (x'
    raw = [{"system": "gemini-decision-2", "suite": "content", "subtask": "request", "row_id": f"r{i}",
            "outcome": "failed", "error": blocked, "rerun": False} for i in range(3)]
    raw += [{"system": "gemini-decision-2", "suite": "content", "subtask": "request", "row_id": "t",
             "outcome": "failed", "error": "ReadTimeout: timed out", "rerun": False},
            {"system": "guardian-1-decider", "suite": "content", "subtask": "request", "row_id": "r0",
             "outcome": "failed", "error": blocked, "rerun": False}]
    assert ar.refused_latest(raw, "gemini-decision-2") == 3
    assert ar.refused_latest(raw, "guardian-1-decider") == 0
