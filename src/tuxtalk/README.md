# src/tuxtalk: where things are

One line per group, its main file first. Each module's docstring says what it
is for.

- **Tray and menus:** `tray/tray.py`, with `tray/menu.py` (the menu), `tray/service.py`
  (starting and stopping the service), `tray/dbus_app.py` and `tray/dbus_service.py`
  (what the GNOME extension calls, with `tray/extension_words.py`, its menu's words
  in the desktop's language, and `dbus_names.py`, the names it is reached
  by), and `tray/menu_window.py` (the menu as a window where there is no tray).
- **Dictation service:** `app.py`, with `service/pipeline.py` (audio to text in the
  window, the data it carries in `service/dictation_job.py`, and what follows the
  words in `service/after_words.py`: the key said after them, the automatic send,
  carrying on), `service/recording.py`, `service/dictation_worker.py`, `service/tick.py`
  (which takes the requests to start, stop and quit in `service/signals.py`)
  and `service_launcher.py` (the one place that starts and stops it).
- **Preferences:** `prefs/prefs.py`, with one `prefs_*.py` file per tab or part
  (`prefs/dictation.py`, `prefs/speech.py`, `prefs/audio.py` for Sound,
  `prefs/text.py`, `prefs/words.py`, `prefs/labs.py`, `prefs/stats.py`,
  `prefs/system.py` and the rest); `prefs/tab.py` holds what the tabs share
  (a page of cards, a setting with the line saying what it does, folds),
  `prefs/ai.py` the AI switch two tabs use, and `prefs/search.py` (the
  settings read from the window) with `prefs/search_box.py` (the box above
  the tabs) searches them.
- **Hotkeys and the hotkey helper:** `hotkeys/hotkeys.py`, with `hotkeys/hotkey_helper.py` (the
  helper that reads the keyboards), `hotkeys/hotkey_helper_client.py`,
  `hotkeys/modifier_hotkeys.py` (Right Ctrl, Right Alt, Left Ctrl+Space: typing waits
  while they're down), `hotkeys/noted_keys.py` (the keyboards and keys it waits on),
  `hotkeys/compose_key.py` (a dictation key that's the Compose key),
  `hotkeys/secure_input.py`, the desktop hold-backs (`shortcuts/kwin_hotkeys.py`,
  `shortcuts/cosmic_hotkeys.py`, `shortcuts/tiling_hotkeys.py` for Hyprland and Sway,
  `shortcuts/x11_hotkeys.py`) and the first-run test
  (`hotkeys/hotkey_test_dialog.py`).
- **Typing and the virtual keyboard:** `output/virtual_keyboard.py`, with
  `output/keyboard_layout.py` (which keys to press for the layout), `output/keyboard_output.py`
  (typing and pasting), `service/delivery.py` (a finished dictation into the window) and
  `output/clipboard.py`.
- **Speech engines:** `service/engine.py`, with `engines/parakeet_engine.py`, `engines/parakeet_gpu.py`,
  `engines/parakeet_ultra.py` (the Parakeet download), `engines/whisper_vulkan.py` (the Vulkan
  engine), `engines/model_helper.py` (loading the models, and the windows that download
  them) and `engines/model_download.py` (fetching a model's files).
- **Voice commands:** `commands/voice_actions.py`, with `commands/command_phrases.py` (the one
  parser), `commands/voice_commands.py` (undo, "fix that word", select and move),
  `commands/reference.py` (the table Help shows), and one file per kind of
  command (`apps/open_app.py`, `commands/window_actions.py`, `commands/desktop_actions.py`,
  `commands/web_commands.py`, `pointer/mouse_grid.py`, `commands/voice_edit.py` and others).
- **Help:** `help/dialog.py`, with `help/pages/*.txt` (what it says, a file a
  page, in other languages from `translations/help/`, a paragraph at a time,
  `help_outline.translated`), `help/text.py` (fills them in for this
  computer), `help/help_pages.py`
  and `help/cards.py` (the card look), `help/search.py` and `help/results.py` (its
  search; `help/word_search.py` is the matching and `help/search_pane.py` the box and
  its keys, both shared with Preferences' search), and
  `help/problem_report_window.py` (Report a Problem).
- **Show me tours:** `help/tours.py` (a feature practised in a small window, its
  steps in `help/pages/tours.txt`), with `help/whats_new.py` (the window after an
  update, a button to try each new thing).
- **Other languages:** `i18n.py` (`tr()`: a text's translation from
  `translations/*.po`, read as they are, or the English as written;
  `ntr()`: the form of a text with a count in it that the count takes), with
  `language_codes.py` (which language the desktop is in) and `languages.py`
  (the languages the pickers offer, and the one the user usually dictates in).
- **What every window shares:** `ui/style.py` (stylesheets, the dropdowns'
  look, the floating labels' painting, the emoji font and the Fold button),
  with `ui/window_fit.py` (each window fitted to the screen, its content
  scrolled when it's taller), `ui/web_links.py` (web pages opened in the
  browser), `ui/message_box.py` (message boxes, and Escape closing a
  window), `ui/floating_note.py` (a question floating over the window you
  type in: the Remember note and the second-language one,
  `service/language_offer.py`), `plain_words.py` (a list put as a sentence says it)
  and `home_paths.py` (a path with the home folder as ~, in a message or a
  command to paste).
- **Files beside the code:** `package_files.py` (Help's pages, the translations,
  fonts, icons, the voice detector's model and the word lists, found from the
  package wherever the module asking sits, and the dev version's source
  checkout around it), and `config_folders.py` (where the settings, the log
  and the data go, the dev version's apart).
- **The portable brain:** the text rules (`text/normalize.py`, with German's mark
  words in `text/german_marks.py`, and Spanish's, French's and the other first
  tries' in `text/spanish_marks.py`, `text/french_marks.py` and so on, read as English
  by `text/said_marks.py`, `text/marks_heard_as_names.py` for a said mark Parakeet wrote
  as a name, `text/spoken_numbers.py`,
  `text/spoken_quotes.py`, `text/cleanup.py`, `text/word_spelling.py` for Your Words,
  `text/word_cases.py` for common English words that are never a name and German
  ones seldom a noun,
  `text/custom_commands.py` for snippets), the AI correction check
  (`ai/correction_safety.py`), voice editing's exact rules (`commands/voice_edit_rules.py`),
  Parakeet's lean toward Your Words (`engines/parakeet_bias.py`) and its hold to your
  languages' alphabets (`engines/parakeet_alphabets.py`), the AI's requests
  (`ai/cleanup.py`, handed the server that runs it), the spoken commands
  (`text/undo.py`, `commands/voice_navigation.py`, `commands/command_phrases.py`, `apps/app_commands.py`,
  `pointer/mouse_phrases.py`), the microphone (`audio/mic_stream.py`), silence and voice
  detection (`audio/silence.py`, `audio/chunking.py`, `audio/voice_detector.py`), the wake word's
  phrases and judge (`wake/words.py`; `wake/spotter.py` runs its two listeners,
  `wake/pauses.py` says when it waits, `wake/listener.py` ties them to the
  service and the tray), long audio cut at
  its quiet moments for the engines (`audio/pieces.py`) and the
  settings' fields and the values each accepts (`settings_schema.py`;
  `config.py` reads and saves the file), among others: BRAIN in
  `tests/test_brain_wall.py` lists them all. The test keeps each free of GTK,
  D-Bus and other Linux-only imports, so a Windows or Mac app could run it;
  new dictation logic goes there, its screens elsewhere.
