"""Five-second direction and ten-second confirmation from Running chart.js.

Only real, newly acquired MQ scans after power-on may be supplied.  Missing
channels or gaps must never be interpreted as eight stable measurements.
"""
from collections import deque
import math


class RunningStability:
    def __init__(self, names, max_gap=3.0):
        self.names = tuple(names)
        self.max_gap = max_gap
        self.reset()

    def reset(self):
        self.points = deque()
        self.directions = {}
        self.last = None

    def update(self, when, values):
        if len(values) != len(self.names) or any(not isinstance(v, (int, float)) or isinstance(v, bool) or not math.isfinite(v) for v in values):
            self.reset()
            return None
        if self.last is not None and (when <= self.last or when - self.last > self.max_gap):
            self.reset()
        self.last = when
        self.points.append((when, tuple(values)))
        while len(self.points) > 1 and self.points[1][0] <= when - 5:
            self.points.popleft()
        if self.points[0][0] > when - 5:
            return None
        statuses = {}
        for index, name in enumerate(self.names):
            diff = values[index] - self.points[0][1][index]
            direction = 1 if diff > 0 else -1 if diff < 0 else 0
            previous = self.directions.get(name)
            since = when if previous is None or previous[0] != direction else previous[1]
            self.directions[name] = (direction, since)
            statuses[name] = "Stabil" if direction == 0 or when - since < 10 else ("Menaik" if direction > 0 else "Menurun")
        return statuses
