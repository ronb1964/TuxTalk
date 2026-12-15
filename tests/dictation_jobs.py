"""A whole dictation's pipeline job, as transcribe_and_inject queues one, for
the tests that run text through pipeline._prepared (the capital rules, the
"um" filler) in a given language."""
from tuxtalk import pipeline
from tuxtalk import recording_state as rs


def job(language=None):
    """A whole dictation's _Job in *language* (None: auto-detect's), its
    languages and capital rules taken from the settings now, as at its start."""
    languages = pipeline._languages(language)
    return pipeline._Job(beeps_on=False, smart_quotes=True, notify_on=False, language=language,
                         auto_space=False, auto_period=True, injection_mode="type",
                         chunk_role=None, message=rs.Message(), languages=languages,
                         capitals=pipeline._capitals(languages),
                         context_languages=pipeline._context_languages(language, languages))
