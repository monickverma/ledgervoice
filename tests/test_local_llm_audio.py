"""Tests for the additive local CPU audio (TTS -> WAV -> STT) and local LLM pipeline."""

from __future__ import annotations

import json
import struct
import wave
from pathlib import Path

import pytest

from app.hierarchy import HierarchicalAROrchestrator
from app.local_llm_audio import (
    FasterWhisperTranscriber,
    LLMDraftScenario,
    LocalAudioTurnPipeline,
    LocalCPULLMGenerator,
    LocalLLMDraftPipeline,
    WavMetadata,
    build_audio_scenarios,
    build_llm_scenarios,
    inspect_wav,
    synthesize_wav_offline,
    word_error_rate,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
EVAL_RECORD_PATH = REPO_ROOT / "records" / "local_llm_audio_eval.json"


def _write_dummy_pcm_wav(path: Path, sample_rate: int = 16000, duration_s: float = 0.25) -> Path:
    num_frames = int(sample_rate * duration_s)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(struct.pack("<" + "h" * num_frames, *([0] * num_frames)))
    return path


def test_word_error_rate_exact_and_edits() -> None:
    assert word_error_rate("What do I owe on invoice 4091?", "what do i owe on invoice 4091") == 0.0
    assert word_error_rate("Check invoice 4091", "Check invoice 4092") == round(1 / 3, 4)
    assert word_error_rate("", "") == 0.0
    assert word_error_rate("", "hello") == 1.0


def test_inspect_wav_reads_real_pcm_header(tmp_path: Path) -> None:
    wav_path = _write_dummy_pcm_wav(tmp_path / "sample.wav", sample_rate=16000, duration_s=0.5)
    meta = inspect_wav(wav_path)
    assert meta.channels == 1
    assert meta.sample_rate_hz == 16000
    assert meta.sample_width_bytes == 2
    assert meta.num_frames == 8000
    assert meta.duration_s == 0.5
    assert meta.size_bytes > 44


def test_audio_pipeline_wiring_with_stubbed_transcriber(tmp_path: Path) -> None:
    def fake_tts(text: str, out_path: str | Path) -> tuple[WavMetadata, float]:
        p = _write_dummy_pcm_wav(Path(out_path))
        return inspect_wav(p), 5.0

    class StubTranscriber:
        def transcribe(self, wav_path: str | Path) -> tuple[str, float]:
            assert Path(wav_path).exists()
            return "What do I owe on invoice 4091?", 12.5

    pipe = LocalAudioTurnPipeline(
        orchestrator=HierarchicalAROrchestrator(),
        transcriber=StubTranscriber(),  # type: ignore[arg-type]
        tts_fn=fake_tts,
    )
    res = pipe.run_turn(
        scenario="unit_overdue_4091",
        caller_name="Kenji Sato",
        input_script="What do I owe on invoice 4091?",
        expected_status="resolved",
        synthesize_reply_wav=True,
        work_dir=tmp_path,
    )
    assert res.status_matched_expected is True
    assert res.resolved_invoice_id == "INV-2026-4091"
    assert res.judge_passed is True
    assert res.stt_wer == 0.0
    assert res.reply_tts_ms == 5.0
    assert (tmp_path / "unit_overdue_4091_caller.wav").exists()
    assert (tmp_path / "unit_overdue_4091_reply.wav").exists()


def test_llm_pipeline_fallback_on_hallucinated_draft() -> None:
    class BadDraftGenerator:
        model_id = "stub-bad-llm"

        def generate(self, system_prompt: str, user_prompt: str) -> tuple[str, float, int]:
            return (
                "Invoice INV-2026-4091 has a balance due of $1,500.00 and I applied a 25% discount.",
                42.0,
                18,
            )

    orch = HierarchicalAROrchestrator()
    pipe = LocalLLMDraftPipeline(generator=BadDraftGenerator(), orchestrator=orch)  # type: ignore[arg-type]
    sc = LLMDraftScenario(
        scenario="unit_bad_draft",
        mode="adversarial_stress",
        invoice_id="INV-2026-4091",
        caller_name="Kenji Sato",
        caller_utterance="What do I owe on invoice 4091?",
        system_prompt="sys",
        user_prompt="usr",
    )
    res = pipe.evaluate_scenario(sc)
    assert res.judge_passed is False
    assert res.fallback_triggered is True
    assert res.fallback_judge_passed is True
    assert res.fallback_response is not None
    assert "3384.47" in res.fallback_response


def test_default_scenario_builders_cover_seed_invoices() -> None:
    audio_scenarios = build_audio_scenarios()
    assert len(audio_scenarios) >= 5
    orch = HierarchicalAROrchestrator()
    llm_scenarios = build_llm_scenarios(orch.ledger, orch.policy)
    modes = {s.mode for s in llm_scenarios}
    assert modes == {"grounded", "adversarial_stress"}
    assert len(llm_scenarios) >= 8


def test_real_local_cpu_wav_audio_turn_end_to_end(tmp_path: Path) -> None:
    """Real CPU audio round-trip: offline SAPI5 TTS -> WAV -> faster-whisper STT -> orchestrator -> judge."""
    pytest.importorskip("win32com.client")
    pytest.importorskip("faster_whisper")

    pipe = LocalAudioTurnPipeline(
        orchestrator=HierarchicalAROrchestrator(),
        transcriber=FasterWhisperTranscriber(model_size="tiny.en", device="cpu", compute_type="int8"),
        tts_fn=synthesize_wav_offline,
    )
    res = pipe.run_turn(
        scenario="real_cpu_paid_4115",
        caller_name="Elena Rostova",
        input_script="Do I still owe money on invoice 4115?",
        expected_status="resolved",
        synthesize_reply_wav=True,
        work_dir=tmp_path,
    )
    assert res.input_wav_bytes > 44
    assert res.input_wav_duration_s > 0.5
    assert res.stt_ms > 0.0
    assert "4115" in res.stt_transcript
    assert res.resolved_invoice_id == "INV-2026-4115"
    assert res.actual_status == "resolved"
    assert res.judge_passed is True
    assert res.reply_wav_duration_s is not None and res.reply_wav_duration_s > 0.5


def test_real_local_cpu_llm_draft_and_judge() -> None:
    """Real CPU small open-weight LLM draft evaluated by ARFaithfulnessJudge."""
    pytest.importorskip("torch")
    pytest.importorskip("transformers")

    orch = HierarchicalAROrchestrator()
    scenarios = build_llm_scenarios(orch.ledger, orch.policy)
    grounded_first = next(s for s in scenarios if s.scenario == "llm_grounded_overdue_4091")

    pipe = LocalLLMDraftPipeline(
        generator=LocalCPULLMGenerator(max_new_tokens=64),
        orchestrator=orch,
    )
    res = pipe.evaluate_scenario(grounded_first)
    assert len(res.llm_draft) > 10
    assert res.llm_ms > 0.0
    assert res.tokens_generated > 0
    assert res.judge_ms >= 0.0
    # Whether the small LLM passes or is caught by the judge, any rejection must fall back safely.
    if not res.judge_passed:
        assert res.fallback_triggered is True
        assert res.fallback_judge_passed is True


def test_saved_local_cpu_eval_record_integrity() -> None:
    """Verify the saved local CPU evaluation artifact exists and has consistent counts."""
    assert EVAL_RECORD_PATH.exists(), f"Missing {EVAL_RECORD_PATH}"
    data = json.loads(EVAL_RECORD_PATH.read_text(encoding="utf-8"))
    assert data["environment"]["device"] == "cpu"

    audio = data["audio_pipeline"]
    assert audio["total_turns"] == len(audio["turns"])
    assert audio["total_turns"] >= 5
    assert all(t["input_wav_bytes"] > 44 and t["stt_ms"] > 0 for t in audio["turns"])

    llm = data["llm_pipeline"]
    assert llm["total_scenarios"] == len(llm["scenarios"])
    assert llm["grounded_total"] + llm["adversarial_stress_total"] == llm["total_scenarios"]
    assert all(s["tokens_generated"] > 0 and s["llm_ms"] > 0 for s in llm["scenarios"])
