"""Ports for time and identifiers, so that use cases stay deterministic in tests."""

from collections.abc import Callable
from datetime import datetime

type Clock = Callable[[], datetime]
type IdFactory = Callable[[], str]
