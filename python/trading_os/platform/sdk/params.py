"""Strategy parameters (15 §2.3): a frozen pydantic model, its JSON schema, and the fingerprint of a configuration.

A strategy declares its parameters once, with types and bounds; the same model validates a configuration, feeds the cockpit form and the
optimiser's search space (through the JSON schema), and is hashed into every manifest. A value outside its bounds is refused, never
clamped. No engine import: the registry and the inspector read parameters without NautilusTrader.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from pydantic import BaseModel, ConfigDict, ValidationError

from trading_os.platform.engine.manifest import config_hash


class StrategyParams(BaseModel):
    """Base class of every strategy's parameters. Subclasses only add fields (``Annotated[float, Field(ge=…, le=…)]``)."""

    model_config = ConfigDict(frozen=True, extra="forbid")


class InvalidParamsError(ValueError):
    """A configuration does not satisfy its strategy's parameter model. ``code`` is stable (15 §8): ``params_invalid``."""

    code = "params_invalid"

    def __init__(self, model: type[StrategyParams], errors: list[dict[str, Any]]) -> None:
        fields = ", ".join(".".join(str(p) for p in e.get("loc", ())) or "<root>" for e in errors)
        super().__init__(f"invalid parameters for {model.__name__}: {fields}")
        self.model = model
        self.errors = errors


def validate_params(model: type[StrategyParams], values: Mapping[str, Any] | StrategyParams) -> StrategyParams:
    """Validate a configuration against its model. An instance of the model is re-validated (it may have been built elsewhere)."""
    if not (isinstance(model, type) and issubclass(model, StrategyParams)):
        raise TypeError(f"{model!r} is not a StrategyParams model")
    raw = values.model_dump(mode="json") if isinstance(values, BaseModel) else dict(values)
    try:
        return model.model_validate(raw)
    except ValidationError as exc:
        details = [{"loc": list(e["loc"]), "type": e["type"], "msg": e["msg"]} for e in exc.errors()]
        raise InvalidParamsError(model, details) from exc


def params_json_schema(model: type[StrategyParams]) -> dict[str, Any]:
    """The JSON schema stored with the strategy version: the cockpit's form and the optimiser's bounds come from it."""
    return model.model_json_schema(mode="validation")


def params_schema_sha256(model: type[StrategyParams]) -> str:
    return config_hash(params_json_schema(model))


def config_sha256(params: StrategyParams) -> str:
    """``config_sha256 = sha256(canonical_json(values))`` (15 §2.3): the same values give the same fingerprint, whatever their order."""
    return config_hash(params.model_dump(mode="json"))
