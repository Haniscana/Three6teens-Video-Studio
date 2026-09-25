"""
Account integration for YouTube and other platforms
"""
import streamlit as st

def render_account_integration():
    """Render account connection interface"""
    st.markdown("### 🔗 Platform Integrations")

    # YouTube Integration
    with st.container():
        st.markdown("#### 📺 YouTube Integration")
        col1, col2 = st.columns([2, 1])

        with col1:
            st.write("Connect your YouTube account to automatically upload videos")
            if st.session_state.get('youtube_connected'):
                st.success("✅ YouTube Connected")
                st.write(f"Channel: {st.session_state.get('youtube_channel', 'Unknown')}")
            else:
                st.warning("⚠️ YouTube Not Connected")

        with col2:
            if not st.session_state.get('youtube_connected'):
                if st.button("🔗 Connect YouTube", key="connect_yt"):
                    # Simulate YouTube OAuth flow
                    st.session_state.youtube_connected = True
                    st.session_state.youtube_channel = "Three6teens Productions"
                    st.success("YouTube account connected successfully!")
                    st.rerun()
            else:
                if st.button("🚫 Disconnect", key="disconnect_yt"):
                    st.session_state.youtube_connected = False
                    st.session_state.youtube_channel = None
                    st.rerun()

    # Other Platforms
    platforms = [
        {"name": "TikTok", "icon": "🎵", "connected": st.session_state.get('tiktok_connected', False)},
        {"name": "Instagram", "icon": "📸", "connected": st.session_state.get('instagram_connected', False)},
        {"name": "Rumble", "icon": "🌐", "connected": st.session_state.get('rumble_connected', False)},
    ]

    for platform in platforms:
        with st.container():
            col1, col2 = st.columns([2, 1])
            with col1:
                status = "✅ Connected" if platform['connected'] else "⚠️ Not Connected"
                st.write(f"{platform['icon']} **{platform['name']}** - {status}")
            with col2:
                if not platform['connected']:
                    if st.button(f"Connect {platform['name']}", key=f"connect_{platform['name']}"):
                        st.session_state[f"{platform['name'].lower()}_connected"] = True
                        st.success(f"{platform['name']} connected!")
                        st.rerun()
                else:
                    if st.button(f"Disconnect", key=f"disconnect_{platform['name']}"):
                        st.session_state[f"{platform['name'].lower()}_connected"] = False
                        st.rerun()

def get_connected_platforms():
    """Get list of connected platforms"""
    platforms = []
    if st.session_state.get('youtube_connected'):
        platforms.append('youtube')
    if st.session_state.get('tiktok_connected'):
        platforms.append('tiktok')
    if st.session_state.get('instagram_connected'):
        platforms.append('instagram')
    if st.session_state.get('rumble_connected'):
        platforms.append('rumble')
    return platforms