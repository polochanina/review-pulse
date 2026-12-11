"""The editable-instructions block used on the Reply inbox and Social posts pages."""

from __future__ import annotations

import streamlit as st

from reviewpulse.services.ui.common import api


def prompt_editor(location_key: str, kind: str, title: str):
    path = f"/locations/{location_key}/prompts/{kind}"
    current = api("GET", path)
    # A new widget key after Reset makes the text area show the default again.
    version_key = f"prompt-version-{kind}-{location_key}"
    widget = f"prompt-{kind}-{location_key}-{st.session_state.get(version_key, 0)}"
    label = f"{title} ({'customised' if current['is_custom'] else 'default'})"
    with st.expander(f"⚙️ {label}"):
        text = st.text_area(
            "Your instructions",
            current["instructions"],
            key=widget,
            height=150,
            help="Used for the next draft you generate. Saved separately for each café.",
        )
        save, reset, _ = st.columns([1, 1, 3])
        if save.button("Save", key=f"save-{widget}", type="primary", use_container_width=True):
            if text.strip():
                api("PUT", path, json={"instructions": text})
                st.rerun()
            st.warning("Instructions can't be empty. Use Reset to go back to the default.")
        if reset.button(
            "Reset to default", key=f"reset-{widget}", disabled=not current["is_custom"], use_container_width=True
        ):
            api("DELETE", path)
            st.session_state[version_key] = st.session_state.get(version_key, 0) + 1
            st.rerun()
        # Not a nested expander: Streamlit doesn't allow expanders inside expanders.
        st.markdown("**🔒 System prompt**")
        st.caption("These rules always apply and override your instructions:")
        st.code(current["locked_rules"], language=None, wrap_lines=True)
