"""
Video player and preview component
"""
import streamlit as st
import os
from pathlib import Path

def render_video_player(project):
    """Render video player for a project"""
    if project.get('video_path') and os.path.exists(project['video_path']):
        st.markdown("### 🎬 Video Preview")

        # Video player
        video_file = open(project['video_path'], 'rb')
        video_bytes = video_file.read()

        st.video(video_bytes)

        # Video details
        col1, col2, col3 = st.columns(3)
        with col1:
            st.metric("Duration", f"{project.get('duration', 0)}s")
        with col2:
            st.metric("Quality", project.get('quality', '1080p'))
        with col3:
            st.metric("Size", f"{project.get('file_size_mb', 0)} MB")

        # Distribution options
        if st.session_state.get('youtube_connected'):
            if st.button("📤 Upload to YouTube", use_container_width=True):
                # Simulate upload process
                with st.spinner("Uploading to YouTube..."):
                    import time
                    time.sleep(2)
                    st.success("✅ Video uploaded to YouTube successfully!")

        return True
    else:
        st.info("🎥 Video not yet generated. Complete the project to view the video.")
        return False

def render_video_gallery():
    """Render gallery of all created videos"""
    projects = st.session_state.get('projects', [])
    video_projects = [p for p in projects if p.get('status') == 'completed']

    if not video_projects:
        st.info("📭 No videos created yet. Start by creating your first project!")
        return

    st.markdown("### 🎬 Video Gallery")

    for project in video_projects:
        with st.expander(f"🎥 {project.get('topic', 'Untitled')} - {project.get('created_at', '')}", expanded=False):
            col1, col2 = st.columns([2, 1])

            with col1:
                # Video preview or thumbnail
                if project.get('video_path') and os.path.exists(project['video_path']):
                    try:
                        video_file = open(project['video_path'], 'rb')
                        video_bytes = video_file.read()
                        st.video(video_bytes)
                    except Exception as e:
                        st.error(f"Could not load video: {e}")
                else:
                    st.image("https://via.placeholder.com/400x225/1f2937/ffffff?text=Video+Preview",
                            caption="Video will appear here after generation")

            with col2:
                st.write(f"**Topic:** {project.get('topic', 'N/A')}")
                st.write(f"**Duration:** {project.get('duration', 0)}s")
                st.write(f"**Created:** {project.get('created_at', 'N/A')}")
                st.write(f"**Status:** {project.get('status', 'N/A')}")

                # Quick actions
                if st.button("👁️ View Details", key=f"view_{project.get('id')}"):
                    st.session_state.active_project = project.get('id')
                    st.session_state.current_page = "Progress Tracker"
                    st.rerun()

                if st.button("📤 Distribute", key=f"dist_{project.get('id')}"):
                    st.session_state.active_project = project.get('id')
                    st.info("Redirecting to distribution...")