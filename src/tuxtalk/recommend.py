"""What TuxTalk should run on this computer.

How fast and accurate dictation is depends on the model, the device and the
language, and they only work in some combinations: Parakeet knows 25
languages and can't use CUDA; large-v3 needs a graphics card; a small
built-in graphics chip can be slower than the processor. This module turns
the facts about the computer and the user's language into one Setup. First
run, the tray presets, the GNOME menu (over D-Bus) and the update notice all
ask it, so they can't disagree. Pure logic apart from detect_hardware().
"""
import functools
import os
from dataclasses import dataclass

from .language_codes import display_locale, locale_language
from . import whisper_vulkan
from .parakeet_alphabets import PARAKEET_LANGUAGES
from .parakeet_engine import is_parakeet
from .cuda_download import DOWNLOAD_SIZE_TEXT as CUDA_SIZE_TEXT
from .i18n import tr
from .whisper_vulkan import ENGINE_SIZE_TEXT

PARAKEET = "parakeet-v3"

# Each language with its name in the windows' language (i18n), which is set
# for good before this module loads.
LANGUAGES = [
    ("en", tr("English")), ("es", tr("Spanish")), ("fr", tr("French")),
    ("de", tr("German")), ("it", tr("Italian")), ("pt", tr("Portuguese")),
    ("ru", tr("Russian")), ("ja", tr("Japanese")), ("ko", tr("Korean")),
    ("zh", tr("Chinese")), ("ar", tr("Arabic")), ("hi", tr("Hindi")),
    ("nl", tr("Dutch")), ("sv", tr("Swedish")), ("no", tr("Norwegian")),
    ("da", tr("Danish")), ("fi", tr("Finnish")), ("pl", tr("Polish")),
    ("tr", tr("Turkish")), ("he", tr("Hebrew")), ("th", tr("Thai")),
    ("vi", tr("Vietnamese")), ("uk", tr("Ukrainian")), ("cs", tr("Czech")),
    ("hu", tr("Hungarian")), ("ro", tr("Romanian")), ("bg", tr("Bulgarian")),
    ("hr", tr("Croatian")), ("sk", tr("Slovak")), ("sl", tr("Slovenian")),
    ("et", tr("Estonian")), ("lv", tr("Latvian")), ("lt", tr("Lithuanian")),
    ("el", tr("Greek")), ("mt", tr("Maltese")),
]
_NAMES = dict(LANGUAGES)

# Each language's name in itself, so someone who doesn't read English can
# still find theirs in the pickers. Spellings checked against Qt's
# QLocale.nativeLanguageName(), capitalised for a list. No flags: a language
# isn't a country, and a flag can turn political.
_NATIVE = {
    "en": "English", "es": "Español", "fr": "Français", "de": "Deutsch", "it": "Italiano",
    "pt": "Português", "ru": "Русский", "ja": "日本語", "ko": "한국어",
    "zh": "中文", "ar": "العربية", "hi": "हिन्दी", "nl": "Nederlands",
    "sv": "Svenska", "no": "Norsk", "da": "Dansk", "fi": "Suomi",
    "pl": "Polski", "tr": "Türkçe", "he": "עברית", "th": "ไทย",
    "vi": "Tiếng Việt", "uk": "Українська", "cs": "Čeština", "hu": "Magyar",
    "ro": "Română", "bg": "Български", "hr": "Hrvatski", "sk": "Slovenčina",
    "sl": "Slovenščina", "et": "Eesti", "lv": "Latviešu", "lt": "Lietuvių",
    "el": "Ελληνικά", "mt": "Malti",
}

_TITLES = {PARAKEET: "Parakeet", "small": "Whisper Small", "large-v3": "Whisper Large-v3",
           "medium": "Whisper Medium", "base": "Whisper Base", "tiny": "Whisper Tiny"}

_BENEFIT = {
    (PARAKEET, "vulkan"): tr("Very accurate and nearly instant."),
    (PARAKEET, "cpu"): tr("Very accurate, and fast even without a graphics card."),
    ("small", "vulkan"): tr("Knows 99 languages. Quick on most computers."),
    ("small", "cpu"): tr("Knows 99 languages. Quick on most computers."),
    ("large-v3", "vulkan"): tr("Whisper's most accurate, and it knows 99 languages."),
}

_DOWNLOAD = {
    (PARAKEET, "vulkan"): "700 MB",
    (PARAKEET, "cpu"): "670 MB",
    ("small", "vulkan"): "290 MB",
    ("small", "cpu"): "490 MB",
    ("large-v3", "vulkan"): "1.1 GB",
}


def language_name(code):
    """A language code's name in the windows' language, or the code itself
    if unknown."""
    return _NAMES.get(code, code)


def language_label(code):
    """How the language pickers show *code*: "Spanish (Español)", the name
    in the windows' language first so the list keeps its order, and alone
    when that is the language's own name ("English" in English)."""
    name, native = language_name(code), _NATIVE.get(code)
    return f"{name} ({native})" if native and native != name else name


def system_language(env=None):
    """ISO 639-1 code of the desktop's language, from the locale variables."""
    return locale_language(display_locale(env)) or "en"


def effective_language(cfg):
    """The usual language: a language picked by hand in Preferences (always
    the latest choice: first run never sets one, and it keeps an existing
    Japanese setup off Parakeet), then the first-run choice, then the
    desktop's language. A setup is recommended for every language dictated
    in (language_limit.dictated), this one among them."""
    if getattr(cfg, "language_mode", "auto") == "manual" and getattr(cfg, "language", ""):
        return cfg.language
    return getattr(cfg, "dictation_language", "") or system_language()


@dataclass(frozen=True)
class Hardware:
    """What detect_hardware() found."""
    gpu_name: str | None      # None: no graphics chip worth using
    has_nvidia: bool = False

    @property
    def gpu(self):
        """Whether there is a graphics chip worth using."""
        return self.gpu_name is not None


@functools.lru_cache(maxsize=1)
def _nvidia_name():
    """The NVIDIA card's name from nvidia-smi, once per process."""
    from .cuda_helper import detect_nvidia_gpu
    found = detect_nvidia_gpu()
    if isinstance(found, str) and found.strip():
        return found.strip().splitlines()[0]
    return None


@functools.lru_cache(maxsize=1)
def _vulkan_facts():
    """(Vulkan usable, graphics vendor ids), once per process."""
    return whisper_vulkan.is_offered(), frozenset(whisper_vulkan.graphics_vendors())


def detect_hardware(cfg=None):
    """The graphics chip TuxTalk should use, if any. Never raises.

    No chip on the Flatpak (no Vulkan engine in the sandbox), and none once
    the speed check found the processor faster (cfg.vulkan_slower), so a
    small built-in chip isn't recommended over and over."""
    if os.environ.get("FLATPAK_ID"):
        return Hardware(None, False)
    usable, vendors = _vulkan_facts()
    nvidia = _nvidia_name()
    has_nvidia = bool(nvidia) or whisper_vulkan.NVIDIA_VENDOR in vendors
    if not usable or (cfg is not None and getattr(cfg, "vulkan_slower", False)):
        return Hardware(None, has_nvidia)
    if has_nvidia:
        name = nvidia or tr("NVIDIA graphics card")
    elif whisper_vulkan.AMD_VENDOR in vendors:
        name = tr("AMD graphics")
    elif whisper_vulkan.INTEL_VENDOR in vendors:
        name = tr("Intel graphics")
    else:
        name = tr("graphics card")
    return Hardware(name, has_nvidia)


@dataclass(frozen=True)
class Setup:
    """A recommended model and device, with the text that presents them."""
    model: str
    device: str
    title: str
    explanation: str
    download_text: str


def beyond_parakeet(languages):
    """The first of *languages* (codes; none means English) that Parakeet
    doesn't understand, or None when it knows them all."""
    return next((code for code in languages or ("en",) if code not in PARAKEET_LANGUAGES),
                None)


def recommend(languages, hw, model=None, use_gpu=None):
    """The setup for this computer and *languages*, the codes of every
    language dictated in: Parakeet only when it knows them all. *model* and
    *use_gpu* are the user's own choices from Other options; one that can't
    work is replaced, and the explanation says why. *model* is Parakeet,
    small or large-v3 (the ones Other options offers); others have no entry
    in _BENEFIT or _DOWNLOAD."""
    beyond = beyond_parakeet(languages)
    gpu = hw.gpu if use_gpu is None else bool(use_gpu and hw.gpu)
    note = ""
    if model in (None, PARAKEET) and beyond:
        # The benefit line that follows already says Whisper knows 99 languages.
        note = tr("Parakeet doesn't understand {language}, so this uses Whisper.").format(
            language=language_name(beyond)) + " "
        model = "large-v3" if gpu else "small"
    elif model is None:
        model = PARAKEET
    elif model == "large-v3" and not gpu:
        note = tr("Large-v3 needs a graphics card, so this uses Whisper Small "
                  "on the processor.") + " "
        model = "small"
    device = "vulkan" if gpu else "cpu"
    return Setup(
        model=model,
        device=device,
        title=setup_title(model, device, hw),
        explanation=note + _BENEFIT[(model, device)],
        download_text=tr("About {size}, downloaded once.").format(
            size=_DOWNLOAD[(model, device)]),
    )


def model_title(model):
    """"Parakeet", "Whisper Small": a model's name as the menus show it."""
    return _TITLES.get(model, f"Whisper {model.capitalize()}")


def effective_device(model_name, device) -> str:
    """The device a model really runs on, for the menus. Parakeet runs on the
    graphics chip only through Vulkan, and only once its files for that are
    downloaded (parakeet_gpu.py); otherwise it's on the processor, so a
    leftover "cuda" setting must not make the menus claim it's on the GPU."""
    if not is_parakeet(model_name):
        return device or "cpu"
    if (device or "").lower() == "vulkan" and whisper_vulkan.is_installed(model_name):
        return "vulkan"
    return "cpu"


def engine_status(cfg_model, cfg_device, running=None):
    """(model id, device text) for what the menus say runs: "GPU (Vulkan)", "CPU".

    *running* is (model, device) as reported by the dictation service, or None
    when it hasn't reported (stopped, starting, or an older service). The lines
    show what really runs, so a fallback to the processor is not reported as
    the graphics card; when that differs from the setting, the device text
    says why in a few words.
    """
    names = {'cpu': 'CPU', 'cuda': 'GPU (CUDA)', 'vulkan': 'GPU (Vulkan)'}
    wanted = str(cfg_device or "cpu").lower()
    if running:
        model, device = running[0], str(running[1]).lower()
    else:
        model, device = cfg_model, effective_device(cfg_model, wanted)
    text = names.get(device, device.upper())
    if device == "cpu" and wanted in ("cuda", "vulkan"):
        if wanted == "cuda" and is_parakeet(model):
            text += " (" + tr("Parakeet can't use CUDA") + ")"
        elif running:
            text += " (" + tr("{engine} didn't start").format(
                engine="CUDA" if wanted == "cuda" else "Vulkan") + ")"
    return model, text


def where_it_runs(device_text):
    """engine_status's device text in words, keeping any reason: "the
    processor", "the graphics card (Vulkan)", "the processor (Vulkan didn't start)"."""
    if device_text.startswith("CPU"):
        return tr("the processor") + device_text[len("CPU"):]
    return tr("the graphics card") + device_text[len("GPU"):]


def engine_line(cfg_model, cfg_device, running=None):
    """The menus' one line about what runs: "Parakeet on the graphics card (Vulkan)".
    The tray, the no-tray menu window and the GNOME extension (GetStatus) all show it."""
    model, device_text = engine_status(cfg_model, cfg_device, running)
    return tr("{model} on {where}").format(model=model_title(model),
                                          where=where_it_runs(device_text))


def setup_title(model, device, hw):
    """"Parakeet on your NVIDIA GeForce RTX 4070", "Whisper Small on this
    computer's processor": a model and device in words. Parakeet on CUDA runs
    on the processor (parakeet_engine), so it says so. *hw* is None when the
    hardware couldn't be looked at."""
    name = model_title(model)
    if device == "cpu" or (device == "cuda" and model == PARAKEET):
        return tr("{model} on this computer's processor").format(model=name)
    card = (hw and hw.gpu_name) or tr("graphics card")
    if device == "cuda":
        return tr("{model} on your {card} (CUDA)").format(model=name, card=card)
    return tr("{model} on your {card}").format(model=name, card=card)


def _about(size):
    """A download's size, said roughly: "about 670 MB"."""
    return tr("about {size}").format(size=size)


@dataclass(frozen=True)
class OptionState:
    model: str
    label: str
    size: str
    description: str
    available: bool
    reason: str


def option_states(languages, hw, use_gpu=None):
    """The models offered under Other options for *languages* (codes), each
    with why it can't be picked when it can't. Tiny, Base and Medium live
    in Preferences. Sizes are what each one downloads with the graphics card
    on or off (*use_gpu*, default: on when there is a usable one)."""
    beyond = beyond_parakeet(languages)
    parakeet_ok = beyond is None
    gpu = hw.gpu if use_gpu is None else bool(use_gpu and hw.gpu)
    device = "vulkan" if gpu else "cpu"
    return [
        OptionState(PARAKEET, "Parakeet", _about(_DOWNLOAD[(PARAKEET, device)]),
                    tr("The most accurate for English and 24 European languages. "
                       "Fast even without a graphics card."),
                    parakeet_ok, "" if parakeet_ok else
                    tr("Doesn't understand {language}.").format(language=language_name(beyond))),
        OptionState("small", "Whisper Small", _about(_DOWNLOAD[("small", device)]),
                    tr("Knows 99 languages. A good choice on an older or slower computer."),
                    True, ""),
        OptionState("large-v3", "Whisper Large-v3", _about(_DOWNLOAD[("large-v3", "vulkan")]),
                    tr("Whisper's most accurate, for languages Parakeet doesn't know. "
                       "Needs a graphics card."),
                    gpu, "" if gpu else (tr("Needs the graphics card ticked.") if hw.gpu
                                         else tr("Needs a graphics card."))),
    ]


@dataclass(frozen=True)
class Preset:
    id: str
    label: str
    description: str
    model: str
    device: str
    extras: tuple = ()      # ((config key, value), ...)


def presets(languages, hw):
    """The tray's Performance menu for *languages* (codes), in order."""
    rec = recommend(languages, hw)
    return [
        Preset("recommended", tr("Recommended for this computer"), rec.title, rec.model,
               rec.device),
        Preset("lightest", tr("Lightest"),
               tr("Whisper Base on the processor: a small download and little work"),
               "base", "cpu"),
        Preset("battery", tr("Battery saver"),
               tr("Whisper Tiny on the processor, rests after 2 idle minutes"),
               "tiny", "cpu",
               (("auto_timeout_enabled", True), ("auto_timeout_minutes", 2))),
    ]


def match_preset(cfg, preset_list):
    """Id of the preset the settings match, or "custom". Presets with extra
    settings are checked first, since they share a model and device with
    nothing else but must also match their extras."""
    def same(p):
        return (getattr(cfg, "model", None) == p.model
                and getattr(cfg, "device", None) == p.device
                and all(getattr(cfg, k, None) == v for k, v in p.extras))
    for p in sorted(preset_list, key=lambda p: not p.extras):
        if same(p):
            return p.id
    return "custom"


def differs_from_recommendation(cfg, languages, hw):
    """The recommended Setup for *languages* (codes) when *cfg*'s model and
    device aren't it, else None."""
    rec = recommend(languages, hw)
    if (getattr(cfg, "model", None), getattr(cfg, "device", None)) == (rec.model, rec.device):
        return None
    return rec


# What runs where, for Preferences' "What works with what?" window. Rows of
# (models, processor, Vulkan, CUDA); each cell is (works, note).
# tests/test_compatibility_help.py checks the Vulkan column against
# whisper_vulkan.MODEL_FILES, so the help can't drift from what really runs.
COMPATIBILITY = (
    ("Parakeet", (PARAKEET,),
     (True, tr("fast")), (True, tr("fastest")), (False, tr("runs on the processor"))),
    ("Tiny, Base", ("tiny", "base"),
     (True, ""), (True, ""), (True, "")),
    ("Small, Medium", ("small", "medium"),
     (True, tr("slower")), (True, ""), (True, "")),
    ("Large-v3", ("large-v3",),
     (False, tr("too slow")), (True, ""), (True, "")),
)

COMPATIBILITY_NOTES = (
    tr("Languages: Parakeet knows English and 24 European languages. "
       "Whisper models know about 99."),
    tr("Vulkan is a {engine} engine, and each model needs its own copy for it the "
       "first time. CUDA is a one-time {cuda} download.").format(
        engine=ENGINE_SIZE_TEXT, cuda=CUDA_SIZE_TEXT),
)


def this_computer(hw, slower=False):
    """The line under the table saying which columns apply here. *slower*:
    the speed check found the processor faster than the graphics chip, which
    detect_hardware reports as no chip at all."""
    from .cuda_helper import ctranslate2_has_cuda
    name = (hw.gpu_name if hw.gpu_name not in (None, tr("graphics card"))
            else tr("a graphics card"))
    # A distro's speech library may be built without CUDA: the card alone isn't enough.
    cuda = hw.has_nvidia and ctranslate2_has_cuda()
    if hw.gpu and cuda:
        return tr("Your computer: {name}, so all three columns work here.").format(name=name)
    if hw.gpu:
        why = (tr("The speech library installed here can't use CUDA.") if hw.has_nvidia
               else tr("CUDA needs an NVIDIA card."))
        return tr("Your computer: {name}, so the processor and Vulkan columns work here. "
                  "{why}").format(name=name, why=why)
    if slower and cuda:
        return tr("Your computer: an NVIDIA card, but your processor was faster through "
                  "Vulkan in TuxTalk's speed check, so the processor and CUDA columns "
                  "apply here.")
    if slower:
        return tr("Your computer: its graphics chip was slower than the processor in "
                  "TuxTalk's speed check, so the processor column applies here.")
    if cuda:
        return tr("Your computer: an NVIDIA card, but Vulkan isn't working on it, so the "
                  "processor and CUDA columns apply here.")
    return tr("Your computer: no graphics chip TuxTalk can use, so the processor "
              "column applies here.")
