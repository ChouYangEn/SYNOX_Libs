"""自學家教的測試 fixture（共用的東西在 ct.py）。"""
import pytest

from .ct import Mem, engine


@pytest.fixture
def mem():
    return Mem()


@pytest.fixture
def docs(mem):
    return engine("store").Docs(mem)
