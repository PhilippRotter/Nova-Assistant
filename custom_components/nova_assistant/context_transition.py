"""Typed context transitions shared by execution and isolated replay."""
from dataclasses import dataclass

from .dynamic_history import HistoricalMeasurement
from .dynamic_query import Request
from .history_quality import Window


@dataclass(frozen=True)
class MeasurementContext:
    request: Request
    entity: str
    route: str | None = None
    history: HistoricalMeasurement | None = None
    period: Window | None = None


@dataclass(frozen=True)
class TurnContext:
    reads: object
    lights: object
    key: tuple
    read_token: object
    light_token: object
    fingerprint: bytes

    def measurement(self,result: MeasurementContext):
        self.reads.remember(self.key,self.read_token,result.request,result.entity,self.fingerprint,
                            route=result.route,history=result.history,period=result.period)

    def light(self,reviewed):
        self.lights.remember(self.key,self.light_token,self.fingerprint,reviewed)


def legacy_history(texts,limit):
    """The legacy classifier receives user messages only, with bounded context."""
    if not limit:
        return []
    return [{"role":"user","content":text[:400]} for text in texts if isinstance(text,str)][-limit:]
