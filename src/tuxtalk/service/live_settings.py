"""The dictation service's options that change without a restart: read
from config.toml at startup and again whenever Preferences saves it
(apply), with Your Words and the snippets, each from its own file. The
service reads them here at the moment it uses them, as live_settings.X."""
import os
import threading

from tuxtalk import config as config_module
from tuxtalk.desktop import detect as desktop_detect
from tuxtalk.hotkeys.dictation_keys import shown_name
from tuxtalk import languages
from tuxtalk.config import load_custom_commands
from tuxtalk.i18n import tr
from tuxtalk.logger import redact_text, setup_logger

logger = setup_logger(__name__)

# Whether the full text of transcriptions may be written to the on-disk log.
# Off by default so dictation never persists in plain text; refreshed from
# config at startup and by the live-settings reload, so the Preferences toggle
# takes effect on the next utterance without a restart.
log_transcripts = False

# Whether each dictation is counted in the usage stats (service/stats.py, Preferences >
# Stats). Numbers only; the text itself is never stored.
usage_stats = True

# Put the user's clipboard back after pasting a dictation (config
# restore_clipboard, issue #7); refreshed with the other live settings.
restore_clipboard = False

# Keystroke Typing (No Clipboard): nothing TuxTalk types takes a detour
# through the clipboard, not a character the layout can't type nor a line
# break in KDE's editors (keyboard_output). Read where the typing happens, so
# every way in (dictation, web search, Fix a Word) keeps to it.
no_clipboard = False

# Pause music and videos while recording (config pause_media, sound/media_pause.py).
# Off until the service reads config at startup, so tests that call the real
# start_recording never pause anyone's music; refreshed with the live settings.
pause_media = False

# Turn other apps' sound down while recording (config duck_audio, sound/audio_duck.py).
# Off until the service reads config, for the same reason as pause_media.
duck_audio = False

# The Paste Last Dictation combo (config paste_last_hotkey), for the "couldn't
# type that" notice; refreshed with the live settings. "" when turned off.
paste_last_hotkey = ""


def loggable(text):
    """Render transcribed text for a log line, redacted unless the user opted in."""
    return redact_text(text, reveal=log_transcripts)


# Dictation cleanup (Preferences). remove_fillers enables the "um"/"uh" and
# repeated-word rules. It and the options below follow config through apply(),
# at startup and on every live-settings reload.
remove_fillers = False
swiss_spelling = False     # ß -> ss in the finished text (Swiss Standard German)

# Spoken numbers as digits: None (off), "all" or "small_as_words" (one to nine
# stay words), and the language to read them in. See text/spoken_numbers.py.
numbers_mode = None
numbers_language = "en"

# The language voice commands are said in ("en", "de", "fr", ...); English
# is always understood too. See settings_schema.COMMAND_LANGUAGES.
command_language = "en"

# Select and move by voice (TuxTalk Labs, commands/voice_navigation.py).
voice_navigation = False

# Open apps by voice (TuxTalk Labs, apps/open_app.py); off in the Flatpak (_labs).
open_apps = False

# What's been said so far, shown while dictating (TuxTalk Labs, service/live_text.py);
# off in the Flatpak (_labs).
live_text = False

# Plain text in terminals and code editors (app_kind, plain_for_app).
adapt_to_app = True

# Period at the end: Never (dictation_text.without_final_period).
no_final_period = False

# Press Enter after every dictation, as if each ended with "press enter"
# (commands/key_commands.py).
press_enter_after = False      # after send_countdown's wait
# That wait in seconds, and the dictation key a tap of which holds it, as
# its "Sending in 2 s. Tap F8 to hold it." label names it.
press_enter_delay = 2.0
hotkey_name = "F8"

# The languages auto-detect may pick from, () for any (engines/language_limit.py).
auto_languages = ()

# The local AI engine (ai/cleanup.py), and which of the features using it
# are on. The engine runs while any is; each checks its own flag first.
ai_engine = None
ai_corrections = False
voice_editing = False
lists_and_paragraphs = False
# Told when the engine starts and ends each request, for the indicator's AI
# working look (ai_working.AIWorking.busy); app.main sets it.
on_ai_busy = None

# Seconds of silence that end a toggle recording (0 = auto-stop off).
auto_stop_seconds = 0.0

# Seconds of silence that end a chunk (0 = chunked dictation off).
chunk_pause_seconds = 0.0

# The settings as last applied. Work that isn't handed the settings (Type at
# pause's middle phrases, live text's reads) reads beeps, quotes and the
# language here.
settings = None

# Type at pause fine-tuning (Preferences → Labs).
chunk_context_marks = True


def _labs(on):
    """A Labs setting's switch: off in the Flatpak, whose Labs are hidden, so
    a backup from another install can't turn one on there."""
    return bool(on) and not os.environ.get("FLATPAK_ID")


def apply(cfg, start_ai=True):
    """Bring every live option in line with *cfg*, at startup and on each
    settings reload; start or stop the AI engine, unless *start_ai* is
    False (the service's startup, which calls start_ai later)."""
    global remove_fillers, auto_stop_seconds, ai_corrections, voice_editing, lists_and_paragraphs
    global swiss_spelling, numbers_mode, numbers_language, command_language
    global voice_navigation, adapt_to_app, no_final_period
    global open_apps, live_text
    global auto_languages, press_enter_after, press_enter_delay, hotkey_name
    global chunk_pause_seconds, settings, chunk_context_marks
    global log_transcripts, usage_stats, restore_clipboard, pause_media, duck_audio
    global paste_last_hotkey, no_clipboard
    log_transcripts = cfg.log_transcripts
    usage_stats = cfg.usage_stats
    restore_clipboard = cfg.restore_clipboard
    no_clipboard = cfg.injection_mode.lower() == "type_only"
    pause_media = cfg.pause_media
    duck_audio = cfg.duck_audio
    paste_last_hotkey = desktop_detect.more_shortcut(cfg, "paste_last_hotkey")
    auto_stop_seconds = float(cfg.auto_stop_seconds) if cfg.auto_stop_silence else 0.0
    settings = cfg
    chunk_context_marks = bool(cfg.chunk_context_marks)
    pause = float(cfg.chunk_pause_seconds) if cfg.chunked_dictation else 0.0
    if pause > 0 and auto_stop_seconds > 0 and pause >= auto_stop_seconds:
        # A pause as long as auto-stop's would end the recording instead of
        # the chunk, so the chunk pause gives way.
        clamped = max(0.3, auto_stop_seconds - 0.2)
        logger.warning(f"chunk_pause_seconds {pause} is not below auto_stop_seconds "
                       f"{auto_stop_seconds}; using {clamped}")
        pause = clamped
    chunk_pause_seconds = pause
    remove_fillers = bool(cfg.remove_fillers)
    swiss_spelling = bool(cfg.swiss_spelling)
    voice_navigation = bool(cfg.voice_navigation)
    open_apps = _labs(cfg.open_apps)
    live_text = _labs(cfg.live_text)
    adapt_to_app = bool(cfg.adapt_to_app)
    no_final_period = bool(cfg.no_final_period)
    press_enter_after = bool(cfg.press_enter_after)
    press_enter_delay = float(cfg.press_enter_delay)
    hotkey_name = shown_name(cfg.hotkey) or tr("the hotkey")
    from tuxtalk.engines import language_limit
    auto_languages = language_limit.parse(cfg.auto_languages)
    if cfg.numbers_as_digits:
        numbers_mode = "small_as_words" if cfg.numbers_small_as_words else "all"
    else:
        numbers_mode = None
    numbers_language = languages.effective_language(cfg)
    command_language = cfg.command_language
    ai_corrections = bool(cfg.ai_corrections)
    voice_editing = bool(cfg.voice_editing)
    lists_and_paragraphs = _labs(cfg.lists_and_paragraphs)
    if start_ai:
        _apply_ai(cfg.ai_model, _wants_ai())


def start_ai():
    """Start the AI engine if the settings last applied turn it on: at
    startup, once the speech model has loaded. The engine puts on the
    graphics card what fits in the memory free when it starts, keeping
    1 GB spare. Started first, it counted the speech model's share as free,
    and the speech model's load then took the spare: a 4 GB card was left
    with 90 MB, and Parakeet failed on the next longer dictation (#62)."""
    _apply_ai(settings.ai_model, _wants_ai())


def _wants_ai() -> bool:
    """Whether a feature that runs on the AI is on."""
    return ai_corrections or voice_editing or lists_and_paragraphs


# The model file the running AI engine was started with (ai_download.model_path).
_ai_model_file = None


def _apply_ai(model_setting, want_ai):
    """Start, stop or restart the AI engine: on when *want_ai*, on the model
    *model_setting* picks (ai_download.chosen), started again when that is
    another file than the one it runs."""
    global ai_engine, _ai_model_file
    from tuxtalk.ai import download as ai_download
    model_file = ai_download.model_path(model_setting)
    if ai_engine is not None and (not want_ai or model_file != _ai_model_file):
        stopping, ai_engine = ai_engine, None
        # stop() can wait up to 5 s for the server to exit. This runs on the
        # input thread, which must keep reading the hotkeys meanwhile.
        threading.Thread(target=stopping.stop, daemon=True, name="tt-ai-stop").start()
    if not want_ai:
        return
    if ai_engine is not None:
        if lists_and_paragraphs:
            ai_engine.warm_up_layout()
        return
    if not ai_download.is_installed(model_setting):
        logger.warning("The AI is on but not downloaded; turn the option off and on in "
                       "Preferences")
        return
    from tuxtalk.ai import cleanup as ai_cleanup
    from tuxtalk.ai.server import AIServer
    ai_engine = ai_cleanup.CorrectionEngine(
        AIServer(warm_up=ai_cleanup.warm_up_chats(lists_and_paragraphs),
                 model_setting=model_setting,
                 on_busy=on_ai_busy))
    _ai_model_file = model_file
    ai_engine.start()


# Global custom commands (loaded from config in main)
commands: dict[str, str] = {}

# Your Words (custom_words.py): names and terms to spell the user's way. Told
# to Whisper before it listens, and fixed in every engine's output afterwards.
# Empty until main() loads them; reloaded when custom_words.txt changes.
words: list[str] = []

_last_words_mtime = None

# config.file_stamp of the config file as of the last check. None means
# "not yet seen".
_last_config_stamp = None

# Same, for custom_commands.toml. It is a separate file, so it needs its own
# mtime — config.toml's says nothing about whether the commands changed.
_last_commands_mtime = None


def config_file_changed() -> bool:
    """Whether config.toml has changed since the last check (config.file_stamp).

    Returns True on the very first call once the file exists, so a service that
    starts before the file is written still picks it up. A missing or unreadable
    file is not a change — there is nothing new to apply.
    """
    global _last_config_stamp
    stamp = config_module.file_stamp(config_module.CONFIG_PATH)
    if stamp is None or stamp == _last_config_stamp:
        return False
    _last_config_stamp = stamp
    return True


def commands_file_changed() -> bool:
    """Whether custom_commands.toml's mtime has moved since the last check.

    Custom commands live in their own file, so config.toml's mtime says nothing
    about them; this is what makes an edit in the Commands tab take effect.

    Same contract as config_file_changed(): True once per change, and a missing
    or unreadable file is not a change.
    """
    global _last_commands_mtime
    try:
        mtime = os.path.getmtime(config_module.CUSTOM_COMMANDS_PATH)
    except OSError:
        return False

    if mtime == _last_commands_mtime:
        return False

    _last_commands_mtime = mtime
    return True


def reload_commands() -> None:
    """Re-read custom_commands.toml into the running service.

    A damaged file leaves the commands already in force untouched. load_config's
    reload follows the same rule: a bad file must never degrade a live dictation
    session, and load_custom_commands() returns {} on a read failure, which would
    otherwise silently disable every command mid-session.
    """
    global commands
    try:
        fresh = load_custom_commands()
        if config_module.custom_commands_unreadable():
            logger.warning("Custom commands unreadable, keeping the current ones")
            return
        commands = fresh
        logger.info(f"Reloaded {len(commands)} custom voice command(s)")
    except Exception as e:
        logger.warning(f"Could not reload custom commands, keeping current: {e}")


def words_file_changed() -> bool:
    """Whether custom_words.txt's mtime has moved since the last check.
    Same contract as commands_file_changed()."""
    global _last_words_mtime
    from tuxtalk import custom_words
    try:
        mtime = os.path.getmtime(custom_words.path())
    except OSError:
        return False
    if mtime == _last_words_mtime:
        return False
    _last_words_mtime = mtime
    return True


def reload_words() -> None:
    """Re-read custom_words.txt into the running service. A file that can't
    be read keeps the words already in force, like reload_commands."""
    global words
    from tuxtalk import custom_words
    try:
        fresh = custom_words.load(strict=True)
    except (OSError, UnicodeDecodeError) as e:
        logger.warning(f"Could not reload your words, keeping the current ones: {e}")
        return
    words = fresh
    logger.info(f"Reloaded your words ({len(words)})")
