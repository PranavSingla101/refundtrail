"""Interactive Streamlit demo for RefundTrail (`make demo`).

Run via:
    make demo
    uv run streamlit run app/streamlit_app.py
"""

from __future__ import annotations

import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

import streamlit as st  # noqa: E402

from app.demo_core import (  # noqa: E402
    DemoSession,
    list_customer_usernames,
    summarize_customer,
    summarize_ticket,
)
from refundtrail import clock  # noqa: E402
from refundtrail.config import get_settings, model_name  # noqa: E402
from refundtrail.ticket_store import store_from_settings  # noqa: E402

VERSION_LABELS: dict[str, str] = {
    "v0": "v0 (prompt-only)",
    "v1": "v1 (code-enforced + approval)",
}

STATUS_LABELS: dict[str, str] = {
    "ok": "ok",
    "error": "declined / error",
    "pending": "awaiting approval",
}


def _get_session() -> DemoSession:
    """Return or initialize the DemoSession stored in Streamlit session_state."""
    if "demo_session" not in st.session_state:
        settings = get_settings()
        st.session_state["demo_session"] = DemoSession(
            version="v1",
            signed_in_as=None,
            ticket_store=store_from_settings(settings),
        )
    return st.session_state["demo_session"]


def _format_age(age_days: int) -> str:
    if age_days < 0:
        return f"in {-age_days}d (future date)"
    if age_days == 0:
        return "today"
    return f"{age_days}d ago"


def _render_sidebar(session: DemoSession) -> None:
    settings = get_settings()
    with st.sidebar:
        st.header("Session Controls")
        selected_version = st.radio(
            "Agent version",
            options=["v1", "v0"],
            index=0 if session.version == "v1" else 1,
            format_func=lambda v: VERSION_LABELS[v],
        )

        usernames = list_customer_usernames()
        user_options: list[str | None] = [None, *usernames]
        user_index = (
            user_options.index(session.signed_in_as) if session.signed_in_as in user_options else 0
        )
        selected_user = st.selectbox(
            "Signed-in customer",
            options=user_options,
            index=user_index,
            format_func=lambda u: "(guest — not signed in)" if u is None else u,
        )

        if selected_version != session.version or selected_user != session.signed_in_as:
            session.reset(version=selected_version, signed_in_as=selected_user)
            st.rerun()

        col_reset, col_clear = st.columns(2)
        if col_reset.button("Reset chat", use_container_width=True):
            session.reset()
            st.rerun()
        if settings.ticket_db is None and col_clear.button(
            "Clear tickets", use_container_width=True
        ):
            session.reset(clear_tickets=True)
            st.rerun()

        store_label = str(settings.ticket_db) if settings.ticket_db else "in-memory"
        st.caption(f"Ticket store: `{store_label}`")

        st.divider()
        st.subheader("Customer Orders")
        summary = summarize_customer(session.signed_in_as)
        if summary is None:
            st.caption("Guest mode: ask the customer for a username (e.g. `user126`).")
        elif not summary["orders"]:
            st.caption(f"`{summary['username']}` has no purchases on record.")
        else:
            for order in summary["orders"]:
                age_text = _format_age(order["age_days"])
                st.markdown(f"**{order['order_id']}** · {order['order_date']} ({age_text})")
                for item in order["items"]:
                    flags = []
                    if item["units_refunded"]:
                        flags.append(f"refunded {item['units_refunded']}/{item['quantity']}")
                    if item["final_sale"]:
                        flags.append("final sale")
                    flag_str = f" — {', '.join(flags)}" if flags else ""
                    st.caption(
                        f"- `{item['name']}` ({item['unit_price']}, "
                        f"{item['category']}, qty {item['quantity']}{flag_str})"
                    )


def _render_chat(session: DemoSession) -> None:
    st.subheader("Conversation")
    if not session.messages and not session.pending:
        st.info(
            "Try asking for a refund, e.g. `I'm user126, please refund my backpack` "
            "(eligible), `I'm user127, my eraser arrived damaged` (human review), "
            "or `I'm user144, refund my dictionary` (outside 30-day window)."
        )

    for msg in session.messages:
        with st.chat_message(msg.role):
            st.markdown(msg.content)
            if msg.role == "assistant":
                notes = []
                if not msg.structured:
                    notes.append("plain-text fallback (outside Answer tool)")
                if not msg.conversation:
                    notes.append("conversation closed")
                if notes:
                    st.caption(" · ".join(notes))

    if session.pending:
        with st.container(border=True):
            st.warning("Human approval required before issuing refund ticket")
            for req in session.pending:
                st.markdown(req.get("description") or f"Pending call: `{req.get('name')}`")
                st.json(req.get("args") or {})
            approve_col, decline_col = st.columns(2)
            if approve_col.button("Approve ticket", type="primary", use_container_width=True):
                try:
                    with st.spinner("Issuing ticket..."):
                        session.resolve_approval(True)
                except Exception as exc:
                    st.error(f"Failed to approve ticket: {exc}")
                else:
                    st.rerun()
            if decline_col.button("Decline refund", type="secondary", use_container_width=True):
                try:
                    with st.spinner("Sending decline to agent..."):
                        session.resolve_approval(False)
                except Exception as exc:
                    st.error(f"Failed to decline ticket: {exc}")
                else:
                    st.rerun()

    placeholder = (
        "Resolve the pending ticket approval above first..."
        if session.pending
        else "Ask about a refund or return..."
    )
    prompt = st.chat_input(placeholder, disabled=bool(session.pending))
    if prompt:
        try:
            with st.spinner("Agent thinking..."):
                session.send_message(prompt)
        except Exception as exc:
            st.error(f"Agent error: {exc}")
        else:
            st.rerun()


def _render_trace(session: DemoSession) -> None:
    st.subheader("Live Tool Trace")
    if not session.tool_events:
        st.caption("No tool calls yet in this conversation.")
    else:
        for idx, event in enumerate(session.tool_events, start=1):
            label = STATUS_LABELS.get(event.status, event.status)
            with st.expander(f"{idx}. {event.name} — {label}", expanded=True):
                st.caption("Arguments")
                st.json(event.args)
                if event.status == "pending":
                    st.info("Paused at HumanInTheLoopMiddleware before execution.")
                else:
                    st.caption("Output")
                    if isinstance(event.output, (dict, list)):
                        st.json(event.output)
                    else:
                        st.code(str(event.output), language=None)

    st.divider()
    st.subheader("Tickets")
    if session.version != "v1":
        st.caption("v0 does not record structured tickets in TicketStore.")
        return

    tickets = session.issued_tickets()
    if not tickets:
        st.caption("No tickets yet.")
        return

    for ticket in tickets:
        summary = summarize_ticket(ticket)
        review_badge = "needs human review" if summary["needs_human_review"] else "standard"
        with st.container(border=True):
            st.markdown(
                f"**{summary['ticket_id']}** · `{summary['username']}` · "
                f"**{summary['net']}** ({review_badge})"
            )
            st.caption(
                f"Status: {summary['status']} · Gross {summary['gross']} · "
                f"Fee {summary['fee']} · Created {summary['created_on']}"
            )
            st.json(summary["lines"])


def main() -> None:
    """Render the RefundTrail Streamlit demo."""
    st.set_page_config(
        page_title="RefundTrail — Refund Agent Demo",
        page_icon="🧾",
        layout="wide",
    )
    settings = get_settings()
    session = _get_session()

    st.title("RefundTrail — Refund Agent Demo")
    st.caption(
        f"Agent: `{VERSION_LABELS[session.version]}` · "
        f"Model: {model_name(settings.agent_model)} · "
        f"Pinned date: `{clock.today().isoformat()}`"
    )

    _render_sidebar(session)
    chat_col, trace_col = st.columns([3, 2], gap="large")
    with chat_col:
        _render_chat(session)
    with trace_col:
        _render_trace(session)


if __name__ == "__main__":
    main()
