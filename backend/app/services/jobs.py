"""One local worker; SQLite owns the queue, browser connections do not."""
import asyncio
import logging
from starlette.concurrency import run_in_threadpool
from app import job_storage

logger=logging.getLogger(__name__)


class GenerationWorker:
    def __init__(self,handler):
        self.handler=handler
        self.task=None
        self.closing=False
        self.active_job=None

    def start(self):
        self.task=asyncio.create_task(self.run())

    async def run(self):
        while not self.closing:
            try:
                job_id=await run_in_threadpool(job_storage.claim_next)
                if job_id:
                    if self.closing:
                        await run_in_threadpool(job_storage.release_claim,job_id)
                        return
                    self.active_job=job_id
                    try:
                        await self.handler(job_id)
                    finally:
                        self.active_job=None
                else:
                    await asyncio.sleep(.5)
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception('Generation worker error')
                await asyncio.sleep(1)

    async def stop(self):
        self.closing=True
        if self.task:
            if not self.active_job:
                # Let an in-flight SQLite claim close its connection before shutdown.
                try:
                    await asyncio.wait_for(asyncio.shield(self.task),timeout=30)
                    return
                except asyncio.TimeoutError:
                    pass
            else:
                job=await run_in_threadpool(job_storage.get,self.active_job)
                if job['stage'] in ('saving','deploying'):
                    try:
                        await asyncio.wait_for(asyncio.shield(self.task),timeout=30)
                        return
                    except asyncio.TimeoutError:
                        pass
            self.task.cancel()
            try:
                await self.task
            except asyncio.CancelledError:
                pass
