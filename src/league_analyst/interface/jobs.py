"""Runs slow work in the background, so the app never freezes."""

import logging
import threading
from collections.abc import Callable, Iterable
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass
class Job:
    done: bool = False
    error: str | None = None
    step: str = ""


class Jobs:
    def __init__(self) -> None:
        self._jobs: dict[str, Job] = {}

    def start(self, name: str, work: Callable[[], Iterable[str] | None]) -> Job:
        """Starts the work, unless it is already running. It can name its steps as it goes."""
        job = self._jobs.get(name)
        if job is None or job.done:
            job = self._jobs[name] = Job()
            threading.Thread(target=self._run, args=(name, job, work), daemon=True).start()
        return job

    def get(self, name: str) -> Job | None:
        return self._jobs.get(name)

    def forget(self) -> None:
        """Drops what is finished, so that it is done again with new data."""
        self._jobs = {name: job for name, job in self._jobs.items() if not job.done}

    @staticmethod
    def _run(name: str, job: Job, work: Callable[[], Iterable[str] | None]) -> None:
        try:
            for step in work() or ():
                job.step = step
        except (ValueError, OSError, RuntimeError) as error:
            # These are written for people.
            logger.warning("%s stopped: %s", name, error)
            job.error = str(error)
        except Exception:
            logger.exception("%s failed", name)
            job.error = "Something went wrong. The terminal shows the details"
        job.done = True
