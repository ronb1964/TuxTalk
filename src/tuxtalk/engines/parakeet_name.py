"""The name that selects Parakeet, as config.toml stores it and the model
pickers show it, and the test for it. Kept apart from the engine
(parakeet_engine), which brings numpy, so a window or a download that only
needs the name doesn't load it."""

PARAKEET_MODEL = "parakeet-v3"


def is_parakeet(model_name) -> bool:
    """True if *model_name* selects the Parakeet engine rather than Whisper."""
    return model_name == PARAKEET_MODEL
