"""LiveKit Agents (v1.x) worker for accounts receivable calls. Not run with LiveKit.

LiveKit is not installed here, and no audio, STT, LLM or TTS has been run. Tests use simple fakes
for the LiveKit classes. No voice latency has been measured.

- Planned pipeline: Deepgram STT -> LLM -> Cartesia TTS, with LiveKit turn detection
- Handoffs through @function_tool: Triage -> Finance -> Supervisor (not tested with a real model)
- Invoice lookup uses the same ID-only resolver as the orchestrator
- `reconcile_invoice` checks its tool summary with the judge

Spoken output is NOT checked. `verify_spoken_agent_turn()` is a standalone function that only tests
call, so LLM replies and `say()` text are not checked. Nothing is saved: the worker creates no
ticket, dispute, discount, waiver or payment plan. Its supervisor handoff switches to another AI
agent and does not reach a person. The worker uses today's date; the orchestrator's default is
fixed (2026-11-29).

To run it (needs LIVEKIT_URL, LIVEKIT_API_KEY, LIVEKIT_API_SECRET, DEEPGRAM_API_KEY,
OPENAI_API_KEY and CARTESIA_API_KEY in .env):
    python -m app.livekit_worker dev
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import date

from app.judge import ARFaithfulnessJudge
from app.ledger import ARLedger, compute_ar_contract
from app.models import ARPolicy
from app.rag_cache import VoiceAgentRAGCache


INVOICE_NOT_IDENTIFIED = (
    "INVOICE_NOT_IDENTIFIED: Ask the caller to repeat the full invoice number in the format INV-YYYY-NNNN."
)


@dataclass
class ARCallState:
    caller_name: str = "Caller"
    invoice_id: str | None = None
    verified_balance_usd: float | None = None
    escalated_reason: str | None = None
    handoff_history: list[str] = field(default_factory=list)


def verify_spoken_agent_turn(
    spoken_text: str,
    ledger: ARLedger,
    invoice_id: str | None,
    policy: ARPolicy | None = None,
    judge: ARFaithfulnessJudge | None = None,
    as_of: date | None = None,
) -> tuple[bool, str, dict]:
    """Check one piece of text with ARFaithfulnessJudge. Standalone: the live worker never calls it.

    Returns (passed, text, audit_dict). If the judge rejects the text, returns fallback text instead.
    """
    ar_policy = policy or ARPolicy()
    ar_judge = judge or ARFaithfulnessJudge()
    inv = ledger.semantic_file_route("", invoice_id)
    calc = compute_ar_contract(inv, as_of=as_of or date.today()) if inv else None
    verdict = ar_judge.evaluate(spoken_text, inv, calc, ar_policy)
    if verdict.passed:
        return True, spoken_text, verdict.model_dump()

    safe_fallback = (
        "I could not verify that reply, so I am not quoting any figures. "
        "This needs human review. I have not created a ticket or transferred the call."
    )
    return False, safe_fallback, verdict.model_dump()


def _require_livekit():
    try:
        from livekit.agents import Agent, AgentSession, JobContext, RunContext, WorkerOptions, cli, function_tool
        from livekit.plugins import cartesia, deepgram, openai, silero, turn_detector
    except ImportError as exc:
        raise RuntimeError(
            "LiveKit voice dependencies are not installed in this environment. "
            "Install with: pip install '.[livekit]'"
        ) from exc
    return Agent, AgentSession, JobContext, RunContext, WorkerOptions, cli, function_tool, cartesia, deepgram, openai, silero, turn_detector


def build_livekit_agents(ledger: ARLedger | None = None):
    """Create the three LiveKit agent classes for one ledger."""
    Agent, _, _, RunContext, _, _, function_tool, *_ = _require_livekit()
    ar_ledger = ledger or ARLedger()
    rag_cache = VoiceAgentRAGCache(ar_ledger)
    rag_cache.warm_all()
    policy = ARPolicy()
    judge = ARFaithfulnessJudge()

    class SupervisorEscalationAgent(Agent):
        def __init__(self) -> None:
            super().__init__(
                instructions=(
                    "You are an AI review assistant for a demo accounts receivable workflow, not a "
                    "human supervisor. Explain that the request needs human review. You cannot apply, "
                    "approve, log or save anything, create a ticket, or transfer the call to a person. "
                    "Never say that any of these happened, never give a ticket reference, and never "
                    "state dollar figures."
                )
            )

        async def on_enter(self) -> None:
            state: ARCallState = self.session.userdata
            state.handoff_history.append("SupervisorEscalationAgent")
            await self.session.generate_reply(
                instructions=(
                    f"Say that the request ({state.escalated_reason}) needs human review. "
                    "Say that nothing has been applied or saved, the current balance is unchanged, and "
                    "no ticket has been created and no transfer to a person has been made."
                )
            )

    class FinanceARAgent(Agent):
        def __init__(self) -> None:
            super().__init__(
                instructions=(
                    "You are the finance assistant in a demo accounts receivable workflow. Always call "
                    "`reconcile_invoice` before stating any dollar figure, due date, or late fee, and "
                    "state the as-of date with every balance or fee. Never do mental arithmetic. "
                    "You can only make proposals. With each one, say that nothing has been applied and "
                    "the current balance is unchanged. "
                    "If the caller requests a discount above 5% or >3 installments, call `escalate_to_supervisor`."
                )
            )

        async def on_enter(self) -> None:
            state: ARCallState = self.session.userdata
            state.handoff_history.append("FinanceARAgent")
            if state.invoice_id:
                asyncio.create_task(rag_cache.background_prefetch(state.invoice_id))
            await self.session.generate_reply(
                instructions=f"Greet {state.caller_name} and confirm you are checking invoice {state.invoice_id}."
            )

        @function_tool
        async def reconcile_invoice(self, context: RunContext[ARCallState], invoice_id: str) -> str:
            """Look up one invoice, calculate its figures and check the summary with the judge."""
            # Clear the previous invoice first, so a failed lookup can't leave its ID or balance.
            context.userdata.invoice_id = None
            context.userdata.verified_balance_usd = None
            # Filler speech during the lookup. The judge does not check it.
            self.session.say("One moment while I check the ledger.", allow_interruptions=True)
            inv, cache_hit, _ = rag_cache.fast_lookup(utterance="", explicit_invoice_id=invoice_id)
            if inv is None:
                return INVOICE_NOT_IDENTIFIED

            calc = compute_ar_contract(inv, as_of=date.today())
            summary = (
                f"Invoice {inv.invoice_id} ({inv.customer_name}) | Status: {inv.status.value} | "
                f"Due: {inv.due_date.isoformat()} | Total: ${calc.invoice_total_usd:.2f} | "
                f"Paid: ${calc.amount_paid_usd:.2f} | Late fee and balance as of "
                f"{calc.as_of_date.isoformat()} | Late fee: ${calc.accrued_late_fee_usd:.2f} | "
                f"Verified Balance Due: ${calc.total_balance_due_usd:.2f} (cache_hit={cache_hit})"
            )
            verdict = judge.evaluate(summary, inv, calc, policy)
            if not verdict.passed:
                return (
                    "SUMMARY_NOT_VERIFIED: State no figures. Say that this needs human review and that "
                    "no ticket has been created and no transfer to a person has been made."
                )
            context.userdata.invoice_id = inv.invoice_id
            context.userdata.verified_balance_usd = calc.total_balance_due_usd
            return summary

        @function_tool
        async def escalate_to_supervisor(self, context: RunContext[ARCallState], reason: str):
            """Switch to the AI review assistant. This does not reach a person or save anything."""
            context.userdata.escalated_reason = reason
            return SupervisorEscalationAgent()

    class TriageVoiceAgent(Agent):
        def __init__(self) -> None:
            super().__init__(
                instructions=(
                    "You are the triage assistant in a demo accounts receivable workflow. Greet the "
                    "caller, ask for their name and full invoice number in the format INV-YYYY-NNNN, "
                    "then call `transfer_to_finance_specialist`. Keep turns short for voice."
                )
            )

        async def on_enter(self) -> None:
            self.session.userdata.handoff_history.append("TriageVoiceAgent")
            await self.session.generate_reply(
                instructions="Greet the caller and ask for their name and invoice number."
            )

        @function_tool
        async def transfer_to_finance_specialist(
            self, context: RunContext[ARCallState], caller_name: str, invoice_id: str
        ):
            """Switch to the finance assistant, but only if the ID identifies exactly one invoice."""
            context.userdata.caller_name = caller_name
            context.userdata.invoice_id = None
            context.userdata.verified_balance_usd = None
            inv, _, _ = rag_cache.fast_lookup(utterance="", explicit_invoice_id=invoice_id)
            if inv is None:
                return INVOICE_NOT_IDENTIFIED
            context.userdata.invoice_id = inv.invoice_id
            return FinanceARAgent()

    return TriageVoiceAgent, FinanceARAgent, SupervisorEscalationAgent


async def entrypoint(ctx) -> None:
    """LiveKit worker entrypoint (not run; see the module docstring)."""
    _, AgentSession, _, _, _, _, _, cartesia, deepgram, openai, silero, turn_detector = _require_livekit()
    TriageVoiceAgent, _, _ = build_livekit_agents()

    await ctx.connect()
    session = AgentSession[ARCallState](
        userdata=ARCallState(),
        stt=deepgram.STT(model="nova-3", language="en"),
        llm=openai.LLM(model="gpt-4o-mini", temperature=0.0),
        tts=cartesia.TTS(model="sonic-2"),
        vad=silero.VAD.load(),
        turn_detection=turn_detector.MultilingualModel(),
        allow_interruptions=True,
    )
    await session.start(agent=TriageVoiceAgent(), room=ctx.room)


if __name__ == "__main__":
    _, _, _, _, WorkerOptions, cli, *_ = _require_livekit()
    cli.run_app(WorkerOptions(entrypoint_fnc=entrypoint))
