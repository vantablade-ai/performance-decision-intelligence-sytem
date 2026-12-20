import pytest

from engine.bootstrap import DEMO_TIME, create_engine


@pytest.fixture
def clock():
    class Clock:
        now = DEMO_TIME

        def __call__(self):
            return self.now

    return Clock()


@pytest.fixture
def engine(tmp_path, clock):
    return create_engine(tmp_path / "engine.db", clock=clock)
