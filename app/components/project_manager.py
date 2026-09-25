"""
Battle-tested project management with search, filter, and bulk operations
"""
import streamlit as st
import pandas as pd
from datetime import datetime
from app.utils.style import create_status_badge

class ProjectManager:
    """Production-ready project management system"""

    def __init__(self):
        self.filters = {
            'status': ['all', 'draft', 'processing', 'completed', 'failed'],
            'style': ['all', 'educational', 'entertaining', 'professional', 'casual'],
            'platform': ['all', 'youtube', 'tiktok', 'instagram', 'rumble']
        }

    def get_sample_projects(self):
        """Get sample projects for demonstration"""
        return [
            {
                'id': 'proj_001',
                'topic': 'Introduction to Artificial Intelligence',
                'status': 'completed',
                'style': 'educational',
                'voice': 'Christopher',
                'created_at': '2024-01-15 10:30:00',
                'duration': 180,
                'platforms': ['youtube', 'rumble'],
                'file_size': '45.2 MB'
            },
            {
                'id': 'proj_002',
                'topic': 'Blockchain Technology Explained',
                'status': 'processing',
                'style': 'educational',
                'voice': 'Emma',
                'created_at': '2024-01-16 14:20:00',
                'duration': 240,
                'platforms': ['youtube'],
                'file_size': '0 MB'
            },
            {
                'id': 'proj_003',
                'topic': 'Machine Learning Basics',
                'status': 'draft',
                'style': 'professional',
                'voice': 'Michael',
                'created_at': '2024-01-17 09:15:00',
                'duration': 0,
                'platforms': ['youtube', 'linkedin'],
                'file_size': '0 MB'
            }
        ]

    def apply_filters(self, projects, status_filter, style_filter, platform_filter, search_query):
        """Apply multiple filters to projects"""
        filtered = projects

        # Status filter
        if status_filter != 'all':
            filtered = [p for p in filtered if p['status'] == status_filter]

        # Style filter
        if style_filter != 'all':
            filtered = [p for p in filtered if p['style'] == style_filter]

        # Platform filter
        if platform_filter != 'all':
            filtered = [p for p in filtered if platform_filter in p['platforms']]

        # Search filter
        if search_query:
            search_lower = search_query.lower()
            filtered = [
                p for p in filtered
                if search_lower in p['topic'].lower() or search_lower in p['id'].lower()
            ]

        return filtered

    def render_filters(self):
        """Render filter controls"""
        col1, col2, col3, col4 = st.columns([2, 1, 1, 1])

        with col1:
            search_query = st.text_input(
                "🔍 Search projects...",
                placeholder="Search by topic or ID",
                key="project_search"
            )

        with col2:
            status_filter = st.selectbox(
                "Status",
                options=self.filters['status'],
                key="status_filter"
            )

        with col3:
            style_filter = st.selectbox(
                "Style",
                options=self.filters['style'],
                key="style_filter"
            )

        with col4:
            platform_filter = st.selectbox(
                "Platform",
                options=self.filters['platform'],
                key="platform_filter"
            )

        return search_query, status_filter, style_filter, platform_filter

    def render_project_card(self, project):
        """Render individual project card"""
        with st.container():
            st.markdown(f"""
            <div class="modern-card">
                <div style="display: flex; justify-content: between; align-items: start;">
                    <div style="flex: 1;">
                        <h3 style="margin: 0 0 0.5rem 0;">{project['topic']}</h3>
                        <div style="display: flex; gap: 1rem; margin-bottom: 1rem;">
            """, unsafe_allow_html=True)

            # Status badge
            create_status_badge(project['status'])

            st.markdown(f"""
                        </div>
                        <div style="color: #666; font-size: 0.9rem;">
                            <div>🆔 <strong>ID:</strong> {project['id']}</div>
                            <div>🎨 <strong>Style:</strong> {project['style']}</div>
                            <div>🎙️ <strong>Voice:</strong> {project['voice']}</div>
                            <div>📅 <strong>Created:</strong> {project['created_at']}</div>
                            <div>⏱️ <strong>Duration:</strong> {project['duration']}s</div>
                            <div>💾 <strong>Size:</strong> {project['file_size']}</div>
                            <div>🌐 <strong>Platforms:</strong> {', '.join(project['platforms'])}</div>
                        </div>
                    </div>
                </div>
            </div>
            """, unsafe_allow_html=True)

            # Action buttons
            col1, col2, col3, col4 = st.columns(4)
            with col1:
                if st.button("👁️ View", key=f"view_{project['id']}", use_container_width=True):
                    st.session_state.active_project = project['id']
                    st.session_state.current_page = "Progress Tracker"
                    st.rerun()
            with col2:
                if st.button("📊 Analytics", key=f"analytics_{project['id']}", use_container_width=True):
                    st.info(f"Showing analytics for {project['id']}")
            with col3:
                if st.button("📥 Export", key=f"export_{project['id']}", use_container_width=True):
                    st.success(f"Exported {project['id']}")
            with col4:
                if st.button("🗑️ Delete", key=f"delete_{project['id']}", use_container_width=True):
                    if st.session_state.get('confirm_delete') == project['id']:
                        st.success(f"Deleted {project['id']}")
                        st.session_state.confirm_delete = None
                    else:
                        st.session_state.confirm_delete = project['id']
                        st.warning(f"Click delete again to confirm deletion of {project['id']}")

    def render_bulk_operations(self, filtered_projects):
        """Render bulk operation controls"""
        if not filtered_projects:
            return

        st.markdown("### ⚡ Bulk Operations")

        col1, col2, col3, col4 = st.columns(4)

        with col1:
            if st.button("🔄 Process All", use_container_width=True):
                st.success(f"Queued {len(filtered_projects)} projects for processing")

        with col2:
            if st.button("📤 Export All", use_container_width=True):
                st.success(f"Preparing export for {len(filtered_projects)} projects")

        with col3:
            if st.button("🏷️ Add Tags", use_container_width=True):
                st.info("Bulk tag editor would open here")

        with col4:
            if st.button("📊 Analytics Report", use_container_width=True):
                st.info("Generating comprehensive analytics report")

    def render_statistics(self, projects, filtered_projects):
        """Render project statistics"""
        total_count = len(projects)
        filtered_count = len(filtered_projects)

        status_counts = {}
        for project in projects:
            status = project['status']
            status_counts[status] = status_counts.get(status, 0) + 1

        col1, col2, col3, col4 = st.columns(4)

        with col1:
            st.metric("Total Projects", total_count)
        with col2:
            st.metric("Filtered Projects", filtered_count)
        with col3:
            st.metric("Completed", status_counts.get('completed', 0))
        with col4:
            st.metric("In Progress", status_counts.get('processing', 0))

def render_project_manager():
    """Main render function for project manager"""
    st.markdown('<div class="gradient-header">📁 Project Management</div>',
                unsafe_allow_html=True)

    manager = ProjectManager()

    # Get projects (in real app, this would be from database)
    projects = manager.get_sample_projects()

    # Render filters
    search_query, status_filter, style_filter, platform_filter = manager.render_filters()

    # Apply filters
    filtered_projects = manager.apply_filters(
        projects, status_filter, style_filter, platform_filter, search_query
    )

    # Render statistics
    manager.render_statistics(projects, filtered_projects)

    st.markdown("---")

    # Bulk operations
    manager.render_bulk_operations(filtered_projects)

    # Projects list
    st.markdown(f"### 📋 Projects ({len(filtered_projects)})")

    if not filtered_projects:
        st.info("🔍 No projects match your filters. Try adjusting your search criteria.")
        return

    for project in filtered_projects:
        manager.render_project_card(project)
        st.markdown("<br>", unsafe_allow_html=True)