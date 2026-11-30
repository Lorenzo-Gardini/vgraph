"""Example functions for graphs/retry.yaml: a loop that retries until the check passes."""

import asyncio
from enum import Enum

from vgraph import branch, node

DELAY = 0.5  # seconds each node sleeps, so the UI shows the blue "running" state
ATTEMPTS = 3  # the check passes on this attempt


class Verdict(Enum):
    RETRY = "retry"
    DONE = "done"


@node
async def download(feedback: str = "") -> int:
    """Returns the attempt number; feedback holds one 'x' per earlier attempt."""
    await asyncio.sleep(DELAY)
    return len(feedback) + 1


@node(out="feedback")
async def evaluate(download: int) -> str:
    await asyncio.sleep(DELAY)
    return "x" * download


@branch
async def check(feedback: str) -> Verdict:
    await asyncio.sleep(DELAY)
    return Verdict.DONE if len(feedback) >= ATTEMPTS else Verdict.RETRY


@node
async def publish(download: int) -> str:
    await asyncio.sleep(DELAY)
    return f"published after {download} attempts"
