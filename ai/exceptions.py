class AIServiceError(Exception):
    pass

class ToolExecutionError(Exception):
    """Raised when a tool request is rejected."""


class ToolInputError(ToolExecutionError):
    """A safe, actionable hint about invalid tool input.

    Only messages authored by our handlers may use this class: they are
    forwarded to the model so it can ask the customer for the missing detail.
    """
    pass