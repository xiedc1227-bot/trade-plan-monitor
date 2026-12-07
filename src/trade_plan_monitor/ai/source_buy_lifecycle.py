"""Source declarations that authorize the native daily BUY lifecycle."""

import re

from trade_plan_monitor.ai.source_boundaries import partition_at, source_partitions
from trade_plan_monitor.ai.source_obligations import declarations
from trade_plan_monitor.domain.unified_plan_models import DailyBuyLifecycle

_PATH = re.compile(r"buy_lifecycle(?:\.(entry_rule_id|entry_paths|after_risk_exit))?")


def is_buy_lifecycle_path(path):
    return _PATH.fullmatch(path) is not None


def buy_lifecycle_declarations(source):
    if "buy_lifecycle" not in source:
        return ()
    partitions = source_partitions(source)
    return tuple(
        row for row in declarations(source)
        if is_buy_lifecycle_path(row.path) and partition_at(partitions, row.start) == "A"
    )


def declared_buy_lifecycle(rows):
    if not rows:
        return None
    values = {}
    for row in rows:
        field = _PATH.fullmatch(row.path)[1]
        fields = {field: row.value} if field else row.value
        if not isinstance(fields, dict) or not fields or values.keys() & fields.keys():
            raise ValueError("invalid or duplicated BUY lifecycle declaration")
        values.update(fields)
    return DailyBuyLifecycle.model_validate(values)
