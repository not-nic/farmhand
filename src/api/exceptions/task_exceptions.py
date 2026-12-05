"""
A collection of exceptions raised when validating a Task's optional
farmland_id / season_id references.
"""


class TaskReferenceNotFoundError(LookupError):
    """
    :exception: raised when a task's farmland_id or season_id doesn't
    reference an existing farmland or season.
    """

    pass


class TaskReferenceMismatchError(ValueError):
    """
    :exception: raised when a task's farmland_id or season_id belongs to a
    different farm than the task.
    """

    pass
