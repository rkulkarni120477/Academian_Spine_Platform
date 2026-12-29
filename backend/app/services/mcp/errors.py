"""Errors raised by the MCP and approval services. Messages are safe to show a caller."""


class McpServiceError(Exception):
    """Base class. Route and tool adapters map subclasses to status codes or tool errors."""


class McpAuthError(McpServiceError):
    """A client credential is missing, malformed, unknown, expired, revoked or inactive."""


class McpForbidden(McpServiceError):
    pass


class McpNotFound(McpServiceError):
    pass


class McpConflict(McpServiceError):
    pass


class McpInvalid(McpServiceError):
    pass
