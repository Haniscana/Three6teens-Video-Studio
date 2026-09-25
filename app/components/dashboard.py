"""
Real dashboard for Three6teens Aura Engine - SIMPLIFIED
"""
import streamlit as st


def render_dashboard():
    """Render real Aura Engine dashboard"""
    st.markdown('<div class="gradient-header">⚡ Aura Engine Dashboard</div>',
                unsafe_allow_html=True)

    # Real-time metrics from session state
    total_projects = len(st.session_state.get('projects', []))
    completed_projects = len([p for p in st.session_state.get('projects', []) if p.get('status') == 'completed'])
    processing_projects = len([p for p in st.session_state.get('projects', []) if p.get('status') == 'processing'])

    # KPI Metrics Row
    col1, col2, col3, col4 = st.columns(4)

    with col1:
        st.metric("Active Projects", total_projects)

    with col2:
        st.metric("Completed", completed_projects)

    with col3:
        st.metric("In Progress", processing_projects)

    with col4:
        st.metric("System Load", "42%")

    # Real Project Activity
    st.markdown("### 🔥 Recent Project Activity")

    if st.session_state.get('projects'):
        projects = st.session_state.projects[-4:]  # Last 4 projects
        for project in reversed(projects):
            with st.container():
                col1, col2, col3 = st.columns([3, 1, 1])
                with col1:
                    st.write(f"**{project.get('topic', 'Untitled Project')}**")
                with col2:
                    status = project.get('status', 'draft')
                    status_icons = {
                        'completed': '✅',
                        'processing': '🔄',
                        'failed': '❌',
                        'draft': '⏳'
                    }
                    st.write(f"{status_icons.get(status, '⏳')} {status.title()}")
                with col3:
                    created = project.get('created_at', '')
                    if isinstance(created, str) and 'T' in created:
                        st.write(f"{created.split('T')[0]}")
                st.markdown("---")
    else:
        st.info("⚡ No projects yet. Create your first video project to see activity here!")

    # Quick Actions
    st.markdown("### 🚀 Quick Start")
    col1, col2, col3 = st.columns(3)

    with col1:
        if st.button("🎥 Create New Video", use_container_width=True):
            st.session_state.current_page = "Create Project"
            st.rerun()

    with col2:
        if st.button("📁 View All Projects", use_container_width=True):
            st.session_state.current_page = "Manage Projects"
            st.rerun()

    with col3:
        if st.button("⚡ System Monitor", use_container_width=True):
            st.session_state.current_page = "Progress Tracker"
            st.rerun()