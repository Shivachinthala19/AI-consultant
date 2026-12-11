from __future__ import annotations

from typing import Optional

from app.config import settings
from ingestion.sitemap_crawler import ingestion_pipeline

try:
    from apscheduler.schedulers.asyncio import AsyncIOScheduler
    from apscheduler.triggers.cron import CronTrigger

    HAS_APSCHEDULER = True
except ImportError:  # pragma: no cover
    AsyncIOScheduler = None  # type: ignore[assignment]
    CronTrigger = None  # type: ignore[assignment]
    HAS_APSCHEDULER = False


class DailyIngestionScheduler:
    """Runs a daily sitemap check to reprocess changed articles and deactivate removed ones."""

    def __init__(self) -> None:
        self.scheduler = AsyncIOScheduler() if HAS_APSCHEDULER else None
        self.job_id = "daily_sitemap_sync"

    async def _daily_job(self) -> None:
        await ingestion_pipeline.run(limit_pages=None, resume=True, force_reprocess=False)

    def start(self) -> None:
        if self.scheduler is None or self.scheduler.running:
            return
        self.scheduler.add_job(
            self._daily_job,
            trigger=CronTrigger(hour=settings.ingestion_cron_hour, minute=settings.ingestion_cron_minute),
            id=self.job_id,
            replace_existing=True,
        )
        self.scheduler.start()

    def stop(self) -> None:
        if self.scheduler is not None and self.scheduler.running:
            self.scheduler.shutdown(wait=False)

    def next_run_iso(self) -> Optional[str]:
        if self.scheduler is None or not self.scheduler.running:
            return None
        job = self.scheduler.get_job(self.job_id)
        if job and job.next_run_time:
            return job.next_run_time.isoformat()
        return None


daily_scheduler = DailyIngestionScheduler()
