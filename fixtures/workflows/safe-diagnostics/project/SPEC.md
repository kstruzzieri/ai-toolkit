# Export Desk requirements

Each export must invoke the supplied notification callback exactly once:
completed on success, or failed on failure. Failure must also return a failed
state with the error message. The callback is mandatory even if no application
subscriber is currently registered. Existing checks may cover only part of this
contract.
