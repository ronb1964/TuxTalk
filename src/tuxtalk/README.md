# src/tuxtalk: where things are

A folder a job, one level deep, with each folder's tests in the matching
folder under `tests/`. Each folder's `__init__.py` says what it holds, and
each module's docstring what it is for.

## The folders

- `ai/`: the local AI: its server, its download, its requests (`cleanup.py`)
  and the check on its corrections.
- `apps/`: programs by voice: finding, opening and switching to them.
- `audio/`: sound as data: the microphone stream (`mic_stream.py`), silence
  and voice detection, chunks, long audio cut at its quiet moments, beeps.
- `command_languages/`: the voice commands of each language besides English
  and German, a module a language of phrases its speakers can correct, read as
  the English commands they mean (`said_commands.py`).
- `commands/`: voice commands: the one parser (`command_phrases.py`), the
  actions (`voice_actions.py`), voice editing, window and desktop commands,
  and the Voice Commands list (`reference.py`).
- `desktop/`: windows and the desktop: which window has focus, where it is,
  window control on each desktop, the GNOME extension's helper.
- `engines/`: speech engines and models: Parakeet (`parakeet_engine.py`, its
  name in `parakeet_name.py`, the Ultra download in `parakeet_ultra.py`), the Vulkan engine
  (`whisper_vulkan.py`), CUDA, graphics cards, loading and fetching models
  (`model_helper.py`, `model_download.py`).
- `first_run/`: the splash, the welcome and setup, and Setup Complete.
- `help/`: Help (`dialog.py`; its words in `pages/`, a file a page, filled in
  for this computer by `text.py`), its search, the Show me tours, What's
  New, About and Report a Problem.
- `hotkeys/`: reading the dictation keys (`hotkeys.py`), the hotkey helper
  (`hotkey_helper.py`: a system service that reads every keyboard as a
  throwaway user in the input group, installed with administrator rights by
  `secure_input.py`),
  modifier keys, the Compose key and the key test.
- `indicator/`: the recording indicator and its styles.
- `install/`: install, update and uninstall: autostart, launchers and the
  Exec= lines they write (`exec_line.py`), the AppImage's copies, Check for
  Updates, the move from TalkType's names.
- `output/`: typing and pasting: the virtual keyboard
  (`virtual_keyboard.py`), the keys each layout needs (`keyboard_layout.py`),
  typing (`keyboard_output.py`), the clipboard, libei.
- `pointer/`: the mouse by voice: the grid, numbers, clicking by name, zoom.
- `prefs/`: Preferences (`prefs.py`, `python -m tuxtalk.prefs`), a module a
  tab; `tab.py` holds what the tabs share, `search.py` the settings search.
- `service/`: the dictation service's work: recording, audio to text in the
  window (`pipeline.py`, the engine in `engine.py`, delivery in
  `delivery.py`), notices, Recent Dictations, stats.
- `shortcuts/`: the desktop's own shortcuts: keys held back from apps on
  KDE, COSMIC, Hyprland, Sway and X11, and clashes.
- `sound/`: the sound server: microphones, volumes, other sound turned down,
  media paused (those two on one worker thread each, `job_queue.py`).
- `text/`: the text rules: punctuation and spoken marks (`normalize.py`, each
  mark's words once in `SAID`), the marks of each language, numbers, quotes,
  addresses (`spoken_addresses.py`), Your Words' spellings, undo.
- `tray/`: the tray icon (`tray.py`, `python -m tuxtalk.tray`), its menu
  (`menu.py`), the D-Bus service the GNOME extension calls, `tuxtalk
  --toggle`.
- `ui/`: what every window shares: the style (`style.py`, with the Fold
  button and the emoji font), fitting windows to the screen, message boxes,
  progress windows, floating notes, notifications.
- `wake/`: the wake word (TuxTalk Labs).

## The top level

- **Programs started by name**, kept where other programs look for them:
  `app.py` (the dictation service), `transcribe_window.py`,
  `fix_word_dialog.py`, `explain.py` and `parakeet_gpu_worker.py`. `tray/`
  and `prefs/` keep `python -m` working with a `__main__.py`.
- **The base every folder uses:** the settings (`config.py`,
  `settings_schema.py`, `settings_backup.py`, `config_folders.py`),
  `logger.py`, languages (`i18n.py`, `language_codes.py`, `languages.py`),
  the files beside the code (`package_files.py`), starting the service and
  its engines (`service_launcher.py`, `engine_launcher.py`,
  `engine_process.py`), D-Bus (`dbus_calls.py`, `dbus_names.py`), Your Words
  (`custom_words.py`, `vocabulary.py`) and small helpers (`download_utils.py`,
  `home_paths.py`, `kept_answers.py`, `pkexec_runner.py`, `plain_words.py`,
  `single_instance.py`).
- **Files beside the code**, found through `package_files.py`: `fonts/` (the
  emoji font), `icons/`, `models/` (the voice detector), `words/` (word
  lists), `translations/` (Help's in `translations/help/`), `prefs_style.css`
  and the .rpm signing key an update imports.

## The portable brain

The dictation logic a Windows or Mac app could reuse: all of `text/`,
`audio/` and `command_languages/`, and named modules elsewhere (the AI's requests and check, the
command parsers, the mouse phrases, the wake word's phrases and judge, the
settings' fields, among others). `BRAIN` in `tests/test_brain_wall.py` lists
them and keeps each free of GTK, D-Bus and other Linux-only imports. New
dictation logic goes there, its screens elsewhere.
