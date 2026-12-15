"""Hyperparameter descriptions and the checks that stand between a request and a model.

A model is only ever built from parameters named here and inside the stated limits, so a request
cannot pass anything else to a library constructor.
"""

from dataclasses import dataclass, field
from typing import Any, Literal

from mltp.training.errors import TrainError

Kind = Literal["int", "float", "choice", "int_list", "bool"]


@dataclass(frozen=True)
class ParamSpec:
    name: str
    kind: Kind
    default: Any
    minimum: float | None = None
    maximum: float | None = None
    choices: tuple[str, ...] = ()
    # for an int_list: how many items it may have
    min_items: int = 1
    max_items: int = 5
    # a parameter that only applies to one kind of problem
    task: str | None = None
    # choices that differ by task, for example a tree's split criterion
    choices_by_task: dict[str, tuple[str, ...]] = field(default_factory=dict)

    def choices_for(self, task: str) -> tuple[str, ...]:
        return self.choices_by_task.get(task, self.choices)

    def describe(self, task: str | None = None) -> dict[str, Any]:
        """The description sent to the interface."""
        return {
            "name": self.name,
            "kind": self.kind,
            "default": self.default,
            "min": self.minimum,
            "max": self.maximum,
            "choices": list(self.choices_for(task) if task else self.choices),
            "min_items": self.min_items if self.kind == "int_list" else None,
            "max_items": self.max_items if self.kind == "int_list" else None,
        }


def _bad(code: str, name: str, **extra: Any) -> TrainError:
    return TrainError(code, {"param": name, **extra})


def check_value(spec: ParamSpec, value: Any, task: str) -> Any:
    """``value`` as the right type, or a ``TrainError`` saying what is wrong with it."""
    if spec.kind in ("int", "float"):
        if isinstance(value, bool) or not isinstance(value, int | float):
            raise _bad("training.param_invalid", spec.name)
        number = int(value) if spec.kind == "int" else float(value)
        if spec.kind == "int" and number != value:
            raise _bad("training.param_invalid", spec.name)
        if spec.minimum is not None and number < spec.minimum:
            raise _bad("training.param_out_of_range", spec.name, min=spec.minimum, max=spec.maximum)
        if spec.maximum is not None and number > spec.maximum:
            raise _bad("training.param_out_of_range", spec.name, min=spec.minimum, max=spec.maximum)
        return number
    if spec.kind == "bool":
        if not isinstance(value, bool):
            raise _bad("training.param_invalid", spec.name)
        return value
    if spec.kind == "choice":
        if not isinstance(value, str) or value not in spec.choices_for(task):
            raise _bad("training.param_invalid", spec.name, allowed=list(spec.choices_for(task)))
        return value
    # int_list
    if not isinstance(value, list | tuple) or not spec.min_items <= len(value) <= spec.max_items:
        raise _bad("training.param_invalid", spec.name)
    items = []
    for item in value:
        if isinstance(item, bool) or not isinstance(item, int):
            raise _bad("training.param_invalid", spec.name)
        if spec.minimum is not None and item < spec.minimum:
            raise _bad("training.param_out_of_range", spec.name, min=spec.minimum, max=spec.maximum)
        if spec.maximum is not None and item > spec.maximum:
            raise _bad("training.param_out_of_range", spec.name, min=spec.minimum, max=spec.maximum)
        items.append(item)
    return items


def validate_params(
    specs: list[ParamSpec],
    defaults: dict[str, Any],
    given: dict[str, Any] | None,
    task: str,
) -> dict[str, Any]:
    """All parameters for a model: the defaults, then ``given`` on top, each one checked."""
    by_name = {s.name: s for s in specs if s.task in (None, task)}
    unknown = sorted(set(given or {}) - set(by_name))
    if unknown:
        raise TrainError("training.unknown_param", {"param": unknown[0]})
    merged = {**defaults, **(given or {})}
    return {
        name: check_value(by_name[name], merged[name], task) for name in by_name if name in merged
    }
