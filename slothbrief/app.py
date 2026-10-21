"""Streamlit interface for SlothBrief: Local-first overnight group chat digests."""

from datetime import datetime
from pathlib import Path

import streamlit as st

from slothbrief.actions import extract_action_items
from slothbrief.metrics import calculate_metrics
from slothbrief.noise_filter import filter_messages
from slothbrief.parser import parse_whatsapp_export
from slothbrief.store import ChatStore
from slothbrief.summarizer import summarize_messages

st.set_page_config(page_title="SlothBrief 🌙", page_icon="🦥", layout="wide")

st.title("🦥 SlothBrief")
st.subheader("Read your group chats overnight so you don't have to.")
st.caption("Built for Hacktoberfest 2026: Week 3 (Slow & Steady) · Powered 100% locally by Google Gemma")

tab_digest, tab_history = st.tabs(["🌅 Morning Digest", "📚 Saved Digests History"])

with st.sidebar:
    st.header("⚙️ Settings")
    user_name = st.text_input("Your Name / Nicknames", value="Ishaan, Ishu", help="Comma-separated. Messages mentioning these or asking you questions will be flagged under 'Needs You'.")
    user_names = [n.strip() for n in user_name.split(",") if n.strip()]

    group_name = st.text_input("Group Name", value="CS302 - Data Structures")
    st.markdown("---")
    st.markdown("**🔒 Privacy Guarantee**")
    st.caption("All inference and parsing runs 100% on localhost via Ollama (Gemma 3). Zero messages or personal data ever leave this computer.")

with tab_digest:
    sample_dir = Path(__file__).resolve().parent.parent / "sample_data"
    sample_files = list(sample_dir.glob("*.txt")) if sample_dir.exists() else []

    col_up, col_sample = st.columns([2, 1])

    with col_up:
        uploaded = st.file_uploader(
            "Upload a WhatsApp chat export (.txt)",
            type=["txt"],
            help="In WhatsApp, open any group → More → Export chat (Without Media). Upload the .txt file here.",
        )

    with col_sample:
        st.write("**Or test with sample data:**")
        sample_options = ["None"] + [f.name for f in sample_files]
        selected_sample = st.selectbox("Select demo chat", sample_options)

    if uploaded is not None:
        try:
            st.session_state["chat_text"] = uploaded.getvalue().decode("utf-8-sig")
            st.session_state["chat_filename"] = uploaded.name
        except UnicodeDecodeError:
            st.error("Couldn't decode this export as UTF-8. Please save it as a UTF-8 text file.")
    elif selected_sample != "None":
        chosen_path = sample_dir / selected_sample
        st.session_state["chat_text"] = chosen_path.read_text(encoding="utf-8")
        st.session_state["chat_filename"] = selected_sample

    chat_text = st.session_state.get("chat_text")

    if chat_text:
        st.divider()
        st.caption(f"Loaded: `{st.session_state.get('chat_filename', 'chat export')}`")

        try:
            parsed_messages = parse_whatsapp_export(chat_text)
        except ValueError as exc:
            st.error(f"Couldn't parse this chat export: {exc}")
            st.stop()

        filtered = filter_messages(parsed_messages, names=user_names)
        kept_messages = filtered.kept
        skipped_messages = filtered.skipped

        metrics = calculate_metrics(parsed_messages, kept_messages, skipped_messages)

        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Total Messages", metrics.total_messages)
        m2.metric("Kept for Digest", metrics.kept_messages)
        m3.metric("Noise Filtered", f"{metrics.noise_reduction_percent}% ({metrics.skipped_messages} msgs)")
        m4.metric("☕ Time Saved", f"~{metrics.minutes_saved} min", help="Calculated based on average reading speed of 200 words/min")

        with st.expander("🔍 Preview filtered messages (noise dropped)"):
            st.caption(f"{len(skipped_messages)} messages identified as noise (greetings, forwarded stickers, reactions):")
            for msg in skipped_messages[:30]:
                st.write(f"- *{msg.sender}:* {msg.text}")
            if len(skipped_messages) > 30:
                st.caption(f"... and {len(skipped_messages) - 30} more.")

        if not kept_messages:
            st.warning("All messages were filtered as noise. No meaningful content left.")
        else:
            if st.button("🦥 Generate Morning Brief", type="primary"):
                with st.spinner("Channeling your inner sloth... Gemma is reading so you don't have to..."):
                    try:
                        summary = summarize_messages(kept_messages)
                        actions = extract_action_items(kept_messages, user_names=user_names)
                        st.session_state["latest_digest"] = {
                            "group": group_name.strip() or "My Group",
                            "summary": summary,
                            "actions": actions,
                            "metrics": metrics,
                            "kept_messages": kept_messages,
                            "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                        }
                    except Exception as exc:
                        st.error("Digest generation failed. Check that Ollama is running and gemma3:4b is pulled.")
                        st.exception(exc)

        digest = st.session_state.get("latest_digest")
        if digest:
            st.divider()
            st.subheader(f"☕ Morning Brief: {digest['group']}")
            st.caption(f"Generated at {digest['generated_at']} · {len(digest['kept_messages'])} meaningful messages processed")

            # 1. NEEDS YOU SECTION
            st.markdown("### 🚨 Needs You")
            needs_you_items = digest["actions"].needs_you
            if needs_you_items:
                for item in needs_you_items:
                    with st.container(border=True):
                        cols = st.columns([3, 1])
                        with cols[0]:
                            tags_list = item.tags if item.tags else [item.category.upper()]
                            cat_badge = " · ".join(f"🏷️ {t}" for t in tags_list)
                            st.markdown(f"**{cat_badge}**: {item.task}")
                            st.caption(f"From: **{item.owner}** | Source: *\"{item.evidence}\"*")
                        with cols[1]:
                            if item.deadline:
                                st.info(f"**Due:** {item.deadline}")
                            if item.amount:
                                st.warning(f"**Amount:** {item.amount}")
            else:
                st.success("🎉 Nothing specifically requires your attention! Sit back and relax.")

            # 2. GROUP SUMMARY
            st.markdown("### 📝 Group Update")
            st.info(digest["summary"].summary)

            if digest["summary"].important_points:
                st.markdown("**Key Highlights:**")
                for pt in digest["summary"].important_points:
                    st.markdown(f"- {pt}")

            # 3. TEAM COMMITMENTS
            team_actions = digest["actions"].action_items
            if team_actions:
                st.markdown("### 🤝 Team Commitments & Follow-ups")
                for act in team_actions:
                    owner_text = f"**{act.owner}**" if act.owner else "Unassigned"
                    st.markdown(f"- {owner_text}: {act.task}")
                    st.caption(f"Evidence: \"{act.evidence}\"")

            # Grounding filter stats
            if digest["actions"].unsupported_items_dropped > 0:
                st.caption(f"🛡️ Grounding Guard: Dropped {digest['actions'].unsupported_items_dropped} unverified hallucinations.")

            # Save to history button
            if st.button("💾 Save Digest to History"):
                store = ChatStore()
                inserted = store.import_messages(digest["group"], digest["kept_messages"])
                unproc = store.get_unprocessed(digest["group"])
                message_ids = [row.id for row in unproc] or [1]
                store.save_digest(
                    digest["group"],
                    summary=digest["summary"].summary,
                    message_ids=message_ids,
                    metrics=digest["metrics"].to_dict(),
                )
                st.success("Saved to local SQLite database!")

with tab_history:
    st.header("Local Digest History")
    store = ChatStore()
    history = store.get_digest_history(group_name)

    if not history:
        st.info("No saved digests yet for this group. Run a brief and click 'Save Digest to History'!")
    else:
        for entry in history:
            with st.expander(f"📅 {entry['created_at'].strftime('%Y-%m-%d %H:%M:%S')} - {group_name}"):
                st.markdown(f"**Summary:**\n{entry['summary']}")
                metrics_data = entry.get("metrics", {})
                if metrics_data:
                    c1, c2, c3 = st.columns(3)
                    c1.write(f"**Total Messages:** {metrics_data.get('total_messages', 'N/A')}")
                    c2.write(f"**Noise Skipped:** {metrics_data.get('noise_reduction_percent', 'N/A')}%")
                    c3.write(f"**Time Saved:** ~{metrics_data.get('minutes_saved', 'N/A')} min")
