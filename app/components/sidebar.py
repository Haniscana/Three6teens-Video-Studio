"""
Modern sidebar navigation for Three6teens Aura Engine - UPDATED
"""
import streamlit as st
from .account_integration import get_connected_platforms


def render_sidebar():
    """Render electric cyber sidebar navigation"""
    with st.sidebar:
        st.markdown("""
        <div style="text-align: center; padding: 2rem 0;">
            <div style="font-size: 2.5rem; margin-bottom: 0.5rem;">⚡</div>
            <h2 style="background: linear-gradient(90deg, #60a5fa, #3b82f6); -webkit-background-clip: text; -webkit-text-fill-color: transparent; margin-bottom: 2rem;">Three6teens Aura</h2>
        </div>
        """, unsafe_allow_html=True)

        # Navigation menu - UPDATED with new pages
        menu_items = [
            {"icon": "📊", "label": "Aura Dashboard", "key": "Dashboard"},
            {"icon": "🎥", "label": "Create Project", "key": "Create Project"},
            {"icon": "📁", "label": "Manage Projects", "key": "Manage Projects"},
            {"icon": "⚡", "label": "Progress Tracker", "key": "Progress Tracker"},
            {"icon": "🎬", "label": "Video Gallery", "key": "Video Gallery"},  # NEW
            {"icon": "🔗", "label": "Account Integrations", "key": "Account Integrations"}  # NEW
        ]

        for item in menu_items:
            is_active = st.session_state.current_page == item["key"]
            active_class = "active" if is_active else ""

            if st.button(
                    f"{item['icon']} {item['label']}",
                    key=f"nav_{item['key']}",
                    use_container_width=True,
                    type="primary" if is_active else "secondary"
            ):
                st.session_state.current_page = item["key"]
                st.rerun()

        # Connected platforms status
        st.markdown("---")
        st.markdown("### 🌐 Connected Platforms")
        connected = get_connected_platforms()
        if connected:
            for platform in connected:
                st.write(f"✅ {platform.title()}")
        else:
            st.write("⚠️ No platforms connected")

        # Quick actions
        st.markdown("---")
        st.markdown("### ⚡ Quick Actions")

        if st.button("🔄 Refresh All", use_container_width=True):
            st.rerun()

        if st.button("🗑️ Clear Cache", use_container_width=True):
            st.cache_data.clear()
            st.success("Aura Cache Cleared!")