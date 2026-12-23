"""
A collection of exceptions raised when calling external services.
"""


class ServiceUnavailableError(Exception):
    """
    :exception: raised when an external service is unreachable or its response is unusable.
    """

    pass
