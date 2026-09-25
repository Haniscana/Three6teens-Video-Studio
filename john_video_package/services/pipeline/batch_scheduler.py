# batch_scheduler.py
import asyncio
import csv
import json
import logging
from datetime import datetime, timedelta
from pathlib import Path
from typing import List, Dict, Any
import schedule
import time
import sys

logger = logging.getLogger(__name__)


class BatchProductionScheduler:
    """
    📅 Automated batch video production scheduler with JSON support
    """

    def __init__(self, config_manager):
        self.config_manager = config_manager
        self.running = False
        self.current_jobs = {}
        self.schedule_file = Path("schedule.json")
        self._load_schedule()

    def _load_schedule(self):
        """Load schedule from JSON file"""
        self.schedule_data = {
            "version": "1.0",
            "schedule_name": "Daily Medical Videos",
            "created_at": datetime.now().isoformat(),
            "scheduled_jobs": [],
            "settings": {
                "max_concurrent_jobs": 2,
                "retry_failed_jobs": True,
                "max_retries": 3,
                "notify_on_completion": False
            }
        }

        if self.schedule_file.exists():
            try:
                with open(self.schedule_file, 'r', encoding='utf-8') as f:
                    loaded_data = json.load(f)
                self.schedule_data.update(loaded_data)
                logger.info(f"✅ Schedule loaded: {len(self.schedule_data['scheduled_jobs'])} jobs")
            except Exception as e:
                logger.error(f"❌ Schedule load failed: {e}")
        else:
            self._save_schedule()
            logger.info("📄 Created new schedule file")

    def _save_schedule(self):
        """Save schedule to JSON file"""
        try:
            with open(self.schedule_file, 'w', encoding='utf-8') as f:
                json.dump(self.schedule_data, f, indent=2, ensure_ascii=False)
        except Exception as e:
            logger.error(f"❌ Schedule save failed: {e}")

    def add_scheduled_job(self, job_data: Dict) -> str:
        """Add a new scheduled job"""
        job_id = f"job_{datetime.now().strftime('%Y%m%d_%H%M%S')}"

        job = {
            "job_id": job_id,
            "topic": job_data["topic"],
            "voice": job_data.get("voice", "Christopher"),
            "style": job_data.get("style", "educational"),
            "duration": job_data.get("duration", "2-3 minutes"),
            "upload": job_data.get("upload", False),
            "background_music": job_data.get("background_music", True),
            "schedule_time": job_data.get("schedule_time", "09:00"),
            "enabled": job_data.get("enabled", True),
            "last_run": None,
            "next_run": self._calculate_next_run(job_data.get("schedule_time", "09:00"))
        }

        self.schedule_data["scheduled_jobs"].append(job)
        self._save_schedule()
        logger.info(f"✅ Added scheduled job: {job_id} - {job_data['topic']}")
        return job_id

    def _calculate_next_run(self, schedule_time: str) -> str:
        """Calculate next run time"""
        today = datetime.now()
        try:
            hour, minute = map(int, schedule_time.split(':'))
            next_run = today.replace(hour=hour, minute=minute, second=0, microsecond=0)

            # If time already passed today, schedule for tomorrow
            if next_run < today:
                next_run += timedelta(days=1)

            return next_run.isoformat()
        except Exception:
            # Default to tomorrow at 09:00
            tomorrow = today + timedelta(days=1)
            return tomorrow.replace(hour=9, minute=0, second=0, microsecond=0).isoformat()

    def remove_scheduled_job(self, job_id: str) -> bool:
        """Remove a scheduled job"""
        initial_count = len(self.schedule_data["scheduled_jobs"])
        self.schedule_data["scheduled_jobs"] = [
            job for job in self.schedule_data["scheduled_jobs"]
            if job["job_id"] != job_id
        ]

        if len(self.schedule_data["scheduled_jobs"]) < initial_count:
            self._save_schedule()
            logger.info(f"✅ Removed scheduled job: {job_id}")
            return True
        return False

    def enable_job(self, job_id: str, enabled: bool = True) -> bool:
        """Enable or disable a scheduled job"""
        for job in self.schedule_data["scheduled_jobs"]:
            if job["job_id"] == job_id:
                job["enabled"] = enabled
                self._save_schedule()
                status = "enabled" if enabled else "disabled"
                logger.info(f"✅ {status.capitalize()} job: {job_id}")
                return True
        return False

    def get_scheduled_jobs(self) -> List[Dict]:
        """Get all scheduled jobs"""
        return self.schedule_data["scheduled_jobs"]

    def get_enabled_jobs(self) -> List[Dict]:
        """Get only enabled scheduled jobs"""
        return [job for job in self.schedule_data["scheduled_jobs"] if job.get("enabled", True)]

    def setup_scheduled_jobs(self):
        """Setup all enabled jobs in the scheduler"""
        schedule.clear()
        enabled_jobs = self.get_enabled_jobs()

        for job in enabled_jobs:
            if job.get("enabled", True):
                self._schedule_single_job(job)

        logger.info(f"📅 Scheduled {len(enabled_jobs)} jobs")

    def _schedule_single_job(self, job: Dict):
        """Schedule a single job"""

        def job_wrapper():
            asyncio.create_task(self._execute_scheduled_job(job))

        try:
            schedule_time = job.get("schedule_time", "09:00")
            schedule.every().day.at(schedule_time).do(job_wrapper)
            logger.info(f"⏰ Scheduled job {job['job_id']} at {schedule_time}")
        except Exception as e:
            logger.error(f"❌ Failed to schedule job {job['job_id']}: {e}")

    async def _execute_scheduled_job(self, job: Dict):
        """Execute a scheduled job"""
        job_id = job["job_id"]
        logger.info(f"🎬 Executing scheduled job: {job_id} - {job['topic']}")

        try:
            # Update job status
            self._update_job_status(job_id, "running", datetime.now().isoformat())

            # Process the video
            result = await self._process_single_video({
                "topic": job["topic"],
                "voice": job["voice"],
                "style": job["style"],
                "duration": job["duration"],
                "upload": job["upload"],
                "background_music": job["background_music"]
            })

            # Update job status
            if result.get("success"):
                self._update_job_status(job_id, "completed", datetime.now().isoformat())
                logger.info(f"✅ Scheduled job completed: {job_id}")
            else:
                self._update_job_status(job_id, "failed", datetime.now().isoformat(), result.get("error"))
                logger.error(f"❌ Scheduled job failed: {job_id} - {result.get('error')}")

        except Exception as e:
            self._update_job_status(job_id, "failed", datetime.now().isoformat(), str(e))
            logger.error(f"💥 Scheduled job crashed: {job_id} - {e}")

    def _update_job_status(self, job_id: str, status: str, last_run: str, error: str = None):
        """Update job status in schedule data"""
        for job in self.schedule_data["scheduled_jobs"]:
            if job["job_id"] == job_id:
                job["last_run"] = last_run
                job["last_status"] = status
                if error:
                    job["last_error"] = error
                job["next_run"] = self._calculate_next_run(job.get("schedule_time", "09:00"))
                break
        self._save_schedule()

    async def process_batch_csv(self, csv_file: str) -> Dict[str, Any]:
        """Process a CSV file with multiple video production tasks"""
        results = []

        try:
            with open(csv_file, 'r', encoding='utf-8') as f:
                reader = csv.DictReader(f)

                for row_num, row in enumerate(reader, 1):
                    try:
                        # Validate row
                        topic = row.get('topic', '').strip()
                        if not self.config_manager.validate_topic(topic):
                            logger.warning(f"⚠️ Skipping invalid topic at row {row_num}: {topic}")
                            continue

                        # Process video
                        result = await self._process_single_video(row)
                        results.append(result)

                        # Respect rate limiting
                        await asyncio.sleep(2)

                    except Exception as e:
                        logger.error(f"❌ Row {row_num} failed: {e}")
                        results.append({
                            "success": False,
                            "error": str(e),
                            "row": row_num,
                            "topic": row.get('topic', 'unknown')
                        })

            return {
                "batch_id": f"batch_{datetime.now().strftime('%Y%m%d_%H%M%S')}",
                "total_processed": len(results),
                "successful": len([r for r in results if r.get('success')]),
                "failed": len([r for r in results if not r.get('success')]),
                "results": results,
                "completed_at": datetime.now().isoformat()
            }

        except Exception as e:
            logger.error(f"❌ Batch processing failed: {e}")
            return {
                "success": False,
                "error": str(e),
                "batch_id": f"batch_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
            }

    async def _process_single_video(self, row: Dict) -> Dict[str, Any]:
        """Process a single video from row data"""
        from john_video_package.services.pipeline.intelligent_orchestrator import IntelligentVideoOrchestrator

        try:
            # Get orchestrator
            config = self.config_manager.get_video_config()
            orchestrator = IntelligentVideoOrchestrator(config)

            # Extract parameters with defaults
            topic = row['topic']
            voice = row.get('voice', self.config_manager.config['batch_processing']['default_voice'])
            style = row.get('style', self.config_manager.config['batch_processing']['default_style'])
            duration = row.get('duration', self.config_manager.config['batch_processing']['default_duration'])
            upload = row.get('upload', 'false').lower() == 'true'
            background_music = row.get('background_music', 'true').lower() == 'true'
            modify_script = row.get('modify_script', '')

            # Execute production
            result = await orchestrator.create_complete_video(
                topic=topic,
                voice=voice,
                style=style,
                duration=duration,
                modify_script=modify_script if modify_script else None,
                upload=upload,
                background_music=background_music
            )

            orchestrator.close()
            return result

        except Exception as e:
            logger.error(f"❌ Single video processing failed for '{row.get('topic', 'unknown')}': {e}")
            return {
                "success": False,
                "error": str(e),
                "topic": row.get('topic', 'unknown')
            }

    def start_scheduler(self):
        """Start the background scheduler"""
        self.setup_scheduled_jobs()
        self.running = True
        logger.info("🚀 Starting production scheduler")

        while self.running:
            schedule.run_pending()
            time.sleep(60)  # Check every minute

    def stop_scheduler(self):
        """Stop the scheduler"""
        self.running = False
        logger.info("🛑 Production scheduler stopped")