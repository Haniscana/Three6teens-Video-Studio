"""
Modern project creation interface with validation and preview
"""
import streamlit as st
import uuid
from datetime import datetime
from app.utils.style import create_status_badge

class ProjectCreator:
    """Battle-tested project creation with validation"""

    def __init__(self):
        self.required_fields = ['topic', 'style', 'voice']
        self.default_values = {
            'topic': '',
            'style': 'educational',
            'voice': 'Christopher',
            'background_music': True,
            'platforms': ['youtube'],
            'quality': '1080p'
        }

    def validate_topic(self, topic):
        """Robust topic validation"""
        if not topic or len(topic.strip()) == 0:
            return False, "Topic cannot be empty"
        if len(topic) < 5:
            return False, "Topic must be at least 5 characters"
        if len(topic) > 200:
            return False, "Topic must be less than 200 characters"
        return True, "Valid topic"

    def validate_script(self, script_text, uploaded_file):
        """Validate script input"""
        if not script_text and not uploaded_file:
            return False, "Either enter script text or upload a file"
        if script_text and len(script_text) < 50:
            return False, "Script text must be at least 50 characters"
        return True, "Valid script input"

    def create_project_data(self, form_data):
        """Create structured project data"""
        project_id = str(uuid.uuid4())

        return {
            'id': project_id,
            'topic': form_data['topic'],
            'style': form_data['style'],
            'voice': form_data['voice'],
            'background_music': form_data['background_music'],
            'platforms': form_data['platforms'],
            'quality': form_data['quality'],
            'script_text': form_data.get('script_text', ''),
            'created_at': datetime.now().isoformat(),
            'status': 'draft',
            'estimated_duration': self.estimate_duration(form_data['script_text'])
        }

    def estimate_duration(self, script_text):
        """Estimate video duration from script"""
        if not script_text:
            return 0
        word_count = len(script_text.split())
        return max(30, min(600, word_count // 3))  # 3 words per second

    def render_creation_form(self):
        """Render the project creation form"""
        with st.form("project_creation_form", clear_on_submit=True):
            st.markdown("### 🎬 Project Details")

            # Topic Input
            topic = st.text_input(
                "🎯 Video Topic *",
                placeholder="Enter your video topic (e.g., 'Introduction to AI')",
                help="Be specific and descriptive for better AI results"
            )

            # Style Selection
            col1, col2 = st.columns(2)
            with col1:
                style = st.selectbox(
                    "🎨 Video Style *",
                    options=['educational', 'entertaining', 'professional', 'casual', 'dramatic'],
                    help="Choose the tone and style of your video"
                )

            with col2:
                voice = st.selectbox(
                    "🎙️ Voice Style *",
                    options=['Christopher', 'Emma', 'Michael', 'Sophia', 'David'],
                    help="Select AI voice personality"
                )

            # Script Input
            st.markdown("### 📝 Script Content")
            script_option = st.radio(
                "Script Input Method:",
                options=['Write Script', 'Upload Script File'],
                horizontal=True
            )

            script_text = ""
            uploaded_file = None

            if script_option == 'Write Script':
                script_text = st.text_area(
                    "✍️ Enter your script:",
                    placeholder="Start typing your video script here...",
                    height=200,
                    help="Write engaging content for your video. Minimum 50 characters."
                )
            else:
                uploaded_file = st.file_uploader(
                    "📁 Upload script file",
                    type=['txt', 'docx', 'pdf'],
                    help="Supported formats: TXT, DOCX, PDF"
                )

            # Advanced Settings
            with st.expander("⚙️ Advanced Settings"):
                col1, col2, col3 = st.columns(3)

                with col1:
                    background_music = st.checkbox(
                        "🎵 Background Music",
                        value=True,
                        help="Add ambient background music"
                    )

                with col2:
                    quality = st.selectbox(
                        "📹 Video Quality",
                        options=['720p', '1080p', '4K'],
                        index=1
                    )

                with col3:
                    auto_distribute = st.checkbox(
                        "🚀 Auto Distribute",
                        value=False,
                        help="Automatically publish to platforms"
                    )

                platforms = st.multiselect(
                    "🌐 Target Platforms",
                    options=['youtube', 'tiktok', 'instagram', 'rumble', 'linkedin'],
                    default=['youtube'],
                    help="Select platforms for distribution"
                )

            # Validation and Submission
            st.markdown("---")
            submit_col, preview_col = st.columns([1, 1])

            with submit_col:
                submitted = st.form_submit_button(
                    "🚀 Create Video Project",
                    use_container_width=True,
                    type="primary"
                )

            with preview_col:
                if st.form_submit_button("👁️ Preview Settings", use_container_width=True):
                    self.show_preview(topic, style, voice, script_text)

            if submitted:
                return self.handle_form_submission(
                    topic, style, voice, script_text, uploaded_file,
                    background_music, quality, platforms
                )

        return None

    def show_preview(self, topic, style, voice, script_text):
        """Show project preview"""
        if not topic:
            st.warning("⚠️ Please enter a topic to see preview")
            return

        with st.container():
            st.markdown("### 👁️ Project Preview")

            col1, col2 = st.columns(2)

            with col1:
                st.markdown("**Project Details:**")
                st.write(f"🎯 **Topic:** {topic}")
                st.write(f"🎨 **Style:** {style}")
                st.write(f"🎙️ **Voice:** {voice}")
                st.write(f"⏱️ **Est. Duration:** {self.estimate_duration(script_text)}s")

            with col2:
                st.markdown("**Content Preview:**")
                if script_text:
                    preview = script_text[:200] + "..." if len(script_text) > 200 else script_text
                    st.text_area("Script Preview", preview, height=100, disabled=True)
                else:
                    st.info("No script content yet")

    def handle_form_submission(self, topic, style, voice, script_text, uploaded_file,
                             background_music, quality, platforms):
        """Handle form submission with validation"""
        # Validate inputs
        topic_valid, topic_msg = self.validate_topic(topic)
        script_valid, script_msg = self.validate_script(script_text, uploaded_file)

        if not topic_valid:
            st.error(f"❌ Topic Error: {topic_msg}")
            return None

        if not script_valid:
            st.error(f"❌ Script Error: {script_msg}")
            return None

        # Create project data
        project_data = self.create_project_data({
            'topic': topic,
            'style': style,
            'voice': voice,
            'script_text': script_text,
            'background_music': background_music,
            'quality': quality,
            'platforms': platforms
        })

        # Handle file upload
        if uploaded_file:
            project_data['uploaded_filename'] = uploaded_file.name
            # In real implementation, save the file

        # Success message
        st.success("🎉 Project created successfully!")

        # Show next steps
        with st.expander("📋 Next Steps", expanded=True):
            st.write("1. 🎬 Your video is now in the production queue")
            st.write("2. ⚡ Monitor progress in the Progress Tracker")
            st.write("3. 📊 Check analytics in the Dashboard")
            st.write(f"4. 🆔 Project ID: `{project_data['id']}`")

        return project_data

def render_project_creator():
    """Main render function for project creator"""
    st.markdown('<div class="gradient-header">🎥 Create New Video</div>',
                unsafe_allow_html=True)

    creator = ProjectCreator()
    project_data = creator.render_creation_form()

    # Store in session state if created
    if project_data and 'projects' in st.session_state:
        st.session_state.projects.append(project_data)
        st.session_state.active_project = project_data['id']

        # Show quick actions
        st.markdown("---")
        col1, col2, col3 = st.columns(3)
        with col1:
            if st.button("🚀 Start Production", use_container_width=True):
                st.session_state.current_page = "Progress Tracker"
                st.rerun()
        with col2:
            if st.button("📁 View Projects", use_container_width=True):
                st.session_state.current_page = "Manage Projects"
                st.rerun()
        with col3:
            if st.button("🆕 Create Another", use_container_width=True):
                st.rerun()