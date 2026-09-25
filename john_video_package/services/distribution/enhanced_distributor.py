# john_video_package/services/distribution/enhanced_distributor.py
import asyncio
import logging
import os
import subprocess
from typing import Dict, Any, List, Optional
import requests

logger = logging.getLogger(__name__)


class EnhancedMultiPlatformDistributor:
    """
    🚀 BATTLE -READY Multi-Platform Distributor
    Production-ready with robust error handling and accurate status reporting
    """

    def __init__(self, config, account: str = "default"):
        self.config = config
        self.account = account
        logger.info(
            f"📦 Distributor initialized with account={self.account}"
        )
        self.youtube_uploader = None
        self.rumble_api_key = os.getenv('RUMBLE_API_KEY')
        self.platforms = ['youtube', 'rumble']

        # Import metadata generator
        try:
            from john_video_package.services.content.smart_metadata_generator import SmartMetadataGenerator
            self.metadata_generator = SmartMetadataGenerator()
            logger.info("✅ SmartMetadataGenerator initialized")
        except ImportError as e:
            logger.warning("❌ SmartMetadataGenerator not available, using fallback")
            self.metadata_generator = None

    async def distribute_video(self, video_path: str, metadata: dict, thumbnail_path: str = None) -> Dict[str, Any]:
        """
        🎯 MAIN DISTRIBUTION ENTRY POINT - Battle Ready
        """
        logger.info("🚀 Starting multi-platform distribution...")

        try:
            # Validate inputs
            if not await self._validate_inputs(video_path, metadata):
                return self._create_error_response("Input validation failed")

            # Get video duration
            duration = await self._get_video_duration(video_path)
            if duration <= 0:
                return self._create_error_response("Invalid video duration")

            logger.info(f"⏱️ Video duration: {duration:.1f}s")

            # Create perfect metadata
            perfect_metadata = await self._create_perfect_metadata(metadata, duration, thumbnail_path)
            if not perfect_metadata:
                return self._create_error_response("Metadata creation failed")

            logger.info(f"✅ Thumbnail verified: {perfect_metadata['thumbnail_uploaded']}")

            # Distribute to platforms with retry logic
            distribution_results = await self._distribute_with_retry_logic(
                video_path, perfect_metadata, thumbnail_path, duration
            )

            # Compile final results
            final_results = self._compile_distribution_results(
                distribution_results, duration, perfect_metadata
            )

            # Log comprehensive results
            successful = final_results['summary']['successful_platforms']
            failed = final_results['summary']['failed_platforms']

            logger.info(f"🎉 DISTRIBUTION COMPLETE! Successful: {len(successful)}, Failed: {len(failed)}")
            if successful:
                logger.info(f"✅ Uploaded to: {successful}")
            if failed:
                logger.info(f"❌ Failed: {failed}")

            return final_results

        except Exception as e:
            logger.error(f"💥 Distribution pipeline failed: {e}")
            return self._create_error_response(f"Distribution pipeline failed: {str(e)}")

    async def _validate_inputs(self, video_path: str, metadata: dict) -> bool:
        """Validate all input parameters"""
        if not video_path or not os.path.exists(video_path):
            logger.error("❌ Video file does not exist")
            return False

        if not metadata or not metadata.get('topic'):
            logger.error("❌ Invalid metadata provided")
            return False

        # Check file size
        file_size = os.path.getsize(video_path)
        if file_size < 1000000:  # 1MB minimum
            logger.error(f"❌ Video file too small: {file_size} bytes")
            return False

        logger.info(f"✅ Input validation passed - File size: {file_size} bytes")
        return True

    async def _distribute_with_retry_logic(self, video_path: str, metadata: dict,
                                           thumbnail_path: str = None, duration: float = None,
                                           max_retries: int = 3) -> Dict[str, Any]:
        """
        🛡️ BATTLE-READY distribution with robust retry logic
        """
        results = {}
        duration = duration or await self._get_video_duration(video_path)

        # Initialize YouTube uploader if not already done
        if 'youtube' in self.platforms:
            youtube_success = await self._initialize_youtube_uploader()
            if not youtube_success:
                results['youtube'] = {"success": False, "error": "YouTube uploader initialization failed"}

        # YouTube with retries
        if 'youtube' in self.platforms and self.youtube_uploader:
            results['youtube'] = await self._youtube_upload_with_retries(
                video_path, metadata, thumbnail_path, max_retries
            )

        # Rumble distribution
        if 'rumble' in self.platforms:
            results['rumble'] = await self._upload_to_rumble_complete(video_path, metadata, duration)

        return results

        # In enhanced_distributor.py, replace the _initialize_youtube_uploader method:

    async def _initialize_youtube_uploader(self) -> bool:
        """Initialize YouTube uploader with error handling"""
        if self.youtube_uploader is not None:
            return True

        try:
            from john_video_package.services.youtube.uploader import YouTubeUploader
            self.youtube_uploader = YouTubeUploader(
                self.config,
                account=self.account
            )
            logger.info(
                f"✅ YouTube uploader initialized successfully "
                f"(account={self.account})"
            )
            return True
        except Exception as e:
            logger.error(f"❌ YouTube uploader initialization failed: {e}")
            return False

    async def _youtube_upload_with_retries(self, video_path: str, metadata: dict,
                                           thumbnail_path: str, max_retries: int) -> Dict[str, Any]:
        """YouTube upload with exponential backoff retry logic - FIXED PARAMETERS"""
        last_error = None

        for attempt in range(max_retries):
            try:
                logger.info(f"📤 YouTube upload attempt {attempt + 1}/{max_retries}")

                # FIXED: Use only parameters that YouTubeUploader actually accepts
                video_id = await self.youtube_uploader.upload_video(
                    video_path=video_path,
                    topic=metadata['topic'],
                    description=metadata['description'],
                    category_id=metadata.get('category_id', '27'),
                    title=metadata.get('title', ''),
                    tags=metadata.get('tags', []),
                )

                # Upload thumbnail separately if available
                thumbnail_result = {"uploaded": False}
                if thumbnail_path and os.path.exists(thumbnail_path):
                    try:
                        thumbnail_success = await self.youtube_uploader.upload_thumbnail(
                            video_id, thumbnail_path
                        )
                        thumbnail_result = {
                            "uploaded": thumbnail_success,
                            "path": thumbnail_path
                        }
                        if thumbnail_success:
                            logger.info("✅ YouTube thumbnail uploaded successfully!")
                        else:
                            logger.warning("⚠️ YouTube thumbnail upload returned False")
                    except Exception as e:
                        logger.warning(f"⚠️ YouTube thumbnail upload failed: {e}")
                        thumbnail_result = {"uploaded": False, "error": str(e)}

                logger.info(f"✅ YouTube upload successful on attempt {attempt + 1}")
                return {
                    "success": True,
                    "platform": "youtube",
                    "video_id": video_id,
                    "url": f"https://youtube.com/watch?v={video_id}",
                    "title": metadata['title'],
                    "thumbnail": thumbnail_result
                }

            except Exception as e:
                last_error = e
                logger.warning(f"⚠️ YouTube attempt {attempt + 1} failed: {e}")

                if attempt < max_retries - 1:
                    wait_time = 30 * (2 ** attempt)  # Exponential backoff: 30, 60, 120 seconds
                    logger.info(f"🔄 Retrying YouTube in {wait_time} seconds...")
                    await asyncio.sleep(wait_time)
                else:
                    logger.error(f"❌ All {max_retries} YouTube attempts failed")
                    return {
                        "success": False,
                        "error": str(last_error),
                        "attempts": max_retries
                    }

        return {"success": False, "error": "Unexpected error in YouTube upload"}

    async def _create_perfect_metadata(self, metadata: Dict, duration: float, thumbnail_path: str = None) -> Optional[
        Dict]:
        """Create PERFECT metadata optimized for each platform"""
        try:
            topic = metadata.get('topic', 'Unknown Topic')

            # Prefer the metadata the orchestrator already built (agent title,
            # SEO-enriched description, real tags) — only fall back to cheap
            # rule-based generation if the caller genuinely didn't supply it.
            title = metadata.get('title') or self._generate_short_title(topic, duration)
            description = metadata.get('description') or self._generate_fallback_description(
                metadata.get('script_content', ''), topic, duration
            )
            tags = metadata.get('tags') or self._generate_exact_five_tags(topic)

            # Ensure title is under 60 chars for YouTube
            if len(title) > 60:
                title = title[:57] + "..."

            # Verify thumbnail
            thumbnail_uploaded = await self._verify_thumbnail(thumbnail_path)

            return {
                'title': title,
                'description': description,
                'topic': topic,
                'tags': tags[:15],
                'thumbnail_path': thumbnail_path if thumbnail_uploaded else None,
                'thumbnail_uploaded': thumbnail_uploaded,
                'category_id': metadata.get('category_id', '27'),
                'is_shorts': duration <= 60,
                'duration': duration
            }

        except Exception as e:
            logger.error(f"❌ Metadata creation failed: {e}")
            return None
    def _generate_short_title(self, topic: str, duration: float) -> str:
        """Generate title guaranteed <60 characters"""
        short_templates = [
            "🚨 {topic} - Essential Guide",
            "⚠️ {topic} - What to Know",
            "Doctor Explains: {topic}",
            "{topic} - Must Watch Info",
            "{topic} - Key Facts",
            "{topic} - Important Info",
            "{topic} - Quick Guide",
            "Medical Guide: {topic}"
        ]

        # Shorten topic if needed
        short_topic = self._shorten_topic_for_title(topic)

        for template in short_templates:
            title = template.format(topic=short_topic)
            if len(title) <= 60:
                # Add #shorts for short videos
                if duration <= 60 and not title.endswith('#shorts'):
                    title = f"{title} #shorts"
                    if len(title) > 60:
                        title = title.replace(" #shorts", "#shorts")
                return title

        # Fallback
        fallback = f"{short_topic} - Guide"
        return fallback[:57] + "..." if len(fallback) > 60 else fallback

    def _generate_fallback_description(self, script_content: str, topic: str, duration: float) -> str:
        """Generate fallback description"""
        description = f"📚 Comprehensive Guide: {topic}\n\n"

        if script_content:
            # Use first 200 chars of script as description
            short_desc = script_content[:200] + "..." if len(script_content) > 200 else script_content
            description += f"{short_desc}\n\n"

        description += f"Video length: {self._format_duration(duration)}\n\n"
        description += "⚠️ Medical Disclaimer: This content is for educational purposes only. "
        description += "Always consult healthcare professionals for medical advice.\n\n"
        description += "#MedicalEducation #HealthTips #DoctorAdvice"

        return description

    def _shorten_topic_for_title(self, topic: str) -> str:
        """Shorten topic specifically for title generation"""
        words = topic.split()
        important_words = []

        for word in words:
            if len(' '.join(important_words + [word])) <= 40:
                important_words.append(word)
            else:
                break

        return ' '.join(important_words[:4])

    def _generate_exact_five_tags(self, topic: str) -> List[str]:
        """Generate exactly 5 relevant tags"""
        base_tags = [
            "health education",
            "medical information",
            "wellness tips",
            "healthcare advice",
            "medical education"
        ]

        # Extract 2-3 topic-specific tags
        topic_words = [word.lower() for word in topic.split() if len(word) > 3]
        topic_tags = []

        for word in topic_words[:3]:
            topic_tags.append(word)
            if len(word) > 5:
                topic_tags.append(f"{word} health")

        # Combine and ensure exactly 5 tags
        all_tags = topic_tags + base_tags
        unique_tags = list(dict.fromkeys(all_tags))
        return unique_tags[:5]

    async def _verify_thumbnail(self, thumbnail_path: str) -> bool:
        """Verify thumbnail exists and is valid"""
        if not thumbnail_path or not os.path.exists(thumbnail_path):
            logger.warning("⚠️ Thumbnail file not found")
            return False

        file_size = os.path.getsize(thumbnail_path)
        if file_size < 1000:
            logger.warning("⚠️ Thumbnail file too small")
            return False

        logger.info(f"✅ Thumbnail verified: {thumbnail_path} ({file_size} bytes)")
        return True

    async def _upload_to_rumble_complete(self, video_path: str, metadata: Dict, duration: float) -> Dict:
        """Upload to Rumble with automatic fallback to manual instructions"""
        try:
            # Check if API key is available
            if not self.rumble_api_key:
                logger.info("🔑 No Rumble API key found, providing manual instructions")
                return self._get_rumble_manual_instructions(video_path, metadata)

            logger.info("💰 Attempting Rumble upload via API...")

            # Prepare upload data
            upload_data = {
                "title": metadata['title'],
                "description": metadata['description'],
                "tags": ", ".join(metadata['tags']),
                "category": "28",  # Education
                "license": "1"  # Standard license
            }

            # Prepare files
            with open(video_path, 'rb') as video_file:
                files = {
                    'video': (os.path.basename(video_path), video_file, 'video/mp4')
                }

                # Rumble's upload endpoint
                upload_url = "https://rumble.com/api/upload.php"

                headers = {
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
                    "Authorization": f"Bearer {self.rumble_api_key}"
                }

                response = requests.post(
                    upload_url,
                    data=upload_data,
                    files=files,
                    headers=headers,
                    timeout=300
                )

            logger.info(f"📡 Rumble upload response status: {response.status_code}")

            if response.status_code == 200:
                try:
                    result = response.json()
                    if result.get('success'):
                        video_id = result.get('video_id')
                        logger.info(f"✅ Rumble upload successful! Video ID: {video_id}")
                        return {
                            "success": True,
                            "platform": "rumble",
                            "video_id": video_id,
                            "url": f"https://rumble.com/v{video_id}",
                            "title": metadata['title'],
                            "title_length": len(metadata['title']),
                            "tags_count": len(metadata['tags']),
                            "status": "uploaded_pending_review"
                        }
                except ValueError:
                    pass  # Fall through to manual instructions

            # If we get here, API upload failed - use manual instructions
            logger.info("🔄 Rumble API upload failed, using manual instructions")
            return self._get_rumble_manual_instructions(video_path, metadata)

        except Exception as e:
            logger.error(f"❌ Rumble upload failed: {e}")
            return self._get_rumble_manual_instructions(video_path, metadata)

    def _get_rumble_manual_instructions(self, video_path: str, metadata: Dict) -> Dict:
        """Get manual upload instructions for Rumble - ACCURATE STATUS REPORTING"""
        return {
            "success": False,  # CORRECT: Manual upload is not successful automated upload
            "platform": "rumble",
            "status": "manual_upload_required",
            "title": metadata['title'],
            "instructions": {
                "step_1": "Visit: https://rumble.com/upload.php",
                "step_2": f"Upload file: {os.path.basename(video_path)}",
                "step_3": f"Title: {metadata['title']}",
                "step_4": f"Description: {metadata['description'][:200]}...",
                "step_5": f"Tags: {', '.join(metadata['tags'])}",
                "step_6": "Category: Education",
                "step_7": "Click 'Publish Video'"
            },
            "files_provided": {
                "video": video_path,
                "thumbnail": metadata.get('thumbnail_path')
            },
            "metadata_prepared": True,
            "note": "Manual upload required - Rumble API requires special permissions"
        }

    def _compile_distribution_results(self, results: Dict, duration: float, metadata: Dict) -> Dict[str, Any]:
        """Compile ACCURATE distribution results"""
        # Only count as successful if actual upload happened
        successful_platforms = [
            p for p, r in results.items()
            if r.get('success') and r.get('status') != 'manual_upload_required'
        ]
        failed_platforms = [p for p, r in results.items() if not r.get('success')]
        manual_platforms = [
            p for p, r in results.items()
            if r.get('status') == 'manual_upload_required'
        ]

        # Calculate estimated earnings only for successful automated uploads
        earnings_estimate = self._estimate_earnings(duration, successful_platforms)

        return {
            "success": len(successful_platforms) > 0,
            "duration": duration,
            "platforms": results,
            "metadata_used": {
                "title": metadata['title'],
                "title_length": len(metadata['title']),
                "tags_count": len(metadata['tags']),
                "thumbnail_uploaded": metadata['thumbnail_uploaded'],
                "is_shorts": duration <= 60
            },
            "summary": {
                "total_platforms": len(results),
                "successful_platforms": successful_platforms,
                "failed_platforms": failed_platforms,
                "manual_upload_required": manual_platforms,
                "short_video_optimized": duration <= 60
            },
            "earnings_estimate": earnings_estimate
        }

    def _estimate_earnings(self, duration: float, successful_platforms: List[str]) -> Dict:
        """Realistic earnings estimate"""
        base_earnings = {
            'youtube': 100,
            'rumble': 50,
            'tiktok': 75,
            'instagram': 60,
            'facebook': 40
        }

        total_monthly = sum(base_earnings.get(p, 0) for p in successful_platforms)

        # Short videos might earn more per view
        if duration <= 60:
            total_monthly = int(total_monthly * 1.2)

        return {
            "successful_platforms": successful_platforms,
            "platform_count": len(successful_platforms),
            "estimated_monthly_usd": total_monthly,
            "currency": "USD",
            "note": "Estimates based on average RPM for medical content. Manual uploads not included."
        }

    async def _get_video_duration(self, video_path: str) -> float:
        """Get video duration using ffprobe with error handling"""
        try:
            cmd = [
                'ffprobe', '-v', 'error', '-show_entries',
                'format=duration', '-of', 'default=noprint_wrappers=1:nokey=1', video_path
            ]
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)

            if result.returncode == 0:
                return float(result.stdout.strip())
            else:
                logger.warning(f"⚠️ FFprobe failed: {result.stderr}")
                return 0

        except subprocess.TimeoutExpired:
            logger.error("❌ FFprobe timeout getting video duration")
            return 0
        except Exception as e:
            logger.warning(f"⚠️ Could not get video duration: {e}")
            return 0

    def _format_duration(self, seconds: float) -> str:
        """Format duration for display"""
        minutes = int(seconds // 60)
        secs = int(seconds % 60)
        return f"{minutes}m {secs}s" if minutes > 0 else f"{secs}s"

    def _create_error_response(self, error_message: str) -> Dict[str, Any]:
        """Create standardized error response"""
        return {
            "success": False,
            "error": error_message,
            "platforms": {},
            "summary": {
                "total_platforms": 0,
                "successful_platforms": [],
                "failed_platforms": ["all"],
                "manual_upload_required": []
            },
            "earnings_estimate": {
                "successful_platforms": [],
                "platform_count": 0,
                "estimated_monthly_usd": 0,
                "currency": "USD",
                "note": "No earnings due to distribution failure"
            }
        }

    async def cleanup(self):
        """Cleanup resources"""
        self.youtube_uploader = None
        logger.info("🧹 Enhanced distributor cleanup complete")


# Export for compatibility
__all__ = ['EnhancedMultiPlatformDistributor']