"""
Three6teens Database Module
Fixed SQL syntax for SQLite compatibility
"""
import sqlite3
import os
import platform
from datetime import datetime
import hashlib
import uuid


def get_proper_db_path():
    """Get proper database path for current OS"""
    system = platform.system()
    if system == "Windows":
        base_dir = os.path.join(os.environ.get('LOCALAPPDATA', os.path.expanduser('~')), 'Three6teens')
    elif system == "Darwin":  # macOS
        base_dir = os.path.expanduser('~/Library/Application Support/Three6teens')
    else:  # Linux and other Unix-like
        base_dir = os.path.expanduser('~/.config/Three6teens')

    os.makedirs(base_dir, exist_ok=True)
    return os.path.join(base_dir, 'aura_platform.db')


DB_PATH = get_proper_db_path()


class UserDatabase:
    def __init__(self):
        print(f"📦 Database location: {DB_PATH}")
        self.init_database()

    def init_database(self):
        """Initialize database with tables"""
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()

        # Users table with social login support
        cursor.execute('''
                       CREATE TABLE IF NOT EXISTS users
                       (
                           id
                           INTEGER
                           PRIMARY
                           KEY
                           AUTOINCREMENT,
                           username
                           TEXT
                           UNIQUE
                           NOT
                           NULL,
                           email
                           TEXT
                           UNIQUE
                           NOT
                           NULL,
                           password_hash
                           TEXT
                           NOT
                           NULL,
                           social_id
                           TEXT,
                           social_provider
                           TEXT,
                           created_at
                           TIMESTAMP
                           DEFAULT
                           CURRENT_TIMESTAMP,
                           last_login
                           TIMESTAMP,
                           is_active
                           BOOLEAN
                           DEFAULT
                           1
                       )
                       ''')

        # Videos table
        cursor.execute('''
                       CREATE TABLE IF NOT EXISTS videos
                       (
                           id
                           INTEGER
                           PRIMARY
                           KEY
                           AUTOINCREMENT,
                           user_id
                           INTEGER
                           NOT
                           NULL,
                           title
                           TEXT
                           NOT
                           NULL,
                           script
                           TEXT,
                           video_path
                           TEXT,
                           thumbnail_path
                           TEXT,
                           file_size
                           INTEGER,
                           duration
                           INTEGER,
                           platforms
                           TEXT,
                           status
                           TEXT
                           DEFAULT
                           'completed',
                           created_at
                           TIMESTAMP
                           DEFAULT
                           CURRENT_TIMESTAMP,
                           published_at
                           TIMESTAMP,
                           FOREIGN
                           KEY
                       (
                           user_id
                       ) REFERENCES users
                       (
                           id
                       )
                           )
                       ''')

        # Platform credentials table
        cursor.execute('''
                       CREATE TABLE IF NOT EXISTS platform_credentials
                       (
                           id
                           INTEGER
                           PRIMARY
                           KEY
                           AUTOINCREMENT,
                           user_id
                           INTEGER
                           NOT
                           NULL,
                           platform_name
                           TEXT
                           NOT
                           NULL,
                           email
                           TEXT,
                           username
                           TEXT,
                           password_hash
                           TEXT,
                           channel_name
                           TEXT,
                           access_token
                           TEXT,
                           refresh_token
                           TEXT,
                           is_connected
                           BOOLEAN
                           DEFAULT
                           0,
                           connected_at
                           TIMESTAMP,
                           last_sync
                           TIMESTAMP,
                           FOREIGN
                           KEY
                       (
                           user_id
                       ) REFERENCES users
                       (
                           id
                       ),
                           UNIQUE
                       (
                           user_id,
                           platform_name
                       )
                           )
                       ''')

        # User settings table
        cursor.execute('''
                       CREATE TABLE IF NOT EXISTS user_settings
                       (
                           id
                           INTEGER
                           PRIMARY
                           KEY
                           AUTOINCREMENT,
                           user_id
                           INTEGER
                           NOT
                           NULL,
                           default_video_duration
                           INTEGER
                           DEFAULT
                           30,
                           default_platforms
                           TEXT,
                           video_quality
                           TEXT
                           DEFAULT
                           '720p',
                           auto_publish
                           BOOLEAN
                           DEFAULT
                           0,
                           created_at
                           TIMESTAMP
                           DEFAULT
                           CURRENT_TIMESTAMP,
                           updated_at
                           TIMESTAMP
                           DEFAULT
                           CURRENT_TIMESTAMP,
                           FOREIGN
                           KEY
                       (
                           user_id
                       ) REFERENCES users
                       (
                           id
                       ),
                           UNIQUE
                       (
                           user_id
                       )
                           )
                       ''')

        conn.commit()
        conn.close()
        print("✅ Database initialized successfully!")

    def _hash_password(self, password):
        """Hash password using SHA-256 with salt"""
        salt = "three6teens_aura_salt"
        return hashlib.sha256((password + salt).encode()).hexdigest()

    def create_user(self, username, email, password, social_id=None, social_provider=None):
        """Create new user account"""
        try:
            conn = sqlite3.connect(DB_PATH)
            cursor = conn.cursor()

            password_hash = self._hash_password(password)

            cursor.execute('''
                           INSERT INTO users (username, email, password_hash, social_id, social_provider)
                           VALUES (?, ?, ?, ?, ?)
                           ''', (username, email, password_hash, social_id, social_provider))

            user_id = cursor.lastrowid

            # Create default settings for user
            cursor.execute('''
                           INSERT INTO user_settings (user_id)
                           VALUES (?)
                           ''', (user_id,))

            conn.commit()
            conn.close()

            print(f"👤 New user created: {username} (ID: {user_id})")
            return user_id

        except sqlite3.IntegrityError as e:
            print(f"❌ User creation failed: {str(e)}")
            return None
        except Exception as e:
            print(f"❌ User creation error: {str(e)}")
            return None

    def authenticate_user(self, username_or_email, password):
        """Authenticate user with username/email and password"""
        try:
            conn = sqlite3.connect(DB_PATH)
            cursor = conn.cursor()

            password_hash = self._hash_password(password)

            cursor.execute('''
                           SELECT id, username, email, created_at, last_login
                           FROM users
                           WHERE (username = ? OR email = ?)
                             AND password_hash = ?
                             AND is_active = 1
                           ''', (username_or_email, username_or_email, password_hash))

            user = cursor.fetchone()

            if user:
                # Update last login
                cursor.execute('''
                               UPDATE users
                               SET last_login = CURRENT_TIMESTAMP
                               WHERE id = ?
                               ''', (user[0],))
                conn.commit()

                user_dict = {
                    'id': user[0],
                    'username': user[1],
                    'email': user[2],
                    'created_at': user[3],
                    'last_login': user[4]
                }
                conn.close()
                return user_dict

            conn.close()
            print(f"❌ Authentication failed for: {username_or_email}")
            return None

        except Exception as e:
            print(f"❌ Authentication error: {str(e)}")
            return None

    def user_exists(self, username, email):
        """Check if username or email already exists"""
        try:
            conn = sqlite3.connect(DB_PATH)
            cursor = conn.cursor()

            cursor.execute('''
                           SELECT id
                           FROM users
                           WHERE username = ?
                              OR email = ?
                           ''', (username, email))

            exists = cursor.fetchone() is not None
            conn.close()
            return exists

        except Exception as e:
            print(f"❌ User exists check error: {str(e)}")
            return True  # Return True to prevent creation on error

    def get_user_by_email(self, email):
        """Get user by email"""
        try:
            conn = sqlite3.connect(DB_PATH)
            cursor = conn.cursor()

            cursor.execute('''
                           SELECT id, username, email, created_at
                           FROM users
                           WHERE email = ?
                           ''', (email,))

            user = cursor.fetchone()
            conn.close()

            if user:
                return {
                    'id': user[0],
                    'username': user[1],
                    'email': user[2],
                    'created_at': user[3]
                }
            return None

        except Exception as e:
            print(f"❌ Get user by email error: {str(e)}")
            return None

    def save_video_record(self, user_id, title, script, video_path, file_size, duration, platforms):
        """Save video record to database"""
        try:
            conn = sqlite3.connect(DB_PATH)
            cursor = conn.cursor()

            platforms_str = ','.join(platforms) if platforms else ''

            cursor.execute('''
                           INSERT INTO videos (user_id, title, script, video_path, file_size, duration, platforms)
                           VALUES (?, ?, ?, ?, ?, ?, ?)
                           ''', (user_id, title, script, video_path, file_size, duration, platforms_str))

            conn.commit()
            conn.close()
            return True

        except Exception as e:
            print(f"❌ Save video record error: {str(e)}")
            return False

    def get_user_videos(self, user_id):
        """Get all videos for a user"""
        try:
            conn = sqlite3.connect(DB_PATH)
            cursor = conn.cursor()

            cursor.execute('''
                           SELECT id,
                                  title,
                                  script,
                                  video_path,
                                  file_size,
                                  duration,
                                  platforms,
                                  created_at,
                                  status
                           FROM videos
                           WHERE user_id = ?
                           ORDER BY created_at DESC
                           ''', (user_id,))

            videos = []
            for row in cursor.fetchall():
                videos.append({
                    'id': row[0],
                    'title': row[1],
                    'script': row[2],
                    'video_path': row[3],
                    'file_size': row[4],
                    'duration': row[5],
                    'platforms': row[6].split(',') if row[6] else [],
                    'created_at': row[7],
                    'status': row[8]
                })

            conn.close()
            return videos

        except Exception as e:
            print(f"❌ Get user videos error: {str(e)}")
            return []

    def save_platform_credentials(self, user_id, platform_name, credentials):
        """Save platform credentials for user"""
        try:
            conn = sqlite3.connect(DB_PATH)
            cursor = conn.cursor()

            password_hash = self._hash_password(credentials.get('password', '')) if credentials.get(
                'password') else None

            cursor.execute('''
                INSERT OR REPLACE INTO platform_credentials
                (user_id, platform_name, email, username, password_hash, channel_name, is_connected, connected_at)
                VALUES (?, ?, ?, ?, ?, ?, 1, CURRENT_TIMESTAMP)
            ''', (
                user_id, platform_name,
                credentials.get('email'),
                credentials.get('username'),
                password_hash,
                credentials.get('channel')
            ))

            conn.commit()
            conn.close()
            return True

        except Exception as e:
            print(f"❌ Save platform credentials error: {str(e)}")
            return False

    def get_user_platforms(self, user_id):
        """Get connected platforms for user"""
        try:
            conn = sqlite3.connect(DB_PATH)
            cursor = conn.cursor()

            cursor.execute('''
                           SELECT platform_name, email, username, channel_name, connected_at
                           FROM platform_credentials
                           WHERE user_id = ?
                             AND is_connected = 1
                           ''', (user_id,))

            platforms = {}
            for row in cursor.fetchall():
                platforms[row[0]] = {
                    'email': row[1],
                    'username': row[2],
                    'channel': row[3],
                    'connected_at': row[4]
                }

            conn.close()
            return platforms

        except Exception as e:
            print(f"❌ Get user platforms error: {str(e)}")
            return {}

    def reset_database(self):
        """Reset database (for development)"""
        try:
            if os.path.exists(DB_PATH):
                os.remove(DB_PATH)
                print("🗑️ Database reset successfully!")
                self.init_database()
                return True
            return False
        except Exception as e:
            print(f"❌ Database reset error: {str(e)}")
            return False


# For backward compatibility
def get_db_path():
    return DB_PATH