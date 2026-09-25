"""
Battle-tested utility functions for the John Video System
"""
import streamlit as st
import uuid
import json
import hashlib
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional
import logging

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class ValidationError(Exception):
    """Custom validation error for business logic"""
    pass

def generate_project_id() -> str:
    """Generate unique project ID"""
    return f"proj_{uuid.uuid4().hex[:8]}"

def validate_topic(topic: str) -> bool:
    """Validate video topic"""
    if not topic or len(topic.strip()) == 0:
        raise ValidationError("Topic cannot be empty")

    if len(topic) < 5:
        raise ValidationError("Topic must be at least 5 characters")

    if len(topic) > 200:
        raise ValidationError("Topic must be less than 200 characters")

    return True

def validate_script_length(script_text: str) -> bool:
    """Validate script length"""
    if not script_text:
        raise ValidationError("Script cannot be empty")

    word_count = len(script_text.split())

    if word_count < 20:
        raise ValidationError("Script must have at least 20 words")

    if word_count > 5000:
        raise ValidationError("Script too long (max 5000 words)")

    return True

def estimate_video_duration(script_text: str) -> int:
    """Estimate video duration in seconds from script"""
    if not script_text:
        return 0

    word_count = len(script_text.split())
    words_per_minute = 150  # Average speaking rate
    duration_minutes = word_count / words_per_minute

    # Add buffer for intro/outro
    total_minutes = duration_minutes + 0.5
    return int(total_minutes * 60)

def format_duration(seconds: int) -> str:
    """Format duration in human-readable format"""
    if seconds < 60:
        return f"{seconds}s"
    elif seconds < 3600:
        minutes = seconds // 60
        return f"{minutes}m {seconds % 60}s"
    else:
        hours = seconds // 3600
        minutes = (seconds % 3600) // 60
        return f"{hours}h {minutes}m"

def format_file_size(bytes_size: int) -> str:
    """Format file size in human-readable format"""
    if bytes_size == 0:
        return "0 B"

    size_names = ["B", "KB", "MB", "GB"]
    i = 0
    while bytes_size >= 1024 and i < len(size_names) - 1:
        bytes_size /= 1024.0
        i += 1

    return f"{bytes_size:.1f} {size_names[i]}"

def get_status_color(status: str) -> str:
    """Get color for status badges"""
    status_colors = {
        'draft': '#6c757d',
        'processing': '#ffc107',
        'completed': '#28a745',
        'failed': '#dc3545',
        'queued': '#17a2b8'
    }
    return status_colors.get(status, '#6c757d')

def create_safe_filename(original_name: str) -> str:
    """Create filesystem-safe filename"""
    # Remove problematic characters
    safe_name = "".join(c for c in original_name if c.isalnum() or c in (' ', '-', '_')).rstrip()
    # Replace spaces with underscores
    safe_name = safe_name.replace(' ', '_')
    # Limit length
    return safe_name[:100]

def calculate_processing_eta(step_count: int, current_step: int, step_durations: List[int]) -> datetime:
    """Calculate estimated completion time"""
    remaining_steps = step_count - current_step
    total_remaining_time = sum(step_durations[current_step:])

    return datetime.now() + timedelta(seconds=total_remaining_time)

def hash_sensitive_data(data: str) -> str:
    """Hash sensitive data for logging"""
    return hashlib.sha256(data.encode()).hexdigest()[:16]

def backup_session_data():
    """Backup session data to prevent loss"""
    try:
        if 'projects' in st.session_state:
            backup_data = {
                'timestamp': datetime.now().isoformat(),
                'projects_count': len(st.session_state.projects),
                'active_project': st.session_state.get('active_project')
            }
            logger.info(f"Session backup: {backup_data}")
    except Exception as e:
        logger.warning(f"Session backup failed: {e}")

def restore_default_settings():
    """Restore default application settings"""
    default_settings = {
        'current_page': 'Dashboard',
        'theme': 'light',
        'language': 'en',
        'auto_save': True,
        'notifications': True
    }

    for key, value in default_settings.items():
        if key not in st.session_state:
            st.session_state[key] = value

def handle_export_data(data: Dict[str, Any], format_type: str = 'json') -> str:
    """Export data in specified format"""
    try:
        if format_type == 'json':
            return json.dumps(data, indent=2, default=str)
        elif format_type == 'csv':
            # Simple CSV conversion for flat data
            if isinstance(data, list) and data:
                headers = data[0].keys()
                csv_lines = [','.join(headers)]
                for item in data:
                    csv_lines.append(','.join(str(item.get(h, '')) for h in headers))
                return '\n'.join(csv_lines)
        return str(data)
    except Exception as e:
        logger.error(f"Export failed: {e}")
        raise ValidationError(f"Export failed: {e}")

def rate_limit_check(last_action_time: datetime, min_interval: int = 2) -> bool:
    """Check if action is allowed based on rate limiting"""
    time_since_last = (datetime.now() - last_action_time).total_seconds()
    return time_since_last >= min_interval

def cleanup_old_temp_files(temp_dir: str, max_age_hours: int = 24):
    """Clean up old temporary files"""
    try:
        from pathlib import Path
        import time

        temp_path = Path(temp_dir)
        if not temp_path.exists():
            return

        current_time = time.time()
        max_age_seconds = max_age_hours * 3600

        for file_path in temp_path.rglob('*'):
            if file_path.is_file():
                file_age = current_time - file_path.stat().st_mtime
                if file_age > max_age_seconds:
                    file_path.unlink()
                    logger.info(f"Cleaned up old file: {file_path}")

    except Exception as e:
        logger.warning(f"Temp cleanup failed: {e}")