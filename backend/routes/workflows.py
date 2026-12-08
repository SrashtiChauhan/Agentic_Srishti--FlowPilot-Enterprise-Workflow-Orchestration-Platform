import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.database.database import get_db
from backend.database.models.workflow import WorkflowDB
from backend.database.models.workflow_execution import WorkflowExecutionDB
from backend.schemas.workflow import WorkflowCreate, WorkflowRunRequest
from backend.services.workflow_execution_service import (
    WorkflowExecutionError,
    execute_workflow,
)


router=APIRouter(
    prefix="/workflows",
    tags=["Workflows"],

)

@router.get("/")
async def get_workflows(db:Session=Depends(get_db)):
    result=db.execute(select(WorkflowDB))
    workflows=result.scalars().all()
    return{
        "message": "Workflows fetched successfully",
        "workflows":workflows,
    }

@router.get("/{workflow_id}")
async def get_workflow(
    workflow_id: str,
    db: Session = Depends(get_db),
):
    result = db.execute(
        select(WorkflowDB).where(WorkflowDB.id == workflow_id)
    )

    workflow = result.scalar_one_or_none()

    if workflow is None:
        raise HTTPException(
            status_code=404,
            detail="Workflow not found.",
        )

    return workflow

@router.post("/")
async def create_workflow(
    workflow: WorkflowCreate,
    db: Session = Depends(get_db),
):
    new_workflow = WorkflowDB(
        id=str(uuid.uuid4()),
        name=workflow.name,
        description=workflow.description,
        status=workflow.status,
        nodes=[node.model_dump() for node in workflow.nodes],
        edges=[edge.model_dump() for edge in workflow.edges],
    )

    db.add(new_workflow)
    db.commit()
    db.refresh(new_workflow)

    return new_workflow

@router.put("/{workflow_id}")
async def update_workflow(
    workflow_id: str,
    workflow: WorkflowCreate,
    db: Session = Depends(get_db),
):
    result = db.execute(
        select(WorkflowDB).where(WorkflowDB.id == workflow_id)
    )

    existing_workflow = result.scalar_one_or_none()

    if existing_workflow is None:
        raise HTTPException(
            status_code=404,
            detail="Workflow not found.",
        )

    existing_workflow.name = workflow.name
    existing_workflow.description = workflow.description
    existing_workflow.status = workflow.status
    existing_workflow.nodes = [
        node.model_dump() for node in workflow.nodes
    ]
    existing_workflow.edges = [
        edge.model_dump() for edge in workflow.edges
    ]

    db.commit()
    db.refresh(existing_workflow)

    return existing_workflow


@router.delete("/{workflow_id}")
async def delete_workflow(
    workflow_id: str,
    db: Session = Depends(get_db),
):
    result = db.execute(
        select(WorkflowDB).where(WorkflowDB.id == workflow_id)
    )

    existing_workflow = result.scalar_one_or_none()

    if existing_workflow is None:
        raise HTTPException(
            status_code=404,
            detail="Workflow not found.",
        )

    db.delete(existing_workflow)
    db.commit()

    return {
        "message": "Workflow deleted successfully",
        "id": workflow_id,
    }


@router.get("/{workflow_id}/executions")
def get_workflow_executions(
    workflow_id: str,
    db: Session = Depends(get_db),
):
    workflow = db.get(WorkflowDB, workflow_id)

    if workflow is None:
        raise HTTPException(
            status_code=404,
            detail="Workflow not found.",
        )

    result = db.execute(
        select(WorkflowExecutionDB)
        .where(WorkflowExecutionDB.workflow_id == workflow_id)
        .order_by(WorkflowExecutionDB.started_at.desc())
    )

    executions = result.scalars().all()

    return {
        "workflow_id": workflow_id,
        "total": len(executions),
        "executions": executions,
    }

@router.get("/{workflow_id}/executions/{execution_id}")
def get_workflow_execution(
    workflow_id: str,
    execution_id: str,
    db: Session = Depends(get_db),
):
    workflow = db.get(WorkflowDB, workflow_id)

    if workflow is None:
        raise HTTPException(
            status_code=404,
            detail="Workflow not found.",
        )

    result = db.execute(
        select(WorkflowExecutionDB).where(
            WorkflowExecutionDB.id == execution_id,
            WorkflowExecutionDB.workflow_id == workflow_id,
        )
    )

    execution = result.scalar_one_or_none()

    if execution is None:
        raise HTTPException(
            status_code=404,
            detail="Workflow execution not found.",
        )

    return execution

@router.post("/{workflow_id}/run")
def run_workflow(
    workflow_id: str,
    request: WorkflowRunRequest,
    db: Session = Depends(get_db),
):
    result = db.execute(
        select(WorkflowDB).where(WorkflowDB.id == workflow_id)
    )
    workflow = result.scalar_one_or_none()

    if workflow is None:
        raise HTTPException(
            status_code=404,
            detail="Workflow not found.",
        )

    try:
        return execute_workflow(
            workflow_id=workflow.id,
            nodes=workflow.nodes,
            edges=workflow.edges,
            db=db,
            initial_input=request.initial_input,
        )
    except WorkflowExecutionError as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from exc
