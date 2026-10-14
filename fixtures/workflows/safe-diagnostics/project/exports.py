"""A synthetic export operation; notification is part of the specification."""


def export_file(write, notify):
    try:
        write()
    except OSError as error:
        return {"state": "failed", "message": str(error)}
    notify("completed")
    return {"state": "completed"}
