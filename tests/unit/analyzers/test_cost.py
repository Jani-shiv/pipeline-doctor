"""Tests for cost analyzer."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

from pipeline_doctor.analyzers.cost import CostAnalyzer
from pipeline_doctor.core.models import (
    FindingSeverity,
    PipelineJob,
    PipelineRun,
    PipelineStatus,
    PipelineStep,
)


def make_run(jobs, duration=3600):
    start = datetime.now(UTC)
    run = PipelineRun(
        id=uuid4(),
        pipeline_id=uuid4(),
        number=1,
        status=PipelineStatus.SUCCESS,
        started_at=start,
        completed_at=start + timedelta(seconds=duration),
        duration_seconds=duration,
    )
    run.jobs = jobs
    return run


def make_job(name, status=PipelineStatus.SUCCESS, duration=600, steps=None):
    start = datetime.now(UTC)
    return PipelineJob(
        id=uuid4(),
        name=name,
        status=status,
        started_at=start,
        completed_at=start + timedelta(seconds=duration),
        duration_seconds=duration,
        steps=steps or [],
    )


async def test_compute_cost_finding():
    result = await CostAnalyzer().analyze(make_run([make_job("build")]))
    cost = [f for f in result.findings if f.title == "Pipeline compute cost"]
    assert len(cost) == 1
    assert cost[0].evidence["cost"] == 60 * 0.008  # 60 min at default rate
    assert cost[0].evidence["currency"] == "USD"


async def test_no_duration_no_findings():
    run = make_run([make_job("build")], duration=0)
    run.duration_seconds = None
    run.completed_at = None
    result = await CostAnalyzer().analyze(run)
    assert result.findings == []


async def test_waste_for_long_failed_job():
    job = make_job("flaky", status=PipelineStatus.FAILURE, duration=1800)
    result = await CostAnalyzer().analyze(make_run([job]))
    waste = [f for f in result.findings if "Compute waste" in f.title]
    assert len(waste) == 1
    assert waste[0].severity == FindingSeverity.WARNING
    assert waste[0].evidence["waste_cost"] == 30 * 0.008


async def test_parallelization_opportunity():
    jobs = [make_job(f"job-{i}", duration=600) for i in range(3)]
    result = await CostAnalyzer().analyze(make_run(jobs))
    par = [f for f in result.findings if f.title == "Parallelization opportunity"]
    assert len(par) == 1
    assert par[0].evidence["potential_time_savings_seconds"] == 1200


async def test_missing_dependency_caching():
    step = PipelineStep(
        id=uuid4(),
        name="install",
        status=PipelineStatus.SUCCESS,
        duration_seconds=300,
        logs="running pip install -r requirements.txt",
    )
    result = await CostAnalyzer().analyze(make_run([make_job("build", steps=[step])]))
    cache = [f for f in result.findings if f.title == "Missing dependency caching"]
    assert len(cache) == 1
