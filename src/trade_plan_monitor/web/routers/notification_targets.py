"""Local aliases, subscriptions and explicitly confirmed notification operations."""

import asyncio
from contextlib import contextmanager
from typing import Annotated, Literal, Self
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from pydantic import ConfigDict, Field, model_validator
from sqlalchemy.exc import SQLAlchemyError
from yaml import YAMLError

from trade_plan_monitor.market_data.models import AShareSymbol
from trade_plan_monitor.notifications.external_admission import AdmissionBlocked
from trade_plan_monitor.state.external_delivery_repository import ExternalConflict, ExternalNotFound
from trade_plan_monitor.web.errors import ApiError
from trade_plan_monitor.web.notification_service import NotificationService
from trade_plan_monitor.web.schemas import ApiErrorCode, ApiValue, MutationContextDependency

router = APIRouter(prefix="/api/v1", tags=["notification-targets"])
_Alias = Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{1,128}$")]
_Category = Literal["TRADE", "RISK", "REMINDER"]
_Channel = Literal["WEBHOOK", "FEISHU", "DINGTALK", "WECOM", "EMAIL", "TELEGRAM", "DISCORD"]


class NotificationDestinationView(ApiValue):
    alias: _Alias
    channel: _Channel
    destination_id: _Alias
    destination_revision: int = Field(ge=1)


class NotificationTargetCreate(NotificationDestinationView):
    model_config = ConfigDict(validate_by_name=False, validate_by_alias=True)
    enabled: bool
    categories: list[_Category] = Field(min_length=1, max_length=3)
    symbols: list[AShareSymbol] = Field(max_length=500)

    @model_validator(mode="after")
    def unique_subscriptions(self) -> Self:
        if len(set(self.categories)) != len(self.categories) or len(set(self.symbols)) != len(
            self.symbols
        ):
            raise ValueError("duplicate subscription")
        return self


class NotificationTargetUpdate(NotificationTargetCreate):
    expected_revision: int = Field(ge=0)


class NotificationTargetView(NotificationTargetCreate):
    target_id: str
    revision: int
    available: bool


class NotificationTargetPage(ApiValue):
    external_enabled: bool
    destinations: list[NotificationDestinationView]
    items: list[NotificationTargetView]


class NotificationConfirmation(ApiValue):
    model_config = ConfigDict(validate_by_name=False, validate_by_alias=True)
    expected_revision: int = Field(ge=0)
    destination_id: _Alias
    destination_revision: int = Field(ge=1)
    confirmed: bool

    @model_validator(mode="after")
    def explicit_consent(self) -> Self:
        if not self.confirmed:
            raise ValueError("confirmation required")
        return self


class NotificationTestResult(ApiValue):
    status: str
    reason_code: str


class ExternalAttemptView(NotificationTestResult):
    number: int
    started_at: str


class ExternalDeliveryView(NotificationDestinationView):
    delivery_id: str
    target_id: str
    event_id: str
    revision: int
    target_revision: int
    status: str
    reason_code: str
    can_retry: bool
    # Separate from the receipt: why manual retry is currently unavailable.
    retry_block_reason: Annotated[str, Field(pattern=r"^[A-Z][A-Z0-9_]{0,95}$")] | None
    attempts: list[ExternalAttemptView]

    @model_validator(mode="after")
    def consistent_retry(self) -> Self:
        if self.can_retry and self.retry_block_reason is not None:
            raise ValueError("retry reported both available and blocked")
        return self


class ExternalDeliveryPage(ApiValue):
    external_enabled: bool
    items: list[ExternalDeliveryView]


def _service(request: Request) -> NotificationService:
    service = getattr(request.app.state, "external_notifications", None)
    if service is None:
        raise ApiError(ApiErrorCode.SERVICE_UNAVAILABLE)
    return service


Service = Annotated[NotificationService, Depends(_service)]


@contextmanager
def _errors():
    try:
        yield
    except ExternalNotFound:
        raise ApiError(ApiErrorCode.NOT_FOUND) from None
    except ExternalConflict:
        raise ApiError(ApiErrorCode.CONFLICT) from None
    except AdmissionBlocked as error:
        code = (
            ApiErrorCode.SERVICE_UNAVAILABLE
            if error.reason in {"STOPPING", "EXTERNAL_DISABLED", "GENERATION_CHANGED"}
            else ApiErrorCode.CONFLICT
        )
        raise ApiError(code) from None
    except SQLAlchemyError, ValueError, OSError, YAMLError:
        raise ApiError(ApiErrorCode.SERVICE_UNAVAILABLE) from None


@router.get("/notification-targets")
def list_notification_targets(service: Service) -> NotificationTargetPage:
    with _errors():
        return NotificationTargetPage.model_validate(service.targets())


@router.post("/notification-targets")
def add_notification_target(
    command: NotificationTargetCreate, context: MutationContextDependency, service: Service
) -> NotificationTargetView:
    with _errors():
        result = service.save(None, command.model_dump(by_alias=True), context.idempotency_key)
        return NotificationTargetView.model_validate(result)


@router.put("/notification-targets/{targetId}")
def edit_notification_target(
    targetId: UUID,
    command: NotificationTargetUpdate,
    context: MutationContextDependency,
    service: Service,
) -> NotificationTargetView:
    with _errors():
        result = service.save(
            str(targetId), command.model_dump(by_alias=True), context.idempotency_key
        )
        return NotificationTargetView.model_validate(result)


@router.post("/notification-targets/{targetId}/test")
async def test_notification_target(
    targetId: UUID,
    command: NotificationConfirmation,
    context: MutationContextDependency,
    service: Service,
) -> NotificationTestResult:
    with _errors():
        result = await service.test_target(
            str(targetId), command.model_dump(by_alias=True), context.idempotency_key
        )
        return NotificationTestResult.model_validate(result)


@router.get("/notification-deliveries")
def list_notification_deliveries(
    event_id: Annotated[UUID, Query(alias="eventId")],
    service: Service,
) -> ExternalDeliveryPage:
    with _errors():
        return ExternalDeliveryPage.model_validate(service.deliveries(str(event_id)))


@router.post("/notification-deliveries/{deliveryId}/retry")
async def retry_notification_delivery(
    deliveryId: UUID,
    command: NotificationConfirmation,
    context: MutationContextDependency,
    service: Service,
) -> ExternalDeliveryView:
    with _errors():
        result = await asyncio.to_thread(
            service.retry,
            str(deliveryId),
            command.model_dump(by_alias=True),
            context.idempotency_key,
        )
        service.worker.wake()
        return ExternalDeliveryView.model_validate(result)
