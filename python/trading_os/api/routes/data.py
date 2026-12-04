"""The Data Center (lot E1; docs/strategy-platform/15 §6.3).

Reading is ``read:platform``. An import is ``data:import``: the request is checked here and queued as a ``data.import`` job (202), run by a
research worker; an agent may import, under its own role, and sees only its own jobs. Declaring the partitions is
``data:partition:declare`` — never an agent's — and archiving a dataset is a person's. The preview never shows ``FINAL_TEST``.
Not yet: the MetaTrader source (an open terminal is needed) and ``/data/instruments`` (the specifications come with that source).
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel

from trading_os.api.routes.governance import caller
from trading_os.platform.data.models import (
    ArchiveRequest,
    DatasetImportRequest,
    DatasetView,
    ImportAccepted,
    ImportJob,
    PartitionsRequest,
    Preview,
    QualityReport,
    SourceDescription,
)
from trading_os.platform.data.service import PREVIEW_MAX_ROWS, DataCenter
from trading_os.platform.data.sessions import DEFAULT_CALENDAR
from trading_os.shared.errors import ValidationFailed

router = APIRouter(prefix="/api/data", tags=["data"])


def get_data_center(request: Request) -> DataCenter:
    center: DataCenter = request.app.state.data
    return center


Center = Annotated[DataCenter, Depends(get_data_center)]


class Closure(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, frozen=True)
    closed_from: datetime
    closed_to: datetime


class SessionCalendarView(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, frozen=True)
    name: str
    closures: list[Closure]
    not_modelled: list[str]


@router.get(
    "/sources",
    response_model=list[SourceDescription],
    summary="Where data can come from, and the import folder's files",
)
async def list_sources(center: Center) -> list[SourceDescription]:
    return center.sources()


@router.get(
    "/sessions", response_model=SessionCalendarView,
    summary="The market calendar the quality check uses, and its closures in a window (default: the next 7 days)",
)  # fmt: skip
async def sessions(
    start: Annotated[datetime | None, Query(alias="from")] = None,
    end: Annotated[datetime | None, Query(alias="to")] = None,
) -> SessionCalendarView:
    begin = start or datetime.now().astimezone()
    finish = end or begin + timedelta(days=7)
    if begin.tzinfo is None or finish.tzinfo is None or finish <= begin or finish - begin > timedelta(days=92):
        raise ValidationFailed("a window with time zones, at most 92 days", code="window_invalid")
    return SessionCalendarView(
        name=DEFAULT_CALENDAR.name,
        closures=[Closure(closed_from=a, closed_to=b) for a, b in DEFAULT_CALENDAR.closures(begin, finish)],
        not_modelled=["public holidays", "a broker's own shortened sessions"],
    )


@router.post(
    "/datasets/imports", response_model=ImportAccepted, status_code=202,
    summary="Queue an import (synthetic, csv, parquet); the same request by the same caller is the same job",
)  # fmt: skip
async def import_dataset(body: DatasetImportRequest, request: Request, center: Center) -> ImportAccepted:
    return await center.request_import(caller(request), body)


@router.get(
    "/datasets/imports/{job_id}", response_model=ImportJob, summary="An import job: its status, then its result"
)
async def get_import(job_id: str, center: Center) -> ImportJob:
    return await center.import_job(job_id)


@router.get("/datasets", response_model=list[DatasetView], summary="The datasets, newest first")
async def list_datasets(
    center: Center,
    symbol: Annotated[str | None, Query()] = None,
    kind: Annotated[str | None, Query()] = None,
    source: Annotated[str | None, Query()] = None,
    synthetic: Annotated[bool | None, Query()] = None,
    status: Annotated[str | None, Query()] = None,
) -> list[DatasetView]:
    return await center.datasets(symbol=symbol, kind=kind, source=source, synthetic=synthetic, status=status)


@router.get(
    "/datasets/{dataset_id}",
    response_model=DatasetView,
    summary="A dataset: provenance, fingerprint, quality, partitions",
)
async def get_dataset(dataset_id: str, center: Center) -> DatasetView:
    return await center.dataset(dataset_id)


@router.get("/datasets/{dataset_id}/quality", response_model=QualityReport, summary="The quality report of a dataset")
async def get_quality(dataset_id: str, center: Center) -> QualityReport:
    return await center.quality(dataset_id)


@router.get(
    "/datasets/{dataset_id}/preview", response_model=Preview,
    summary=f"Rows of a dataset (at most {PREVIEW_MAX_ROWS}), never inside FINAL_TEST",
)  # fmt: skip
async def preview(
    dataset_id: str,
    center: Center,
    start: Annotated[datetime | None, Query(alias="from")] = None,
    end: Annotated[datetime | None, Query(alias="to")] = None,
    limit: Annotated[int, Query(ge=1, le=PREVIEW_MAX_ROWS)] = 1000,
) -> Preview:
    return await center.preview(dataset_id, start=start, end=end, limit=limit)


@router.post(
    "/datasets/{dataset_id}/partitions", response_model=DatasetView, status_code=201,
    summary="Declare TRAIN, VALIDATION and FINAL_TEST — once, in that order in time; never an agent's",
)  # fmt: skip
async def declare_partitions(dataset_id: str, body: PartitionsRequest, request: Request, center: Center) -> DatasetView:
    return await center.declare_partitions(caller(request), dataset_id, body)


@router.post(
    "/datasets/{dataset_id}/archive", response_model=DatasetView,
    summary="Archive a dataset (a person's decision; refused while a run uses it)",
)  # fmt: skip
async def archive_dataset(dataset_id: str, body: ArchiveRequest, request: Request, center: Center) -> DatasetView:
    return await center.archive(caller(request), dataset_id, body.reason)
