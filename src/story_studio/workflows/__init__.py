"""Built-in story & analysis workflows."""

from story_studio.analysis.source_pipeline import ANALYZE_SOURCE_STAGES, get_analyze_source_handlers
from story_studio.orchestrator.engine import StageHandler

from .story_create import CONTINUE_STORY_STAGES, CREATE_STORY_STAGES
from .story_create import get_workflow_handlers as _get_story_handlers
from .story_transform import (
    REWRITE_STORY_STAGES,
    TRANSFORM_STORY_STAGES,
    get_rewrite_handlers,
    get_transform_handlers,
)


def get_workflow_handlers(workflow_name: str) -> dict[str, StageHandler]:
    if workflow_name in ("create_story", "continue_story"):
        return _get_story_handlers(workflow_name)
    if workflow_name == "analyze_source":
        return get_analyze_source_handlers()
    if workflow_name == "transform_story":
        return get_transform_handlers()
    if workflow_name == "rewrite_story":
        return get_rewrite_handlers()
    raise ValueError(f"Unknown workflow '{workflow_name}'.")


__all__ = [
    "ANALYZE_SOURCE_STAGES",
    "CONTINUE_STORY_STAGES",
    "CREATE_STORY_STAGES",
    "REWRITE_STORY_STAGES",
    "TRANSFORM_STORY_STAGES",
    "get_workflow_handlers",
]
