import asyncio
import time
from collections.abc import Iterator
from threading import Event
from typing import Any
from unittest.mock import AsyncMock, Mock

import pytest

from league_analyst.interface.jobs import Job, Jobs
from league_analyst.interface.pro_api import ProApi
from league_analyst.interface.scout_api import ScoutApi


class EndsWhileReading(dict[Any, Any]):
    """The work ends right after the page's answer was read, which is the worst moment."""

    def __init__(self, job: Job) -> None:
        self._job = job

    def get(self, key: Any, default: Any = None) -> Any:
        self._job.done = True
        return default


def test_work_says_what_it_is_doing_and_is_forgotten_when_it_is_done() -> None:
    go_on = Event()

    def work() -> Iterator[str]:
        yield "first"
        yield "second"
        go_on.wait(5)
        raise ValueError("no luck")

    jobs = Jobs()
    job = jobs.start("work", work)
    while job.step != "second":
        time.sleep(0.001)
    jobs.forget()
    assert jobs.get("work") is job
    go_on.set()
    while not job.done:
        time.sleep(0.001)
    assert job.error == "no luck"
    jobs.forget()
    assert jobs.get("work") is None


@pytest.fixture
def job() -> Job:
    return Job()


@pytest.fixture
def jobs(job: Job) -> Mock:
    return Mock(get=Mock(return_value=job))


def test_the_page_keeps_asking_for_the_rest_of_a_jungler(job: Job, jobs: Mock) -> None:
    api = ScoutApi(Mock(), jobs)
    api._junglers = EndsWhileReading(job)
    request = Mock(path_params={"team": "T1"})
    assert asyncio.run(api.jungler(request))["done"] is False
    assert asyncio.run(api.jungler(request))["done"] is True


def test_the_page_keeps_asking_for_the_rest_of_a_matchup(job: Job, jobs: Mock) -> None:
    api = ProApi(Mock(), jobs, Mock())
    api._matchups = EndsWhileReading(job)
    asked = {"role": "top", "me": "Gnar", "them": "Jax"}
    request = Mock(json=AsyncMock(return_value=asked))
    assert asyncio.run(api.matchup(request))["done"] is False
    assert asyncio.run(api.matchup(request))["done"] is True
