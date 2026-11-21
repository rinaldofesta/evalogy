"""Count the recorded mechanisms a probe combines."""

from importlib.resources import files

from evalogy.models import Probe
from evalogy.ontology.formats import Artifact


class LevelTable(Artifact):
    version: str
    thresholds: dict[str, int]


def load_level_table() -> LevelTable:
    return LevelTable.model_validate_json(files("evalogy.data").joinpath("levels.json").read_bytes())


def level(probe: Probe, table: LevelTable) -> int:
    count = 0
    for name, value in (probe.difficulty_factors or {}).items():
        if name not in table.thresholds:
            raise ValueError(f"{probe.probe_id}.difficulty_factors.{name}: unknown factor in level table {table.version}")
        if type(value) is not int:
            raise ValueError(f"{probe.probe_id}.difficulty_factors.{name}: expected an integer")
        count += value >= table.thresholds[name]
    return count
