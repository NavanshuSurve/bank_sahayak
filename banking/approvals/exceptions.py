"""Expected failures raised by the approval workflow."""


class ApprovalError(Exception):
    """Base class for approval failures translated into API responses."""

    code = "APPROVAL_ERROR"
    status_code = 400

    def __init__(self, detail, code=None, status_code=None):
        super().__init__(detail)
        self.detail = detail
        if code is not None:
            self.code = code
        if status_code is not None:
            self.status_code = status_code


class ApprovalNotFound(ApprovalError):
    code = "RESOURCE_NOT_FOUND"
    status_code = 404


class ApprovalExpired(ApprovalError):
    code = "APPROVAL_EXPIRED"
    status_code = 409


class ApprovalStateInvalid(ApprovalError):
    code = "APPROVAL_STATE_INVALID"
    status_code = 409


class ApprovalVerificationFailed(ApprovalError):
    code = "APPROVAL_VERIFICATION_FAILED"
    status_code = 403


class ApprovalLocked(ApprovalError):
    code = "APPROVAL_LOCKED"
    status_code = 403


class ApprovalPolicyViolation(ApprovalError):
    code = "APPROVAL_POLICY_VIOLATION"
    status_code = 400


class ApprovalExecutionFailed(ApprovalError):
    code = "APPROVAL_EXECUTION_FAILED"
    status_code = 409
