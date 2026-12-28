class ProviderError(RuntimeError):
    """Provider failure with a public message and a stable diagnostic category."""

    def __init__(self, kind: str, message: str):
        super().__init__(message)
        self.kind = kind
