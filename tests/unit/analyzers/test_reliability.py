"""Tests for reliability analyzer."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

from pipeline_doctor.analyzers.reliability import ReliabilityAnalyzer
from pipeline_doctor.core.models import (
    FindingSeverity,
    PipelineJob,
    PipelineRun,
    PipelineStatus,
    PipelineStep,
)


def make_run(jobs):
    start = datetime.now(UTC)
    run = PipelineRun(
        id=uuid4(),
        pipeline_id=uuid4(),
        number=1,
        status=PipelineStatus.SUCCESS,
        started_at=start,
        completed_at=start + timedelta(minutes=10),
    )
    run.jobs = jobs
    return run


def make_job(name="build", status=PipelineStatus.SUCCESS, metadata=None, steps=None):
    start = datetime.now(UTC)
    return PipelineJob(
        id=uuid4(),
        name=name,
        status=status,
        started_at=start,
        completed_at=start + timedelta(minutes=5),
        metadata=metadata or {},
        steps=steps or [],
    )


async def test_clean_run_no_findings():
    result = await ReliabilityAnalyzer().analyze(make_run([make_job()]))
    assert result.findings == []


async def test_single_retry_is_warning():
    job = make_job(metadata={"retry_count": 1})
    result = await ReliabilityAnalyzer().analyze(make_run([job]))
    assert len(result.findings) == 1
    assert result.findings[0].severity == FindingSeverity.WARNING
    assert result.findings[0].evidence["retry_count"] == 1


async def test_multiple_retries_is_error():
    job = make_job(metadata={"retry_count": 3})
    result = await ReliabilityAnalyzer().analyze(make_run([job]))
    assert result.findings[0].severity == FindingSeverity.ERROR


async def test_step_retry_reported():
    step = PipelineStep(
        id=uuid4(),
        name="test",
        status=PipelineStatus.SUCCESS,
        metadata={"retry_count": 2},
    )
    result = await ReliabilityAnalyzer().analyze(make_run([make_job(steps=[step])]))
    assert [f.title for f in result.findings] == ["Step retried 2 time(s)"]
    assert result.findings[0].affected_step == "test"


async def test_job_and_step_timeouts():
    step = PipelineStep(id=uuid4(), name="slow", status=PipelineStatus.TIMEOUT)
    job = make_job(status=PipelineStatus.TIMEOUT, steps=[step])
    result = await ReliabilityAnalyzer().analyze(make_run([job]))
    titles = {f.title for f in result.findings}
    assert titles == {"Job timed out", "Step timed out"}
    assert all(f.severity == FindingSeverity.ERROR for f in result.findings)
