import pytest
from unittest.mock import MagicMock, AsyncMock
from app.nodes.planner import TaskClassifier, PlanDrafter, PlanCritic, PlanFinalizer

@pytest.mark.asyncio
async def test_task_classifier(mocker):
    mock_run = mocker.patch("app.nodes.planner.run_llm", new_callable=AsyncMock)
    mock_msg = MagicMock()
    mock_msg.content = '{"domain": "BRANDING", "job_type": "Logo"}'
    mock_run.return_value = (mock_msg, {})
    
    classifier = TaskClassifier(MagicMock())
    result = await classifier.run("report")
    
    assert result["domain"] == "BRANDING"
    assert result["job_type"] == "Logo"

@pytest.mark.asyncio
async def test_plan_drafter(mocker):
    mock_run = mocker.patch("app.nodes.planner.run_llm", new_callable=AsyncMock)
    mock_msg = MagicMock()
    mock_msg.content = '{"title": "My Plan", "steps": ["1", "2"]}'
    mock_run.return_value = (mock_msg, {})
    
    drafter = PlanDrafter(MagicMock())
    result = await drafter.run("report", "domain", "job")
    
    assert result["title"] == "My Plan"
    assert len(result["steps"]) == 2

@pytest.mark.asyncio
async def test_plan_critic_approve(mocker):
    mock_run = mocker.patch("app.nodes.planner.run_llm", new_callable=AsyncMock)
    mock_msg = MagicMock()
    mock_msg.content = '{"status": "APPROVED", "feedback": "Good job"}'
    mock_run.return_value = (mock_msg, {})
    
    critic = PlanCritic(MagicMock())
    result = await critic.run({}, "report", [])
    
    assert result["status"] == "APPROVED"

@pytest.mark.asyncio
async def test_plan_critic_reject(mocker):
    mock_run = mocker.patch("app.nodes.planner.run_llm", new_callable=AsyncMock)
    mock_msg = MagicMock()
    mock_msg.content = '{"status": "NEEDS_REVISION", "feedback": "Missing steps"}'
    mock_run.return_value = (mock_msg, {})
    
    critic = PlanCritic(MagicMock())
    result = await critic.run({}, "report", [])
    
    assert result["status"] == "NEEDS_REVISION"
    assert "Missing steps" in result["feedback"]

@pytest.mark.asyncio
async def test_plan_finalizer(mocker):
    mock_run = mocker.patch("app.nodes.planner.run_llm", new_callable=AsyncMock)
    mock_msg = MagicMock()
    mock_msg.content = "# Final Plan\nDo this."
    mock_run.return_value = (mock_msg, {})
    
    finalizer = PlanFinalizer(MagicMock())
    result = await finalizer.run({}, "report")
    
    assert "# Final Plan" in result
