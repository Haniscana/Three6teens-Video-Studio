"""
Electric Black Mirror CSS styling for Three6teens Aura Engine - FIXED VISIBILITY
"""
import streamlit as st


def inject_custom_css():
    """Inject electric black mirror CSS styles with better contrast"""
    st.markdown("""
    <style>
    /* Electric Black Mirror Theme - FIXED TEXT CONTRAST */
    * {
        margin: 0;
        padding: 0;
        box-sizing: border-box;
    }

    /* Main App Background - Electric Black */
    .main {
        background: linear-gradient(135deg, #0c0c0c 0%, #1a1a1a 50%, #0c0c0c 100%);
        min-height: 100vh;
        color: #ffffff !important;
    }

    /* Force all text to be white */
    .stApp, .stMarkdown, .stText, .stTitle, .stHeader, .stSubheader {
        color: #ffffff !important;
    }

    /* Specific Streamlit text elements */
    .st-bw, .st-bx, .st-by, .st-bz, .st-c0, .st-c1, .st-c2 {
        color: #ffffff !important;
    }

    /* Input labels and text */
    .stTextInput label, .stTextArea label, .stSelectbox label, .stMultiSelect label {
        color: #e5e7eb !important;
        font-weight: 600;
    }

    /* Glass Morphism Cards */
    .modern-card {
        background: rgba(255, 255, 255, 0.05);
        backdrop-filter: blur(20px);
        border-radius: 16px;
        padding: 2rem;
        margin: 1rem 0;
        border: 1px solid rgba(255, 255, 255, 0.1);
        box-shadow:
            0 8px 32px rgba(0, 0, 0, 0.3),
            inset 0 1px 0 rgba(255, 255, 255, 0.1);
        transition: all 0.3s ease;
        position: relative;
        overflow: hidden;
        color: #ffffff !important;
    }

    .modern-card::before {
        content: '';
        position: absolute;
        top: 0;
        left: -100%;
        width: 100%;
        height: 100%;
        background: linear-gradient(90deg, transparent, rgba(59, 130, 246, 0.1), transparent);
        transition: left 0.5s ease;
    }

    .modern-card:hover::before {
        left: 100%;
    }

    .modern-card:hover {
        transform: translateY(-5px);
        box-shadow:
            0 12px 40px rgba(59, 130, 246, 0.2),
            inset 0 1px 0 rgba(255, 255, 255, 0.2);
        border: 1px solid rgba(59, 130, 246, 0.3);
    }

    /* Electric Gradient Headers */
    .gradient-header {
        background: linear-gradient(90deg, #60a5fa, #3b82f6, #2563eb, #3b82f6, #60a5fa);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
        background-size: 200% auto;
        animation: shimmer 3s ease-in-out infinite;
        font-weight: 800;
        font-size: 2.8rem;
        margin-bottom: 1rem;
        text-shadow: 0 0 30px rgba(59, 130, 246, 0.5);
    }

    @keyframes shimmer {
        0%, 100% { background-position: 0% center; }
        50% { background-position: 200% center; }
    }

    /* Neon Buttons */
    .stButton button {
        background: linear-gradient(135deg, #1e40af, #3b82f6);
        color: white !important;
        border: none;
        border-radius: 12px;
        padding: 0.75rem 2rem;
        font-weight: 700;
        transition: all 0.3s ease;
        box-shadow:
            0 4px 15px rgba(59, 130, 246, 0.4),
            0 0 20px rgba(59, 130, 246, 0.2);
        position: relative;
        overflow: hidden;
    }

    .stButton button::before {
        content: '';
        position: absolute;
        top: 0;
        left: -100%;
        width: 100%;
        height: 100%;
        background: linear-gradient(90deg, transparent, rgba(255, 255, 255, 0.2), transparent);
        transition: left 0.5s ease;
    }

    .stButton button:hover::before {
        left: 100%;
    }

    .stButton button:hover {
        transform: translateY(-3px);
        box-shadow:
            0 6px 25px rgba(59, 130, 246, 0.6),
            0 0 30px rgba(59, 130, 246, 0.3);
    }

    /* Input Fields - Cyber with white text */
    .stTextInput input, .stTextArea textarea {
        background: rgba(255, 255, 255, 0.05) !important;
        border: 1px solid rgba(59, 130, 246, 0.3) !important;
        border-radius: 12px !important;
        padding: 0.75rem !important;
        transition: all 0.3s ease !important;
        color: white !important;
        backdrop-filter: blur(10px) !important;
    }

    .stTextInput input:focus, .stTextArea textarea:focus {
        border-color: #3b82f6 !important;
        box-shadow: 0 0 0 2px rgba(59, 130, 246, 0.3), 0 0 20px rgba(59, 130, 246, 0.2) !important;
        background: rgba(255, 255, 255, 0.08) !important;
        color: white !important;
    }

    /* Select boxes and multi-select */
    .stSelectbox div[data-baseweb="select"] > div,
    .stMultiSelect div[data-baseweb="select"] > div {
        background: rgba(255, 255, 255, 0.05) !important;
        color: white !important;
        border: 1px solid rgba(59, 130, 246, 0.3) !important;
    }

    /* Make all Streamlit text white */
    p, h1, h2, h3, h4, h5, h6, span, div, label {
        color: #ffffff !important;
    }

    /* Metric cards text */
    [data-testid="stMetricValue"], [data-testid="stMetricLabel"] {
        color: #ffffff !important;
    }

    /* Sidebar text */
    .css-1d391kg p, .css-1d391kg h1, .css-1d391kg h2, .css-1d391kg h3 {
        color: #ffffff !important;
    }

    /* Status Badges - Electric */
    .status-badge {
        padding: 0.5rem 1rem;
        border-radius: 20px;
        font-weight: 700;
        font-size: 0.8rem;
        background: rgba(255, 255, 255, 0.1);
        backdrop-filter: blur(10px);
        border: 1px solid rgba(255, 255, 255, 0.2);
        display: inline-block;
        margin: 0.25rem;
        color: white !important;
    }

    .status-completed {
        background: linear-gradient(135deg, #065f46, #059669);
        box-shadow: 0 0 15px rgba(5, 150, 105, 0.4);
    }

    .status-processing {
        background: linear-gradient(135deg, #92400e, #d97706);
        box-shadow: 0 0 15px rgba(217, 119, 6, 0.4);
        animation: pulse 2s infinite;
    }

    @keyframes pulse {
        0%, 100% { opacity: 1; }
        50% { opacity: 0.7; }
    }

    .status-failed {
        background: linear-gradient(135deg, #991b1b, #dc2626);
        box-shadow: 0 0 15px rgba(220, 38, 38, 0.4);
    }

    .status-draft {
        background: linear-gradient(135deg, #374151, #6b7280);
        box-shadow: 0 0 15px rgba(107, 114, 128, 0.4);
    }

    /* Navigation Items - Clickable */
    .nav-item {
        padding: 0.75rem 1rem;
        margin: 0.5rem 0;
        border-radius: 12px;
        cursor: pointer;
        transition: all 0.3s ease;
        color: #e5e7eb;
        background: rgba(255, 255, 255, 0.03);
        border: 1px solid transparent;
    }

    .nav-item:hover {
        background: rgba(59, 130, 246, 0.1);
        border: 1px solid rgba(59, 130, 246, 0.3);
        transform: translateX(5px);
        box-shadow: 0 0 15px rgba(59, 130, 246, 0.2);
    }

    .nav-item.active {
        background: linear-gradient(135deg, rgba(59, 130, 246, 0.2), rgba(37, 99, 235, 0.3));
        border: 1px solid rgba(59, 130, 246, 0.5);
        box-shadow: 0 0 20px rgba(59, 130, 246, 0.3);
    }

    /* Custom scrollbar */
    ::-webkit-scrollbar {
        width: 8px;
    }

    ::-webkit-scrollbar-track {
        background: rgba(255, 255, 255, 0.05);
        border-radius: 4px;
    }

    ::-webkit-scrollbar-thumb {
        background: linear-gradient(135deg, #3b82f6, #60a5fa);
        border-radius: 4px;
    }

    ::-webkit-scrollbar-thumb:hover {
        background: linear-gradient(135deg, #60a5fa, #93c5fd);
    }
    </style>
    """, unsafe_allow_html=True)


def create_metric_card(title, value, delta=None):
    """Create a cyber metric card"""
    if delta:
        return st.metric(
            label=title,
            value=value,
            delta=delta
        )
    return st.metric(label=title, value=value)


def create_status_badge(status):
    """Create a status badge with electric styling"""
    status_colors = {
        "completed": "status-completed",
        "processing": "status-processing",
        "failed": "status-failed",
        "draft": "status-draft"
    }

    badge_class = status_colors.get(status, "status-draft")

    st.markdown(f"""
    <div class="status-badge {badge_class}">
        {status.upper()}
    </div>
    """, unsafe_allow_html=True)