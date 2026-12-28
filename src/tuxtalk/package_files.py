"""Where TuxTalk's own files are: those shipped inside its package (Help's
pages, the translations, the fonts, the stylesheet, the icons, the voice
detector's model, the word lists, the RPM key) and, in the dev version, the
source checkout around it. Both are found from the package, not from the
folder of the module asking, so a module moved into a subfolder still finds
them."""
import os
from importlib.resources import files

# The package's folder, wherever the module asking sits. TuxTalk is a
# regular package on disk in every build, so this is a real, absolute path.
PACKAGE = str(files("tuxtalk"))


def package_file(*parts: str) -> str:
    """The path of *parts* inside the package: package_file("fonts",
    "tuxtalk-emoji.ttf")."""
    return os.path.join(PACKAGE, *parts)


def checkout_root() -> str:
    """The folder two above the package: the source checkout's root when
    TuxTalk runs from one (<root>/src/tuxtalk). Installed, it is a folder of
    the install that holds none of the checkout's files, so callers check
    for the file they want there."""
    return os.path.dirname(os.path.dirname(PACKAGE))
