"""The files TuxTalk ships beside its code are found from the package
(package_files), so a module moved into a subfolder still finds them."""
import os

from tuxtalk import i18n, ui_style, update_install, voice_detector, word_cases
from tuxtalk.config import APP_ID
from tuxtalk.package_files import package_file


def test_each_file_shipped_beside_the_code_is_found():
    """A missing one fails quietly in use: English windows, boxes for emoji,
    no voice detection, capitals left on everyday words, no stylesheet."""
    shipped = [os.path.join(i18n.FOLDER, "de.po"), os.path.join(i18n.HELP_FOLDER, "de.po"),
               voice_detector.MODEL, ui_style.EMOJI_FONT, update_install.RPM_KEY_FILE,
               word_cases._LIST, word_cases._GERMAN_LIST, package_file("prefs_style.css"),
               package_file("icons", f"{APP_ID}.png")]
    assert [str(path) for path in shipped if not os.path.isfile(path)] == []
