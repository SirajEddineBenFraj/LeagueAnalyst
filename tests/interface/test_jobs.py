import asyncio
from typing import Any
from unittest.mock import AsyncMock, Mock

import pytest

from league_analyst.interface.jobs import Job
from league_analyst.interface.pro_api import ProApi
from league_analyst.interface.scout_api import ScoutApi


class EndsWhileReading(dict[Any, Any]):
    """The work ends right after the page's answer was read, which is the worst moment."""

    def __init__(self, job: Job) -> None:
        self._job = job

    def get(self, key: Any, default: Any = None) -> Any:
        self._job.done = True
        return default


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
