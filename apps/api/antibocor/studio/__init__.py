class StudioError(RuntimeError):
    """A condition an examiner can act on. The message contains no source text or paths."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message
