"""Reading what a task points at: fetching, snapshots, conversion and wrapping (§5.4)."""


class SourceError(Exception):
    """The source can't be read. The message, in plain words, is shown to admins."""
