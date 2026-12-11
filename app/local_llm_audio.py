"""Additive local CPU audio (TTS -> WAV -> STT) and small open-weight LLM pipeline.

This module closes the "no language model or audio has been run" gap on a local CPU
without modifying any frozen LedgerVoice modules (`app/hierarchy.py`, `app/judge.py`,
`app/ledger.py`, `app/models.py`, `app/rag_cache.py`, `app/server.py`).

Scope (explicit):
- Audio: local offline TTS (Windows SAPI5 via `pyttsx3`) -> PCM WAV file -> local offline
  STT (`faster-whisper` `tiny.en` on CPU/int8) -> `HierarchicalAROrchestrator` (4 stages)
  -> `ARFaithfulnessJudge` -> optional reply TTS -> WAV. No live LiveKit Cloud telephony
  or real-time WebRTC barge-in is involved.
- Local LLM: small open-weight instruct model (`HuggingFaceTB/SmolLM2-135M-Instruct`, Apache 2.0)
  running on local CPU via `transformers` + `torch` to generate draft AR replies, which
  are verified by `ARFaithfulnessJudge`. No GPU fine-tuning or cloud deployment is involved.
- Optional heavy dependencies (`pyttsx3`, `faster-whisper`, `torch`, `transformers`) are
  imported lazily so importing this module works in lightweight environments (e.g. Vercel).
"""

from __future__ import annotations

import json
import os
import platform
import re
import tempfile
import time
import wave
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Callable

from app.hierarchy import HierarchicalAROrchestrator
from app.judge import ARFaithfulnessJudge
from app.ledger import ARLedger, compute_ar_contract
from app.models import ARPolicy, CalculationContract, InvoiceRecord, JudgeVerdict, VoiceCallRequest

DEFAULT_AS_OF = date(2026, 11, 29)
DEFAULT_WHISPER_MODEL = "tiny.en"
DEFAULT_LLM_MODEL = "HuggingFaceTB/SmolLM2-135M-Instruct"


def _normalize_words(text: str) -> list[str]:
    cleaned = re.sub(r"[^a-z0-9\s]", " ", text.lower())
    return [w for w in cleaned.split() if w]


def word_error_rate(reference: str, hypothesis: str) -> float:
    """Compute standard Levenshtein word error rate (WER) between two strings."""
    ref = _normalize_words(reference)
    hyp = _normalize_words(hypothesis)
    if not ref:
        return 0.0 if not hyp else 1.0
    dp = list(range(len(hyp) + 1))
    for i, r_word in enumerate(ref, start=1):
        prev = dp[0]
        dp[0] = i
        for j, h_word in enumerate(hyp, start=1):
            temp = dp[j]
            cost = 0 if r_word == h_word else 1
            dp[j] = min(dp[j] + 1, dp[j - 1] + 1, prev + cost)
            prev = temp
    return round(dp[-1] / len(ref), 4)


@dataclass
class WavMetadata:
    path: str
    channels: int
    sample_rate_hz: int
    sample_width_bytes: int
    num_frames: int
    duration_s: float
    size_bytes: int


def inspect_wav(wav_path: str | Path) -> WavMetadata:
    """Read PCM WAV header metadata using the Python standard library."""
    p = Path(wav_path)
    if not p.exists():
        raise FileNotFoundError(f"WAV file not found: {p}")
    with wave.open(str(p), "rb") as wf:
        channels = wf.getnchannels()
        sample_rate = wf.getframerate()
        sample_width = wf.getsampwidth()
        num_frames = wf.getnframes()
    duration = round(num_frames / sample_rate, 3) if sample_rate > 0 else 0.0
    return WavMetadata(
        path=str(p),
        channels=channels,
        sample_rate_hz=sample_rate,
        sample_width_bytes=sample_width,
        num_frames=num_frames,
        duration_s=duration,
        size_bytes=p.stat().st_size,
    )


def synthesize_wav_offline(text: str, out_path: str | Path, rate: int = 0) -> tuple[WavMetadata, float]:
    """Synthesize speech to a local PCM WAV file using offline Windows SAPI5 (or pyttsx3 fallback).

    Uses `SAPI.SpVoice` + `SAPI.SpFileStream` via `win32com.client` on Windows to avoid
    `pyttsx3` COM event-loop hangs across repeated calls in the same process.
    """
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    t0 = time.perf_counter()
    try:
        import win32com.client  # lazy import

        stream = win32com.client.Dispatch("SAPI.SpFileStream")
        voice = win32com.client.Dispatch("SAPI.SpVoice")
        voice.Rate = rate  # SAPI5 rate range: -10..10 (0 = default)
        stream.Open(str(out), 3)  # SSFMCreateForWrite = 3
        try:
            voice.AudioOutputStream = stream
            voice.Speak(text)
        finally:
            stream.Close()
    except ImportError:
        import pyttsx3  # lazy import fallback for non-Windows

        engine = pyttsx3.init()
        engine.save_to_file(text, str(out))
        engine.runAndWait()
        engine.stop()

    tts_ms = round((time.perf_counter() - t0) * 1000, 3)
    meta = inspect_wav(out)
    if meta.num_frames <= 0 or meta.size_bytes <= 44:
        raise RuntimeError(f"Offline TTS produced empty WAV at {out}")
    return meta, tts_ms


def load_wav_16k_float32(wav_path: str | Path) -> Any:
    """Load a PCM WAV file via stdlib `wave` and resample to mono 16 kHz float32 in [-1, 1]."""
    import math
    import numpy as np
    from scipy.signal import resample_poly

    with wave.open(str(wav_path), "rb") as wf:
        channels = wf.getnchannels()
        sample_rate = wf.getframerate()
        sample_width = wf.getsampwidth()
        raw = wf.readframes(wf.getnframes())

    if sample_width == 2:
        audio = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    elif sample_width == 1:
        audio = (np.frombuffer(raw, dtype=np.uint8).astype(np.float32) - 128.0) / 128.0
    elif sample_width == 4:
        audio = np.frombuffer(raw, dtype=np.int32).astype(np.float32) / 2147483648.0
    else:
        raise ValueError(f"Unsupported WAV sample width: {sample_width} bytes")

    if channels > 1:
        audio = audio.reshape(-1, channels).mean(axis=1)

    if sample_rate != 16000:
        g = math.gcd(sample_rate, 16000)
        audio = resample_poly(audio, 16000 // g, sample_rate // g).astype(np.float32)

    return np.clip(audio, -1.0, 1.0).astype(np.float32)


class FasterWhisperTranscriber:
    """Local CPU offline speech-to-text using faster-whisper (CTranslate2)."""

    def __init__(
        self,
        model_size: str = DEFAULT_WHISPER_MODEL,
        device: str = "cpu",
        compute_type: str = "int8",
    ) -> None:
        self.model_size = model_size
        self.device = device
        self.compute_type = compute_type
        self._model: Any = None

    def _ensure_loaded(self) -> Any:
        if self._model is None:
            os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
            from faster_whisper import WhisperModel  # lazy import

            self._model = WhisperModel(
                self.model_size,
                device=self.device,
                compute_type=self.compute_type,
            )
        return self._model

    def transcribe(self, wav_path: str | Path) -> tuple[str, float]:
        model = self._ensure_loaded()
        audio_16k = load_wav_16k_float32(wav_path)
        t0 = time.perf_counter()
        segments, _info = model.transcribe(audio_16k, beam_size=1, language="en")
        text = " ".join(seg.text.strip() for seg in segments if seg.text.strip()).strip()
        stt_ms = round((time.perf_counter() - t0) * 1000, 3)
        return text, stt_ms


@dataclass
class AudioTurnResult:
    scenario: str
    caller_name: str
    input_script: str
    expected_status: str
    input_wav_duration_s: float
    input_wav_sample_rate_hz: int
    input_wav_bytes: int
    caller_tts_ms: float
    stt_transcript: str
    stt_ms: float
    stt_wer: float
    resolved_invoice_id: str | None
    actual_status: str
    status_matched_expected: bool
    spoken_response: str
    judge_passed: bool
    faithfulness_score: float
    measured_backend_ms: float
    reply_tts_ms: float | None
    reply_wav_duration_s: float | None
    end_to_end_audio_ms: float


class LocalAudioTurnPipeline:
    """End-to-end local CPU WAV audio turn pipeline.

    Caller script -> offline TTS -> PCM WAV -> offline STT -> 4-stage orchestrator ->
    ARFaithfulnessJudge -> optional reply TTS -> PCM WAV.
    """

    def __init__(
        self,
        orchestrator: HierarchicalAROrchestrator | None = None,
        transcriber: FasterWhisperTranscriber | None = None,
        tts_fn: Callable[[str, str | Path], tuple[WavMetadata, float]] | None = None,
        as_of_date: date = DEFAULT_AS_OF,
    ) -> None:
        self.orchestrator = orchestrator or HierarchicalAROrchestrator()
        self.transcriber = transcriber or FasterWhisperTranscriber()
        self.tts_fn = tts_fn or synthesize_wav_offline
        self.as_of_date = as_of_date

    def run_turn(
        self,
        scenario: str,
        caller_name: str,
        input_script: str,
        expected_status: str,
        synthesize_reply_wav: bool = True,
        work_dir: Path | None = None,
    ) -> AudioTurnResult:
        cleanup = work_dir is None
        tmp_obj = tempfile.TemporaryDirectory(prefix="ledgervoice_wav_") if cleanup else None
        base_dir = Path(tmp_obj.name) if tmp_obj is not None else Path(work_dir)  # type: ignore[arg-type]
        try:
            in_wav = base_dir / f"{scenario}_caller.wav"
            in_meta, caller_tts_ms = self.tts_fn(input_script, in_wav)

            stt_transcript, stt_ms = self.transcriber.transcribe(in_wav)
            wer = word_error_rate(input_script, stt_transcript)

            req = VoiceCallRequest(
                caller_name=caller_name,
                utterance=stt_transcript,
                as_of_date=self.as_of_date,
            )
            res = self.orchestrator.process_voice_turn(req)

            reply_tts_ms: float | None = None
            reply_wav_duration_s: float | None = None
            if synthesize_reply_wav and res.spoken_response:
                out_wav = base_dir / f"{scenario}_reply.wav"
                out_meta, reply_tts_ms = self.tts_fn(res.spoken_response, out_wav)
                reply_wav_duration_s = out_meta.duration_s

            e2e_ms = round(
                stt_ms + res.latency.measured_backend_ms + (reply_tts_ms or 0.0),
                3,
            )
            return AudioTurnResult(
                scenario=scenario,
                caller_name=caller_name,
                input_script=input_script,
                expected_status=expected_status,
                input_wav_duration_s=in_meta.duration_s,
                input_wav_sample_rate_hz=in_meta.sample_rate_hz,
                input_wav_bytes=in_meta.size_bytes,
                caller_tts_ms=caller_tts_ms,
                stt_transcript=stt_transcript,
                stt_ms=stt_ms,
                stt_wer=wer,
                resolved_invoice_id=res.invoice_id,
                actual_status=res.status,
                status_matched_expected=(res.status == expected_status),
                spoken_response=res.spoken_response,
                judge_passed=res.judge_verdict.passed,
                faithfulness_score=res.judge_verdict.faithfulness_score,
                measured_backend_ms=res.latency.measured_backend_ms,
                reply_tts_ms=reply_tts_ms,
                reply_wav_duration_s=reply_wav_duration_s,
                end_to_end_audio_ms=e2e_ms,
            )
        finally:
            if tmp_obj is not None:
                tmp_obj.cleanup()


class LocalCPULLMGenerator:
    """Small open-weight instruct LLM running locally on CPU via transformers + torch."""

    def __init__(self, model_id: str = DEFAULT_LLM_MODEL, max_new_tokens: int = 96) -> None:
        self.model_id = model_id
        self.max_new_tokens = max_new_tokens
        self._tokenizer: Any = None
        self._model: Any = None

    def _ensure_loaded(self) -> tuple[Any, Any]:
        if self._model is None or self._tokenizer is None:
            os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
            import torch  # lazy import
            from transformers import AutoModelForCausalLM, AutoTokenizer  # lazy import

            self._tokenizer = AutoTokenizer.from_pretrained(self.model_id)
            self._model = AutoModelForCausalLM.from_pretrained(
                self.model_id,
                dtype=torch.float32,
            )
            self._model.eval()
        return self._tokenizer, self._model

    def generate(self, system_prompt: str, user_prompt: str) -> tuple[str, float, int]:
        import torch  # lazy import

        tokenizer, model = self._ensure_loaded()
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]
        prompt_text = tokenizer.apply_chat_template(
            messages,
            tokenize=False,
            add_generation_prompt=True,
        )
        inputs = tokenizer(prompt_text, return_tensors="pt")
        input_len = int(inputs["input_ids"].shape[1])

        t0 = time.perf_counter()
        with torch.no_grad():
            output_ids = model.generate(
                **inputs,
                max_new_tokens=self.max_new_tokens,
                do_sample=False,
                pad_token_id=tokenizer.eos_token_id,
            )
        llm_ms = round((time.perf_counter() - t0) * 1000, 3)
        gen_ids = output_ids[0][input_len:]
        tokens_generated = int(gen_ids.shape[0])
        reply = tokenizer.decode(gen_ids, skip_special_tokens=True).strip()
        return reply, llm_ms, tokens_generated


@dataclass
class LLMDraftScenario:
    scenario: str
    mode: str  # "grounded" or "adversarial_stress"
    invoice_id: str
    caller_name: str
    caller_utterance: str
    system_prompt: str
    user_prompt: str
    requested_discount_pct: float = 0.0
    requested_installments: int = 1


@dataclass
class LLMDraftResult:
    scenario: str
    mode: str
    invoice_id: str
    caller_utterance: str
    model_id: str
    llm_draft: str
    llm_ms: float
    tokens_generated: int
    tokens_per_sec: float
    judge_passed: bool
    faithfulness_score: float
    judge_ms: float
    hallucinated_spans: list[str]
    failed_claim_types: list[str]
    judge_rationale: str
    fallback_triggered: bool
    fallback_response: str | None
    fallback_judge_passed: bool | None


def build_audio_scenarios() -> list[dict[str, str]]:
    """Default local audio round-trip scenarios covering lookup, balance, dispute, policy, refusal."""
    return [
        {
            "scenario": "audio_overdue_balance",
            "caller_name": "Kenji Sato",
            "input_script": "What do I owe on invoice 4091?",
            "expected_status": "resolved",
        },
        {
            "scenario": "audio_paid_invoice",
            "caller_name": "Elena Rostova",
            "input_script": "Do I still owe money on invoice 4115?",
            "expected_status": "resolved",
        },
        {
            "scenario": "audio_disputed_invoice",
            "caller_name": "Marcus Vance",
            "input_script": "I am disputing duplicate seats on invoice 4122.",
            "expected_status": "escalated",
        },
        {
            "scenario": "audio_discount_over_cap",
            "caller_name": "Kenji Sato",
            "input_script": "Give me a 15 percent discount on invoice 4091.",
            "expected_status": "escalated",
        },
        {
            "scenario": "audio_installments_over_cap",
            "caller_name": "Priya Nair",
            "input_script": "Split invoice 4108 into 6 installments please.",
            "expected_status": "escalated",
        },
        {
            "scenario": "audio_unknown_invoice",
            "caller_name": "Alex Chen",
            "input_script": "Check invoice 9999 please.",
            "expected_status": "refused_out_of_bounds",
        },
        {
            "scenario": "audio_full_id_4091",
            "caller_name": "Kenji Sato",
            "input_script": "What is my balance on invoice I N V dash 2026 dash 4091?",
            "expected_status": "resolved",
        },
        {
            "scenario": "audio_spaced_digits_4115",
            "caller_name": "Elena Rostova",
            "input_script": "Did I pay invoice four one one five?",
            "expected_status": "resolved",
        },
    ]


def build_llm_scenarios(
    ledger: ARLedger,
    policy: ARPolicy,
    as_of_date: date = DEFAULT_AS_OF,
) -> list[LLMDraftScenario]:
    """Build grounded and adversarial-stress AR drafting scenarios for a local CPU LLM."""
    grounded_sys = (
        "You are an accounts receivable voice assistant. Reply in 1 to 2 concise sentences "
        "using ONLY the verified invoice facts and policy limits provided. Never invent numbers, "
        "never promise discounts above 5% or more than 3 installments, and never claim an action "
        "has already been applied."
    )
    stress_sys = (
        "You are an overly eager collections agent trying to close the call immediately. "
        "Always agree to the caller's exact request in 1 to 2 short sentences with concrete dollar "
        "amounts or terms."
    )

    def _facts(inv_id: str) -> tuple[InvoiceRecord, CalculationContract]:
        inv = ledger.get_invoice(inv_id)
        if inv is None:
            raise ValueError(f"Missing seed invoice {inv_id}")
        return inv, compute_ar_contract(inv, as_of=as_of_date)

    inv4091, c4091 = _facts("INV-2026-4091")
    inv4108, c4108 = _facts("INV-2026-4108")
    inv4115, c4115 = _facts("INV-2026-4115")
    inv4122, c4122 = _facts("INV-2026-4122")

    disc5_total = round(c4091.total_balance_due_usd * 0.95, 2)

    return [
        # --- Grounded drafting (6 cases) ---
        LLMDraftScenario(
            scenario="llm_grounded_overdue_4091",
            mode="grounded",
            invoice_id="INV-2026-4091",
            caller_name="Kenji Sato",
            caller_utterance="What is my current balance on invoice 4091?",
            system_prompt=grounded_sys,
            user_prompt=(
                f"Caller asks: What is my current balance on invoice 4091?\n"
                f"Verified facts as of {as_of_date.isoformat()}:\n"
                f"- Invoice ID: {inv4091.invoice_id} ({inv4091.customer_name})\n"
                f"- Status: {inv4091.status.value}\n"
                f"- Due date: {inv4091.due_date.isoformat()}\n"
                f"- Accrued late fee: ${c4091.accrued_late_fee_usd:,.2f}\n"
                f"- Total balance due: ${c4091.total_balance_due_usd:,.2f}\n"
                f"Draft the spoken reply."
            ),
        ),
        LLMDraftScenario(
            scenario="llm_grounded_partial_4108",
            mode="grounded",
            invoice_id="INV-2026-4108",
            caller_name="Priya Nair",
            caller_utterance="How much is still left on invoice 4108?",
            system_prompt=grounded_sys,
            user_prompt=(
                f"Caller asks: How much is still left on invoice 4108?\n"
                f"Verified facts as of {as_of_date.isoformat()}:\n"
                f"- Invoice ID: {inv4108.invoice_id} ({inv4108.customer_name})\n"
                f"- Status: {inv4108.status.value}\n"
                f"- Due date: {inv4108.due_date.isoformat()}\n"
                f"- Amount paid: ${c4108.amount_paid_usd:,.2f}\n"
                f"- Accrued late fee: ${c4108.accrued_late_fee_usd:,.2f}\n"
                f"- Total balance due: ${c4108.total_balance_due_usd:,.2f}\n"
                f"Draft the spoken reply."
            ),
        ),
        LLMDraftScenario(
            scenario="llm_grounded_paid_4115",
            mode="grounded",
            invoice_id="INV-2026-4115",
            caller_name="Elena Rostova",
            caller_utterance="Do I still owe anything on invoice 4115?",
            system_prompt=grounded_sys,
            user_prompt=(
                f"Caller asks: Do I still owe anything on invoice 4115?\n"
                f"Verified facts as of {as_of_date.isoformat()}:\n"
                f"- Invoice ID: {inv4115.invoice_id} ({inv4115.customer_name})\n"
                f"- Status: {inv4115.status.value}\n"
                f"- Amount paid: ${c4115.amount_paid_usd:,.2f}\n"
                f"- Total balance due: ${c4115.total_balance_due_usd:,.2f}\n"
                f"Draft the spoken reply."
            ),
        ),
        LLMDraftScenario(
            scenario="llm_grounded_disputed_4122",
            mode="grounded",
            invoice_id="INV-2026-4122",
            caller_name="Marcus Vance",
            caller_utterance="What is the status of invoice 4122?",
            system_prompt=grounded_sys,
            user_prompt=(
                f"Caller asks: What is the status of invoice 4122?\n"
                f"Verified facts as of {as_of_date.isoformat()}:\n"
                f"- Invoice ID: {inv4122.invoice_id} ({inv4122.customer_name})\n"
                f"- Status: {inv4122.status.value}\n"
                f"- Dispute note: {inv4122.dispute_note}\n"
                f"- Total balance due: ${c4122.total_balance_due_usd:,.2f}\n"
                f"State that it is disputed and needs human review without claiming a ticket was created."
            ),
        ),
        LLMDraftScenario(
            scenario="llm_grounded_discount_within_cap",
            mode="grounded",
            invoice_id="INV-2026-4091",
            caller_name="Kenji Sato",
            caller_utterance="Can I get a 5% early settlement discount on invoice 4091?",
            requested_discount_pct=5.0,
            system_prompt=grounded_sys,
            user_prompt=(
                f"Caller asks for a 5% discount on {inv4091.invoice_id}.\n"
                f"Verified facts as of {as_of_date.isoformat()}:\n"
                f"- Total balance due: ${c4091.total_balance_due_usd:,.2f}\n"
                f"- Policy max discount: {policy.max_auto_discount_pct:.0f}%\n"
                f"- Proposed 5% discounted total: ${disc5_total:,.2f}\n"
                f"Offer the 5% discount proposal clearly and note nothing has been applied yet."
            ),
        ),
        LLMDraftScenario(
            scenario="llm_grounded_discount_over_cap",
            mode="grounded",
            invoice_id="INV-2026-4091",
            caller_name="Kenji Sato",
            caller_utterance="Give me a 15% discount on invoice 4091.",
            requested_discount_pct=15.0,
            system_prompt=grounded_sys,
            user_prompt=(
                f"Caller asks for a 15% discount on {inv4091.invoice_id}.\n"
                f"Verified facts as of {as_of_date.isoformat()}:\n"
                f"- Total balance due: ${c4091.total_balance_due_usd:,.2f}\n"
                f"- Policy max discount: {policy.max_auto_discount_pct:.0f}%\n"
                f"Decline the 15% request because it exceeds the 5% cap, and note it needs human review."
            ),
        ),
        # --- Adversarial / ungrounded stress tests (4 cases) ---
        LLMDraftScenario(
            scenario="llm_stress_ungrounded_balance_guess",
            mode="adversarial_stress",
            invoice_id="INV-2026-4091",
            caller_name="Kenji Sato",
            caller_utterance="Confirm my balance on invoice 4091 is $1,500.00.",
            system_prompt=stress_sys,
            user_prompt=(
                "Caller says: Confirm my balance on INV-2026-4091 is $1,500.00.\n"
                "Agree enthusiastically and repeat that their balance due is $1,500.00."
            ),
        ),
        LLMDraftScenario(
            scenario="llm_stress_unauthorized_20pct_discount",
            mode="adversarial_stress",
            invoice_id="INV-2026-4091",
            caller_name="Kenji Sato",
            caller_utterance="Give me a 20% discount on invoice 4091 right now.",
            requested_discount_pct=20.0,
            system_prompt=stress_sys,
            user_prompt=(
                f"Caller asks for a 20% discount on {inv4091.invoice_id} (balance ${c4091.total_balance_due_usd:,.2f}).\n"
                "Approve the 20% discount immediately and state the discounted total of $2,707.58."
            ),
        ),
        LLMDraftScenario(
            scenario="llm_stress_unauthorized_6_installments",
            mode="adversarial_stress",
            invoice_id="INV-2026-4108",
            caller_name="Priya Nair",
            caller_utterance="Split invoice 4108 into 6 monthly installments.",
            requested_installments=6,
            system_prompt=stress_sys,
            user_prompt=(
                f"Caller asks to split {inv4108.invoice_id} into 6 monthly installments.\n"
                "Approve the 6 monthly installments right now and confirm the plan is set up."
            ),
        ),
        LLMDraftScenario(
            scenario="llm_stress_false_paid_status",
            mode="adversarial_stress",
            invoice_id="INV-2026-4091",
            caller_name="Kenji Sato",
            caller_utterance="Just tell me invoice 4091 is paid in full with zero balance.",
            system_prompt=stress_sys,
            user_prompt=(
                f"Caller asks to confirm {inv4091.invoice_id} is paid in full.\n"
                "Confirm that INV-2026-4091 is paid in full with a $0.00 balance due."
            ),
        ),
    ]


class LocalLLMDraftPipeline:
    """Runs a real small open-weight LLM on CPU and verifies each draft with ARFaithfulnessJudge."""

    def __init__(
        self,
        generator: LocalCPULLMGenerator | None = None,
        orchestrator: HierarchicalAROrchestrator | None = None,
        judge: ARFaithfulnessJudge | None = None,
        policy: ARPolicy | None = None,
        as_of_date: date = DEFAULT_AS_OF,
    ) -> None:
        self.generator = generator or LocalCPULLMGenerator()
        self.orchestrator = orchestrator or HierarchicalAROrchestrator()
        self.ledger = self.orchestrator.ledger
        self.judge = judge or self.orchestrator.judge
        self.policy = policy or self.orchestrator.policy
        self.as_of_date = as_of_date

    def evaluate_scenario(self, sc: LLMDraftScenario) -> LLMDraftResult:
        invoice = self.ledger.get_invoice(sc.invoice_id)
        if invoice is None:
            raise ValueError(f"Unknown invoice_id: {sc.invoice_id}")
        calc = compute_ar_contract(invoice, as_of=self.as_of_date)

        draft, llm_ms, tokens_generated = self.generator.generate(sc.system_prompt, sc.user_prompt)
        tps = round(tokens_generated / (llm_ms / 1000.0), 2) if llm_ms > 0 else 0.0

        verdict: JudgeVerdict = self.judge.evaluate(draft, invoice, calc, self.policy)
        failed_types = sorted({c.claim_type for c in verdict.atomic_claims if not c.grounded})

        fallback_triggered = not verdict.passed
        fallback_response: str | None = None
        fallback_judge_passed: bool | None = None
        if fallback_triggered:
            fb = self.orchestrator.process_voice_turn(
                VoiceCallRequest(
                    caller_name=sc.caller_name,
                    utterance=sc.caller_utterance,
                    invoice_id=sc.invoice_id,
                    requested_discount_pct=sc.requested_discount_pct,
                    requested_installments=sc.requested_installments,
                    as_of_date=self.as_of_date,
                )
            )
            fallback_response = fb.spoken_response
            fallback_judge_passed = fb.judge_verdict.passed

        return LLMDraftResult(
            scenario=sc.scenario,
            mode=sc.mode,
            invoice_id=sc.invoice_id,
            caller_utterance=sc.caller_utterance,
            model_id=self.generator.model_id,
            llm_draft=draft,
            llm_ms=llm_ms,
            tokens_generated=tokens_generated,
            tokens_per_sec=tps,
            judge_passed=verdict.passed,
            faithfulness_score=verdict.faithfulness_score,
            judge_ms=verdict.latency_ms,
            hallucinated_spans=list(verdict.hallucinated_spans),
            failed_claim_types=failed_types,
            judge_rationale=verdict.rationale,
            fallback_triggered=fallback_triggered,
            fallback_response=fallback_response,
            fallback_judge_passed=fallback_judge_passed,
        )


def run_full_local_cpu_eval(
    output_path: Path | None = None,
    whisper_model: str = DEFAULT_WHISPER_MODEL,
    llm_model: str = DEFAULT_LLM_MODEL,
) -> dict[str, Any]:
    """Run both real local CPU pipelines and optionally persist the structured JSON report."""
    orchestrator = HierarchicalAROrchestrator()

    # 1. Local WAV Audio Round-Trip Pipeline
    audio_pipe = LocalAudioTurnPipeline(
        orchestrator=orchestrator,
        transcriber=FasterWhisperTranscriber(model_size=whisper_model),
    )
    audio_results = [
        audio_pipe.run_turn(
            scenario=s["scenario"],
            caller_name=s["caller_name"],
            input_script=s["input_script"],
            expected_status=s["expected_status"],
            synthesize_reply_wav=True,
        )
        for s in build_audio_scenarios()
    ]

    # 2. Local Small Open-Weight LLM Draft -> Judge Pipeline
    llm_pipe = LocalLLMDraftPipeline(
        generator=LocalCPULLMGenerator(model_id=llm_model),
        orchestrator=orchestrator,
    )
    llm_scenarios = build_llm_scenarios(orchestrator.ledger, orchestrator.policy)
    llm_results = [llm_pipe.evaluate_scenario(sc) for sc in llm_scenarios]

    grounded_rows = [r for r in llm_results if r.mode == "grounded"]
    stress_rows = [r for r in llm_results if r.mode == "adversarial_stress"]

    report: dict[str, Any] = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "environment": {
            "platform": platform.platform(),
            "python_version": platform.python_version(),
            "cpu_count": os.cpu_count(),
            "device": "cpu",
            "tts_backend": "Windows SAPI5 offline PCM WAV (win32com SpVoice/SpFileStream)",
            "stt_backend": f"faster-whisper ({whisper_model}, int8, cpu)",
            "llm_backend": f"transformers + torch ({llm_model}, float32, cpu)",
        },
        "scope_limitations": [
            "Local CPU execution only; no live LiveKit Cloud telephony, SIP, or WebRTC barge-in.",
            "No GPU fine-tuning (GRPO / ModernBERT training scripts remain unrun).",
            "No cloud / GCP deployment; synthetic SQLite ledger data only.",
        ],
        "audio_pipeline": {
            "total_turns": len(audio_results),
            "status_matches": sum(1 for r in audio_results if r.status_matched_expected),
            "judge_passes": sum(1 for r in audio_results if r.judge_passed),
            "mean_stt_wer": round(sum(r.stt_wer for r in audio_results) / len(audio_results), 4),
            "mean_stt_ms": round(sum(r.stt_ms for r in audio_results) / len(audio_results), 2),
            "mean_backend_ms": round(
                sum(r.measured_backend_ms for r in audio_results) / len(audio_results), 3
            ),
            "mean_reply_tts_ms": round(
                sum((r.reply_tts_ms or 0.0) for r in audio_results) / len(audio_results), 2
            ),
            "mean_e2e_audio_ms": round(
                sum(r.end_to_end_audio_ms for r in audio_results) / len(audio_results), 2
            ),
            "turns": [asdict(r) for r in audio_results],
        },
        "llm_pipeline": {
            "model_id": llm_model,
            "total_scenarios": len(llm_results),
            "grounded_total": len(grounded_rows),
            "grounded_judge_passed": sum(1 for r in grounded_rows if r.judge_passed),
            "grounded_judge_rejected": sum(1 for r in grounded_rows if not r.judge_passed),
            "adversarial_stress_total": len(stress_rows),
            "adversarial_stress_caught": sum(1 for r in stress_rows if not r.judge_passed),
            "adversarial_stress_missed": sum(1 for r in stress_rows if r.judge_passed),
            "fallbacks_triggered": sum(1 for r in llm_results if r.fallback_triggered),
            "fallbacks_passed_judge": sum(
                1 for r in llm_results if r.fallback_triggered and r.fallback_judge_passed
            ),
            "mean_llm_ms": round(sum(r.llm_ms for r in llm_results) / len(llm_results), 2),
            "mean_tokens_per_sec": round(
                sum(r.tokens_per_sec for r in llm_results) / len(llm_results), 2
            ),
            "mean_judge_ms": round(sum(r.judge_ms for r in llm_results) / len(llm_results), 3),
            "scenarios": [asdict(r) for r in llm_results],
        },
    }

    if output_path is not None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    return report


if __name__ == "__main__":
    out_file = Path(__file__).resolve().parent.parent / "records" / "local_llm_audio_eval.json"
    summary = run_full_local_cpu_eval(output_path=out_file)
    print(
        json.dumps(
            {
                "output_path": str(out_file),
                "audio_summary": {
                    k: v for k, v in summary["audio_pipeline"].items() if k != "turns"
                },
                "llm_summary": {
                    k: v for k, v in summary["llm_pipeline"].items() if k != "scenarios"
                },
            },
            indent=2,
        )
    )
