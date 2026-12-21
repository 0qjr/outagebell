import json
import sqlite3
from dataclasses import dataclass
from itertools import count, pairwise

from outagebell.statistics import CHART_BUCKETS, ResponsePoint

CHART_WIDTH = 960
CHART_HEIGHT = 240
TIME_LABEL_COUNT = 5
MINIMUM_OUTAGE_WIDTH = 2


@dataclass(frozen=True)
class OutageBand:
    x: float
    width: float


@dataclass(frozen=True)
class Chart:
    line_path: str
    outages: list[OutageBand]
    scale_top: int
    time_labels: list[int]
    hover_points: str


def build_chart(
    points: list[ResponsePoint],
    incidents: list[sqlite3.Row],
    interval_seconds: int,
    start: int,
    end: int,
) -> Chart:
    scale_top = round_scale_up(max((point.response_ms for point in points), default=0))
    positions = [
        (
            round((point.measured_at - start) / (end - start) * CHART_WIDTH, 1),
            round(CHART_HEIGHT - point.response_ms / scale_top * CHART_HEIGHT, 1),
        )
        for point in points
    ]
    longest_gap = 3 * max(interval_seconds, (end - start) // CHART_BUCKETS)
    return Chart(
        line_path=draw_line(points, positions, longest_gap),
        outages=[place_outage(incident, start, end) for incident in incidents],
        scale_top=scale_top,
        time_labels=[
            start + (end - start) * index // (TIME_LABEL_COUNT - 1)
            for index in range(TIME_LABEL_COUNT)
        ],
        hover_points=json.dumps(
            [
                {"x": x, "y": y, "time": point.measured_at, "ms": point.response_ms}
                for point, (x, y) in zip(points, positions, strict=True)
            ]
        ),
    )


def round_scale_up(highest: int) -> int:
    steps = (factor * 10**exponent for exponent in count(1) for factor in (1, 2, 5))
    return next(step for step in steps if step >= highest)


def draw_line(
    points: list[ResponsePoint], positions: list[tuple[float, float]], longest_gap: int
) -> str:
    if not points:
        return ""
    commands = [move_to(positions[0])]
    for (previous, current), position in zip(pairwise(points), positions[1:], strict=True):
        is_continuous = current.measured_at - previous.measured_at <= longest_gap
        commands.append(f"L{position[0]} {position[1]}" if is_continuous else move_to(position))
    return "".join(commands)


def move_to(position: tuple[float, float]) -> str:
    return f"M{position[0]} {position[1]}h0"


def place_outage(incident: sqlite3.Row, start: int, end: int) -> OutageBand:
    first = max(incident["started_at"], start)
    last = min(incident["ended_at"] or end, end)
    width = max((last - first) / (end - start) * CHART_WIDTH, MINIMUM_OUTAGE_WIDTH)
    x = min((first - start) / (end - start) * CHART_WIDTH, CHART_WIDTH - width)
    return OutageBand(round(x, 1), round(width, 1))
