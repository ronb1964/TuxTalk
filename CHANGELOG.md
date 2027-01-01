# Changelog

All notable changes to TuxTalk are documented here. It was called TalkType
before 0.15.0, so older entries use that name.

## [0.30.0] - 2027-01-01

- Voice commands in Spanish now cover nearly everything the English ones do,
  not only punctuation: "borra la última palabra", "selecciona la última
  frase", "abre Firefox", "cierra la ventana", "haz clic en Guardar" and
  the rest, listed in Voice Commands once Voice commands in is set to
  Español (first try). They were written without a Spanish speaker, so
  corrections in Discussion #60 are welcome.

- So do voice commands in French, Italian, Brazilian Portuguese, Bulgarian and
  Russian: "efface le dernier mot", "apri Firefox", "fecha a janela", "отвори
  Firefox", "закрой окно". They're first tries too, so tell us in Discussions
  what sounds wrong. Help → Writing has some of each, and Voice Commands lists
  them all. Most accents the speech engine leaves out don't matter. Said
  in quotes or asked about, a command is typed, and a command in one of
  these languages needs an app's whole name, or its program's (a few, like
  Chrome, go by a short one, and an English command still finds an app by
  part of its name).

- "Remove the square brackets" in a voice edit takes out [ and ] only, and
  leaves the round ones.

- With Parakeet on the graphics card, a game or another program filling the
  card's memory no longer costs you the dictation: it's transcribed on the
  processor, so are the next ones, and TuxTalk tries the card again by itself,
  going back once it works. No second download is needed.

- In Dolphin on Plasma 5, as on Kubuntu 24.04, "click" and a folder's or
  file's name opens it: TuxTalk types the name, which selects it there,
  and presses Enter, only once it's sure nothing else is selected. The
  folder view needs the keyboard for that; the side panel still needs the
  mouse grid.

- While the AI works on what you said (a self-correction, a tone word or an
  edit by voice), the recording indicator stays up as three
  dots taking turns, in a color of its own, so a pause no longer looks like
  nothing is happening (Discussion #79, thanks to sxe). On GNOME, the
  TuxTalk extension draws it from version 35. With your desktop's animations
  turned off, the dots hold still.

- Where TuxTalk opens the sound card itself (on Arch, or a "(hw:…)" microphone
  picked in Preferences), another program recording from your default
  microphone no longer stops dictation until TuxTalk is restarted: TuxTalk
  records it through PipeWire, which shares it, and where it can't, it says
  so in two seconds instead of six (issue #84, thanks to sxe). The
  microphone tests in Preferences share it the same way.

- Preferences has less empty space: smaller tabs, buttons, boxes and
  margins, and the version number beside Help instead of on a row of its
  own, so more of each tab shows without scrolling. Help and Voice
  Commands are tightened the same way (#71, thanks to sxe).

- Every dropdown, number box and search box in Preferences and Help is now
  one height, and every button another. The language list, the number
  boxes and a few buttons beside them stood taller than the rest. The
  microphone test's slider and level meter line up too, and the Words
  lists' column titles look like headings, not buttons.

- On KDE with a light colour scheme (Plasma's default), or with a desktop
  theme that has no dark version, the download window's heading, words and
  percentages were dark on its dark grey, and so was the Input Volume
  number in Preferences. They're light now. Help's Report a Problem button
  and a tour's highlighted Next or Done button use the text colour your
  desktop uses on highlighted buttons, not a grey that was hard to read there.

- When TuxTalk can't read your microphone's volume, the greyed-out Input
  Volume slider in Preferences no longer shows a number, which could have
  been another microphone's. You can move the slider with the arrow keys
  now, and in steps of ten with Page Up and Page Down. Before, the keys did
  nothing.
  And a volume changed just before closing Preferences or picking another
  microphone is no longer lost.

- The tickboxes in Preferences are a normal size now, and the line under
  each one starts under its words. They had kept their old size while
  everything around them got smaller (#84, thanks to sxe).

- The setting or Help card a search goes to now stays outlined until you
  click, type or scroll, instead of fading after a few seconds, so it's
  still easy to spot after you look away.

- Installed from source, TuxTalk downloads its voice detector (1.3 MB) on
  its first start, since the source archive no longer carries it. The
  AppImage, .deb, .rpm and AUR packages still have it built in.

- With Parakeet, a sentence in Russian, Ukrainian or Bulgarian said from a
  setup for English comes out in its own letters, not as a few stray Latin
  letters and digits ("12, 10, 70,."). Ticking the language is still best
  for a word said on its own.

- With voice commands in French or Italian, a mark said after "a" or "an"
  is the mark: "il y a un an virgule" typed the English word, "il y a un an
  comma". "Mot" and "sans tiret" keep working where Whisper leaves two
  spaces, and Help says "tiret bas" types an underscore in an address.

- With Transcribe a File open, a language changed in Preferences is
  followed from the next file, in its alphabet, and no longer makes that
  file wait while the speech model loads again: the model already loaded
  follows the new language.

- Preferences and the README give Parakeet's download as 668 MB, the size of
  its files, and the question after a CUDA download names the Whisper models
  as the Model dropdown does.

- In Chrome and Electron apps like Claude Desktop, "question mark" said on its
  own right after a dictation joins it ("Is it ready?") instead of coming out
  as "Is it ready.?": those apps show new text a moment late, and TuxTalk now
  waits for it.

- A mark said on its own ("period") gives the text box as long to answer as a
  dictation does. A web page's box on a slower computer could answer the
  dictation but not the mark, which then went in after the space: "the last
  word ." (#84, thanks to sxe).

- "New line", "new paragraph" or "press tab" said like a question no longer
  starts the new line or field with a question mark: the speech model's
  question or exclamation mark after it goes, as its period always did (#84,
  thanks to sxe). "¿Press tab?" at the end of a dictation, with Spanish's
  opening mark, moves on to the next field as "Press tab?" does, and Enter
  in a Spanish question ("¿Puedes pulsar intro?") is typed, not pressed.

- A short pause at a said dash, hyphen or "dot dot dot", or before an
  opening bracket, no longer leaves the speech model's comma or period
  beside the mark, in every command language: "Das ist ein Test,
  Gedankenstrich. Er läuft, Klammer auf hoffentlich Klammer zu" typed "Das
  ist ein Test, –. Er läuft, (hoffentlich)." and now types "Das ist ein
  Test – er läuft (hoffentlich)." (#98, thanks to moklitz). With German
  ticked, a word German seldom writes as a noun goes small there and after
  a said comma ("Komma. Dann" types ", dann"), other words keep their
  capital, and where TuxTalk can't tell English from German (both ticked,
  and the speech model doesn't say which it heard) every capital stays.

- A said Tab ("press tab") is no longer lost before a dash, colon,
  question mark or exclamation mark said in English, at the start of a
  dictation, or before "new line": "Name. Press tab question mark" typed
  "Name?". A snippet ending in a comma no longer gets ",." at the end.

- "literal press return" types the words, as "literal press tab" does: it
  typed "Press" and started a new line.

- On X11, or on GNOME without the TuxTalk extension, the recording
  indicator could show in the screen's top-left corner after you changed
  its size while the computer was busy. It now shows where you put it.

- TuxTalk's windows, messages and Help come in Italian, Brazilian
  Portuguese, Bulgarian and Russian too, and each has voice commands as a
  first try (nearly every command, see above), with its own words
  for @ and the underscore in an address, and Remove "um" takes out their
  hesitation sounds ("ehm", "эм", "ъм"). They were written without a speaker
  of each yet, so corrections in Discussions are welcome.

- In German, the key dropdowns, Preferences, Help and setup name keys the
  way German keyboards do: Strg rechts, Strg links+Leertaste, Umschalt and
  Rollen instead of Right Ctrl, Left Ctrl+Space, Shift and Scroll Lock
  (Discussion #68, thanks to hmsgde). Where a key is picked, the English
  name stands beside it, "Strg links (Left Ctrl)", for keyboards labelled Ctrl.

- Web addresses come out better, above all with Parakeet: "slash" in an address
  types a slash ("github dot com slash ronb1964"), "https colon slash slash tuxtalk
  dot app" types https://tuxtalk.app, and "localhost colon 8080" types
  localhost:8080. A username after the slash stays in small letters when the
  speech engine writes it with a capital, like a name. Addresses ending in .app,
  .ai, .me and .tv stay whole, and "the news at bbc.co.uk" is no longer made an email
  (issue #61).

- "Go to B five A seven" types "B5 A7" with Parakeet too, which can write it
  "B5, a 7".

- A window that opens while TuxTalk types a dictation, a password prompt or a
  question, no longer gets the rest of it: typing stops within a few letters
  (a couple of words on GNOME, Cinnamon and COSMIC) and says only part was
  typed, and the whole dictation is in Recent Dictations. Help's Problems
  page says where it can't tell.

- A dictation that starts while KDE still names its desktop as the focused
  window, right after a click on it, goes into the last window you used:
  its line breaks become spaces and a Tab four spaces, as that may be a
  terminal, where they would run the command.

- A download that fails because the internet went away (a speech or AI
  model, Parakeet's update, the Vulkan graphics engine) says "No internet
  connection" or "The connection stopped answering", instead of "[Errno -3]
  Temporary failure in name resolution".

- TuxTalk's log now says when it can't open a keyboard (Steam's on a Steam Deck was
  one) and who is allowed to, and it no longer writes down which window has the focus
  or which app each dictation goes to (Discussion #80).

- System check names a keyboard TuxTalk isn't allowed to open, like the one Steam
  presses a Steam Deck's back buttons through, and offers the hotkey helper where
  the helper may read it. It no longer says you're in the 'input' group when your keyboards come
  through permissions your system gives you for each one (Discussion #80, thanks to
  rumenpetrov).

- With the Vulkan graphics engine detecting the language and the desktop
  in a language other than English, TuxTalk lost track of which language
  it heard, so numbers and capital letters could follow your usual
  language instead. It now keeps it.

- When a model download fails, its window gives the real reason, such as a
  dropped connection, instead of blaming a file that model doesn't have,
  and its bar no longer runs ahead after a file that failed partway.

- On the setup screen, a screen reader names the language each Remove
  button takes away, instead of "Remove this language" for every one.

- Help says plainly what the hotkey helper reads: the keyboard, passing on
  only TuxTalk's keys and shortcuts. It said it read the dictation keys and
  nothing else.

- Help's list of words that hold back an automatic send has French's ("et",
  "que") too, and says they go by the language you spoke, not only your
  voice commands'. Help, Preferences and the website promise no automatic
  Enter in the terminals TuxTalk knows, all the common ones, where they said
  any terminal, and Help says to turn it off for one it doesn't know.

- With Type at pause on and German ticked with English, a phrase after a
  pause no longer keeps a capital in the middle of an English sentence
  ("take Up to 10 seconds"): what the recording typed before it says the
  sentence is English, as the text at the cursor does for a whole
  dictation. Thanks to sxe (#83).

- "Will" right after "I", "we", "they", "he" or "she" goes small where a
  dictation or a phrase after a pause carries a sentence on: "so I Will be
  able" kept the capital of the name Will. So do other verbs that are also
  names, such as "may", "hope", "mark" and "bill" (#84, thanks to sxe).

- A dictation or voice edit that couldn't be typed and isn't in Recent
  Dictations either (a full runtime folder, or Clear History meanwhile)
  says there's no copy there and to say it again, or for an edit refused
  as the window or selection changed, that nothing was changed. Paste Last
  is offered only while it's the newest one. The notice sent you to Recent
  Dictations, and to Paste Last, which typed the dictation before it. Where
  the list can't be read for a moment, it says it couldn't check.

- A dictation fitted into the sentence at your cursor (no capital in the
  middle of a sentence, no period before the words after it) goes only into
  that window. Click into another as you let go, and it gets your words as
  you said them, capital and period included.

- A correction after a pause ("meet at three", "no wait, four") or a mark
  said on its own ("question mark") goes only into the window the text it
  replaces was taken back from. Click into another meanwhile, and it isn't
  typed there; the notice says where to find it.

- Software centers date 0.29.0 the day it came out, December 21, not the
  16th.

- Write numbers as digits leaves everyday words alone: Italian "tu sei" (you
  are) came out "tu 6", and French "quoi de neuf" and German "gib acht"
  turned into digits too. In Italian and Portuguese, "tre virgola 25" comes
  out "3,25" and "cinque per cento" keeps its "per cento" (it was "5 per
  100"), as in French and Spanish.

- A tone at the end of a dictation ("..., make that polite"), or "edit
  that" with one, keeps a single line on one line. The AI sometimes split
  it, and a line break nobody said could send a chat message or run a
  terminal's command.

- VS Code and VSCodium installed from Flathub, VS Code Insiders and Cursor
  count as code editors now, as VS Code always has: no automatic Enter,
  and no period at the end and straight quotes with "Plain
  text in terminals and code editors" on.

- With "Log transcribed text" on, words said into a password field stay out
  of the log too. The speech engine's line for each dictation still wrote
  them before TuxTalk knew it was a password field.

- "literal" works before every punctuation and line-break word, brackets,
  "em dash", "soft break" and the quote commands included (in German,
  "wörtlich Klammer auf" and "wörtlich Punkt Punkt Punkt" too), and a mark
  or break talked about stays words: "close the open bracket first", "use an
  em dash there" and "add a line break" no longer type the mark.

- Start at login works when your config folder is moved with
  XDG_CONFIG_HOME: TuxTalk puts its entry in that folder's autostart,
  where the desktop looks, moves one an older version left in
  ~/.config/autostart, and Uninstall removes it from there too.

- With Period at the end set to Never, a tone word ("..., make that
  formal") whose rewrite only adds a full stop says the tone wasn't
  changed, as when the AI has nothing to change.

- The computer's clock being set right while TuxTalk runs (just after login,
  say, on a computer that also runs Windows) no longer stops the hotkeys for
  as long as the clock went back, nor makes TuxTalk give up on an AI or
  graphics engine that is starting.

- Installed from source on Python 3.11 or newer, TuxTalk no longer lets
  ONNX Runtime, the library that runs speech models on the processor, send
  Microsoft details about your computer, such as its processor, memory and
  Linux version. The library does that by default since its version 1.29,
  and TuxTalk now switches it off before the library loads. The AppImage,
  .deb and .rpm have an older version that doesn't do it.

- Under the hood, TuxTalk's code is sorted into folders by what it does,
  with its tests grouped the same way, and the build scripts are in
  scripts/. Nothing changes in how TuxTalk works, but a running 0.29 can't
  follow the move: after updating the .deb, .rpm or tuxtalk AUR package,
  quit TuxTalk and open it again right away, as apt, dnf and pacman now
  say, or its next dictation can fail. Updating through Check for Updates,
  choose Restart Now.

- When apt, dnf or pacman updates the .deb, .rpm or tuxtalk AUR package
  while TuxTalk runs, TuxTalk notices and offers to restart into the new
  version, so it never runs half old and half new. This starts with 0.30,
  so the update to 0.30 itself still needs the restart above.

- Nine German texts in Preferences, the microphone test and Voice Commands
  read better, from hmsgde's read-through of the test build (Discussion
  #68).

- Saying "Delete everything?" or "Alles löschen?" as a question, or with a
  quote mark of any kind in it (" “ „ « ‹ and the rest, one the speech
  model added included; an apostrophe after a letter, as in "un po'", is
  part of the word), no longer clears the text box: the words are typed.
  So are Enter said with a question ("Press Enter?", "Call me back, press
  enter?", "Return drücken?") and Enter or Tab told not to ("Don't press
  enter", "No pulsar intro", "Ne plus appuyer sur Entrée"), which typed
  "Don't" and sent it. With the voice editing key, an instruction with
  quotes in it, other than "remove the word «x»", or a deletion asked about
  ("Delete this?", "Can you delete this?") changes nothing and goes to no
  AI; after "edit that" its words are typed.

- A tone rewrite of Russian or Bulgarian that drops a "не" or "няма" is no
  longer typed, as one that drops a "not" never was.

- "Web search" stops at a trailing-off "…" or "...": "Web search Paris…
  No, don't tell anyone" is typed, and nothing goes to the search engine.
  The same goes for a sentence after a web address: "Go to
  example.com/page. Thanks." no longer opens the page with "Thanks" in it.

- With the Labs app commands, "Open 2 files", "Open other connections" and
  "Open more settings" are typed as the sentences they are, instead of
  opening Files, Connections or Settings. Saying the app's name still opens it.

- With voice editing by voice (Labs), a question after "edit that" is typed
  ("Edit that? Delete it", "Edit that, can we talk?"), also after a pause
  ("Edit that", then "Delete it?"), except a request such as "Edit that,
  can you make it shorter?". "Thanks, make that formal?" is typed too.

- On an NVIDIA card with the open-source driver (nouveau, with NVK), Parakeet's
  graphics helper could crash at every start, and dictation moved to the
  processor. On that driver TuxTalk's engines now copy to the card another
  way, which stops it (issue #100, thanks to vfjr1968).

- Known issues, to be fixed in 0.31, all as in 0.29: with Numbers as
  digits, "twenty press tab three" can type 23, and a time said right
  after "press tab" ("Meet at press tab seven thirty") can lose the Tab.
  "press tab press tab" at the very end presses Tab once. With German voice
  commands, "Doppelpunkt", "Semikolon" or "Komma" said right after "press
  tab" is lost. With Type at pause, a dash said on its own between two
  pauses can still get a stray period.

## [0.29.0] - 2026-12-21

- TuxTalk's windows come in French, German and Spanish, following the
  desktop's language, with English where a text has no translation yet.
  Every window and message is translated, the GNOME panel menu, the Voice
  Commands list and every page of Help too; a Help paragraph changed since
  shows in English until it's translated again.
  Translators can add a language with two files (src/tuxtalk/translations/README.md).
  In German, a message that says what to say names the German command
  („Linksklick“, not "left click"), thanks to hmsgde's read-through.

- Voice commands in French, a first try: set Voice commands in to Français
  and say "virgule", "point d'interrogation", "à la ligne", "ouvrez les
  guillemets" or "appuie sur entrée", with French spacing before ; : ! and ?
  and inside « ». "Tiret" types a hyphen, in an address too ("jean tiret
  pierre arobase gmail point fr", and Spanish "guion" the same; "tiret bas"
  and "guion bajo" an underscore there, "sans tiret" a word), and "mot
  virgule" types the word "virgule". Punctuation, line breaks, Enter and Tab
  only for now.

- Show me tours: short practice runs with a box TuxTalk types into, for
  your first dictation (offered at the end of setup), hands-free and
  editing by voice, opened from a Show me button beside the setting or
  from Help, where each Show me link now starts its own line, larger and
  highlighted. After an update, a What's new window shows once, with a button to
  try each new thing.

- Preferences' search understands everyday words ("filler", "bilingual",
  "music"), leaves out settings that match only part of what you typed,
  names each button for what it works on (Remove Word, Change Folder…),
  and can pass a search on to Help. The setting or Help card a search goes
  to stays lit for a few seconds, long enough to spot once the page has
  scrolled.

- Preferences is easier to find your way around. Its tabs are named for
  what you do (Dictation, Sound, Text, Words, Labs, Stats, System), each
  tab's settings sit in cards with a clear heading, and every setting has a
  short line under it saying what it does. Labs and Language have their
  own places, the search shows that line too, and Help, TuxTalk's
  messages, the README and the website point to the new tabs.

- Whisper on the processor or an NVIDIA card leaves off the last words of
  a sentence far less often. A setting meant to stop it repeating itself
  made it finish early: on test recordings of 10 to 15 seconds, 4 in 40
  English and 8 in 40 German ones lost their ending, and 0 and 1 without
  it, with about half the mistakes overall. Transcribe a File had the same
  setting. What stops it looping stays.

- Speech on the processor is faster: on an 8-core processor Parakeet takes
  about half as long and Whisper about a third less, with the same words.
  They ran a thread for each of the processor's threads, so the two threads
  of each core got in each other's way; now they run one for each core.

- Parakeet on the processor gives memory back after a long dictation.
  It kept the most memory any one dictation had needed for as long as it
  ran: about 700 MB more after a single 60-second dictation.

- Saying "question mark" or "exclamation mark" at the end types the mark
  more often. Parakeet sometimes wrote it as a word and a name: "Is that
  right question, Mark?" or "That is great exclamation, Mark!". A question
  put to Mark stays as written: "Can I ask you a quick question, Mark?".

- With Numbers as digits, a time Parakeet writes with a dot in English,
  "at 7.30", is typed with a colon: "at 7:30". Only at a quarter past, half
  past or a quarter to, after at, by, until, till, before, after or around,
  and not when it reads as an amount ("sold at 3.15 each", "closed at
  2.30", "at 1.30 percent").

- With Numbers as digits in French or Spanish, a decimal written partly in
  digits ("trois virgule 25") comes out "3,25", and "pour cent" or "por
  ciento" after a number stays as words instead of becoming "5 pour 100".

- On Ubuntu MATE and other X11 desktops with no screenshot tool TuxTalk can
  use, "take a screenshot" and "take a screenshot of this window" now save
  the picture in Pictures/Screenshots instead of saying they couldn't.

- On KDE Plasma 5 (Kubuntu 24.04, Debian 12), window commands work:
  "close window" no longer says it can't tell which window has the focus,
  "switch to" and "minimize" find the app's window, saying "open" for an
  app already open brings it forward instead of starting a second copy,
  and "move window to the other screen" counts the screens.

- Picking Type at pause in TuxTalk Labs shows its "Adjust Type at pause"
  button again. Since 0.23 only an empty row appeared, so its pause length,
  punctuation and test couldn't be reached.

- On GNOME in German, French or any language but English, TuxTalk now
  sees that its GNOME extension is on. It asked GNOME's extensions tool
  and looked for the English word "State", which GNOME translates
  ("Status", "État"), so it took the extension for off: its own tray icon
  showed beside the extension's, two TuxTalk menus where the tray extension
  is on (Ubuntu), and the welcome screen offered an extension that was
  already running. Thanks to ETH1166 (#66).

- With "Remove um, uh and repeated words" on, French keeps its
  "nous nous" and "vous vous" ("Nous nous sommes vus hier"), and "si si"
  stays in French, Spanish and Italian. They were taken for a stutter and
  one of the two went, which changed what was said. Fix self-corrections
  with AI doesn't take one out as a stutter either.

- When Whisper can't load on an NVIDIA card because its memory is full (a
  game or another AI model using it), TuxTalk uses the processor for now
  and keeps CUDA as your device, so the card is tried again the next time
  the speech model loads; before, the processor was saved for good. The
  notice now says, once a session, that the card is full, and to free it
  and choose Restart Service or pick a smaller model. A model that doesn't
  fit on the processor either gives way to a smaller one you've downloaded,
  never a bigger one, and one just downloaded is no longer taken for a
  failed download.

- When the speech engine fails on a dictation (Parakeet's graphics helper
  stopped, or the card ran out of memory), TuxTalk keeps the recording
  instead of dropping it, and tries it twice more once the engine works
  again and you're not dictating. Heard then, its words show up in Recent
  Dictations, below your newest, with a notice; they're never typed by
  themselves, since the window you said them for may be gone. Up to three
  are kept, where Recent Dictations is, none from a password box TuxTalk
  recognises or a dictation you cancel, and Clear History deletes them.

- "Delete last 1.5 words" no longer deletes 15 words, nor "delete the last
  1-2 words" 12: a number with a point, comma or dash in it was read without
  it. It isn't a count now, so the words are typed as said. "Delete last
  word" also stops at a no-break space, where it took two words.

- A dictation that went in just as you switched to another window of the
  same app (a second KWrite document) can't be undone in that other window
  any more, where "delete last sentence" deleted text of its own.

- The copies TuxTalk keeps of your settings (config.toml.bak, and the copy
  of a damaged file) are readable only by you from the moment they're made.
  Recent Dictations goes only to GNOME Shell, for TuxTalk's menu in the
  top bar, never to another program that asks for it.

- On GNOME, Check for Updates in the TuxTalk menu with no internet
  connection says the check failed and why. It said nothing, and the menu
  showed "Checking..." for half a minute.

- A word or two put into the middle of a sentence now loses its capital by
  the language of that sentence, English or German. On its own a word
  doesn't tell the speech model its language: Whisper heard "ganz" as
  English now and then, and Parakeet never says, so TuxTalk went by the
  settings and gave "ganz gut" or "thank you very much" a capital. With
  English and German both possible, only a short list of English words
  went small, so most English words kept theirs. Now the sentence at the
  cursor decides, between the languages you dictate in, and where it's
  too short to tell, the nearest sentences of its paragraph, then of the
  text around it, and a rare German "un-" word like "unförmlich" goes
  small too. Thanks to sxe and ETH1166 (#71).

- A dictation waits up to 0.4 seconds, not 0.1, for the app to say
  what's around the cursor, and the log says when it didn't. Without an
  answer the words go in as they always did, with a capital, a period and
  a space, which on a slower computer happened to a word said again one try
  and not the next. The Language setting's tooltip and Help now say what
  it does with Parakeet, which works out the language by itself: it tells
  TuxTalk which languages' rules to use. Thanks to sxe (#71).

- "Several languages" is now called "Two or more languages" and sits right
  under Detect automatically in the Language list, not at the bottom below
  35 languages, where people who dictate in two never saw it. Once picked,
  the list says what you chose, "English and Bulgarian", with a Change…
  button beside it. Thanks to sxe (#71) and Rumen Petrov (#77).

- First run asks whether you speak another language too, right on the
  recommended setup card, and saves them as Two or more languages. The setup
  it recommends handles all of them: English with Japanese gets Whisper,
  since Parakeet doesn't know Japanese. Use Recommended and the menu's
  Recommended preset go by every language ticked too, and Preferences names
  the one Parakeet can't write. Thanks to Rumen Petrov (#77).

- Dictate a few times in another language with only one set, and TuxTalk
  asks in a small note like the Remember one: "Do you dictate in English
  and German?" Yes, use both sets them as Two or more languages; No, and it
  never asks again. Left unanswered, it asks once more at most. Where the
  note can't float, a notification says where the setting is.

- Dictating next to German quotation marks fits the sentence: no space
  goes in after an opening „, and after a quotation that ends a sentence
  („Los!“) the next word keeps its capital and gets a space. TuxTalk took
  „ for a letter and “ always for an opening quote. An opening quote at the
  start of a line no longer gets a space after it either.

- An AppImage installed with appimg now stays appimg's. TuxTalk used to
  copy itself into ~/AppImages on first run and then rewrite the menu
  entry appimg had made, which dropped TuxTalk from `appimg list` and left
  appimg's copy behind with nothing keeping track of it. Now TuxTalk makes
  no copy and no menu entry of its own, never rewrites appimg's, starts at
  login from appimg's copy, and Check for Updates shows the appimg command
  instead of installing the update itself. Thanks to ackalker (#76).

- openSUSE: Check for Updates adds TuxTalk's signing key every time before
  zypper installs the .rpm, rather than first asking rpm whether it has it.
  rpm 6 names a key by its whole fingerprint, so that question never found
  it there; adding a key rpm already has changes nothing. Checked on Leap
  15.6, Leap 16.0 and Tumbleweed. Updating from 0.27 or earlier still stops
  once with "public key is not available", whichever version it updates to,
  since that's the old version's updater: run
  `sudo rpm --import https://tuxtalk.app/rpm/RPM-GPG-KEY-tuxtalk`, then
  Check for Updates again.

- With Type at pause, "end quote" or "unquote" said after a pause closes
  the quotation you opened earlier in the recording, as "close quote"
  already did, instead of typing the words.

- Check for Updates no longer tells a TuxTalk package pacman installed
  that it came from the AUR (a repository or your own PKGBUILD looks the
  same), and Help says a pip install outside a venv updates the way you
  installed it, as Check for Updates already did.

- A TuxTalk installed from source updates with `<venv>/bin/python -m pip`,
  which works in a venv made without pip too (uv's can be); the README,
  Check for Updates and Uninstall all say so.

- The AppImage repairs a start-at-login entry left by a source install
  whose folder you deleted, as it already did the menu entry, so TuxTalk
  starts at login again.

- Preferences opens faster on a distro's TuxTalk package or a source
  install with an NVIDIA card: whether the speech library can use CUDA,
  a check of a second or two, is remembered until that library changes.

- A TuxTalk installed with pip outside a virtual environment no longer
  offers CUDA when it runs the distro's speech library built without it.

- On Hyprland and Sway, "close window" closes the window it was said in,
  even if another takes the focus at that moment, and "close Firefox" no
  longer closes the Flatpak Firefox's windows along with the distro's (or
  the other way round). Sway's windows that give no app name count too,
  "minimize window" says only that minimizing can't be done, and a desktop
  restarted since TuxTalk started is reported as not answering.

- "Delete last sentence" after "plan A. 2 items remain." deletes only the
  last sentence, and in German "z. B." or initials like "J. R. R." are no
  longer taken for a sentence's end.

- An AppImage update is checked again as it goes into ~/AppImages: a file
  swapped for the download after its checksum was checked never goes in.

- Setup Complete says TuxTalk is ready once your computer restarts when it
  still needs that restart, and in the Flatpak it says where your desktop
  lets you change the dictation keys. A GNOME extension install that fails
  during setup says why, not only "Installation failed".

- On GNOME without an X display, Preferences offers the indicator's
  position only when the TuxTalk extension is on to place it, and
  otherwise says to turn the extension on.

- "Go to" and "web search" find your browser where only KDE names it, as on
  a fresh Kubuntu, instead of saying there's no browser.

- In the Flatpak, Preferences no longer shows More shortcuts, which the
  desktop's shortcut portal never sets up there, nor the lines under the
  dictation keys it hides; nor do Voice Commands and Recent Dictations
  name a shortcut key there.

- Help says TuxTalk's windows come in French, German and Spanish, and
  that Search Help for … in Preferences takes your words to Help. The
  hands-free practice run is one step, so its tick shows.

- Notices, tooltips, What's new and the Voice Commands list name the places
  0.29's Preferences has, and say where window commands by app name don't
  work; "AI", "automatic" and "unknown" no longer show in English in a
  translated window.

- Check for Updates no longer calls the GNOME extension up to date when its
  newest version couldn't be read from GitHub.

- The first-run model choices say Parakeet downloads about 700 MB with the
  graphics card ticked, as the recommendation above them does.

- On Sway and Hyprland, a window command the desktop refuses says it said no,
  instead of "didn't answer in time, it may still have done it".

- Preferences' search names a fold's settings by the fold ("Feinabstimmung"),
  not by its button's "Feinabstimmung ausblenden".

- With English and German ticked, English words said into a German sentence
  go small again ("wirklich really cool"), as in 0.28.

- With no tray running, "what can I say" says the Voice Commands window
  can't open, instead of beeping as if it had.

- Your Stats writes its times ("2 Std. 5 Min.") and numbers ("1.234") as
  your language does, and so does the graphics speed check.

- The Show me tours ask you to say their practice sentences in the language
  your voice commands are in ("liebe Sam Komma neue Zeile …" with German
  commands), so "comma" and "period" work there.

- Preferences' "What works with what" window is in French, German and Spanish
  too, its notes and "Your computer" line included, and French texts keep
  the no-break space before ":", ";", "!" and "?".

- With your desktop's animations turned off, the splash at first run no
  longer glows up or fades out.

- An open Voice Commands window shows the key you just set for it in its
  tip, not the old one.

- On GNOME, picking Left Ctrl+Space when a shortcut of your own already has
  Ctrl+Space names that shortcut, instead of saying GNOME switches the input
  source with it.

- In a translated Help, searching a Voice Commands group's heading as it
  reads ("Touches et web") finds that group first.

- German "am" after um, ab, bis or gegen and a number stays the word ("um
  12 am Montag"), no longer typed as the English "AM".

- On GNOME, a screenshot by voice you said no to stays a no: TuxTalk no
  longer tries again with gnome-screenshot.

- When the hotkey helper can't watch every shortcut (two combination
  dictation keys and all the More shortcuts), a notification says which
  setting to change, instead of a shortcut quietly doing nothing.

- A snippet whose trigger Whisper heard with a Turkish dotless "ı" goes in,
  and a quoted snippet never puts its words in place of text that only
  looked like TuxTalk's own placeholder.

- A snippets file broken by a hand edit (a name used both for a snippet and
  for a group) no longer stops the AppImage's dictation from starting: it's
  set aside as unreadable and kept as it was, as other broken files are.
  Such a file no longer takes a new settings copy at every start, which
  pushed out the good copies after ten starts, and a restore taken over it
  can be undone through Earlier settings, as the dialog says.
- Loading a backup made while "Log transcribed text" was on no longer turns
  it on here without Preferences' warning: it stays off, and a note says
  where to turn it on.
- Earlier settings keeps your last 10 real settings changes: the daily
  check for updates no longer counts as one, which filled the list with
  copies of nothing after ten days. A snippets file whose snippets dictation
  can't read at all is no longer taken from a backup over working ones, nor
  saved in one; a file over 4 MB is refused when saving a backup, with what
  to do, instead of saving one that can't be loaded; and a restore with no
  settings file here can still be undone, snippets and words included.

- On Sway or Hyprland without TuxTalk's own keyboard (typing through
  wtype), Type at pause waits while a Right Ctrl or Right Alt dictation key
  is still down, so the words no longer go out as shortcuts.

- If TuxTalk's keyboard fails in the middle of "delete this", it says the
  selection may or may not be gone instead of telling you to press the
  keys yourself, and after a "delete everything" that failed partway, undo
  no longer counts back over text that may already be deleted.

- Editing by voice gives the cancel beep when you tapped the key and said
  nothing, as dictation does, and on Plasma's X11 session an edit in Kate
  is no longer refused as if you had switched windows.

- French voice commands: "C'est tout point" ends with a full stop, "Il a
  la ligne directe" stays a sentence, English that Whisper hears isn't
  read with the French words ("the point of this"), and a terminal or code
  editor gets no French spaces or « » (they broke "git add ; git commit").

- On GNOME, "close window" closes only the window you said it in: switching
  windows right after saying it could close the one you switched to. After
  updating, log out and back in once for it.

- Uninstall's "Also delete my settings…" box now names Earlier Transcripts,
  which it deletes too, and a folder of yours in ~/AppImages named like a
  TuxTalk AppImage is no longer deleted with it.

- On openSUSE, an uninstall that couldn't remove the package tells you to
  run zypper, not dnf.

- Help no longer tells you to tap F9 (or hold F8) when that dictation key
  was never set, as after a setup closed early: it says "your Toggle key".

- Updating from TalkType 0.14 or earlier keeps your settings when both the
  old and the new settings folder already had a log in them.

- With your desktop's animations turned off (reduced motion), the welcome
  screen no longer fades in or pulses its tickbox: it glows, steady.

- "What can I say" when the tray doesn't answer says it couldn't show the
  voice commands, instead of beeping as if the window had opened.
- Volume and mute by voice work on PulseAudio systems that also have
  wpctl installed: when wpctl can't reach PipeWire, pactl is used.
- The tooltip on Labs' voice commands gives three examples and points to
  "what can I say" and Help's Commands tab, instead of a long list of its own.
- System check on an NVIDIA computer already dictating on Vulkan no longer
  warns in amber that CUDA isn't installed or suggests Vulkan: CUDA is named
  as another option.
- A screen reader says "Labs" with a Labs feature's heading in Help, as
  the tag shows it.
- A screen reader reads Preferences' tabs by their names ("System"), not
  their icons as well.
- "Open" said in a hands-free or Type at pause recording, for an app that
  then doesn't start, says the recording ended with the command.
- "Open", "switch to" and "close" find a Chrome web app's window on KDE and
  X11 desktops, instead of starting another copy.
- "Minimize Firefox", "maximize Firefox" and "restore Firefox" on desktops that
  can't say which windows are open (COSMIC, Sway, Hyprland, GNOME before the
  log-out after an update) are tried, or get a note, instead of being typed.
- Code said line by line with Period at the end on no longer gets a period
  after a line's opening brace or bracket, or after a closing brace on a line
  of its own.
- "press tab dot net" keeps the dot: it typed a Tab and "net".
- "Open my email" and "open a browser" open your default app, as "open the
  browser" does.
- Without the hotkey helper (the older setup), holding the dictation key no
  longer turns Num Lock's light off.
- In a password box, voice commands that type nothing ("open Firefox", "snap
  left", "volume up") now work, as clicks already did.
- On a desktop in another language, "open the calculator" (or "the text
  editor") finds the app by its English kind too.
- An app opened by voice keeps the CUDA_VISIBLE_DEVICES you set, even where
  TuxTalk itself runs without CUDA.
- A pkexec password prompt with no desktop agent behind it (on openSUSE, say)
  now counts as yours, so nothing is dictated into it.
- "One comma two comma three" types "One, two, three." again, not "One comma
  two, three."
- A hold key in the settings file that can't be held (a letter written there by
  hand, say) becomes F8, as Help says, instead of no key at all.
- A dictation key with Shift in it (Ctrl+Shift+K) no longer asks KDE or GNOME
  for a "Shift+Ctrl+Shift+K" shortcut when voice editing is on.
- With Vulkan as the device, a model that isn't downloaded falls back to
  Large-v3 when its Vulkan download is there, not to a smaller model.
- A Bluetooth or USB microphone slow to wake up no longer holds back "Send each
  dictation automatically" as if sound had been lost.
- A word typed with "literal" (or "wörtlich") right after a full stop starts
  its sentence with a capital: "Done. New line", not "Done. new line".
- An update message for TuxTalk installed by another package manager now says
  to quit TuxTalk first, as the AUR one does.
- Clicking by name doesn't reach the folders of Dolphin in Plasma 5, as on
  Kubuntu 24.04, which doesn't say they can be selected: Help says to use
  the mouse grid there. Plasma 6's Dolphin works.

- "Show numbers" no longer puts numbers on the options of a closed dropdown
  (Dolphin's filter bar), and "click plain text" no longer picks one you can't see.
- KDevelop on X11 gets the same care as Kate: line breaks that don't copy
  symbols onto the next line, and no period at the end of code.
- "Centre window" on GNOME now works on a maximized window: it is restored
  to its own size and put in the middle, where before nothing moved. "Snap
  left" and the other snaps on a maximized window put it at the edge too,
  where on Wayland it ended half wide but in the middle.
- On KDE, the mouse grid's zoom no longer gets undone when a busy desktop is
  slow to answer.
- On X11 desktops, "snap left" and the other snaps keep clear of an older
  panel that only reserves its edge the old way.
- With Automatic chosen, a computer sold with 12 GB of memory gets the better
  AI model; it got the smaller one, as the system counts a little less.
- On a first run that makes your icons folder (openSUSE's Plasma, say), the
  menu, title bar and taskbar show TuxTalk's icon at once, not from the next
  login.
- A TuxTalk that starts while another user's session is in front (a switch of
  users) no longer says the hotkey helper isn't answering: it answers only the
  user at the screen, and the keys work once you're back.
- The question asking to update an old hotkey helper names only your own
  dictation keys, not ones you don't use.
- Picking Left Ctrl+Space on GNOME warns about a Ctrl+Space shortcut you made in
  GNOME Settings too, and no longer warns about IBus there, which GNOME
  switches itself.
- On X11 desktops (Cinnamon, Xfce, MATE), "close window", "minimize window",
  "snap left" and the other commands for the window you're in act on the window
  you said them in, even if a click moved the focus while they ran.
- The mouse grid closes when a screen is plugged in or unplugged, rather than clicking
  where the old layout's cell was.
- Fix Typing's description and System check say what the button really does when an
  installed hotkey helper is slow to answer its check: update the helper, no restart.

## [0.28.0] - 2026-12-11

- On KDE Plasma, Clear History in the tray's Recent Dictations now works
  after a dictation. Plasma kept its own copy of the list from when you
  first opened it, so a click on Clear History, or on an entry to copy it,
  went to a menu item that was no longer there and did nothing. Thanks to
  Raffinade (#72).

- A Shift pressed a moment after the dictation key, as when Shift and
  Right Ctrl go down together for a voice edit, no longer stays held for
  the desktop once it's let go. The desktop saw Shift go down before
  TuxTalk took the keyboard, but never saw it come up, so everything typed
  next came out in capitals until Shift was pressed again. TuxTalk now
  tells the desktop that any Ctrl, Alt, Shift or Super held then went up,
  as it does for the dictation key. Through the hotkey helper this comes
  with its update to 1.18: TuxTalk asks to update it when it starts, and
  System check says why (updating asks for your password once). Help now
  says Shift goes down first for a voice edit: pressed after the key, it's
  a dictation. Help → Problems says how to free a Shift that stays held.
  Thanks to Andy (sxe, #68).

- With Period at the end set to Never, a dictation that ends with a
  snippet in quotes (typed exactly as written, like "Thanks." or
  "(Thanks.)") keeps the snippet's own full stop.

- With a Whisper model, Remove "um", numbers as digits and the capitals
  follow the language Whisper heard, not a guess from your settings. Set up
  for English and German, an English "um" now goes and a German "um 14 Uhr"
  stays, German numbers are read as German ("um 14 30" stays a time, where
  it became 1430), and an English sentence gets English capitals;
  Transcribe a File does the same with "um", each piece of a file in its
  own language, also when you open it again from Earlier Transcripts.
  Parakeet doesn't say which language it heard, so it goes by your settings
  as before.

- On Xfce, a web search and "open the browser" find the browser you
  picked in Default Applications in more setups: Debian's "Debian
  Sensible Browser" choice (the browser update-alternatives picks), a
  "snap run" command, a launcher script of your own in ~/.local/bin, a
  Flatpak run with options such as --cwd, or from a Flatpak installation
  of its own. A Firefox of your own in /opt is no longer taken for the
  distro's Firefox just because they share a name, nor is a launcher
  script called firefox that TuxTalk can't read through (one that may
  start another profile, or changes its home folder first) or that starts
  another app's Snap.

- Preferences has a search box above the tabs. Type a setting's name or
  any word about it ("quotes", "clipboard", "login") and the settings that
  match show up with where each one is, like Advanced → Fine-tuning →
  Inserting text. Pick one with a click, or the arrow keys and Enter, and
  Preferences opens its tab, opens the fold it's in, puts the keyboard on
  it and lights it up for a moment. Ctrl+F gets to the box, Esc empties
  it. It reads the window itself, so a new setting is found without anyone
  adding it to a list. Help's search now ignores accents too ("loschen"
  finds "löschen"). A screen reader names the Your Words and Snippets
  lists by their titles.

- Ctrl+Alt+O opens Preferences from any window, with the keyboard in its
  search box, so you can start typing what you're looking for. With
  Preferences already open behind other windows, it brings it to the front
  (the tray's Preferences… does that now too, the keyboard back in the
  box). Pick another key, or None, in Preferences → General → More
  shortcuts. It isn't Ctrl+Alt+S because KDE Connect uses that for its SMS
  window. While dictation is on, the app you're in doesn't get it, as with
  F8 (on GNOME that needs TuxTalk's extension, on Hyprland its Lua
  config).

- "The word" before a punctuation word stays in the text: "I don't like
  the word comma" types just that, where it typed "I don't like comma."
  "literal comma" still types the word alone. The same in German ("das
  Wort Komma") and Spanish ("la palabra coma", and now "literal coma" for
  the word alone). Help explains both, with examples. A short pause after
  "literal" no longer stops it working, before a voice command too:
  "literal, press enter" types the words, where it pressed Enter (which
  can send a chat message), and "literal, new tab" no longer opens a tab.
  The same for "wörtlich" ("wörtlich, Komma" types "Komma") and Spanish
  "literal".

- Help and the Voice Commands window follow a change of Voice commands in
  (or the keys) while they're open; before, they showed the old language
  until opened again.

- On Hyprland and Sway, F8 and your other dictation keys no longer reach
  the app you're dictating into: a terminal typed "^[[19~" before the
  words, and Left Ctrl+Space a stray character. While dictation is on,
  TuxTalk makes them key bindings of the desktop's own, gives them back
  when you turn dictation off, and makes them again when you reload your
  desktop's config. A key you've bound yourself is left to you. On Hyprland
  this needs a Lua config (hyprland.lua); with a hyprland.conf, Help's
  Problems page says which keys to pick instead.

- On Hyprland, "Send each dictation automatically" sends again. The
  "Sending in 2 s" label took the keyboard as it appeared, so every send
  stopped with "you switched windows". On Hyprland and Sway, holding a send
  with a tap of your dictation key no longer loses the space after your
  words, so the next dictation doesn't stick to the period: that space went
  into the "Not sent" label. The "remember that" note and the click numbers no longer
  take the keyboard there either.

- On GNOME, TuxTalk shows one menu: the tray icon now hides as soon as the
  GNOME extension is running and comes back if it's turned off, or stops
  working (out of date after a GNOME upgrade, say). Started at login
  before GNOME had loaded the extension, both icons showed; turned off in
  the Extensions app, neither did. Thanks to Thomas (#66).

- On GNOME with XDG_DATA_HOME set to a folder of your own, TuxTalk's
  extension is installed there, where GNOME looks for it. It went into
  ~/.local/share all the same, where GNOME never loaded it, and TuxTalk
  went on saying it wasn't installed.

- Installing TuxTalk's GNOME extension no longer says it failed when GNOME
  turned it on at once but its settings couldn't be read just then.

- Preferences, Updates & Backup no longer says Check for Updates installs
  the new package with your password where TuxTalk can't tell your
  package manager; there it says to update with it, or from the release
  page, as Check for Updates does.

- The window and desktop commands work on Hyprland and Sway: "close
  Firefox", "switch to Firefox", "maximize window" (full screen on Sway),
  "switch to desktop three", "next desktop", "move window to desktop two",
  "move window to the other screen" and "center window" for a floating
  window. "open Firefox" with Firefox open brings it forward there too.
  Minimize, snapping, show desktop and show all windows still say they
  can't be done: a tiling desktop has no such thing. Closing is the
  window's own close, so an app with unsaved work still asks. Thanks to
  Phanlock (#60).

- Dictating into the middle of a sentence with German among your
  languages: a word German seldom or never writes as a noun goes small, so
  "und dann" no longer comes out "und Dann", and a word selected and said
  again no longer "ganz Gut funktioniert"; most nouns, and words that are
  often one, keep their capitals ("das Haus", "der Morgen"), as do "alles
  Gute" and "etwas Neues"; a name or noun that's usually a small word
  ("Herr Lange", "das Gut") goes small, and Your Words keeps it. TuxTalk
  knows which words are almost always small from how German is written,
  with word counts from Leipzig University's Wortschatz collection. With
  English among your languages too, "very much" fitted after "Thank you"
  no longer comes out "Thank you Very much". Thanks to Thomas (#66) and
  Andy (sxe, #71).

- A model name written by hand in config.toml with capitals ("Large-v3")
  is read as meant; it was reset to Parakeet.

- "Edit that" on a dictation it can't select leaves it to "undo that";
  it was forgotten all the same. A tone said after a dictation of many
  short lines is no longer refused as too long sooner than the same text
  selected.

- Voice editing done without the AI ("remove the commas", "make this all
  caps") leaves the number words in your selection as they are; with
  Numbers as digits on, it also turned "two cats" into "2 cats".

- Preferences waits while the AI downloads, as it does for the speech
  models: an uninstall or a second Apply can no longer close or change it
  halfway through.

- Preferences also waits while an update downloads and installs from its
  Updates tab: an uninstall could close it halfway, and the update's
  install, already asking as root, then put TuxTalk back. When a .deb or
  .rpm install takes over five minutes, its message says Preferences stays
  locked until it's done. The tooltip of "Check automatically when TuxTalk
  starts" no longer says the Updates tab opens: a window of its own does.

- Uninstalling deletes TuxTalk's log even when you keep your settings, and
  its question says so: with "Log transcribed text" on, it holds what you
  dictated, and it stayed behind with nothing said. A desktop zoom a mouse
  grid left on is put back first; one that can't be is named when it's done,
  and its note kept so TuxTalk installed again can still put it back.

- Turning "Log transcribed text" on said your words stay in the log until
  you turn it off. Turning it off only stops new ones; what's logged stays
  until Clear log now, and the message, its tooltip and Help now say so.

- When typing a dictation or turning its numbers into digits fails, the
  log names the kind of error only; it could quote what you dictated, even
  with Log transcribed text off.

- A dictation starting with a word or number that begins with a dot
  (".NET", ".env", ".25 percent") is no longer taken for a full stop said
  on its own: the ". " before it stays, and it gets its space.

- Numbers as digits: two numbers in a row are no longer joined into a
  "year" outside English, nor in English below 1300, so "um elf
  fünfundvierzig" types "um 11:45", not "um 1145", and "eleven thirty",
  "twelve fifty" or "eleven oh five" no longer type 1130, 1250 and 1105.
  German times after um, ab, bis or gegen and Spanish ones after a las get
  a colon, as English ones after at do, and "at eleven oh five" or "twelve
  oh five pm" type 11:05 and 12:05 PM.

- Voice editing: "delete this" and "make this bold" leave other text alone
  that you selected while they were being heard, as a rewrite already did;
  before, the Delete or the shortcut went to whatever was selected by then.

- A tone rewrite that adds a "not", or drops one of several ("I can't come
  and I won't pay" made "... and I will pay"), is no longer typed: your
  words are typed as you said them, as when every "not" was dropped.
  German, Spanish, French, Italian, Portuguese and Dutch ones count too:
  "Ich kann nicht kommen" made more formal as "Ich kann kommen" was typed.

- German voice editing: "die Punkte entfernen" keeps the period of every day
  in a date span ("3./4. Mai", "3. bis 5. Mai"), not only the last one's.

- The .rpm is signed, and Fedora and RHEL have a dnf repository: add
  https://tuxtalk.app/rpm/tuxtalk.repo once and TuxTalk updates with your
  other dnf updates, every package and the repository's index checked
  against TuxTalk's own key, whose fingerprint is
  7FC0 3E38 47D0 B22A 8DA8 E46B 7ECD 85C5 B5AD 1597. openSUSE's zypper
  can't use the repository, as it won't fetch a package from another site
  than its index, so there the .rpm is installed as before, after importing
  the key. There, Check for Updates adds TuxTalk's key first when it isn't
  imported yet, since zypper refuses a package signed by a key it doesn't
  know, and then installs it with its signature checked. Thanks to Sean
  (#65).

- Known issue: updating to 0.28 from 0.27 or earlier on openSUSE runs the
  old version's updater, which can't add the key, so Download & Install
  stops once with "public key is not available", unless you imported
  TuxTalk's key already. Run
  `sudo rpm --import https://tuxtalk.app/rpm/RPM-GPG-KEY-tuxtalk`, then
  Check for Updates again.

- German: carrying on a sentence your last dictation left unfinished keeps
  a noun's capital ("und Hand aufs Herz", not "und hand aufs Herz"); only a
  word German seldom or never writes as a noun, like "dann", "und" or
  "gut", goes small.

- On GNOME, TuxTalk says when fitting a dictation into the sentence can't
  work because its GNOME extension is off, which is how it knows which app
  you're in there: in the message after turning accessibility on, once at
  a start for those who turned it on before, in Help and in the
  accessibility box's tooltip, and where to install it when it isn't
  installed, or what to do when it stopped working after a GNOME upgrade
  (on a GNOME older than 45 it can't run at all, and it says so instead of
  offering to install it, and that a GNOME on Xorg session doesn't need it;
  for a copy your distribution installed, it says to update that package or
  install TuxTalk's own) or all extensions are switched off. With it off, every
  dictation started with a capital and ended with a period, and nothing
  said why. Thanks to Thomas (#66).

- Click what you see (TuxTalk Labs, with the apps, windows, keys and mouse
  commands): "click Save" presses the button, link, tab or menu item called
  that in the window you're in, as the accessibility system screen readers
  use tells TuxTalk what's there. KDE and GNOME apps, Firefox and browsers
  built on Chrome, web pages too; apps like Claude Desktop and VS Code show
  almost nothing, and the mouse grid stays for those. Two things with one
  name get a number each, and "show numbers" numbers everything that can be
  clicked: say the number; Esc, "hide numbers" or clicking into another
  window takes them down. A folder or file in a list is clicked with the
  pointer, checked on the spot first, with nothing flashing up, and only
  when TuxTalk can tell you're still in that window. If nothing is
  called what you said, the words are typed. On GNOME it needs TuxTalk's
  GNOME extension on, which tells it which app you're in; without it a
  note says so. In German, "klick auf Speichern" and "Nummern anzeigen".
  Works in a password field too, where nothing is typed: "click Sign in".
  The Labs tickbox's label and tooltip name it.

- Say "remember that" after retyping a name TuxTalk got wrong, and it's
  remembered as Fix a Word would: hold the dictation key, say only "remember
  that", let go. It needs no next dictation, so a fix made after your last
  one counts too, and no mouse, where the note's buttons were the only way
  in. With the note on screen it answers it, and it works with the note
  turned off. In German voice commands it's "merk dir das"; like the note,
  it needs English among the languages you dictate in for now. A sentence
  ending in the words ("I hope you remember that") is typed as said, and so
  are the words alone when TuxTalk sees nothing fixed, or without English
  among your languages ("Remember that?" in a chat). If the fix can't be
  saved (a full disk), it says so and ends with the cancel beep.

- Up to three names fixed by hand in one dictation are offered together
  ("Remember “Kubernetes” for “cooper netties” and “Hyprland” for “hyper
  land”?"), where two fixed names offered neither. An ordinary edit beside a
  fixed name ("big" to "large") is left out of it, and a dictation mostly
  rewritten still offers nothing.

- Help and the "Remove um" tooltips no longer say a plain "um" stays in
  Icelandic: Icelandic isn't a language you can pick, so it only applies
  when it's your desktop's language.

- A name fixed by hand with full stops inside it ("J. K. Rowling", "Dr.
  Kubernetes") is remembered with them, where they were left out.

- A name fixed at the very start or end of a dictation counts too ("send
  it to cooper netties" to "send it to Kubernetes"), where only one in the
  middle did: TuxTalk couldn't tell a change at an end from the text
  beyond it. It now keeps, in memory only, the few characters on either
  side that it reads anyway to fit a dictation into the sentence, and
  finds the dictation's ends by them, wherever the cursor is later.

- With the speech model on a graphics card and the AI on, the speech model
  loads first and the AI takes only the graphics memory it leaves, running
  the rest on the processor. The AI started first and counted the speech
  model's share as free: on a 4 GB card Parakeet was left 90 MB to work
  in and stopped on the next longer dictation. Thanks to Andy (sxe, #62).

- A long dictation with Parakeet on the graphics card goes to it in pieces
  of at most 90 seconds, each cut at a pause, so it needs no more graphics
  memory than a short one: 5 minutes at once took 3.8 GB, more than a 4 GB
  card has, and the dictation was lost. Measured with a 3½
  minute recording, the text came out the same as in one go.

- Ticking just one language in the Several languages window (English and
  German down to Spanish) picks it and is what the window ticks next time:
  it ticked English and German again, and the entry named them.

- Preferences' headings, tabs and links in your desktop's accent colour are
  readable with a dark accent too: a navy or dark purple accent was drawn
  darker still on the dark background, as faint as 1.2 to 1. Now every
  accent reads at 4.5 to 1 or better.

- A "www" address whose name Parakeet writes as two words comes out
  whole: "www dot you tube dot com" typed "Www dot you tube.com." and
  now types www.youtube.com.

- A link clicked in TuxTalk's windows (Help, About, Preferences, Report a
  Problem, the setup's last page) opens the browser the way TuxTalk opens
  apps, with your desktop's own settings. A browser that wasn't running
  yet was started with TuxTalk's Python and library settings from the
  AppImage and the packages, which could make it misbehave.

- The AppImage leaves out about 25 MB (unpacked) of Python's files for
  compiling programs, which it never used.

- On Wayland, a voice edit in an app that took the clipboard with its
  Ctrl+C and then didn't answer says the clipboard can't be used and puts
  back what you had copied. It said "select some text first" and left your
  copy lost.

- A pause after a spoken opening bracket no longer leaves a stray period or
  comma inside it: "In Klammer auf, fünf Klammer zu" typed "In (, fünf)",
  and "see open bracket. Five close bracket" "See [. Five]"; now "(fünf)"
  and "[five]" ("[5]" with numbers as digits), without the capital the
  pause gave the next word (outside German, where a capital stays, as after
  a pause's comma). A full stop said before the closing bracket stays.
  English, German and Spanish. Thanks to hmsgde (#68).

- A Tab said right beside a bracket or before a mark stays: "new line press
  tab close brace" typed a line break and "}", the Tab lost, and "name press
  tab colon value" lost its Tab too; now the "}" is indented and the Tab is
  kept. Thanks to hmsgde (#68).

- "Select the last paragraph" is in the German Voice Commands list ("den
  letzten Absatz markieren"; "markiere letzten Absatz" works too) and in
  Help, which also says that right after a voice edit, what you just said
  is the rewrite: the command selects the AI's new text, or its last
  paragraph (from its last line break on) when it wrote more than one.
  Thanks to hmsgde (#68).

- After a voice edit's "delete this" on text you selected yourself, "select
  that" and "delete last word" no longer count back over the dictation
  before from wherever the cursor is now: "select that" says it works only
  right after dictating, and "delete last word" says there's nothing to
  undo, as after a select or move.

- A letter before a number counting days, weeks or times stays apart:
  "plan B two weeks later" typed "plan B2 weeks later". "F eight" is still
  F8.

- The computer's clock being set while you hold the dictation key (an
  internet time update) no longer makes a dictation a tap, or a tap a
  dictation: the hold is timed by a clock that never jumps. The recording
  indicator's timer no longer jumps with the clock either.

- Preferences waits at most a few seconds for a busy tray when Apply
  restarts dictation or an update restarts TuxTalk; it could freeze for
  up to 50 seconds. The tray still does the restart once it's free.

- In Preferences → Speech, one failed look at the computer's hardware no
  longer hides the recommended setup for as long as the window stays open,
  and the bold setup line above it keeps following the dropdowns. Use
  Recommended and "What works with what?" say when the look fails, where
  the click did nothing.

- On the welcome screen, a Fix Typing or PortAudio install that fails says
  so in a message box, as one that works does, so a screen reader reads it
  out; before, only the small line beside the button changed. A cancelled
  password prompt still just says so on that line.

- On the welcome screen, an Update Helper that fails is titled "The Hotkey
  Helper Wasn't Updated", not "Typing Setup Didn't Work".

- An uninstall that closes Preferences takes its window away at once; on
  a rare timing it stayed on screen, frozen, and the uninstall stopped
  with "Preferences is still open".

- The offers to update the hotkey helper or download Parakeet Ultra, which
  come up by themselves soon after TuxTalk starts, leave the keyboard in
  the window you're dictating into: the words went into the offer, and a
  space could press its Update or Download button.

- On X11, voice editing puts back what you had copied when a clipboard
  manager set to keep every kind of copy (CopyQ can be) took over TuxTalk's
  own short-lived copy; it was left lost. A rewrite typed rather than
  pasted gets your copy back after a second, not two, and quitting TuxTalk
  right after any voice edit puts your copy back first; before, it could
  be lost.

- On X11, when the app you're voice editing in freezes right after copying
  your selection, something you copy elsewhere while TuxTalk waits for it
  is left on the clipboard; your earlier copy went back over it. The same
  for a copy made in the instant before TuxTalk puts your earlier copy back
  after any voice edit.

- A voice edit waits at most three seconds to read your selection, however
  slowly the app or the X server answers, then says the clipboard couldn't
  be used and puts back what you had copied. Each slow answer was waited
  for in turn, which could hold the edit for ten seconds or more.

- The recording indicator no longer opens a dictation with a flash of the
  last one's sound, which could happen when its last bit of audio came in
  just after it was hidden; the orb no longer learns the microphone's
  range from that late audio either.

- Two voice edits one right after the other put back what you had
  copied. The second one started before the first had put your copy back,
  took the first rewrite for your copy, and left that on the clipboard.
  It now waits for the first edit's copy to go back (on X11, once the app
  has read the rewrite), and if that is still under way it says to try
  again in a moment.

- On Sway, TuxTalk types for the keyboard options in Sway's config
  (xkb_options, and the files it includes). With an option such as
  lv3:ralt_alt, which makes Right Alt a plain Alt, characters like @ on a
  Swiss or German keyboard were typed with Right Alt as AltGr, and came out
  as an Alt shortcut in the app instead.

- Power Saving rests the speech model after its time again for people
  who type a lot: every V, P or O typed in any app, and every Esc, counted
  as using TuxTalk, because they are the last keys of its shortcuts. Now
  only the shortcut itself counts (Ctrl+Alt+V and the others, with their
  modifiers held), and Esc only when there is a recording to cancel.
  That holds with a dictation key on the same letter too: with Super+P
  dictating, Ctrl+Alt+P counts as using TuxTalk; it didn't.

- Transcribe a File's Earlier Transcripts offers Clear This List even when
  the transcripts kept can't be read (the list was damaged, or only a
  damaged copy set aside is left), so they can still be deleted from the
  window; it had nothing to offer then. The list is also saved to the disk
  before it replaces the last one, so a power cut right after a transcript
  can't leave the transcripts kept an empty file.

- Ticking "Don't explain this again" on a full disk no longer loses the
  ones ticked before: the file was emptied before the new list was written.

- On a computer whose language setting isn't UTF-8, TuxTalk's files are
  saved and read in UTF-8: a custom word, a voice command or a kept
  transcript with a letter like ü or é failed to save, or came back
  damaged. The same goes for the backup folder you picked and the menu
  and login launchers when your home folder's name has such a letter.

- Hold-to-talk works with a key remapper that repeats a held key as
  quick presses (xremap does, for a key its keymap changes): each repeat
  ended the dictation and cancelled it as a tap, so holding the key did
  nothing. Letting go now stops it a tenth of a second later, unless the
  key comes back down. Thanks to Joffrey (#69).

- With MangoHud turned on for every program (MANGOHUD=1 in
  /etc/environment), the graphics card's speed check at first launch
  crashed. TuxTalk's own engines now start with MangoHud's overlay off;
  your games keep it. Thanks to Joffrey (#69).

## [0.27.0] - 2026-12-08

- Voice commands in Spanish, a first try: set Voice commands in to Español
  (first try) and say "coma", "punto", "dos puntos", "abre
  interrogación" … "cierra interrogación" (¿…?), "abre exclamación" (¡),
  "abre comillas", "abre paréntesis", "guion", "puntos suspensivos",
  "nueva línea", "nuevo párrafo", "punto y aparte" and, at the end, "pulsa
  intro" or "pulsa tabulador"; "juan arroba gmail punto com" types the
  address. The words stay words in an ordinary sentence ("en punto",
  "punto de vista", "que coma"), "la palabra coma" types the word, and
  English commands keep working. Only these for now, and written without
  a Spanish speaker, so it's never picked for you at setup; Discussion #60
  asks Spanish speakers to say what sounds wrong.
- A tone word works in a message that has "no wait" or "I mean" earlier
  in it ("no wait times this week, make that friendlier"): only one right
  before the tone makes it a correction. In a terminal the rewrite is plain
  text, as the words would have been ("please run the backup", not "Please
  run the backup."). With Type at pause, "..., make that formal, press
  enter" presses Enter once the message is changed, where the Enter was
  dropped. And "We can't" made formal as "We are unable to" is used: it
  was refused as if the "not" had gone. A rewrite that adds an amount
  ("Pay $50" made "Please pay $50 plus $500") is refused; only one that
  drops or changes one was.
- Type at pause pastes the mark between two phrases where IBus is
  switched to an input method on KDE and other desktops too, as it did on
  GNOME: typed, a "." could come out "。".
- With voice commands in German, "wörtlich" types the mark's word after
  "neue Zeile", "neuer Absatz", a dash or a pause's double space too:
  "Gut neue Zeile wörtlich Punkt reicht" typed "Wörtlich. Reicht." on the
  new line, where it types "Punkt reicht."
- Two voice edits said together in German, "die Kommas entfernen und mach
  es kürzer", are made one after the other, as in English: the commas go
  exactly, in code. They went to the AI as one.
- A transcript reopened from Earlier Transcripts keeps the languages it
  was made in: a German one opened after switching to English kept its
  "um 14 Uhr" with Remove ums and repeats, where it lost the "um".
- In German, Portuguese and Icelandic, where "um" is a word, Fix
  self-corrections can't take it out any more: "Wir treffen uns um 15 Uhr,
  sorry, um 16 Uhr" could come out as "Wir treffen uns 16 Uhr", since the
  AI is told "um" is a filler. Now its answer must keep the "um", or the
  words are typed as said.
- On GNOME without the TuxTalk extension, voice editing in GNOME Terminal
  or Ptyxis says it doesn't work in a terminal instead of pressing Ctrl+C,
  which stopped the program running there. TuxTalk can't tell which app
  has the focus there, so it asks the accessibility system whether it's a
  terminal.
- A spoken "period" or "full stop" (or German's "Punkt") with the
  engine's pause comma after it no longer leaves the comma behind: "I am
  done period, it is time" typed "I am done. , it is time."
- The Voice Commands window, left open, shows the AI's download size for
  the model picked since, and keeps the keyboard on its tabs when it's
  built again for another command language.
- An email address ending in .info, .dev, .ar, .cl or .pe ("john at
  example.info") is written whole, as one ending in .com is.
- A tab or line break said right before an em dash stays: "Name press
  tab em dash Smith" joined the two fields.
- No space before a line break said after a full stop ("done period new
  paragraph" typed "done. " and then the break).

- A spoken em dash loses the commas the engine writes for the pauses
  around it: "Hello, em dash, world" typed "Hello, — , world." and now
  types "Hello — world." The same for German's Gedankenstrich.
- A question in straight quotes ends right: 'He said "How are you?"' was
  typed 'He said "How are you? ".', and "open quote, How are you? close
  quote" no longer adds a full stop after the question mark.
- In German, "Komma, neue Zeile, neuer Absatz" said with pauses types all
  three, as English does; three marks in a row stay words only for the
  rhyme ("Punkt, Punkt, Komma, Strich").

- Transcribe a File says when part of a file's sound was damaged and is
  missing from the transcript, instead of a plain "Done", and keeps the
  damaged bit's time as silence: the subtitles after it came that much too
  early. Closing the window in the middle of a file waits for the piece
  under way before the speech model is closed, so the two no longer close
  it at once.
- When the speech engine fails partway through a file (the graphics
  card's helper stopping, say), Transcribe a File keeps what it had done:
  it's shown, with what went wrong, and kept under Earlier Transcripts.
  An hour's transcript was lost to one failed piece near the end.

- Typing into LibreOffice waits a little longer between keys (6 ms
  instead of 2): on a slower computer LibreOffice puts keys that arrive
  too fast in the wrong order, and "Text mit einem LibreOffice Dokument"
  came out scrambled. Other apps keep their speed, and a slower key_delay
  set in config.toml is kept. Thanks to duckenfeld (#57).

- The AI's engine and the graphics card's engine check for free disk space
  before they download, as the speech models already did: a full disk now
  says how much room is needed instead of failing partway through.

- A tone rewrite must keep an amount of time as well as the numbers: "the
  cabinets are a week late" made friendlier came back "running a bit
  late", and "a week" has no number for the check to see. Now a rewrite
  that changes or drops "a week", "an hour" or "two days" is refused, and
  your words are typed as you said them.

- A dictation that starts with "new paragraph" (or "new line") and ends
  with a tone ("..., make that formal") keeps its line breaks: the AI's
  rewrite came back without them, so the sentence was typed on the line
  before.

- TuxTalk learns from the fixes you make by hand. Retype a name it got
  wrong ("cooper netties" to "Kubernetes") and start your next dictation:
  a small note floats over the window, Remember "Kubernetes" when you say
  "cooper netties"?, and Remember saves it the way Fix a Word does. No,
  and that pair isn't offered again. It stays while you dictate; left
  alone, it goes 10 seconds after your dictation ends and asks the next
  time you fix it. It never takes the keyboard. It looks only once, in
  the window the dictation went to, in apps that let TuxTalk read the text
  around the cursor, and only when one to three words were replaced with a
  name or a term, not with everyday words, so ordinary editing doesn't ask.
  A name given its capital by hand ("jellyfin" to "Jellyfin") counts too,
  but not a capital that starts a sentence you split by hand. A misheard
  everyday word ("on" for the brand Onn) or abbreviation ("MB" for Emby)
  is offered with the word beside it ("on box" to "Onn box"), so not every
  "on" or "MB" changes. English
  only for now. Nothing is kept of what you dictated: the pairs you
  declined are stored as hashes. Turn it off in Preferences, Words.

- The AI can run on the smaller model again, for computers with little
  memory: Qwen3.5-4B's 3 GB pushed an 8 GB laptop into swap until dictation
  stalled, and the only way out was turning the AI off. TuxTalk now picks
  Qwen2.5-1.5B (about 1.5 GB of memory, a 1.1 GB download) on a computer
  with less than 12 GB of memory, and Preferences, Advanced, Fine-tuning,
  AI model picks either by hand. The smaller one makes more mistakes when
  it rewrites, so the larger stays the choice with memory to spare. With
  the AI on and only the other model downloaded, TuxTalk asks once whether
  to get yours, keeps using the one you have until then, and deletes the
  other after. Thanks to Thomas (#63).

- Parakeet no longer types an English word or address said on its own in
  Russian letters: "www.youtube.com" alone came out as "Дабдаблюдаблюдот
  ютюб дотком." Parakeet picks the language by itself and can't be told
  which, so TuxTalk now keeps it to the alphabets of the languages you
  dictate in: those chosen under Language (one, or Several languages),
  else the one picked at setup. With only English, German or other Latin
  alphabet languages, Cyrillic and Greek letters are held back; Russian,
  Ukrainian, Bulgarian and Greek speakers keep theirs. On the processor
  and the graphics card (the graphics engine updates itself in the
  background to build 3), in dictation and Transcribe a File. Someone who
  speaks English and Russian ticks both under Several languages, now
  offered with Parakeet too: set up for English alone, Russian speech can
  come out as a few Latin letters instead of its own; the Several
  languages window says which letters each tick lets through. Thanks to
  Petros and sxe (#61).

- Hovering over the Language dropdown in Preferences, or its Change list…
  button, explains Several languages. Choosing Detect automatically (or
  unticking every language) no longer leaves the Several entry naming the
  languages ticked before, as "Several: English, German…".

- Preferences' headings stand out from the settings under them: each
  section's title is larger and in your desktop's accent colour, and the
  small headings within a section (Fine-tuning's Formatting, Inserting
  text, Accessibility, Privacy and AI, the groups in the system check and
  TuxTalk Labs) are
  in the accent colour with a line beneath, where plain bold ran together
  with everything else.

- A "www" address comes out whole: Parakeet often writes "www dot
  youtube.com", half joined, sometimes with the "dot" glued on ("www
  dotyoutube.com"), cut to its "d" ("wwwwdgoogle.com") or with a fourth w,
  and it was typed as "Www dot youtube.com." Now it's www.youtube.com, with
  no full stop when it's said on its own. Of eight addresses recorded in a
  real voice, two came out right before and all eight now, on the
  processor and the graphics card (#61).

- When Parakeet stops working on the graphics card and can't move to the
  processor (a Vulkan setup downloads only the graphics card's copy), the
  notice says to choose Restart Service in the TuxTalk menu, which brings
  it back, instead of only that the processor's copy is missing. The log
  now has the graphics engine's own reason when it can't load the model
  again (out of graphics memory, a lost device), so the cause can be
  found. Thanks to sxe (#62).

## [0.26.0] - 2026-11-30

- Remove "um" no longer takes out the word "um" where it's a word: "Wir
  treffen uns um 14 Uhr" lost its "um", as if it were the English
  hesitation sound, and so did Portuguese "Eu tenho um carro" and
  Icelandic "Ég hugsa um þig". When German, Portuguese or Icelandic is your
  dictation language, on your list of languages, or, with neither set, your
  usual language (the one picked at setup, else the desktop's), a plain
  "um" stays; "äh", "ähm" and a drawn-out "umm" still
  go. In dictation, live text and Transcribe a File's Remove ums and
  repeats. Someone set up for English and German keeps an English "um"
  too, since TuxTalk can't tell which of the two a dictation was in.
  Thanks to Thomas (#58).

- With Numbers set to digits, a decimal said from "point" is one number:
  "point two six" typed "point 2 6", and now types .26 ("point two five
  six" is .256, "point zero six" .06), after a word that puts a number
  after it ("for", "to", "up", "at", "is", "rose") or starting a phrase,
  when the number ends the phrase or "percent" follows. Anywhere else
  "point" stays, since it may be the noun or the verb ("at that point two
  six year olds came", "we got to point two three people"), and so does
  "point five" alone and a phone number after it. It's a guess from the
  words around it, leaning towards keeping "point" as a word.

- A punctuation mark said on its own is typed: "question mark" alone
  typed nothing, nor did "comma" said first ("comma and then he left"),
  since a mark at the start of a dictation was dropped with the stray ones
  a speech model leaves there. In an app that tells TuxTalk the text
  before the cursor, it goes on the end of what's already there, in place
  of the full stop and space after it: "Is it ready." and then "question
  mark" is "Is it ready?"; an abbreviation's or an initial's dot stays.
  A full stop said replaces the question and exclamation marks there too
  ("Is it ready?" or "Is it ready?!" then "full stop" is "Is it ready."),
  while a said "!" goes after a "?" (how "?!" is made) and a said "?" or
  "!" takes the place of the same mark (never "??"), and "period" said on
  its own goes in mid-sentence as well, spaced from the next word as any
  dictation is. Thanks to Andy (#52).

- Period at the end, a new choice in Preferences → Advanced → Fine-tuning
  where "Ensure period at end of sentences" was: Always (a period added
  when the speech model leaves one out, as before), As heard (the box
  unticked), or Never, which leaves off the period a dictation ends with,
  the speech model's own too, for names, short entries and commands. A
  period you say is still typed, and so are question marks, an
  abbreviation's dot and the periods between sentences. A tone rewrite
  ("make that formal") of a dictation typed so ends without one too.
  Thanks to Andy (#52).

- Help says how to open a script of your own by voice (opening apps is in
  TuxTalk Labs): give it a menu entry, a small .desktop file naming the
  script and what it takes, and say "open" with its name.

- On Wayland, a dictation starting with "From " now pastes. wl-copy,
  left to guess what it was given, took it for a mailbox and offered it
  only as one, which no app pastes: TuxTalk said it had pasted, and
  nothing came. TuxTalk now tells wl-copy it's text, and does the same
  for what you copy from Recent Dictations, Fix a Word and Transcribe a
  File. Thanks to Jacob Thompson (#56).

- One slow answer from wl-copy, asked at the first paste whether it can
  mark a dictation for clipboard histories to skip, no longer leaves every
  dictation of the session unmarked: it's asked again at the next paste.

- Left Ctrl no longer stays held after the Voice Commands shortcut
  (Ctrl+Alt+V) or Paste Last Dictation (Ctrl+Alt+P). Still holding Ctrl
  when TuxTalk let go of the keyboards, TuxTalk pressed it again for the
  desktop, as it does after a Left Ctrl+Space dictation, but nothing let
  go of it when you did: for ten seconds every key you typed was a Ctrl
  shortcut. And a Left Ctrl TuxTalk pressed again after a Left Ctrl+Space
  dictation now goes up with yours even when you changed the dictation
  keys meanwhile. Thanks to Andy (#52).

- Where /dev/uinput can be written to but not read (mode 0620), TuxTalk
  can't type, and now says so with the way to fix it, as it does where it
  can't be written to: its "couldn't type" notice only asked about writing.
  dotool's udev rule sets it up that way, and Help's "Nothing gets typed"
  says so. Thanks to Andy (#52) for finding it.

- Type at pause gets each phrase in sooner: the space or mark between two
  phrases is typed now, not pasted, which took a third of a second on its
  own before the phrase itself could go in (with Text Injection on Auto,
  the default; with an input method such as IBus or fcitx5 it's still
  pasted, so a typed "." can't turn into "。"). When you pressed Enter right
  after you finished talking, the last phrase could arrive too late for
  the message. Thanks to Bernát Gábor (#55).

- On GNOME, pasting a dictation no longer flashes a window on the screen.
  wl-copy can only set the clipboard there from a window of its own, which
  took the focus for a moment at every paste; TuxTalk's GNOME extension now
  sets the clipboard inside GNOME Shell, and the paste comes a tenth of a
  second sooner. GNOME Shell can't add the mark that tells a clipboard
  history to skip a dictation, so while one that honours it is running
  (GPaste, CopyQ, or a clipboard extension such as Pano or Clipboard
  History), or TuxTalk can't tell, it keeps setting it the old way and the
  flash stays: your dictations stay out of their history. So it does with
  "Put back what I'd copied" on, which reads and restores your clipboard
  the old way, and with a TuxTalk extension from before this, until you
  log out and back in after updating. Thanks to Bernát Gábor (#54).

- A second orb for the recording indicator: Preferences → Audio →
  Customize… → Style → Crisp orb, a solid core, a thin ring and 16 dots,
  each with a clean edge, which stays sharp on a scaled screen where the
  Glowing orb's soft glow can look out of focus. The Glowing orb stays the
  default. On GNOME the Crisp orb needs the TuxTalk extension's version 33:
  until you log out and back in after it updates, you see the Glowing orb.
  Both now follow your voice on a quiet microphone: they measured
  every mic against the same fixed loudness, so a quiet one (a dynamic mic
  like the RØDE PodMic) barely moved them. Like the radial style, they now
  learn how loud your mic gets and how quiet the room is, so talking moves
  them and a silent room leaves them still. Thanks to Bernát Gábor (#53).

- Help shows what to say and what you get, right where each thing is
  explained: "see you tomorrow comma bring snacks period" → See you
  tomorrow, bring snacks. There are examples for punctuation, new lines and
  paragraphs, quotes, numbers, email addresses, removing "um", sending a
  message, terminals, the tone word and German commands. Every example is
  checked against what TuxTalk really types, so Help can't promise
  something it doesn't do. Help's words also moved into a text file per
  page, so Help can keep growing without the code growing with it.
- Help's search finds everything Help shows: the text at the top of a page,
  page titles ("Documents and Email"), the Labs line over a group of
  commands, the Report a Problem button's note and the Commands tab's
  introduction and examples weren't searchable before. A new Writing card,
  "Voice commands in German", says how to turn German commands on, which a
  search for "German" couldn't find until now.
- A spoken "comma" followed by a pause isn't lost any more: the speech
  engine often writes a period for the pause ("Dear Anna comma. New line"),
  and TuxTalk kept that period and dropped your comma ("Dear Anna."). Now
  the mark you said wins, for "semicolon" and "colon" too, and in German
  ("Komma", "Semikolon", "Doppelpunkt"). After a said comma or semicolon
  the capital the engine gave the next word goes too ("See you tomorrow,
  bring snacks."), but only for a common word that's never a name (see
  the next entry). In a language that capitalises its nouns, such as
  German, none goes. And a
  greeting keeps its comma before a spoken new line ("Dear Anna, new line"
  types "Dear Anna,"), also when the speech model writes your spoken
  "comma" as a comma itself, which TuxTalk used to drop as a pause.
- A name keeps its capital where a dictation carries a sentence on: in the
  middle of a sentence (fits the sentence you're in), after a dictation
  that ended on "and" or was undone, and across a pause with Type at pause.
  "Thanks, " and then "John will call" typed "Thanks, john will call".
  In English only a common word that's never a name loses its capital, by
  a list that comes with TuxTalk: it leaves out the places and people the
  dictionaries write with a capital ("China", "More"), a first name given
  to 100 or more US babies, a family word, a letter and an app's, brand's or famous
  person's name ("John", "Sage", "Mom", "B", "Telegram", "Target"); for the
  commonest words only a name 5,000 or more babies had counts, so "any",
  "said" and "beautiful" carry on small. One of Your Words keeps its
  capitals too, all of a name of more than one word ("New York"), also
  right before a said "new line". A name that's also an everyday word
  ("Ash", "Honey") keeps its capital once it's one of Your Words. In
  another language the first word carries on small as before, except I, an
  acronym and Your Words; in German nothing changes.
- Keystroke Typing (No Clipboard), a new choice in Preferences → Advanced →
  Fine-tuning → Text Injection: TuxTalk types your words and never puts them
  on the clipboard, not even for a character your keyboard layout can't
  type or a line break in KDE's editors, and spoken web searches keep to it
  too. A character it can't type stops that line, and the whole dictation
  is in Recent Dictations. Thanks to Christian Reiß, whose pull request #50
  this comes from.
- A tone at the end of a dictation (TuxTalk Labs, with voice editing on):
  say the message the way it comes and end with "make that formal", and
  it's typed already rewritten in that tone, in one go instead of a
  dictation and then "edit that". The tones are formal, professional,
  friendlier, casual and polite; said on its own right after a dictation,
  "make that friendlier" changes what was just typed. A rewrite is never
  sent automatically, since the AI can get the meaning wrong, and one that
  changes a number (a date, a price), drops a "not" or is padded out far
  beyond what you said isn't used: the words are typed as said, and
  they're in Recent Dictations as well. A tone after "no wait",
  "actually" or "sorry", or in a message with a correction in it, is your
  correction, not a tone.
  The tone word came out of the AI writing poll on #42.
- A better AI: self-corrections, voice editing and the tone word now use
  Qwen3.5-4B instead of Qwen2.5-1.5B. On 100 tone rewrites the old one
  changed the meaning of about 8 ("I was under a van all morning" made
  formal came out "under the influence"), the new one of about 1; it got
  19 of 20 self-corrections right against 15. It's a bigger download (2.7
  GB instead of 1.1) and needs about 3 GB of memory while on, and without
  a graphics card a rewrite takes a second or two. If you have the AI on,
  TuxTalk asks once whether to download it, and Preferences → Advanced
  offers it after; until then the old one keeps working, and it's deleted
  once the new one is here.
- German for nearly every command in the Voice Commands list, with voice commands
  in German: voice editing's exact changes ("alles in Großbuchstaben", "die
  Kommas entfernen", "das Wort ... entfernen", "als Aufzählung", "das
  einrücken", "das löschen", "fett machen"), "Geviertstrich" for —,
  "weicher Zeilenumbruch" for a line break, and "wörtlich" before "Tab
  drücken". A few stay English, and the list says so when German is on:
  changing your mind (the AI's German isn't tested yet), the tone word (no
  German tone words yet), "quote ... quote" (German says "Anführungszeichen
  auf ... zu"), "quote unquote" ("in Anführungszeichen" is everyday German),
  "press tab" mid-sentence (so is "Tab drücken") and "soft break". With
  German on, the window says the English words work too. 0.25 left 20 of
  the list's 97 rows without German; a test now fails on a command added
  without German or a reason.
- With voice commands in German, "wörtlich" in the middle of a sentence is
  the everyday word: "Das meine ich wörtlich Ausrufezeichen" typed "Das
  meine ich Ausrufezeichen.", losing the word and the mark, and now types
  "Das meine ich wörtlich!". To type a mark's word, say "wörtlich" at the
  start of a dictation or after a pause ("wörtlich Punkt"), or "das Wort"
  anywhere ("das Wort Punkt"). Before "Enter drücken" or "Tab drücken",
  "wörtlich" anywhere still keeps the key from being pressed, so a message
  isn't sent by mistake.
- Voice editing (TuxTalk Labs) works on X11 too: Xfce, Cinnamon, MATE and
  the rest. It read the selected text with Wayland's clipboard tools, so on
  X11 it only said it needed Wayland; it now reads it through X11's own
  clipboard, and "edit that", a tone said on its own and the tone with Type
  at pause work there as well. Your clipboard is put back afterwards (on
  X11 TuxTalk holds it until you copy something else, as Help explains),
  and Xfce's clipboard history doesn't fill up with TuxTalk's markers.
  Thanks to Andy for asking on #52.
- Voice editing on GNOME without TuxTalk's extension replaces the selected
  text with the rewrite, instead of leaving it there and pasting the
  rewrite next to it, and so does Fix a Word's "Also fix it in my text"
  for a word with a letter your keyboard can't type ("café"): the paste
  also put the text on the primary selection (for terminals), and GTK apps
  drop their own selection when another program takes it.
- On X11, TuxTalk types for the keyboard layout the X server uses, which is
  what turns its keys into letters. On KDE it asked KDE's own keyboard
  service, which can answer "us" when German was set up when the system
  was installed, and then every y came out as z and z as y. It asks with
  setxkbmap, which most X11 desktops have (on Arch: xorg-setxkbmap).
  TuxTalk's log now names the layout it types for. Thanks to Andy (#57).
- Xfce, i3 or another X11 desktop started with startx after a text login
  is X11 to TuxTalk now. Such a session keeps the login's "tty" type, and
  TuxTalk took it for no desktop at all: voice commands like "new tab" and
  spoken web searches said they couldn't tell which window had the focus,
  and Report a Problem's form left the display blank.
- On Xfce, a web search said from another app goes into the browser picked
  in Xfce's Default Applications, in the usual setups (a hand-made helper
  that can't be matched to a menu entry keeps the old behaviour). Xfce
  makes its own "Web Browser" entry the default for web links, which only
  starts the browser picked, and TuxTalk took that entry for the browser:
  it found no window of it, so it started a second browser window, waited
  20 seconds for one that was never going to have that name, and said "The
  browser didn't come forward". "open browser", "open email" and "open
  files" bring the app picked there forward when it's open, rather than
  another window of it. Thanks to Andy (#52).
- Help and the Voice Commands window, opened again after changing Voice
  commands in, show the commands in the new language. They kept the old
  one until they were closed.
- Voice editing: a line starting with a date ("3. Oktober") keeps it when
  made into a list, and "capitalize each word" capitalises ä, ö, ü and
  accented letters too. In German, "die Aufzählungspunkte entfernen" and
  "als Liste mit Aufzählungspunkten" are done exactly, like
  "Aufzählungszeichen", instead of going to the AI. "Die
  Anführungszeichen entfernen" (and "remove the quotes") takes the Swiss
  «» and ‹› and print's »« too, and with German commands German's single
  ‚‘; "die Punkte entfernen" leaves a date's period ("am 3. Oktober");
  and "mach das rot", "die Schriftart ändern", "das zentrieren" or "streich
  das durch" say it can't be done, as in English, instead of the AI
  answering with no change.

## [0.25.0] - 2026-11-24

- Voice commands in German: set Preferences → General → Change model, device
  or language → Voice commands in to Deutsch, and say "Komma", "Punkt",
  "neue Zeile", "Enter drücken", "das letzte Wort löschen" or "Wort
  korrigieren", the verb last as most say it or first ("lösche das letzte
  Wort"). With their TuxTalk Labs setting on, "den letzten Satz
  markieren", "Firefox öffnen", "Fenster schließen" and "Mausraster" work
  too. "Anführungszeichen unten" and "oben" type German quotes („…“), and
  "Punkt 12 Uhr" or "auf den Punkt" stay words. English commands keep
  working beside them, and the command language is its own setting, apart
  from the language you dictate. Help's and the Voice Commands window's
  lists show the German words first. A new install set up for German
  starts with German commands on, and its last setup screen says so in
  German. The words came from hmsgde and jskvbinmv on #49: thank you both.
  Self-corrections ("nein warte") aren't in German yet. A mark the speech
  model writes as two words ("Frage Zeichen", "Doppel Punkt") is the mark too.
- Remove filler words takes German's "äh" and "ähm" too, and keeps a
  German doubled article that's meant ("die Frau, die die Zeitung liest").
  With voice commands in German, Send each dictation automatically holds
  the Enter after a dictation cut off on "und" or "weil", as it does after
  "and".
- Pick your own dictation key: the hold and toggle lists in
  Preferences → General end in "Other key or combination…", where you
  press the keys, such as Alt+D, Ctrl+Shift+K or F13 to F24. TuxTalk
  refuses keys that would type (a letter on its own), reminds you that
  apps may use the same shortcut, and says when KDE, GNOME or COSMIC
  already uses it. A combination with one of Ctrl, Alt or the Windows
  key needs the hotkey helper 1.17: TuxTalk offers the update, and asks
  for your password once. Where a keyboard option makes Left Alt, Super or
  Right Ctrl the AltGr key, a program could learn from the helper which
  of those characters you type; the README and privacy page say so. A
  letter written into config.toml by hand as the dictation key, which
  started a dictation with every one typed, is now refused.
- In a terminal, "new line" types a space, pasted or typed: a line break
  could run the half-said command in programs that don't hold pasted
  lines as text (an older shell over ssh, dash, Python's prompt).
- A recording no longer runs on when a fault while handling one key press
  dropped the key's release read with it.
- With Type at pause (TuxTalk Labs), a failure typing the mark between two
  phrases no longer loses the phrase after it.
- Uninstalling a package or source install says it also deletes the
  TuxTalk AppImages kept in ~/AppImages.
- With checking for updates at start off, System check offers the graphics
  engine's newer build, which closes a way another account on the same
  computer could make the engine unload its model or load a file.
- "No space" joins an email name however the speech model writes it:
  "john Nospace doe at gmail dot com" and "no-space" type johndoe@gmail.com
  too. Thanks to Jim Orcheson (#48). An address said after "new line" or
  "new paragraph" goes in after the line break with no full stop, as one said
  alone does, and so does a quoted snippet for your address.
- With Numbers set to digits, "one" and "two" become digits where they
  number or count something: "number 1", "test 2", "page 1 of 2", "2 cats".
  They stay words elsewhere: "this one", "one of them", "I want one".
- A punctuation word used as an ordinary word stays a word: "came to a
  full stop", "colon cancer", "add a semicolon", "a new line of products",
  "quote marks".
- The AI's fix of a self-correction is typed only if it keeps every
  symbol you said and adds none: a changed "<", a dropped currency sign or
  minus, added quotes, markdown or a question mark keep the sentence as
  you said it.
- A voice edit no longer replaces text you selected while the AI was
  working: nothing is typed, and the rewrite is in Recent Dictations.
- "press tab" said on its own in Claude Desktop is its own undo: "undo
  that" afterwards deletes just its four spaces.
- Two settings saved at the same moment (Preferences and the tray, say)
  no longer undo each other, and a setting you added to config.toml by
  hand survives Preferences and the daily update check.
- `tuxtalk --uninstall` of a .deb, .rpm or Arch package on KDE clears
  TuxTalk's entries in KDE's Shortcuts settings again.
- A dictation recorded while the computer stalled, so that some of the
  sound was lost, is typed but not sent automatically: "Not sent: some of
  the sound was lost, so a word may be missing." A "press enter" you say
  still goes.
- ".NET", ".env", ".5" and "~/.config" keep their dot instead of ending a
  sentence there, an email or web address said inside spoken quotes keeps
  the full stop outside the quotes, and "I’m" with a curly apostrophe keeps its capital.
- On Sway, Hyprland and other desktops where TuxTalk types with wtype, a
  dictation that stopped partway says so instead of saying nothing went
  in, and text meant for one window never goes into another.
- On GNOME, Preferences offers the indicator's position even in a session
  without X, since the TuxTalk extension places it.
- A model too big for the computer's memory falls back to a smaller
  downloaded one for that run instead of stopping dictation, and is no
  longer downloaded again. Large-v3 is never the fallback on the
  processor, and a config from an old version naming small.en or
  large-v2 uses Small or Large-v3.

## [0.24.0] - 2026-11-19

- On GNOME, the TuxTalk extension now draws the recording indicator itself,
  at your screen's own scale: it's sharp on a fractionally scaled screen
  (150%, say) instead of blurry, it sits where Preferences puts it, and the
  live text box lines up with it. Check for Updates offers the new extension
  (version 32), and GNOME loads it after you log out and back in. Without
  the extension, or with an older one, the indicator is its own window as
  before. Contributed by Bernát Gábor (#37).
- The Frequency bars style of the recording indicator shows bars again at
  the Small size; it drew thin slivers.
- The recording indicator, when it follows the window you're in, and the
  messages TuxTalk shows over that window go over the part of it you can
  see: a window partly off the screen no longer pushes them to the
  screen's edge, and on Ubuntu with fractional scaling they're in the
  middle of the desktop, not low and to the right.
- An email or web address said on its own, for a To: box or an address
  bar, no longer gets a period after it, and neither does a snippet that
  types your address. A longer name is said with its marks, in a sentence
  too: "john dot doe at gmail dot com" types john.doe@gmail.com, "jane
  underscore smith" jane_smith, and "john no space doe" johndoe. Thanks
  to Jim Orcheson (#44).
- With Type at pause (TuxTalk Labs), the end of a recording fits the text
  after the cursor too, where the sentence fitting works: in the middle
  of a line it no longer leaves a period and a second space before the
  next word ("the big very.  dog").
- The terminal panel inside Kate, KDevelop or Dolphin is treated as the
  terminal it is, while accessibility is on. A dictation there is typed
  as plain text (no capital, no period), pasted with Shift+Ctrl+V and
  never sent with Enter; it showed "^V" before. A voice edit is refused:
  it pressed Ctrl+C, which stopped the program running in the panel.
  Voice commands follow a terminal's rules there too: "copy" presses
  Shift+Ctrl+C, "delete everything" clears the line, select and move and
  Fix a Word leave it alone, and "save" or "select all" say they don't
  apply in a terminal.
- In Kate, and other KDE and Qt apps with tabs or lists, TuxTalk now finds
  the text box with the cursor while accessibility is on. A tab or list
  item there says it has the focus even when it doesn't, and TuxTalk
  looked no further: the sentence fitting and the check for selected text
  didn't work in Kate, and the password check could miss a password box
  in such a window and type into it.
- On X11, with two copies of one app open, like two Firefox profiles, a
  password box left selected in the one behind no longer stops a
  dictation into the one in front, where the words were lost: TuxTalk now
  tells them apart by which program each window belongs to. On Wayland,
  and for Flatpak apps, it still goes by the app's name.
- On a computer shared by two people logged in at once, the other
  person's password prompt no longer stops your dictation on Cinnamon or
  COSMIC (newer polkit: the prompt's helper runs as root, and TuxTalk
  now tells whose prompt it is).
- Fixed a rare crash of the dictation service, seen on KDE when the mouse
  grid zoomed the desktop and KWin was slow to answer: dictation then
  stopped working, with nothing in the log, until TuxTalk was restarted.
  Any of TuxTalk's calls to another program that was answered late could
  set it off (KWin, the tray, notifications); those calls now go on a
  connection of their own that can't trip over the window thread's.
- Chrome, Brave and the apps built on Chrome, like Claude Desktop, now
  share the text around the cursor too, so a dictation fits the sentence
  there, and TuxTalk keeps out of their password boxes. They have to be
  opened after the desktop's accessibility went on (they check it only
  when they start), and when a recording starts TuxTalk asks the app in
  front for its text boxes, which these apps build only once asked. With
  two or more windows of one of them open, it can't always tell which one
  you're in, and then types as before.
- "press tab" said with a little pause after "press" moves to the next box
  again. Parakeet writes that pause as a comma ("Name, press, tab,
  address"), and TuxTalk then typed the words; "press, enter" at the end
  of a dictation is the Enter key now too.
- In KWrite and Kate, holding Shift with the dictation key when nothing is
  selected no longer throws the cursor to the start of the line. To find
  the selection TuxTalk pressed Ctrl+C, and KDE's editors copy the whole
  line on a Ctrl+C with nothing selected and move the cursor to its start;
  TuxTalk could put it back only right after a dictation. Now, with the
  desktop's accessibility on (TuxTalk asks once), it asks the editor
  whether anything is selected and presses nothing when it isn't, so "select
  the last sentence" and the other commands start from where your cursor
  really is.
- Help can be searched. Type in the box at the top of Help, press Ctrl+F,
  or just start typing, and the tabs make way for the cards that match, each
  naming the tab it's on (and TuxTalk Labs where it is one), where your
  words first appear in bold. Click one, or press Enter for the first, and
  Help opens that tab with the card near the top, outlined for a moment. It looks through every
  card and every voice command as Help shows them to you, your own keys
  included; every word of a search counts, little words like "how" and
  "to" don't, "labs" finds every Labs feature, and everyday words find
  Help's own (CPU finds the processor, GPU the graphics card). The arrow
  keys go through the results, and Esc empties the search before it closes
  Help. Help is sorted by situation, so a feature you know only by its
  name had no tab of its own to look under.
- Help has an Uninstalling card under Problems: what Uninstall removes and
  keeps, that the speech and AI models in the download folder other apps
  share go only if you tick that box, and the command for your install if
  TuxTalk won't open. Start Here now says where Launch TuxTalk at login is.
- A dictation fits into the sentence you're in. Click into the middle of a
  sentence and dictate, and TuxTalk looks at the text on either side of
  the cursor: no capital in the middle of a sentence, a space in front
  where one is missing, and no closing period or doubled space when more
  text follows. It works in apps that tell the desktop's accessibility
  system that text: GTK apps (on GNOME with the TuxTalk extension, which
  says which app you're in), and KDE apps, Firefox, and Chrome and
  the apps built on it (see their entry above) once accessibility is on. TuxTalk asks once before turning it on (it stays on
  until you turn it off in Preferences → Advanced → Fine-tuning →
  Accessibility), and then says that an app already open may need to be
  closed and opened once. Web pages' rich text boxes (Gmail and the like)
  work too, in Firefox and in Chrome. Where an app doesn't say, and in
  terminals, a dictation is typed as before. In German, the first word keeps its
  capital. Uninstalling turns accessibility off again
  only if TuxTalk turned it on. With it on, TuxTalk also recognises
  password boxes in KDE apps and Firefox.

## [0.23.1] - 2026-11-14

- Downloads work on Fedora 45. Fedora 45 moved to OpenSSL 4, and the Python
  inside TuxTalk's AppImage, .deb and .rpm needs OpenSSL 3, so on Fedora 45
  every download failed: the speech model, the graphics engine and updates
  alike, with "unknown url type: https" in the log. TuxTalk now carries its
  own OpenSSL 3 and uses it when the computer has none, with the computer's
  own list of trusted certificates, and the local AI's engine, which needs
  OpenSSL 3 too, gets it as well. Where OpenSSL 3 is installed nothing
  changes. Reported by a Fedora Magazine editor trying TuxTalk on Kinoite.
- When the recording indicator follows the window you're dictating into, it
  sits higher in a tall window: a fifth of the window's height above its
  bottom (at least 40 px, as before), so it no longer covers a chat's message
  box or a status bar. Contributed by Bernát Gábor (#36).
- A browser in the background with its login box still selected no longer
  stops dictation into gnome-terminal, LibreOffice and other apps with
  "TuxTalk doesn't type into password fields". Those apps go by a different
  name to the accessibility system than their windows do, so TuxTalk
  couldn't tell they were the app you were in. It now knows them by name
  everywhere, and on X11 desktops (Cinnamon, Xfce, MATE and others) it
  matches any app by its process too, as the X server reports it. A
  password field TuxTalk finds in the window you're in still gets nothing,
  and the log now says what refused a dictation (issue #40).
- A microphone that stops answering no longer freezes TuxTalk. A USB
  microphone that stopped sending sound could keep a press waiting for
  minutes, with every key queued behind it; now TuxTalk gives up after 3
  seconds and says "Microphone isn't answering", so you can unplug it and
  plug it back in. When the sound system stays stuck on a microphone (one
  that didn't start, or didn't stop at the end of a recording), the next
  press restarts the dictation service instead of hanging, or, with no tray
  running, tells you to restart TuxTalk. Help → Problems says
  what to do. Contributed by Bernát Gábor (#38, #39).

## [0.23.0] - 2026-11-12

- Dictating into Claude Desktop pastes the text in one go, as in every other
  app, instead of typing it key by key: a long dictation went in over
  seconds. Claude Desktop used to ignore TuxTalk's Ctrl+V, and since TuxTalk
  has its own keyboard it doesn't. A tab still goes in as four spaces there,
  since the Tab key jumps to the Send button.
- New in TuxTalk Labs: Live text. Pick "Show the words in a box" under
  Preferences → Advanced → TuxTalk Labs → While you talk, and while you
  dictate, a box by the recording indicator shows what you've said so far,
  updated about twice a second. It grows with a long dictation, away from
  the text box you're typing into (above the indicator in the lower half of
  the screen, below it in the upper half), and the older words settle and
  stop changing.
  What gets typed doesn't change, and the box takes no keys or clicks. It
  needs the speech model on a graphics card: it reads the audio again with
  the model you already have, only when nothing else is being transcribed,
  and on a recent desktop card a read takes well under half a second. If one
  ever takes over about half a second, the box stops until your next
  dictation, and if short ones keep doing that (a built-in graphics chip can
  be that slow) it stays off until TuxTalk restarts, so your typed text is
  never held up for long. The box shows the words as the model hears them,
  before numbers and commands are worked out, and it stays empty for words
  said into a password field. When the box can't show, because the speech
  model runs on the processor, the graphics chip is too slow, or there's no
  XWayland for the box (Wayland desktops nearly all have it), a short
  message over your window and a notification (which a screen reader reads)
  say so once (without XWayland, only the notification), and Preferences
  says so beside the choice when the model is set to run on the processor.
  A reread that fails closes the box for that dictation instead of leaving
  old words up. Asked for in the live-text poll (Discussion #24).
- TuxTalk Labs has one While you talk choice instead of two tickboxes: show
  the words in a box, or type each phrase when you pause. With both on, the
  box showed a phrase and then emptied as it was typed. A settings file with
  both on gets the box.
- On a computer with more than one graphics card you can pick which one
  TuxTalk uses: Preferences → General → Change model, device or language →
  Graphics card, under Device. It lists each card, with how much of its memory
  is free on CUDA, and only shows up with Device on CUDA or Vulkan and more
  than one card to choose from. Automatic works as before: CUDA takes the
  card it ranks fastest and Vulkan the first one that isn't built into the
  processor, which on a machine with several cards might not be the one you
  wanted. Dictation, Transcribe a File and Vulkan's speed check all use the
  card you pick. On CUDA, if the model can't load on the card you picked (a
  busy card, say), the notice names it and says to pick another card or
  Automatic. Help says where the choice is. Asked for by q5sys in
  Discussion #32.
- Transcribe a File keeps your last 10 transcripts, and if that list ever got
  damaged, even one transcript in it, the next transcript was saved over it
  and the earlier ones were gone. Now a damaged list is moved aside in
  TuxTalk's data folder, as recent-transcripts.json.corrupt- and the date and
  time, the way a damaged settings file already is, and a new one is started.
  If it can't be moved it's left alone, and the window asks before you close
  it so the new transcript isn't lost. A damaged transcript saved by an older
  TuxTalk (last-transcript.json) is kept as it is instead of being deleted.
  Clear This List and uninstalling with your data clear the set-aside copies,
  that older file and a half-written copy a crash could leave. Found by a code review.
- With the hotkey helper, Num Lock and Caps Lock no longer go off after
  each dictation (issue #34). When the helper gave the keyboard back, Linux
  set the lock lights to the text console's own, usually all off, and on
  some KDE Plasma setups the number pad then stopped typing numbers. The
  helper (now 1.16) puts back the lights that changed. On KDE Plasma
  TuxTalk asks at start to update the helper; elsewhere System check offers
  it. Either way it asks for your password once. When first-run setup finds
  that same helper update needed and TuxTalk can't type yet, it says the
  update is what lets TuxTalk type, not only that Num Lock stays on.
- In KWrite and Kate, holding Shift with the dictation key when nothing was
  selected moved the cursor to the start of the line: KDE's editor copies
  the whole line on Ctrl+C then (on by default), and moves the cursor while
  it does. So "select the last sentence" said that way selected text in the
  paragraph before, and the next dictation could land at the line's start.
  Right after a dictation TuxTalk now puts the cursor back at its end, after
  the space. And before anything had been highlighted in that session, the
  copied line counted as the selection, so an edit like "make this
  uppercase" with nothing selected typed a copy of the line at its start;
  now it says to select some text first. Found in testing for this release;
  older than 0.23. Known issue: with nothing selected and no dictation just
  before on that line (after a click, or a select command), Shift with the
  dictation key still moves the cursor to the line's start in KDE's editors;
  say the select and move commands there with the dictation key alone. Help
  says so, and 0.24 asks KDE's editor whether anything is selected instead.
- Help's Labs part points to Live text, and the Text Injection tooltip and
  Help now say what Auto really does: it pastes on Wayland (Ctrl+Shift+V in
  a terminal) and types on X11, typing instead if a paste fails.

## [0.22.0] - 2026-11-08

- The recording indicator now shows in the window you're dictating into, out
  of Labs and on for everyone, including anyone who tried it in Labs and
  turned it off. To keep it in one place on the screen, untick "Follows the
  window you're dictating into" under Preferences → Audio → Customize….
- You can use the mouse by voice. Hold your dictation key, say "mouse grid",
  let go, and numbers 1 to 9 appear over your screen (a second screen carries
  on from 10). Say a number to zoom into that part, as often as you like,
  then "click". "double click", "right click" and "middle click" work too,
  "click five" clicks part 5 straight away, and "move here" or "move five"
  puts the pointer there without clicking. "cancel" closes the grid, and so
  does Esc, a minute of waiting, a click, or anything else you dictate. With no
  grid showing, "left click", "right click", "double click" and "middle
  click" click where the pointer is, while a bare number or "click" is typed
  as a word. "literal mouse grid" and "literal left click" type the words, and
  while a grid shows, so do "literal five" and "literal click". If TuxTalk
  can't put the pointer exactly where the grid shows, nothing is clicked and
  a note says so.
- The grid works on KDE, GNOME, COSMIC and X11 desktops like Cinnamon and
  Xfce; on the Wayland ones it needs XWayland, and on X11 compositing (Xfce
  and Cinnamon have it on unless you turned it off). It is in TuxTalk Labs:
  tick Preferences → Advanced → TuxTalk Labs → "Apps, windows, keys and the
  mouse by voice", which also turns on the app, window, key and desktop
  commands below. It is off until you tick it. Help, on the Writing
  page, has the steps, and the Voice Commands list has a card for it.
- Where the desktop's own zoom can be used (KDE with its Zoom effect on, or
  GNOME and Cinnamon with the magnifier set to the whole screen), the whole
  desktop zooms in about three times on the part you picked, so you can see
  what you are aiming at. It goes back after the click, the move, "cancel",
  the minute running out or anything else you dictate, and if you already
  had the zoom or magnifier on, it is left as you had it.
- With two screens on KDE, KDE's zoom magnifies both screens at once (it has
  no zoom for one screen), so the other screen shows a magnified part of
  your desktop while you pick. Moving the mouse while zoomed in moves KDE's
  zoom, and the grid can slide out of view: say "cancel" or press Esc.
- While the grid shows, the pointer is hidden so it doesn't cover a number,
  and it comes back when the grid closes. From the second grid on, thin
  lines mark the parts, their numbers sit small in the corners, and a dot
  marks where the click will land.
- To fine-tune where the click lands, say "left", "right", "up" or "down" to
  move the dot a little, or add a number ("left 3") to move it more. Say a
  number first; before that it tells you so.
- Left Ctrl+Space is a new dictation key, for anyone whose F-keys need Fn
  or who just likes it. Hold Left Ctrl, then Space, talk, and let go of
  either one to stop. As the toggle key, one tap starts and the next stops.
  Pick it in Preferences, General, under Hold Hotkey or Toggle Hotkey. It
  was asked for in Discussion #28.
- Left Ctrl+Space costs you Ctrl+Space in your apps while dictation is on, and Right
  Ctrl+Space too, because a desktop can't tell the two Ctrl keys apart. Code
  completion on that shortcut waits until dictation is off. Preferences says
  so when you pick it, and warns you if IBus, Fcitx 5, GNOME or your keyboard
  options already use Ctrl+Space, or if the keyboard options make Left Ctrl
  something else (Caps Lock, Alt, Compose, a layout switch). On a desktop
  where TuxTalk can't hold keys back from apps (anything but KDE, GNOME with
  the TuxTalk extension, COSMIC and X11) the app gets Ctrl+Space as well.
- If you let go of Space and keep holding Ctrl, Ctrl keeps working: Ctrl+Z
  right after a dictation undoes instead of typing a "z". The dictation is
  typed once you let go of Ctrl.
- Left Ctrl+Space needs a newer hotkey helper than the one 0.21 brought
  (this release has 1.15). With the older one, picking the key asks to
  update it, with one password prompt and no restart. If you already have
  it set as a key with the older helper (from a backup, say), TuxTalk asks
  at start, and System check and the hotkey test say why it does nothing.
- You can open an app by saying its name. Hold your dictation key, say "open
  Firefox", let go. Firefox opens, or comes to the front if it's already
  open, and nothing is typed. "launch" and "start" work too. It's the same
  Labs tickbox, "Apps, windows, keys and the mouse by voice".
- "open new Firefox" or "open another Firefox" starts a second one. "open the
  browser", "open email", "open files", "open the text editor" and "open the
  terminal" open the app your desktop uses for that. "open Firefox Flatpak"
  (or Snap, or AppImage) picks that copy when you have two. "literal open
  Firefox" types the words.
- Only a dictation that is just the command opens something. "I opened
  Firefox yesterday" is typed as usual, and so is a short one that names no
  app. The start of a name or a close spelling counts only when the name is
  said alone, and the start of a name only after "open" or "launch": "open
  thunder" opens Thunderbird, while "Open the file.", "Start work." and
  "Start over." are typed. A short sentence that says an app's whole name
  still opens it ("Open the maps."); "literal" first types it. If two apps
  fit equally well ("open libre"), a note floats over your window naming
  them, the cancel beep sounds and nothing opens.
- Bringing an open app to the front works on KDE, on GNOME with the TuxTalk
  extension and on X11 desktops like Cinnamon and Xfce. On COSMIC, Sway and
  Hyprland the app is started again. In a hands-free or Type at pause
  recording, opening an app ends the recording. An AppImage with no menu
  entry can't be found. The words open, launch and start are English.
- Help, on the Writing page, has the steps.
- The same tickbox does windows, keys and the web. Hold your dictation key,
  say it, let go, and nothing is typed:
  "close Firefox", "close all Firefox", "close window", "switch to Firefox",
  "minimize window", "maximize window" and "restore window"; "new tab", "close
  tab", "next tab", "previous tab", "reopen tab", "go back a page", "go
  forward a page",
  "reload the page", "scroll down" (or "scroll down 5", which scrolls what is
  under the mouse pointer), "page up", "go to the top", "find on page", "save
  the file", "select all", "copy the selection", "paste it" and "press
  escape"; "go to youtube.com", which uses your browser's address bar or opens
  your default browser; and "web search cheap tires", which uses your
  browser's own search engine, always in a new tab, so the page you were
  on stays as it was. In a terminal the keys are the terminal's
  own, and select all, save, find on page, reopen tab, go back a page, go
  forward a page
  and reload the page don't apply there.
  "literal" before any of them types the words. "close Firefox" closes the
  Firefox window you used last, and one word of an open app's name is
  enough ("close Chrome"); a sentence that only sounds like an app's name
  ("Close the file.") is typed.
- Closing a window asks to save unsaved work, like clicking its X. Closing,
  minimizing and switching work on KDE, on GNOME with the TuxTalk extension
  (log out and back in once after updating) and on X11 desktops. On COSMIC,
  Sway and similar, TuxTalk says it can't do that on this desktop.
- The same tickbox runs your desktop. Hold your dictation key,
  say it, let go, and nothing is typed. Windows: "snap left", "snap top
  right", "center window", "move window to desktop two", "move window to the
  other screen", "minimize Firefox", "maximize Firefox", "restore Firefox"
  (for an app that's open: "Restore the files." is typed). Desktops: "show
  desktop" (again brings the windows back), "show all windows", "next
  desktop", "switch to desktop two". Sound: "volume up", "volume down" (add
  a number for more), "mute sound". Music: "pause music", "play music",
  "next track", "previous track", for the player that is playing. Also "lock
  screen", "take a screenshot" and "what can I say", which opens the Voice
  Commands window.
- "Take a screenshot of this window" saves just the window you're working
  in. On KDE, Cinnamon (Linux Mint) and Xfce it's taken straight away; on
  GNOME and Pop!_OS the desktop's own screenshot tool opens, where you
  choose Window and click it. Elsewhere TuxTalk says it can't.
- After "lock screen" TuxTalk checks that the computer says it's locked.
  The ready beep means it is; otherwise a note says the lock isn't
  confirmed, so you know to check the screen before you walk away. On
  Cinnamon (Linux Mint), MATE and Xfce it locks through the desktop's own
  screensaver when that runs, and asks it, since those never tell the
  system they locked.
- One word alone (copy, pause, next) is typed as a word, and "literal"
  before any command types the words.
- Where it works: KDE Plasma 6 has all of it. GNOME has it with the TuxTalk extension
  (log out and back in once after updating). X11 desktops like Cinnamon and
  Xfce have all but "show all windows". On COSMIC, Sway and Hyprland windows
  and desktops can't be done and TuxTalk says so; sound, music, the lock and
  screenshots work. The command words are English.
- Every voice command is now listed in one place, as cards: Help's Commands
  tab, which comes right after Start Here, and the Voice Commands window,
  which has a tab per group (Dictation, Fixing, Editing, Apps and Windows,
  Keys and Web, Sound and System). Each card has a coloured heading, and the
  Labs ones say which tickbox in TuxTalk Labs turns them on. Tab goes from
  card to card, and a screen reader reads each card's commands. Problems is
  the last tab in Help now.
- The rest of Help has the same look: every tab's topics are cards with a
  coloured heading, the features with their own steps (Voice Editing, Type
  at Pause, Transcribe a File) are under a title of their own, and the text
  fills the window's width. Tab goes from card to card there too.
- With "Send each dictation automatically" on, TuxTalk doesn't press Enter
  in a terminal any more. It ran whatever you said as a command, so
  "testing 1, 2, 3" came back "command not found". Say "press enter" at the
  end when you do want it to run.
- Help says what Esc can and can't do. It only stops what hasn't gone in
  yet, so on a fast graphics card a short dictation is usually typed before
  you get to it. Saying "delete last sentence" takes it back.

## [0.21.0] - 2026-11-04

- TuxTalk can be installed from its source code on any distro now. The
  README has the steps, under Installation, From source. It sets up its own
  Python folder in ~/.local/share/TuxTalk/venv with your distro's GTK
  bindings and the library versions we test with, and gives you a tuxtalk
  command and a menu entry with its icon. First run is the same as the
  AppImage: start at login and Fix Typing. We tried it in four VMs.
- TuxTalk doesn't update itself when it's installed that way. Check for
  Updates shows you the one command that installs the new version, and you
  quit TuxTalk first. Uninstall takes out the folder and the tuxtalk link.
  If you put it in a venv somewhere else it tells you how to remove it with
  pip, and doesn't touch it.
- If your distro's package put TuxTalk under /usr, like the tuxtalk package
  on the AUR does, it knows. Check for Updates gives you the AUR helper
  command and tells you to quit TuxTalk first, and Uninstall removes it
  with pacman, along with the packages it pulled in that nothing else uses.
- CUDA is only offered where the speech library installed on your computer
  can use it. Before, a build without CUDA still listed it because the
  NVIDIA libraries were there. If you'd saved CUDA anyway, it shows as the
  processor now, large-v3 runs as medium instead of crawling, and a backup
  with CUDA restores onto another device.
- The update command in Preferences, Updates & Backup, can be selected and
  copied.
- Arch users can install the tuxtalk package from the AUR now. It's built
  on your computer from the release source with Arch's own Python
  packages, and a second package, python-onnx-asr, comes along for
  Parakeet. tuxtalk-appimage is still there and still the quicker install.
  The two can't be installed together, so pacman asks you to pick one.
  After an upgrade, quit TuxTalk and open it again. pacman reminds you.
- If TuxTalk can't read the keyboard when it starts, say the hotkey helper
  is gone or stopped, F8 used to do nothing and say nothing. Now a
  notification tells you and says where to fix it. It stays quiet when
  there's just no keyboard plugged in yet, like a Bluetooth one that
  connects after you log in.
- System check doesn't ask for a restart anymore when the hotkey helper
  from Fix Typing is what's set up, since that one needs none.
- Esc stops more of what's left after you let go. Saying only "press
  enter" won't press it, a voice edit's Delete or Bold won't go in, and
  "clear everything" leaves your text alone.
- When "edit that" ends without changing anything, because you pressed Esc
  or the AI wasn't ready or the window changed, it lets go of the text it
  selected. Before, your next words replaced your dictation. Your
  clipboard comes back the way it was too.
- After Esc on a dictation that stopped on "and", the next one starts with
  a capital again.
- On a Logitech keyboard, with kanata, or on a keyboard the hotkey helper
  can only read, Shift+F8 waits for you to let go of Shift before it
  copies the text, so the copy can't go wrong.
- A Logitech mouse that can only be read isn't called "your keyboard"
  anymore.

## [0.20.0] - 2026-11-02

- TuxTalk now has a voice detector (Silero VAD, 1.3 MB, built in, nothing
  to download). Before, it went by loudness, so a dryer's thump, a fan
  gust or dishes in the kitchen counted as you talking. Hands-free and
  Type at pause both ask the detector now.
- Hands-free next to a dryer or a fan often never stopped by itself,
  since every thump started its wait over. In our tests with 125 people
  reading in seven kinds of noise, the times it never stopped went from
  1,195 to 353, and the ones left are all other people talking in the
  background. Those are voices too, and no detector can tell them from
  yours.
- And the noise after your last word mostly stays out of what the speech
  model hears, so it types "Yeah." or "Thank you." for a cough or a
  clatter after you finish far less often. A click, typing or a clap
  almost never counts as a word now (3 times in 100 at most in our tests).
  A cough or a sneeze still can, about half the time, since they're
  voiced.
- If you talk softly, hands-free could decide after 10 seconds that you'd
  said nothing, while you were still talking. A soft voice is heard like a
  loud one now.
- Type at pause in a noisy room typed nothing until you let go, because
  the noise never looked like a pause. It finds about twice as many of
  your pauses there now (in a dryer, 458 missed of 1,008 went to 119).
- One thing to know: with Type at pause, a very short clipped sound after
  your last pause is left out more often than before, so room noise isn't
  typed as a word. Real short words like "yes" and "no" were all heard in
  our tests. If one of yours goes missing, say so on GitHub.
- Preferences → Advanced → TuxTalk Labs no longer has the Noise filter for
  Type at pause. It only tuned the old loudness check. Old settings and
  backups still load.
- Saying "quote" as a plain word typed a quote mark. "I want to quote him
  on that" came out as I want to " him on that. It's typed as the word now
  when the words around it say so ("to quote", "a quote", "don't quote me"),
  and "he said quote hello quote" still puts hello in quotes. You can also
  open a quotation with "begin quote" and close it with "unquote" or "end
  quote", and "quote unquote" puts the next word in quotes. Said with no
  quotation open, "end quote" stays words ("the end quote was long"). Two
  "quote"s meant as words with nothing around them to tell, like "quote
  and quote again", still pair up.
- On a desktop where Right Ctrl (or Right Alt) is also your Compose key,
  like Pop!_OS out of the box, and you dictate with that key, a few more
  cases no longer eat the first letters typed after it. Holding the key in
  one window and letting go in another, a late answer from the hotkey
  helper, and Shift+Right Alt as Compose are all handled now. And if you
  change the Compose key in your keyboard settings while TuxTalk runs,
  that counts from your next dictation instead of the next restart.
- When the speech engine failed, the error it gave went into TuxTalk's log
  as is, and that text could hold some of what you'd just said. Only the
  kind of error is logged now, there and when a file in Transcribe a File
  or a voice edit fails. The notice on your screen still shows the whole
  thing.
- Pressing Esc right after you let go of the dictation key did nothing,
  so the dictation still went in and an automatic send still went out.
  Esc cancels it now, up until the text starts going in, and that goes
  for a voice edit and a "..., press enter" too.
- With Type at pause, a sentence ending in "Dr." or "etc." could get a
  question mark in place of its period. Those keep their period now. And
  a phrase followed by a key you said ("press tab" where it only types
  spaces, say) is heard with the rest of its sentence again when deciding
  on a question mark.
- The .rpm couldn't be installed on openSUSE at all: it asked for the tray
  library by Fedora's name. It accepts openSUSE's now. And an update or
  uninstall through apt or zypper waits a couple of minutes when the
  desktop's own updater is busy, instead of failing straight away.
- Help and About opened another window every time you clicked them, and
  About asked GitHub for its notes again each time. The open one comes to
  the front now.
- Escape closes Transcribe a File (it still asks first if your text isn't
  saved) and the TuxTalk menu window, like the other windows.
- When the hotkey helper can't read your keyboard, TuxTalk now says so:
  the welcome screen, System check and the hotkey test tell you the
  dictation keys can't work, the helper's log names each device it
  skipped and why, and Report a Problem says how many keyboards it reads
  (issue #26).
- A Logitech keyboard on a Unifying receiver, like the MX Keys, did
  nothing when you pressed F8: the receiver tells Linux the keyboard is a
  mouse too, and the hotkey helper left out anything that looked like a
  mouse (issue #26). It reads those now (helper 1.13), and TuxTalk asks
  you to update the helper on a computer with a Logitech keyboard or
  mouse. Logitech mice look the same, so they're read as well, but their
  movement never reaches the helper. Without the helper (the older "input" group setup), F8 on such
  a keyboard may still reach the window you're in.
- The hotkey helper (now 1.13) uses a keyboard it's only allowed to read
  instead of skipping it, so the dictation keys work there. On such a
  keyboard it can't hide the held key from the window you're typing in,
  so it may repeat there.
- TuxTalk no longer asks at every start to update a hotkey helper that
  already works. It asks, at first run or at start, only where the update
  matters, like a keyboard the old helper can't read; otherwise System
  check offers it.
- The hotkey test could say F8 and F9 were "Working" when only the test
  window itself saw them, while the hotkey helper that dictation listens
  to never did, and then F8 did nothing. A key now counts as working only
  once the helper (or TuxTalk's own reader) has heard it; otherwise it says
  "Seen, not active yet".
- Report a Problem now includes the hotkey helper's own log. When F8 does
  nothing, the reason is written there, not in TuxTalk's log, and the
  report left it out. It's the last 40 lines since the computer started,
  with your computer's name taken out, and like everything else in the
  report you see it all before anything is sent. The helper never logs a
  key you type.
- Report a Problem took your user name out of the report but not your real
  name, so "Ron's AirPods" stayed in it for the user ronb1964. Your real
  name comes out too now.
- If you installed TuxTalk from the .deb or .rpm, an update sat in your
  own folder for a moment before the password prompt installed it, and a
  program already running as you could have swapped it for something else
  in that moment. Now the update is copied somewhere only root can write
  to and checked again there before it's installed. The password prompt
  says it's running bash now, the same as when you set up the hotkey
  helper.
- Dictating on the graphics card through Vulkan is safer. TuxTalk's
  graphics engine only answers requests that carry a key TuxTalk makes
  new every time it starts, so other users' programs and web pages can't
  use it, and it no longer loads a model file some other program names.
  If you already use Vulkan you keep dictating on the graphics card while
  the 22 MB update downloads by itself, unless you turned off checking
  for updates at start.
- The CUDA download got whatever NVIDIA had last put on PyPI, so a new
  version reached you the day it came out, untried. It's pinned now to the
  version TuxTalk has been downloading and tested with, checked by its
  SHA256.

## [0.19.0] - 2026-10-31

- On GNOME, an update to TuxTalk that came with a new extension only told
  you about TuxTalk. Now you're also told the extension has an update, to
  install from Preferences → Updates & Backup once TuxTalk is updated. That
  goes for the check when TuxTalk starts and for Check for Updates in the
  extension's menu.
- An app behind the one you're dictating into could stop every dictation
  with "TuxTalk doesn't type into password fields", when it still said a
  login box of its own had the focus. Now that doesn't count once the app
  you're in answers that its own box isn't one. An app that doesn't answer
  (some only do with accessibility switched on) still lets the other app's
  login box count, the safe way round, and the desktop's own password
  prompts always count.
- With "Send each dictation automatically" on, the Flatpaks of LibreOffice,
  OnlyOffice and AbiWord, and LibreOffice Draw, got a new line after every
  dictation, as if they were a chat. They're left alone now, like the other
  word processors and KWrite already were.
- On a computer where TuxTalk couldn't type at all (no access to its
  virtual keyboard, and no wtype), a dictation was put on the clipboard in
  place of what you'd copied, without the mark that keeps it out of
  clipboard managers. It's left alone now; the dictation is in Recent
  Dictations, as the notice says.
- With "Restore clipboard" on, on Wayland, a password copied from your
  password manager at the very moment TuxTalk read the clipboard could be
  put back without its "secret" mark, and Klipper would then save it in its
  history. What TuxTalk puts back always carries that mark now. Anything
  else you'd copied is in your clipboard history already, from when you
  copied it.
- When typing stopped after the first lines of a dictation were already in
  (a line break or a later line that couldn't go in), TuxTalk said
  "Couldn't type the dictation", and pasting it from Recent Dictations as
  that notice told you put those lines in twice. It says "Only part of the
  dictation was typed" now.
- If you tabbed into a password box while a dictation of several lines was
  going in, the line break before the next line still went into it, and in
  a login form that can press its button. TuxTalk now checks for a password
  box right before every line, line break and paste key, also after it has
  got the clipboard ready, and stops there.
- With Type at pause, a question you paused in the middle of ended with a
  period: "don't you think it would be smart", a pause, then "to pick more
  than one" was typed with a full stop, since each part was heard on its
  own. Now a sentence that runs over a pause is heard whole once more, just
  to decide whether it ends with a question mark. That costs a moment
  whenever such a sentence ends, about a fifth of a second on a graphics
  card. This works with Parakeet, the speech model TuxTalk sets up for you.
- With Type at pause and AI self-corrections on, "meet at three" ... "no
  wait, four" backspaces the first phrase to type the fixed one. If you
  clicked into another window just as those backspaces went out, they
  deleted text there. They go only into the window the phrase is in now;
  otherwise nothing is deleted and the correction is typed as you said it.
- With nothing selected, "select the line" said with Shift+F8 pressed its
  keys into whatever window had the focus once it was understood, so a
  click into another window meanwhile selected text there. Those keys go
  only into the window you said it in now, and if another one has the focus
  by then, nothing is pressed and TuxTalk says the window changed.
- With some microphones, hands-free never stopped by itself with a clothes
  dryer running nearby. Those microphones send the sound in very small
  pieces, and TuxTalk judged each piece on its own. With others, which send
  bigger pieces, it stopped in the middle of a sentence more often. It now
  listens the same way whatever the microphone sends. The flip side: with
  the microphones that send small pieces, in a loud room hands-free can now
  stop during a long pause, as it always has with other microphones.
- With Type at pause, a short word said after a pause, like "yes", was
  lost if you stayed quiet for a moment before letting go of the key (or
  before hands-free stopped). TuxTalk took it for a cough and threw it away.
  It's typed now, though in a noisy room it can still be missed now and
  then. The last word after a pause could also be lost when you let go of
  the key just as you said it. The flip side: a cough or a creaking chair
  after the last pause now reaches the speech engine too, and once in a
  while it types a "Yeah." for it.
- When the sound system stopped answering and a microphone stream couldn't
  be closed, the sound it kept sending also went into your next dictation,
  which could garble its start. Each dictation only takes its own
  microphone's sound now.
- Hands-free stopping one dictation could also stop the next one, if you
  started it right away, and what you said in it was lost.
- With Type at pause, pressing Esc while the AI was still fixing a "no wait"
  in a phrase didn't stop that phrase: it was typed anyway. Now nothing more
  is typed once you press Esc, except a correction that has already taken
  back the phrase before it: that one still goes in, so the phrase isn't
  just gone with nothing in its place.
- With Type at pause, a word you started just as a pause ran out could lose
  its first sound, and with some microphones the whole word. TuxTalk cut the
  pause off in big pieces and the start of the word went with it. The word
  now goes whole into the next phrase.
- With Type at pause in hands-free and a soft voice (or a quiet microphone),
  hands-free could decide after 10 seconds that nothing was said, while you
  were still talking. It threw away the phrase being typed and everything
  since the last pause, and said "Nothing heard". Now it stops and types what
  you said. Hands-free on its own still stops after 10 seconds with a voice
  that soft.
- With Type at pause, Esc pressed while TuxTalk listened to two phrases
  together could still type the period between them, run a command like
  "delete last sentence" said after the pause, or press Enter and send the
  message. Now nothing more happens once you press Esc.
- A "no wait" held back at the end of a Type at pause dictation was typed
  into whatever window you had clicked into. It only goes where the phrase
  before it went now.
- Your Stats counted the words twice when a "no wait" fixed the phrase
  before a pause.
- With "Turn other sounds down", a second browser tab could stay quiet after
  a dictation, and a sound TuxTalk turned down right after it started could
  stay quiet if TuxTalk then stopped.
- "Edit that" said right after a Type at pause dictation changes all of it
  since its last Enter or Tab, the same text "fix that word" works on,
  instead of only its last phrase. If you tapped to hold an automatic send,
  it still changes only the last phrase. If you've typed or moved the cursor
  since, it leaves the text alone and says so.
- The CUDA download for NVIDIA cards is 580 MB now instead of 1.4 GB. It
  included NVIDIA's cuDNN, which the speech engine hasn't needed since 0.16,
  and dictation on CUDA types exactly the same without it. If you downloaded
  CUDA before, TuxTalk deletes that unused part when it starts, which gives
  you back nearly 1 GB.
- On desktops that still run PulseAudio rather than PipeWire (Mint 21,
  Ubuntu 22.04), System Default records from the microphone PulseAudio is set
  to. Before, with a USB headset plugged in, TuxTalk took the headset even
  when you'd picked the built-in mic, and recorded silence or the wrong room.
- Downloading CUDA again over a copy that already works can't break it any
  more. The new files are unpacked to one side and only swapped in once
  every one of them is there, so running out of disk space partway, or
  TuxTalk being closed in the middle, leaves the CUDA you had.
- With the key remapper kanata running, F8 and F9 did nothing, and the
  hotkey test didn't see them either. kanata takes your keyboards for itself
  and passes every key on through a virtual keyboard of its own, which is a
  mouse as well, and TuxTalk skipped it as a mouse. It listens to it now.
  TuxTalk never holds that keyboard back from your apps, since your mouse
  and the text TuxTalk types come through it too, so on some desktops a
  terminal may show a stray character for F8 while kanata runs.
  Thanks to Viktor for tracking it down (issue #23).
- You can pick Right Ctrl, Right Alt or Scroll Lock as a dictation key now,
  in Preferences, General, next to F1 to F12. On a lot of laptops and small
  keyboards the F-keys only work with Fn held, and these three never need it.
  Thanks to Tony for asking, on the Mint forum and in Discussion #18.
- Pick Right Ctrl or Right Alt and it's TuxTalk's key, so it doesn't work as
  Ctrl or Alt any more. Where your keyboard layout uses Right Alt as AltGr
  (German, French and most of Europe) the list says which characters you'd
  lose, like @ and €. TuxTalk hides the key from your apps the moment it goes
  down, so nothing it types while you hold it turns into a Ctrl shortcut.
- Pop!_OS makes Right Ctrl the Compose key, and so can your own keyboard
  settings (Right Alt too). There the list says "your Compose key", and
  when you dictate with it TuxTalk ends the compose its press begins, so the
  start of a dictation isn't swallowed. Through a key remapper like kanata
  it can't, so with one, pick a key that isn't Compose.
- TuxTalk reads your desktop's keyboard options now, not just the layout.
  If you've set Right Alt to be AltGr on a US keyboard, or Compose or plain
  Alt on a German one, the Right Alt choice in the hotkey list says so
  correctly, and characters like @ on a German keyboard with Right Alt as
  Compose are typed right instead of coming out as a Compose sequence.
- Pause isn't on the list. Most keyboards send it as let go the moment it's
  pressed, so you can't hold it.
- The hotkey helper is version 1.11, because it has to report Right Ctrl and
  Right Alt on their own now and hear keys through a key remapper (1.11 also
  tidies its code after a review, limits how much another program can make
  it read, and keeps a keyboard apart from the others once a rule lets
  programs press its keys, all of which you won't notice).
  TuxTalk asks about the update by itself a few seconds after it starts, and
  keeps asking each start until it's done. It takes your password once and no
  restart. Until then Right Ctrl and Right
  Alt do nothing, and if you pick one in Preferences it says so and offers
  the update right there.
- Letting go of Alt+F8 (which resizes a window on KDE and GNOME) stopped a
  dictation you'd started with F9. It keeps going now.
- If the hotkey helper had stopped when TuxTalk started, the dictation key
  did nothing, and it still did nothing after System check's Update brought
  the helper back, though it said no restart was needed. The keys come back
  by themselves within a second now.
- Without the hotkey helper, letting go of the dictation key at the very
  moment the recording started could leave TuxTalk recording, with your
  keyboard held, until you pressed the key again. It stops when you let go.
- With Right Ctrl or Right Alt as the dictation key, letting go of it while
  Paste Last Dictation waited for its keys left the recording running.
- Without the hotkey helper, the first-run hotkey test wrote a line to
  TuxTalk's log for every key you typed anywhere while it was open. It only
  notes the dictation keys now.
- Where TuxTalk sets up its hotkey helper, the hotkey test and the "can't
  type" notice no longer tell you to restart the computer after Fix Typing:
  the helper doesn't need one. The hotkey test's tip no longer mentions
  switching between push-to-talk and toggle, since both keys always work.
- With "Send each dictation automatically" on, a dictation that ends on "and"
  or "the" isn't sent, because you probably let go of the key mid-sentence.
  It used to hold back in silence, so it looked like sending had stopped
  working. Now it says so over the window: Not sent: it ended on “and”.
  Press Enter when you're ready. And "with" and "of" are off that list: "something
  to play around with" is a whole sentence, and it gets sent.
- "Fix that word" fixes the word in your text only if the cursor is still
  where the dictation ended. If you'd clicked somewhere else or used the
  arrow keys first, it used to replace whatever words were at that spot.
  Now it saves the fix to Your Words and leaves your text alone. In a
  terminal it never changes the text, since it can't select words there.
- Quitting TuxTalk, Restart Service, an update or an uninstall now lets a
  dictation that's still being transcribed or typed finish first. It used
  to throw it away. A recording that's still going gets stopped and typed,
  same as letting go of the key. It gets up to 20 seconds, and if it takes
  longer than that it's lost and a notification tells you. Music that was
  paused for it plays again and other sounds come back up, unless a player
  or the sound server doesn't answer in time. If TuxTalk gets cut off before
  it can turn the other sounds back up, it tries again the next time it
  starts.
- Quit takes the icon away right away and TuxTalk finishes up in the
  background. Open it again in that time and it starts once the old one is
  done, instead of telling you it's already running.
- After an update the new version started about 10 seconds after you
  clicked Restart, whether the old one had quit or not. If the old one was
  still typing out a long dictation, you ended up with nothing running. The
  new one waits for the old one now.
- With no tray running, turning dictation off from the GNOME extension
  didn't stop it. It does now.
- If you turned Start at login off while first-run setup was still copying
  the AppImage, and the copy failed, TuxTalk turned it back on. Now it
  stays off.
- On a desktop started without a login manager, two copies of TuxTalk
  could run at once and type everything twice. Now they share a lock in
  /tmp, so only one runs, unless /tmp itself can't be used.
- Uninstalling with Preferences open asks about changes you haven't applied
  yet, the same as closing the window does. They used to just disappear.
- If the first-run copy into ~/AppImages failed and the AppImage you ran
  had a space in its name, like "TuxTalk (1).AppImage", the menu entry
  didn't open anything. It does now.
- The links in About's "What's New in This Version", and in the Update
  Available window, work now. They showed as their raw text ("[vote on the
  AUR page](https://...)") and couldn't be clicked. Click one, or move to it
  with the arrow keys and press Enter, and it opens in your browser.
- Saying "tab" in a sentence ("every tab shows", "the tabs in Claude
  Desktop") typed a tab character instead of the word, almost every time.
  Now only "press tab" makes a tab, and "tab" on its own is just the word.
  Between form fields, say "name press tab address". "literal press tab"
  types the words.
- At the end of a dictation "press tab" presses the real Tab key now, so you
  can fill in a form one box at a time. "John, press tab" puts John in the
  box with no period and goes to the next one. Before, it typed nothing at
  all there, and a tab character pasted into a web form wouldn't have moved
  you anyway. "Send each dictation automatically" doesn't send a box you
  left with "press tab".
- With "Send each dictation automatically" and Type at pause, a recording
  that ended in a pause after you'd clicked into another window could press
  Enter in that window. The Enter only goes where the text went now. On KDE
  and GNOME that tells two windows of one app apart too, so two maximized
  browser windows aren't mixed up, and moving a window while a send counts
  down doesn't stop it any more. On GNOME that needs the new extension
  (version 30): install it from Preferences → Updates & Backup, then log out
  and back in. Until then TuxTalk knows only which app has the focus there,
  as on COSMIC, and doesn't send automatically.
- Sending automatically now checks where the Enter would go one last time,
  right before it goes, whatever it waited for first. Click into another
  window while a long dictation is still going in and the text stays where it
  is, but nothing gets sent. If TuxTalk was typing something else during
  that last check, it doesn't send either, and it tells you. A tap of your
  hotkey holds a "Right away" send now too; before, it often came too late.
  On KDE or GNOME under X11, a busy tray could make TuxTalk think you'd
  switched windows when you hadn't. That's fixed.
- "See you at noon, press enter" goes by the same rule. If you click
  somewhere else while the words go in, or right after, the Enter isn't
  pressed and you're told why. "Press tab" too. Saying only "press enter"
  still presses it wherever you are, so you can still log in after typing a
  password yourself. With Type at pause, once phrases of the same recording
  went into one window, "press enter" said on its own in another window is
  pressed only in a password field: anywhere else it would send whatever is
  in that box. That holds after "edit that" too, which used to forget where
  the message was.
- "Edit that" that couldn't change your text (the AI had no answer, or the
  text couldn't be selected) left the message to be sent automatically as it
  was, the part you wanted changed included. Now it waits for you to press
  Enter.
- An automatic Enter never goes into a TuxTalk window now, and neither does
  "press enter" said after words that went somewhere else. If Preferences or
  the Parakeet offer came up during the countdown, the Enter could press its
  OK button while your message sat there unsent. Dictating into TuxTalk's
  own boxes still works: "ClaudeClaw, press tab" in Add Word moves on.
- Where TuxTalk can't tell which window has the focus, "Send each dictation
  automatically" types your words and doesn't send them. You get "Not sent:
  TuxTalk can't tell which window has the focus. Press Enter when you're
  ready." over the window each time, and as a notification once. That's
  COSMIC, GNOME without TuxTalk's extension or with the old one (install
  version 30 from Preferences → Updates & Backup, then log out and back in),
  and Plasma 5.27 on Wayland. A message sent into the wrong chat can't be
  taken back. Saying "..., press enter" still presses it there, because you
  asked for it and you're looking at the window. The space after your words
  still goes in; before, the next dictation stuck to the last word
  ("noon.How"). A tray too busy to answer for a moment no longer calls off a
  countdown; the last check before the Enter decides.
- When a send doesn't go, you get a notification as well as the note over
  the window, so a screen reader tells you. Holding a send with a tap of
  your hotkey says so in a notification too, and so does a hotkey press that
  held one when the microphone then couldn't open. And if a phrase in Type at
  pause only got partly typed, that message isn't sent, not at the end and
  not with "press enter", even when the phrases after it go in whole.
- In Claude Desktop a tab said in the middle of a dictation is four spaces
  with Keystroke Typing too. It pressed the real Tab, which jumps to the Send
  button. Saying only "press tab" in a password box there presses the real
  Tab.
- On some computers the beeps got cut short, and when you double-tap F9 for
  hands-free you often heard neither the start beep nor the short one after
  it (#21). TuxTalk closed each beep while the end of it was still waiting in
  the sound system, so the slower the sound output, the more of the beep was
  lost. Now each beep plays to the end, also on a slow output (tested on
  PipeWire, and through PulseAudio's plugin to PipeWire), and the beeps play
  on their own, so a sound system that stops answering can't hold up the
  typing, or your hotkeys for more than a second. The double-tap is timed
  from when you hear the end of the start beep. The microphone test in
  Preferences, Audio, plays your recording back to the end too, and Replay
  waits until it's done.
- If your microphone picks up the start beep and it got there late, on a
  slow sound output or behind another sound, a double-tap with nothing said
  could take the beep for a word, and hands-free transcribed it instead of
  dropping the recording. TuxTalk now tells the beep from a word by its
  pitch, wherever in the recording it lands, even when it's loud enough to
  distort the microphone. A word you say before the second tap still counts,
  said softly too. With the beeps turned off nothing is filtered. In a room
  as loud as talking, say a fan right next to the microphone, the room
  itself still counts as a word, beeps on or off. The beeps
  fade in and out over a few thousandths of a second now, so they don't
  click.
- On a desktop where TuxTalk can't make its own keyboard and types with
  wtype instead, your dictation was on wtype's command line for a moment,
  where anyone else logged in to the computer could read it. It goes to
  wtype privately now, and every letter arrives on a system set to a plain
  C locale too. The key that keeps other people's programs off the AI
  self-corrections engine was on its command line too, and is now hidden
  the same way.
- Hands-free often stops by itself now with a very steady machine running,
  like a clothes dryer or a gusty fan. Before, each thump or gust counted as
  you talking and started the wait over, so it never stopped. Steady noise is learned as the room once it
  has gone on for about three seconds after you stop talking, and its
  thumps and gusts then just pause the wait. So it stops, a second or two
  later than your setting. In a quiet room nothing changes, and neither does
  it in a real kitchen, café or street, which aren't that steady: there,
  with the noise close to your voice, tap the key when you're done.
- With a loud dryer and pauses almost as long as your setting, it can stop
  at the soft start of your next sentence, the way a loud fan already
  could. A longer setting, or the mic closer, helps.
- Now and then, in a steady fan's noise close to your voice with a 4 second
  wait, hands-free that used to stop by itself waits for your tap instead.
- The microphone test in Preferences, Audio, tells you when your room is
  noisy for your voice, under the level grade: a headset, or the mic closer
  to your mouth, will help. It measures how far your voice stands above the
  room's usual noise in the recording you just made, so a kitchen, a cafe or
  traffic counts as noisy even when it goes quiet now and then. Say a
  sentence or more: from a single quick word it can't tell.
- Preferences opens again when a number in the settings file was edited by
  hand into something that isn't one, or into nan or inf. It shows that
  setting's default, which is what TuxTalk uses for it.
- Updating from Preferences saves your snippets first too, and doesn't start
  if your unsaved changes couldn't be saved (a full disk, say). Before, the
  update's restart lost them.
- Help looks like Preferences now: the same dark window, the same title,
  and its sections as the same outlined tabs along the top. Before, the two
  windows looked like they came from different apps. Left and Right move
  between the tabs, and Tab takes you into the text, where Page Up and Page
  Down scroll it. On a small screen the tabs scroll instead of running off
  the edge, and the feedback link at the bottom is readable now (it was dark
  blue on dark grey).
- Help has a new Tips section with the practical stuff in one place:
  getting good results (the mic close or a headset matters most, and noise
  filters on the microphone make dictation worse), names and unusual words,
  keys that are easier on the hands, and everyday shortcuts like "press
  enter" and typing your last dictation again. It names your own keys.
- Help's Problems tab opens with a "Report a Problem…" button. It puts together
  what I'd ask for anyway: your TuxTalk version, distro, desktop, keyboard
  layout, graphics card, the settings that matter and the end of the log,
  with your username taken out and no dictated words, not even ones from a
  time you had TuxTalk log them. You see all of it first, then copy it,
  save it to a file only you can read, or open a GitHub issue with it
  filled in. Nothing is sent anywhere unless you do that yourself.
- Preferences' tabs each have a faint outline now. On Breeze dark the tabs
  you weren't on were just words in a row, and it was hard to see they were
  tabs at all.
- With Type at pause and "Send each dictation automatically" both on, a
  recording that ended in a pause right after "and" ("meet me at noon and")
  got a period and was sent, half finished. Now it's held back with no
  period, same as without Type at pause, and what you say next carries on
  in lowercase.
- When a send was called off because you clicked into another window, the
  space after your words could end up in front of the next dictation in
  that other window. That space only goes back into the window it belongs
  to now.
- TuxTalk won't type into a password field, but it asks the accessibility
  bus to find one and only waits a quarter of a second. If a few apps on
  that bus had stopped answering, the time ran out and the dictation was
  typed anyway, even when the password field was in the first app it
  asked. Now it checks each app the moment it finds it.
- Voice editing by voice (TuxTalk Labs): saying "edit that", pausing, then
  clicking into another app before you said what to change selected text in
  that other app and rewrote it. Ctrl+Z got it back, but it shouldn't have
  happened. Now nothing is changed and it says you switched windows.
- Undo ("delete that", "delete last word"), select and move by voice, "edit
  that" and "fix that word" only work on what you just dictated, in the
  window you dictated it into. But they only checked it was the same app,
  so with two KWrite documents or two browser windows, undo in the other
  one deleted its text. On KDE and GNOME, and wherever else the desktop
  says which window it is, they tell the two windows apart now.
- In a terminal, if pasting a dictation with line breaks failed, TuxTalk
  typed it instead, with spaces for the line breaks. Undo still counted the
  dictation as it was said, so it could be a few characters longer than what
  was on screen, and "undo that" deleted some of your own typing too. It
  counts what was typed now.
- With Type at pause, pressing Esc stops the recording, but a phrase that
  had already been cut at a pause still got typed if it was waiting its
  turn or being transcribed. Esc drops those now. Phrases already typed
  stay where they are.
- Power Saving lets go of the speech model after a while without
  dictation, and loads it again when you next press the key. It loaded the
  model named in your settings, which isn't always the one that was running:
  if your model wouldn't load at startup and TuxTalk used another one, it
  tried the broken one again after every rest. Now it loads the one that
  was running. And if it fails, you get one notice for that dictation, not
  two.
- Transcribe a File stopped at the first damaged spot in a recording and
  still said Done, so the rest of the file was just missing from the
  transcript. Now it skips the bit that won't play and carries on.
- Downloads from Preferences and the first-run window (speech models, the
  graphics card engine's models, the AI model) gave up on the first network
  hiccup, so one timeout partway through a 3 GB download meant starting
  over. Each file is tried three times now, like the downloads at startup.
- If a model's files on disk were damaged, TuxTalk said it would download it
  again, then found the same files already there and fetched nothing, so it
  failed the same way. It really downloads them again now.
- Installed from the .deb or .rpm, Preferences' Download & Install
  restarted TuxTalk after the update without saving what you'd changed in
  Preferences, so those settings and any new snippets were lost. It saves
  them first now, as the AppImage update always did.
- In KWrite and Kate, Shift+Enter is "smart new line", which copies the
  symbols at the start of the line above: "$45", new line, "$25" came out
  as "$$25". Pasting already got around it, but with Keystroke Typing (or
  when a paste failed and TuxTalk typed instead) it still happened. Typed
  line breaks there are a pasted newline now, so they go through the
  clipboard, even with Keystroke Typing, and what you'd copied comes back
  afterwards.
- With "Turn everything down" picked for other sounds, if putting an app's
  volume back failed even once when you finished dictating, TuxTalk forgot
  about it, and the app stayed at half volume (your desktop remembers each
  app's volume, so it stayed that way). It keeps trying now, the next time
  it looks and the next time TuxTalk starts.
- On Budgie and GNOME Flashback, TuxTalk thought it was on GNOME, because
  those desktops say so too. It offered the GNOME Shell extension, which
  can't run there, and on X11 it left F8 and F9 to an extension that
  wasn't there, so they typed junk like "^[[19~" into terminals. It tells
  them apart now.
- First-run setup copies the AppImage into ~/AppImages. If that copy
  failed (a full disk, say), TuxTalk in your app menu still pointed at the
  copy that never arrived and opened nothing. It points at the AppImage
  you ran instead now, as starting at login already did.
- Transcribe a File on Parakeet now leans toward Your Words while it
  listens, as dictation does. Before, it only fixed their spelling
  afterwards, so names came out wrong more often in a file than when you
  dictated them.
- Select and move by voice (TuxTalk Labs): after "..., press enter", a
  move like "select the last word" could count on where the cursor was in
  an older dictation and select the wrong text. Once Enter or Tab is
  pressed it knows there's nothing fresh to work on and says so.
- Preferences, System check: if you cancelled the password prompt for
  "Switch to Hotkey Helper" (or "Update Hotkey Helper"), the button came
  back as "Fix Typing Permissions", and clicking it ran the older fix,
  which leaves you in the input group. The button comes back as it was now.
- Saying "soft break" (or "soft line") is meant to type three spaces, as
  Help and Voice Commands say, but it typed one. It types three now.
- The recording indicator's "Animation response" slider did nothing for
  the orb, which is the style you get unless you pick another, or for the
  bars. It works for every style now. And when you changed the indicator's
  size, the orb kept its old size inside the resized window until TuxTalk
  restarted.
- Installing an AppImage update from the tray froze the "Installing
  Update..." window and the tray menu while the new version was copied
  into place. The copy runs in the background now.
- If Parakeet's helper on the graphics card froze halfway through an answer,
  dictation hung until you restarted TuxTalk. Now it gives up after about two
  minutes, and Parakeet runs on the processor until TuxTalk restarts.
- "He said quote hello quote" came out as He said " hello ". with spaces
  inside the quotes. It's He said “hello.” now. And "open quote ... close
  quote" uses smart quotes like everything else and gets a capital when it
  starts a sentence.
- If your home folder has a space in its name, TuxTalk never started at
  login, and the shortcut command in Help didn't work either. Both are fixed,
  and a login entry that's already broken gets fixed the next time the
  AppImage starts.
- In a terminal or a code editor, spoken quotes are always straight quotes
  now, so "git commit -m open quote fix the bug close quote" works.
- With "Restore clipboard" on, something you copied between two quick
  dictations got replaced by what you'd copied before them. It's kept now.
- On X11 desktops (Mint's Cinnamon, Xfce, MATE), "Put back what I'd copied
  after pasting a dictation" works too now. TuxTalk only pastes there for
  what your keyboard layout can't type, like an emoji, and the dictation
  used to stay on the clipboard instead of what you'd copied. TuxTalk holds
  on to what it put back, so when it quits or restarts, copied text goes to
  your clipboard manager if you have one, but a copied password, picture or
  files are gone from the clipboard.
- "Unindent" took every bit of indentation off. It takes off one level now,
  the same step "indent this" adds.
- A graphics engine download that failed to unpack left its 22 MB file
  behind. It cleans up after itself now, and two downloads of it at once
  don't trip over each other.
- Help, Problems has a new part for letters that come out wrong. Mostly
  that's Caps Lock being on, which TuxTalk can't see.
- The first item in the tray menu says what clicking it does now: "Turn
  Dictation Off" (with the checkmark, since it's on) or "Turn Dictation On".
  It used to read "Dictation on/off" with only the checkmark to tell you,
  which a screen reader couldn't say.
- On GNOME, the TuxTalk button in the top bar tells a screen reader whether
  dictation is on now: "TuxTalk, dictation on", "dictation off" or
  "recording". Before, it only ever said "TuxTalk", so you had to open the
  menu to find out.
- Without the hotkey helper, the hotkey test on the welcome screen now
  notices a keyboard you plug in while it's open, within a few seconds,
  even if no keyboard was there when it opened. It only read the keyboards
  that were there at the start, so on a new one a key your desktop keeps
  for itself could look like it didn't work. And if you unplug the keyboard
  it reads, it stops calling a key Working when only the window saw it.
- Picking large-v3 on an NVIDIA card and downloading CUDA with it now
  switches dictation over as soon as the downloads are done, the same as
  picking CUDA under Device always did. Before, it waited for you to click
  Apply or OK first.
- When the Parakeet, graphics engine or AI engine download fails, the
  download window says why now, like no internet connection or a download
  that got cut short, instead of just "Download failed".
- A Whisper model download that was cut off partway isn't refused for disk
  space any more when the rest of it fits.
- If the speech model has to be downloaded when TuxTalk starts, that window
  says "Loading model..." again once the files are in. It used to keep
  showing the last file's name for the seconds the model took to load.
- Help and the Voice Commands window list the same "literal" words now.
  Each had its own list, and they didn't quite agree.
- With "Send each dictation automatically" on, if you pressed your hold key
  to add more and the microphone wouldn't open, the message stayed unsent
  and the space after it was left for your next dictation, so a message you
  then sent yourself could start the next one with a space. Now TuxTalk says
  "Not sent" and puts the space in once you let go of the key. It says so
  too when the last dictation finished typing during your next recording
  and that one then added nothing (you pressed Esc, only tapped the key, or
  said nothing hands-free). Before, nothing told you the message wasn't sent.
- If you read TuxTalk's state over D-Bus in a script of your own: the
  IsRecording, IsServiceRunning, GetCurrentModel and GetDeviceType calls are
  gone. Nothing in TuxTalk used them any more. GetStatus still gives you all
  four, as recording, service_running, model and device. SetModel is gone
  too: change the model in Preferences, or in config.toml followed by
  RestartService.
- If you start your desktop with startx, TuxTalk now types for the keyboard
  layout you have switched on. It didn't recognise that kind of X11 session
  before, so it fell back to the system's default layout.
- If your snippets file was broken by a hand edit, the Words tab showed no
  snippets and didn't say why, and a snippet you added there was thrown
  away without a word when you clicked OK. The tab now says the file can't
  be read and where it is, and OK tells you the snippet wasn't saved and
  stays open, so you don't lose it. Your other settings still save.
- If your settings file was ever left empty, Preferences opened with
  everything at its default, and Apply saved those defaults over the backup
  of your real settings. It now opens with the settings from the backup.
  A dictation key Preferences doesn't list (one you typed into the file
  yourself) is kept instead of being switched back to F8.
- A setting that needs dictation to restart, saved together with a model
  whose download you then cancelled, never took effect, and the next Apply
  said "Your changes are already in effect". The same happened after
  Uninstall's Apply when you then cancelled the uninstall, or when an
  update's download failed. Apply now restarts dictation for them, and if
  you cancel a model's download then, Preferences goes back to the model
  dictation is still using.
- If turning "Launch TuxTalk at login" on or off didn't work (a read-only
  autostart folder, or the Flatpak's request turned down), Preferences said
  everything was applied. It now says start at login wasn't changed, and
  each Apply tries again until it works. OK keeps the window open then,
  so you can.
- With the keyboard alone, the arrow keys on a dropdown in Preferences
  picked the next entry straight away, and some entries start a setup the
  moment they're picked: Up from Parakeet opened large-v3's CUDA setup, and
  the models and devices past it couldn't be reached. The arrow keys now
  open the list, where you move with them and pick with Enter.
- The hold key and the toggle key can't be set to the same key any more.
  Only one of the two could ever work.
- A microphone you picked that isn't plugged in now shows in the list as
  "(not plugged in)" instead of System Default, so you can switch to System
  Default.
- A speed check you stopped, or one that failed, no longer counts as the
  graphics chip losing, so Preferences still recommends your graphics card.
- Screen readers now name the hands-free seconds and Power Saving minutes,
  the boxes in the Snippet and Your Word windows, and hear the line beside
  each "Show ..." button. They no longer read the light bulb beside a
  setting's name aloud ("Model light bulb").

- A .deb or .rpm TuxTalk opened from a program that is itself an AppImage
  (an editor or a terminal) took that program for TuxTalk. First run copied
  it into ~/AppImages, and from then on it started at every login instead
  of TuxTalk. On the AUR, first run also made a copy of TuxTalk in
  ~/AppImages that pacman never updated and that stayed after the package
  was removed. Now first run copies only a TuxTalk AppImage you downloaded
  yourself, and the AUR package starts at login through its own tuxtalk
  command.
- Uninstalling deleted any file of yours you'd put in TuxTalk's data
  folder, and with "Also delete my settings" ticked, in its settings folder
  or an old TalkType folder the 0.15 rename left in place. Only what
  TuxTalk wrote there goes now (a download folder of its own, like cuda,
  still goes whole), and a folder with something of yours still in it
  stays. The downloads in such an old TalkType folder go too now, and so
  does the single transcript older versions kept.
- An update, or the GNOME extension, from a release that was published
  without its checksums file is refused now, with a message saying so. It
  used to go in unchecked, and a .deb or .rpm update installs as root.
- When the daily update check ran before the Wi-Fi was up, it still counted
  as the day's check, so you might never hear about an update. It tries
  again an hour later now, up to three times.
- A failed update download says why ("HTTP 404 Not Found", a lost
  connection) instead of only "Download failed or file was corrupted", and
  the bar no longer jumps back from 100 % to 50 % when the install starts.
- Going back to an earlier copy of your settings now takes away snippets
  and Your Words added since, so it really puts things back the way they
  were. Loading a backup saved on a computer with no Your Words or snippets
  removes the ones on this computer, and TuxTalk says so before you say OK
  and again after, from Load Backup and from Earlier settings alike.
  Earlier settings can bring them back. A restore cut off part-way, by a
  crash or a power cut, is undone when TuxTalk next starts, instead of
  leaving half the old settings and half the new.
- A GNOME extension update cut off part-way left GNOME with no TuxTalk menu
  until you installed the extension again. TuxTalk puts it back when it
  starts. The Vulkan and AI engines keep the old engine now until the new
  one is in place, so a failed update can't leave you with none.
- Launch at login and the menu entry are written whole now, so a full disk
  can't leave an empty one that starts nothing.
- With a screen reader, each download's Cancel button and progress bar are
  named after the download, so two downloads in one window can be told
  apart, and the update window's command box has a name too.
- Transcribe a File: choosing a file again and pressing Stop partway used
  to replace the whole transcript kept from before under Earlier
  Transcripts with the short part. The longer one stays there now.
- Copy All in Transcribe a File keeps the text on the clipboard after you
  close the window, also on desktops with no clipboard manager (Sway,
  Hyprland). It could come back empty there.
- Dropping a web link on Transcribe a File says only a file on this computer
  can be transcribed. Before, nothing happened.
- The Voice Commands window scrolls from the keyboard now (Page Down, the
  arrows, Home and End), and a screen reader can read it, as in Help.
  Before, a keyboard could only reach its Close button, so you saw the
  first third of the list.
- In TuxTalk's menu window (the one you get on a desktop with no system
  tray), turning dictation off while a long dictation was still being typed
  flipped the switch back on for several seconds. It stays off now.
- "Add TuxTalk to the Top Bar..." in that window opened Preferences with
  Install Extension tucked away in a closed section that said everything
  was set up. On a desktop with no tray, a missing GNOME extension now
  counts as something to fix, so System check opens on it.
- Closing the welcome screen before "Set it up" (the X or Esc) left
  TuxTalk running with a tray icon and a dictation key that did nothing,
  and nothing said why. TuxTalk now quits and a notification says to open
  it again to finish setting it up; the welcome screen comes back then.
- The welcome screen can't be closed any more while Fix Typing or the
  PortAudio install is still working. Closed then, the password prompt
  still came up with nothing on screen to explain it.
- "Set it up" on the welcome screen says so when PortAudio isn't
  installed yet, as it already did for typing: without it TuxTalk can't
  hear the microphone.
- Closing the splash screen in its first half second (Alt+F4 under some
  window managers) left first-run setup stuck with nothing on screen until
  TuxTalk was restarted. The welcome screen comes up now.
- A screen reader now names the dictation switch in TuxTalk's menu window
  and the release notes in About and Update Available. Before, it read
  them as an unnamed switch and an unnamed text box.
- If TuxTalk's tray icon crashed and you opened TuxTalk again, the
  dictation that was still running couldn't reach the new one: the GNOME
  panel stopped showing when you were recording, Test Hotkeys never heard a
  key, tuxtalk --start never started, and on GNOME F8 could leak into the
  app you were typing in. That lasted until dictation restarted. Now it
  finds the new tray straight away.
- If you turned Dictation off, picking a Performance preset, applying a
  Preferences change that needs a restart, or the Parakeet Ultra download
  turned it back on. So did loading a settings backup, Fix Typing and a
  cancelled uninstall. Now it stays off, even while your last dictation is
  still being typed, and the change is used when you turn Dictation on.
  Restart Service in the menu still turns it on, since you asked for it.
- Clearing Recent Dictations at the same moment a dictation finished could
  bring the cleared ones back. Now the clear waits for the dictation to be
  saved first.
- TuxTalk's log could be read by other accounts on the same computer. That
  matters if you switched on "Log transcribed text", which puts what you
  dictate in it. Only you can read it now, an old log included.
- A wrong "ready" report reaching the tray while a tuxtalk --start waited
  for the speech model could make TuxTalk send a signal that ends one of
  your other programs. TuxTalk now checks it's its own dictation service
  first.
- If the desktop's notification service hung, a notice from TuxTalk could
  hold up dictation for 25 seconds. It gives up after 2 now, as intended.
- The tray menu no longer freezes for a moment on KDE when dictation stops.
- The KDE "turn off the notification" guide closes with Escape, Enter or
  Space now.
- tuxtalk --uninstall run while TuxTalk was quitting said nothing and did
  nothing, as if it had worked. It says it couldn't now. --open does the
  same.
- AI self-corrections are stricter about what they let through. When you
  correct yourself by saying the same words again ("do not send it, no
  wait, send it"), the AI could drop the second half and keep the first, so
  TuxTalk typed the opposite of what you meant. That answer is thrown away
  now and the sentence is typed as you said it. The same goes for an answer
  that changes a fraction, a time or a range ("5/6" into "5-6"), that puts
  both numbers side by side ("meet at 3 pm, no wait, 4 pm" typed as "meet
  at 3 4 pm"), or that adds a line break, which in a chat box could send
  the message early.
- "Please do not hit the bell." was typed as "Please do not.", and a
  sentence ending in "please subscribe" lost those words. TuxTalk took them
  for the YouTube sign-offs Whisper sometimes makes up from silence. It
  only takes them out now when Whisper says it heard no speech.
- If Parakeet's downloaded files got damaged, dictation didn't start at
  all. TuxTalk now uses another speech model you have downloaded for the
  time being, and says so, as it already did for Whisper.
- When the AI took more than a minute and a half to start (a slow disk, a
  weak graphics chip), AI corrections and voice editing stayed off for the
  rest of the session, while the AI kept its memory. TuxTalk now stops it
  and tries again a minute later, up to three times.
- On a computer shared with other people, another user's program could
  take the spot TuxTalk's graphics engine or AI was about to use, before
  the engine got there. TuxTalk would then have sent it what you said, and
  typed whatever it answered. TuxTalk now checks the engine it's talking to
  is the one it started.
- A web page could tell TuxTalk's graphics engine (Vulkan) to drop its
  speech model or load another file in its place. Its controls now sit at
  a random address each time it starts, which a page can't guess.
- The speech models and the AI model from Hugging Face now always come
  from the same version of each model, and the model files are checked as
  they arrive, the way the engines already were. If someone changed one of
  those models upstream, or a download arrived damaged, TuxTalk won't use
  it. Models you already have aren't downloaded again.
- If Large-v3's download was cut off just before its last small file,
  TuxTalk counted it as downloaded, and then every dictation with it
  failed. It now downloads the missing file.

## [0.18.2] - 2026-10-23

- Hands-free: on a computer where starting a recording takes a moment
  (finding the microphone, opening it and playing the start beep), the
  second tap of a double-tap was read only after all that, and by then it
  counted as too late, so the recording stopped instead. The double-tap is
  now timed from when the recording is ready. The log says how long each
  start took. Thanks to Tony for sticking with it (#21).

## [0.18.1] - 2026-10-23

- Hands-free: a double-tap of the toggle key only counted when the second
  tap came within 0.4 seconds, so at a relaxed pace the second tap stopped
  the recording instead (the light came on and went straight off). The taps
  can now be up to 0.7 seconds apart. Thanks to Tony for reporting it (#21).
- Hands-free: a word said between the two taps of a double-tap, with nothing
  after it, was thrown away as "nothing said" when the recording stopped
  itself. It's typed now.

## [0.18.0] - 2026-10-23

- Security: on systems where the hotkey helper can't run (no systemd), Fix
  Typing wrote its setup script to a temporary file and then ran that file as
  root once the password was typed. Another program running as you could
  have swapped the file while the password box was open. The script now goes
  straight to root's shell without touching the disk, as the hotkey helper's
  setup already did.
- Privacy: the first-run hotkey test, on systems without the hotkey helper,
  wrote every key pressed anywhere to the log while it was open, letters
  included. It now logs only the keys it tests (F1 to F24, Esc, Pause,
  Scroll Lock).
- Privacy: with Your Words steering Parakeet on the processor, the log named
  the word Parakeet wrote even with transcript logging off. It now only says
  that one of your words was used.
- On a French (AZERTY) keyboard, "clear the whole box" pressed Ctrl+Q, which
  quits most apps, because TuxTalk pressed Ctrl+A by key position. Paste,
  copy and select all now use the key that has that letter on your layout,
  so pasting works on Dvorak too.
- Privacy: when the keyboard layout had no key for a character (an emoji, say),
  the log named that character even with transcript logging off.
- A setting hand-edited in config.toml as "false" in quotes was read as on;
  for log_transcripts that meant every dictation was written to the log. The
  words true and false now count either way, and anything else is ignored.
- Preferences → Advanced → Clear log now said "Log cleared." even when the
  log couldn't be erased. It says so now when it couldn't.
- The Text Injection tooltip said TuxTalk can't detect password fields. It
  can, since this release.
- The .rpm now brings pactl (pulseaudio-utils on Fedora), which turning other
  sounds down needs; the .deb already did.
- Help and Preferences said the Vulkan graphics engine is a 24 MB download;
  it's 22 MB, and they now take the size from the engine itself.
- Transcribe a File: Save as Subtitles failed on a long sentence with only one
  space in it, as in Chinese or Japanese with an English word.
- Hands-free: when the microphone started with a moment of digital silence,
  as many do, TuxTalk took the room to be perfectly quiet for the rest of the
  recording. A fan or air conditioner then counted as speech, and the
  recording never stopped by itself.
- Updating the .deb or .rpm from inside TuxTalk: an unexpected error while
  installing left the "Updating TuxTalk" window on screen, and it couldn't be
  closed. It now closes and says what went wrong.
- Without the hotkey helper (the input group), the dictation service could
  stop at login if a device such as a wireless receiver disappeared while it
  was starting. Startup now opens keyboards the way a rescan does, skipping
  one that's gone, and no longer watches mice and power buttons.
- AI self-corrections and voice editing: if the AI engine ever crashed,
  TuxTalk started it again but the new one was stopped as soon as that
  dictation finished, so the AI stayed off until TuxTalk was restarted. It now
  comes back for good.
- AI self-corrections are stricter about what they let through: an answer
  that changes a number's punctuation ("2.5" to "2,5") or drops a "hmm" is
  now refused, and the dictation is typed as you said it.
- Licenses: Transcribe a File's audio library (PyAV) brings FFmpeg, x264,
  x265 and 36 other libraries, and TuxTalk shipped them without their license
  notices. Every one of their license files is now included, with each
  library's exact version and where its source is
  (usr/share/licenses/pyav/), and THIRD_PARTY_LICENSES.md describes them.
- Saying "new line" in KWrite, Kate or KDevelop no longer copies the start
  of the line above. TuxTalk pressed Shift+Enter between the lines, which
  those editors take as Insert Smart Newline: after a line starting with
  "$45", "new line, $25" came out as "$$25", and the same with "- ", "#" or
  "//". The line breaks now go in with the pasted text, as in a terminal.

- TuxTalk no longer types into password fields. Dictate with the cursor in
  a password box and nothing is typed: you hear the low beep and "TuxTalk
  doesn't type into password fields" shows over the window. The words aren't
  kept in Recent Dictations either, since they may be the password. The same
  goes for Paste Last Dictation and voice editing. Saying only "press enter"
  there still presses Enter, so you can log in after typing the password.
  TuxTalk asks the desktop's accessibility service, so it usually works in
  GTK apps (most GNOME, Cinnamon and Xfce apps), and in KDE apps and Firefox
  only while accessibility is on.
  Chrome, Brave and Electron apps (Discord, VS Code) only say so if
  accessibility was already on when they started. The desktop's own
  prompt for your admin password counts too, on GNOME, KDE, Cinnamon,
  COSMIC and Xfce, and on GNOME its keyring and Wi-Fi prompts as well.
- Typing is about six times faster. TuxTalk now types with its own virtual
  keyboard instead of ydotool: a 25-letter sentence that took 0.6 seconds to
  appear now takes about 0.1. Undo and select by voice are as quick. Paste
  stays the way most dictations arrive on Wayland.
- No more "TuxTalk's typing helper had stopped". The ydotool program and its
  ydotoold daemon are gone, so there's nothing to start or keep running, and
  first-run setup no longer asks to install ydotool. The ydotoold an older
  version started, and the service file it set up, are removed when this
  version starts.
- Typing works right after first-run setup on computers that hadn't
  loaded the kernel's uinput module yet. There setup's typing permission
  only took effect after a restart, and every dictation said TuxTalk had
  no permission to type until then. Thanks to sparcher on the Fedora forum
  for the log that showed it.
- If a slow computer drops letters, `key_delay` in config.toml slows the
  keyboard down again (6 or 12 are safe values; 2 is the new default).
- COSMIC (Pop!_OS 24.04 and later) works as the other desktops do. TuxTalk
  now knows which window you're in, so a terminal gets plain text and the
  paste shortcut that works there, and "Send each dictation automatically"
  sends nothing if you switch to another app during the wait. F8 and F9 no longer
  reach the app as well ("^[[19~" in a terminal): while dictation is on they
  are COSMIC shortcuts, listed as TuxTalk's in Settings → Keyboard → Custom
  shortcuts, and they go again when dictation stops. A key COSMIC or you
  already use for something else is left alone, and the log says so.
  Typing follows the keyboard layout set in COSMIC Settings rather than the
  one picked when the system was installed, which on a German keyboard
  swapped Y and Z.
- Emoji show on every computer. Without an emoji font installed, the hint
  markers in Preferences, Help's tab names and the first-run screens showed
  boxes with a code in them instead. TuxTalk now carries the 36 emoji it uses
  in a small font of its own (51 KB). Thanks to Tony for reporting it (#19).
- Notifications say what happened in their title, like "No sound from the
  microphone", with what to do underneath. They used to be titled "TuxTalk",
  which the desktop already shows, and the pop-up cut the message off.
- Uninstall no longer deletes the speech models in Hugging Face's shared
  download folder (~/.cache/huggingface/hub) unless you ask: other apps may
  use the same models. The question has a box for them, unticked, with their
  size, when there are any. Only the folders TuxTalk downloads into are
  removed from there.
- Uninstall and linked folders: if your TuxTalk settings or downloads folder
  is a link into another folder (a synced folder, a bigger disk), only
  TuxTalk's own files are removed from there. Before, everything in that
  folder went.
- Uninstall says what it couldn't remove. It used to finish with "TuxTalk
  is uninstalled" even when the hotkey helper, a file or the input group
  change hadn't gone, and asked you to log out to leave the input group when
  it hadn't managed to. If removing what needs the password runs past its
  time limit, the rest is still uninstalled and the message says it couldn't
  confirm the helper and package went; an error partway still ends with a
  message instead of a half-closed TuxTalk. GNOME's Alt+F7 and Alt+F8, if a
  hotkey test had left them cleared and they won't come back, are named and
  their backup kept, and so are KDE shortcut entries that stay. The question
  lists only what this computer has.
- Power Saving: if the speech model's files were deleted while it rested,
  the next dictation tried to open the download window from the wrong place
  and could crash the dictation service. It now says the model wouldn't
  load, and your choice of model stays as it was.
- On X11 desktops other than KDE and GNOME (Linux Mint Cinnamon, Xfce,
  MATE), the dictation keys no longer reach the app you're in as well.
  Dictating into a terminal typed "^[[19~" (what F8 sends) before the words.
  While dictation is on, the X server now keeps the keys for TuxTalk, as KDE
  and GNOME already did; if another program already uses one of them, the
  log says so.
- On a keyboard that isn't US QWERTY (German, French, Dvorak), a shortcut
  with a letter in it, like Ctrl+Alt+P for Paste Last Dictation, is now the
  key with that letter on it. TuxTalk used to listen to the key in the US
  position while the desktop held back the one with the letter, so the
  labelled key did nothing and the other one also reached the app.
- F8 or F9 pressed with Ctrl, Alt or Super held (Alt+F8 resizes a window
  on KDE and GNOME), or with Shift while voice editing is off, is left to
  the desktop and the app. It used to do that and start a dictation too.
- Every TuxTalk window leaves room for panels and docks. Wayland doesn't
  tell apps where those are, so on a 1280x800 screen Setup Complete and
  About were as tall as the screen and their buttons sat behind Pop!_OS's
  dock. Windows now open at most three quarters of the screen tall, and
  one whose content needs more scrolls it, with its buttons kept in view.
  With two monitors of different heights, a window opened from the tray
  fits the shorter one, so it fits whichever it opens on.
- On X11 desktops (Linux Mint Cinnamon and other X11 sessions), dropdowns
  open as a list under the button again. Since 0.14.3 a wrong check gave X11
  the workaround meant for Wayland.
- Download windows and notices call a model what the menus call it
  ("Whisper Small", not "Small").
- The "Parakeet got more accurate" offer pops up by itself, so Enter there
  now means Not Now. An Enter meant for another window no longer starts the
  670 MB download.
- The waveform, bars and radial indicators all draw the standard soft
  backing again. A backing picked before 0.16 (Off, Soft or Strong) had no
  control left to change it; that setting is gone.
- A dictation pasted into a terminal could come out as a lone ^V. The
  clipboard tool TuxTalk pastes with can open a tiny window of its own for a
  moment, and TuxTalk sometimes took it for the window you were in, so the
  terminal got an ordinary app's paste key instead of its own. "Sending in
  2 s" could be placed over that tiny window too.
- The welcome screen said "Hold F8" as if F8 were the only choice. It now
  says the key can be picked in the next step, and Setup Complete says where
  to change the keys later.

## [0.17.0] - 2026-10-20

- Parakeet is more accurate. TuxTalk now downloads Parakeet Ultra,
  Moondream's retrained version of NVIDIA's Parakeet: the same size and
  speed, with fewer mistakes. In our tests on 2,400 recordings in English,
  German, Spanish and Italian it made 8 to 21% fewer mistakes on the
  graphics card, and 20 to 30% fewer on the processor, where TuxTalk's old
  copy had lost some accuracy to compression. On clips of silence and noise
  it typed nothing, where the old one now and then typed "Thank you.", and
  it writes numbers as digits more often ("8:30", "12 feet"). If you already
  use Parakeet, TuxTalk offers the update once (a 670 MB download); your
  Parakeet keeps working until then, and if you say Not Now. After a Not
  Now, Preferences → General shows an Update Parakeet button until you take
  it.
- New: Uninstall TuxTalk, at the bottom of Preferences → Updates & Backup,
  or `tuxtalk --uninstall` when TuxTalk won't open. Removing the package or
  deleting the AppImage only ever took the program away. The hotkey helper
  kept running, start at login and the menu entry stayed, and the speech
  models, engines and NVIDIA libraries it downloaded sat in your home folder,
  a few GB of them. This removes all of it after one password prompt: the
  program (it removes the .deb, .rpm or AUR package for you), the hotkey
  helper and the typing permission, every download, the GNOME extension and
  KDE's shortcut entries, and the input group if an older version put you
  in it (it asks). Your settings, Your Words, snippets and stats stay unless
  you tick the box, and backups you saved are never touched.
- Removing the .deb or .rpm with apt or dnf now takes the hotkey helper and
  its rules with it. Updating keeps them.
- Fixed: with "Pause music and videos, turn the rest down", a video could
  come back almost silent after dictating (Brave closes its sound while
  paused and reopens it at the lowered level). It now plays at its own
  volume again.
- Numbers, "Digits from 10 up": Parakeet Ultra sometimes writes a small
  count as a digit itself, so "three cats" came out "3 cats". In English
  TuxTalk now writes those as words, but leaves "Python 3", "page 3",
  "3 GB", "3 PM" and "2 to 4" as they are.
- Turning other sounds down is gentler: they go to half their volume
  setting while you dictate, so a call or a video stays audible. A quarter
  of it, as before, sounded almost muted.
- Turning other sounds down now works on Zorin OS: the .deb brings the small
  pulseaudio-utils package it needs, which Zorin doesn't install.
- Fixed: with the GNOME extension, dictating into GNOME Terminal (Ubuntu
  24.04, Zorin, Debian) typed a stray ^V instead of your words, because
  TuxTalk didn't recognize it as a terminal. It now pastes there the way
  terminals need, in plain text.
- Fixed: a quick tap of F8 to hold a send could count as a dictation, so
  "Not sent. Press Enter when you're ready." didn't show.
- Fixed: with Send each dictation automatically on, a dictation you cut off
  on "and" in a text editor like KWrite still got a period ("Meet me at noon
  and."). It now stops without one there too, as it does in a chat box. And
  the next dictation carries that sentence on in lowercase only in the same
  window; elsewhere it starts with a capital.
- Power Saving no longer turns dictation off. After the idle time TuxTalk
  lets go of the speech model, which frees the processor and graphics card
  as before, but F8 keeps working: the next dictation loads the model again,
  a few seconds slower than usual. Before, F8 did nothing until you turned
  dictation back on from the menu, which looked like TuxTalk had stopped
  working. It's on by default on laptops.
- Help is sorted by what you're doing: Start Here, Chatting, Writing,
  Terminals, Hands-free, Mistakes, Problems, and the Commands list. Labs
  features are explained where you'd use them. It uses your own keys, so it
  never says F8 to someone who picked F6. Fixed what it got wrong: it said
  dictation always turns off after 5 minutes (from the Power Saving change
  above, it never does), and that fixing the keys needs a restart (with the
  hotkey helper it doesn't). It now covers turning other sounds down, the
  silent-microphone warning and the hotkey helper. The Voice Commands list
  keeps "delete everything" apart from the undo commands, since it clears
  text you typed yourself too, and adds the voice-editing commands.
- Shorter first run. The welcome screen says it all in three steps: hold
  F8, talk, let go. The "You're All Set!" screen is gone; it came before the
  speech model had downloaded, so it said ready when it wasn't. Its useful
  tips (tap F9, Ctrl+Alt+P for the wrong window, log out for the GNOME
  extension) are on the Setup Complete screen at the end, and its restart
  button now says "Restart computer now".
- Simpler Preferences, General tab. It now starts with your dictation keys.
  The model, device and language sit behind one line that says what you're
  running, like "Parakeet on your graphics card · detects the language", with
  Change model, device or language under it for anyone who wants to. Language
  is one dropdown now: Detect automatically, one language, or Several
  languages (that one is for the Whisper models). It used to be three
  controls. The cheat sheet and Paste Last Dictation shortcuts moved into
  More shortcuts. Your settings carry over as they were.
- Simpler Audio tab. "Pause music and videos" and "Turn other sounds down"
  are one question now, Other sound while you dictate, with four answers.
  The recording indicator is a tickbox and a Customize button; its style,
  size, color and position are in their own window. "Sensitivity" is called
  Animation response there, because it never changed what the microphone
  hears. The backing setting is gone (the default Orb never used it); a
  backing you already picked stays.
- Simpler Advanced tab. On top is what people actually turn on: Send each
  dictation automatically, Numbers (one dropdown now: as the speech model
  writes them, as digits, or digits from 10 up), removing "um" and the AI
  self-corrections. The options that already do the right thing by
  themselves, like smart quotes, the closing period, plain text in
  terminals, how text gets typed and the transcript log, are folded into
  Fine-tuning. The graphics card, typing setup and GNOME extension panels
  are one line, "System check: everything is set up", that opens by itself
  when something needs fixing. Swiss German spelling only shows up when
  German is your computer's language or one you dictate in (or you already
  ticked it).
- Saving a backup into a folder makes it the backup folder, so the next
  Save Backup and Load Backup open there. Backup folder → Change… still
  picks it outright.
- Shorter TuxTalk menu, the same in the tray and the GNOME panel. "Dictation
  Service" is now Dictation on/off. The model and device are one line, like
  "Parakeet on the graphics card (Vulkan)". Text Injection Mode left the
  menu (it's still in Preferences, Advanced, Fine-tuning), and Restart
  Service moved down next to Help, since it's for when something's wrong.
  GNOME extension version 25.
- Every folded part of Preferences is now a real button that says what it
  opens, like "Show fine-tuning", with a short note beside it of what's
  inside or how it's set ("✓ everything is set up", "not moved"). The small
  arrow they had was easy to miss. The welcome screen's "Change language,
  model or graphics card" works the same way.
- Type at pause no longer makes up a sentence for a very short phrase.
  Alone, under two seconds of audio, Parakeet could turn a single "it" into
  "It's a little bit more than a little bit." TuxTalk already hears each
  phrase again with the one before it to place the punctuation; for a phrase
  that short it now types the words it heard there when they're fewer.

## [0.16.0] - 2026-10-18

- New: TuxTalk no longer puts you in the `input` group. That group lets every
  program you run read every key you press, passwords included, and it's how
  TuxTalk, like a lot of Linux tools that read keys, heard its hotkey on
  Wayland. Now a small system service, the hotkey helper, is the only thing
  that reads the keyboard. It tells TuxTalk about F-keys, Esc and shortcuts
  with Ctrl, Alt or Super, nothing else, and only for whoever's at the screen.
  It also means no restart after setup. If you're already set up,
  Preferences, Advanced, Typing Setup has Switch to Hotkey Helper: one
  password, it takes you out of the group, and your hotkeys keep working. On
  a system without systemd it still uses the group, and setup now says so and
  why. It's been through three security reviews, with the attacks tried for
  real on a test machine. Thanks to guelz for pushing on this and for the
  third review (Discussion #12).
- New in Labs: Type at pause, from guelz (PR #13). It types each phrase when
  you pause instead of waiting until you're done. Put it together with
  hands-free (double-tap F9) and you can say a message, watch it come in, say
  "edit that, make it friendlier" if you want it changed, and say "press
  enter" to send it, without touching the keyboard.
- New: say "press enter" at the end of a dictation and TuxTalk types it and
  then presses a real Enter, so a chat message goes out or a terminal command
  runs. Saying only "press enter" just presses Enter. There's also Send each
  dictation automatically (off), which presses Enter after every dictation.
  It waits two seconds first (you can pick none to four) and says so on
  screen: tap F8 in that time and it isn't sent, so you can fix it or add a
  screenshot, or hold F8 to keep talking. It also doesn't send when you
  stopped on a word like "and" or "the", since that sentence was probably
  cut off, or in a text editor or word processor, where Enter would only
  start a new line.
- New: with voice editing on (Labs), start a dictation with "edit that" right
  after dictating something, like "edit that, make it shorter", and it
  rewrites what you just said. No Shift needed. "Edit that file tonight" is
  still typed as words.
- New: Your Words now work with Parakeet too, on the processor and on the
  graphics card, so names come out spelled your way more often. On the
  graphics card this comes with a new engine (whisper.cpp 1.9.5), a one-time
  22 MB download after you update.
- New: a Words tab in Preferences, where Snippets used to be. Your Words is
  the top list now, each name with what TuxTalk hears instead ("bamboo
  studio" for BambuStudio), so the fixes you make with Fix a Word sit with
  their word and not mixed in with your snippets. The first time you open it
  your old word fixes move up there by themselves, and a copy of your old
  list is kept.
- New: Turn other sounds down while dictating (Preferences, Audio, off). It's
  for what pausing can't reach, like a Discord call or a game. It only
  changes what you hear, so a call still hears your microphone.
- New: if the microphone sends nothing but silence (muted, unplugged, wrong
  input), TuxTalk tells you instead of typing nothing.
- New: on a desktop with no system tray, like plain GNOME without the
  extension, opening TuxTalk from your apps shows its menu in a small window.
- Changed: the timeout that turns dictation off after a few idle minutes is
  in Preferences, General now, under Power Saving, and it says plainly that
  F8 stops working until you turn dictation back on. It's on by default only
  on laptops. When it does turn dictation off you get a notice, even with
  notifications off.
- Changed: the AppImage no longer carries NVIDIA's cuDNN (CTranslate2 4.8.3).
  CUDA still downloads what it needs when you pick it.
- Fixed: "delete last sentence" left the next dictation stuck to the period
  before it.
- Fixed: in Fix a Word some clicks didn't pick the word, and the highlight
  took in the punctuation next to it.
- Fixed: talking about a mark, like "it should end with a question mark",
  typed "a?". With "a" or "the" in front, the words stay words.
- Fixed: in Type at pause, a question you paused in the middle of ended with
  a period.
- Fixed: "F eight" sometimes came out as words. A capital letter and a
  number now always go together, so you get F8, vitamin B12, row E9 and grid
  squares like B5 A7, whatever Write numbers as digits is set to.
- Fixed: on KDE Plasma 6.7 the AppImage, .deb and .rpm could lose the start
  of a dictation it pasted. The clipboard tool TuxTalk carries didn't know
  the clipboard protocol newer KDE uses, so it opened a window of its own
  that took the keyboard for a moment, and the paste went there.
- Fixed: TuxTalk's notices never showed up from the AppImage, .deb or .rpm on
  Fedora and similar systems, the "only silence from the microphone" warning
  included. They go straight to the desktop's notification service now.
- Fixed: with the microphone on System Default, switching inputs in GNOME's
  Quick Settings or KDE's volume applet needed a restart before TuxTalk used
  the new one. Thanks to Stefano Scipioni (issue #14).
- Fixed: a microphone that stops answering mid-dictation (a USB headset
  locking up) froze TuxTalk until it was restarted. Now it gives up on that
  mic after two seconds, and if it has to record from another input it says
  which.
- Fixed: "select the last word" took the period after it along, and "it
  inserted a carriage return" typed a line break.
- TuxTalk has its own website now, tuxtalk.app. The About window links to it,
  and so do software centers and the .deb and .rpm packages.

## [0.15.1] - 2026-10-15

- New: `tuxtalk --toggle`, plus `--start` and `--stop`, for your own desktop
  shortcut or a script. AppImage users run the AppImage file with it. If
  TuxTalk isn't running it starts it, and if the speech model is still loading
  the recording starts the moment it's ready, so a press right after login
  isn't lost. Before this you had to call TuxTalk over D-Bus yourself and
  guess when it was ready. Thanks to guelz for asking (Discussion #12).
- New: Transcribe a File, in the tray menu. Give it a recording or a video
  (MP3, M4A, WAV, MP4, MKV and the rest) and you get the text back, to copy,
  save as a text file, or save as subtitles for the video. It uses the same
  model you dictate with, so there's nothing new to download, and it runs on
  its own so dictation keeps working while it goes. On my NVIDIA card with
  Parakeet, three and a half minutes of talking took about nine seconds,
  loading included. Subtitle timing is shared out by sentence length inside
  each half minute, so a line can land a second or two off. Good enough for
  most things, not for a film.
  It keeps your last 10 transcripts under Earlier Transcripts, so you can
  close the window and still save one as subtitles later. Remove ums and
  repeats takes out the um, uh and "this is this is" without touching anything
  else, and unticking it shows the text exactly as it was heard. Closing asks
  first unless you saved it to a file, and you can drop a file anywhere on the
  window.
- Auto-detect can be held to the languages you actually speak. Whisper picks
  from 99 languages, and on a short dictation it sometimes picks wrong, so you
  say something in Spanish and get French back. Preferences, General, Only
  these languages: tick English and Spanish, say, and it only ever picks one of
  those. If Whisper thinks it heard something else it listens again in the
  likeliest language you ticked. It costs nothing when it guesses right. This
  is for the Whisper models. Parakeet has no language setting at all, it picks
  by itself, and Preferences says so.
- Whisper on built-in graphics is faster. The graphics engine was working out
  how likely every language was on every dictation, and TuxTalk never used
  those numbers. On my Ryzen's built-in graphics that extra work was about a
  fifth of a short dictation (0.63 seconds down to 0.49 with the tiny model).
  On a big NVIDIA card you won't notice.
- Numbers can be typed as digits. Parakeet likes to write "twenty-five" and
  "october fifteenth" out in words, so there's a new option in Preferences,
  Advanced, Write numbers as digits. You get 25, 15th, 7:30 and 1984, and zip
  codes read out one digit at a time come out as one number. You can also have
  it spell out one to nine the way a lot of style guides do. Works in English,
  German, Spanish, French, Italian, Portuguese, Dutch and Danish. Thanks to
  thecommedore64 for asking (Discussion #11).
- On KDE, picking a hotkey that already opens an app now warns you. I gave
  the Emoji Selector F6 in System Settings, then made F6 my dictation key, and
  pressing it opened the Emoji Selector and started dictating with no warning
  at all. Now the question after changing the key says which app KDE opens with
  it.
- Say "fix that word" right after a dictation and Fix a Word opens over your
  window with what you just said, so you can click the word it got wrong and
  teach it the right spelling. It fixes the word in your text too. Before, it
  was only in the tray menu, and I don't think many people found it there.
  From the menu, the copy option now says plainly that it copies the whole
  corrected dictation. I mixed that up myself and pasted three lines over one
  word.
- Dictating into a terminal no longer types "Git status." with a capital and a
  period. Terminals get no capital at the start and no period at the end, and
  code editors like VS Code get no period at the end. Everywhere else
  punctuation stays as it was, chat apps included. It's on by default and
  there's a tickbox in Preferences, Advanced if you'd rather not.
- "Delete everything" works in a terminal now. It pressed Ctrl+A, which in a
  terminal jumps to the start of the line, so nothing got deleted. In a
  terminal it now clears the line you're typing.
- New in TuxTalk Labs: select and move by voice. Say "select the last
  sentence", "select all", "go to the end" or "go back three words" on its own
  and TuxTalk does it instead of typing it. Said in the middle of a sentence,
  the words are just typed. Together with voice editing it's hands-free:
  select the last sentence, then "make it more formal". Turn it on in
  Preferences, Advanced, TuxTalk Labs. The Labs section now asks for your
  feedback too. I'd really like to hear how these work for you.
- When voice editing or select and move can't do something because of how it
  works (like "select that" when you haven't just dictated, or voice editing
  in a terminal), a small window now explains it and stays until you click
  Got it. The notification was gone before you could read it. Tick "Don't
  explain this again" and you just get a short reminder over your window
  instead. Show tips again, under TuxTalk Labs in Preferences, brings them all
  back.
- Voice editing (TuxTalk Labs) can do two or three changes at once. Say "make
  this formal and remove the commas" and it does both, one after the other.
  Before, only one of them happened.
- The hands-free option in Preferences now names your actual key ("Double-tap
  F9 for hands-free") and sits right under the toggle key it belongs to, so
  it's easier to notice that double-tapping is a thing.
- The language lists show each language in its own words too, like "Spanish
  (Español)" and "Japanese (日本語)", so you can find yours even if you don't
  read English. Preferences had little flags in its list, and those are gone,
  since a language isn't a country. Its list was also missing Maltese. The
  first-run screen now says "(the language you speak)" next to "I dictate in".
- Quit now also stops the typing helper (ydotoold) if TuxTalk started it. It
  was left running after you quit. One started by a system service is left
  alone.
- GNOME: after Uninstall Extension, the Install button no longer still says
  "Installed", and installing it again later starts it properly on the next
  login. Uninstalling had left it on GNOME's list of disabled extensions.
- Saying "question mark" at the end of a sentence sometimes typed ". ?".
  Parakeet puts its own period there before it hears the command. Now the
  question mark takes the period's place, and "exclamation point" works the
  same way.

## [0.15.0] - 2026-10-13

TalkType is now TuxTalk.

- Turns out another company already owns the TalkType name for dictation
  software, so the app has a new one. Same app, just renamed.
- Updating doesn't lose anything. Your settings, models, voice commands, stats
  and backups move over on their own, and so do the menu entry and start at
  login. Backups you saved with TalkType still load.
- The first time TuxTalk starts after updating from TalkType, a short message
  says so, once, so the new name in your menu doesn't come out of nowhere.
- On KDE the old TalkType hotkeys get cleaned up, so F8 isn't grabbed twice.
- The .deb and .rpm are called tuxtalk now and replace the old talktype package
  when you install them. On Arch it's tuxtalk-appimage, which replaces
  talktype-appimage. The talktype command still works.
- If something still says TalkType somewhere, let me know.

Also new in this one:

- Music and videos pause while you dictate. I had a YouTube video going and it
  turned "isn't it" into "Venezuela". So now anything that's playing pauses when
  you start talking, and when you're done only what TuxTalk paused starts back
  up. If you hit play yourself in the middle, it leaves that alone. It's on by
  default, and you can turn it off in Preferences under Audio & Visual Feedback.
- The Commands tab in Preferences is called Snippets now. Same list, same
  entries. "Commands" kept getting mixed up with the built-in ones like "new
  line" and "period".
- Your Words, in the Snippets tab. Put in the names and terms you use, like
  TuxTalk or Kubernetes, one per line. Whisper models get told about them
  before they listen, so they spell them your way. And every model fixes them
  when they come out split up or with the wrong capitals, so "tux talk" turns
  into TuxTalk. It also catches spellings that sound the same, which is how
  Parakeet kept writing it, "Tuck's talk" and "Tuckstalk". Heads up, Parakeet
  can't be told about words ahead of time, so if it hears one as something
  else entirely, Fix a Word is still the way.
  Words you fix with Fix a Word get added to Your Words too.
- TuxTalk Labs, a new spot at the bottom of Preferences, Advanced, for
  features that work but are still being worked on. There's a Labs page in
  Help that explains them, and a link to tell me how they're working for you.
- Also in Labs: the recording indicator can follow the window you're
  dictating into, showing up near the bottom of it wherever it is on the
  screen. And when voice editing can't do something, like when nothing's
  selected, the message now pops up right over the window you're working in
  instead of only down in the corner where it's easy to miss.
- Voice editing, the first thing in Labs. Select some text, hold Shift+F8 and say how to change it,
  like "make this more formal", "shorten this" or "turn this into a bullet
  list". Say it however you want, there's no fixed wording. The text gets
  replaced with the rewrite, and Ctrl+Z puts it back. It uses the same small AI
  as the self-corrections, so if you already have that, there's nothing more to
  download. It's off unless you turn it on in TuxTalk Labs. Heads up,
  it's a small model: quick changes come out well, but ask it to write a whole
  email from one line and it'll make stuff up.
  Some jobs skip the AI completely because it's bad at them. All caps,
  lowercase, taking out the commas or a word, removing bullets, that's all done
  exactly in code, and so are indenting, "delete this" and turning a few
  lines into a bulleted or numbered list. Bold, italics and underline work in word processors like
  LibreOffice, where TuxTalk just presses Ctrl+B or whatever for you. KWrite has
  no bold at all, so there it tells you so. And select a few lines and you get
  a few lines back, the AI doesn't get to squash them into one.
- Swiss German spelling. Swiss Standard German never writes ß, but the
  speech models do, so there's a new option in Preferences, Advanced that types
  ss instead (Strasse, gross). It's on by itself if your system is set to Swiss
  German. Thanks to BatmansGehilfe for asking (issue #10).
- Ctrl+Alt+P types your last dictation again, wherever your cursor is. Handy
  when a dictation lands in the wrong window because something stole the
  focus. You can change the key or turn it off in Preferences, General.
- Times like "6:41 p.m." sometimes came out as "641 p.m.", with no colon. Turns
  out Parakeet writes the same time two different ways, and only one of them
  was getting fixed. Both come out as 6:41 PM now.
- Preferences has a gear next to it in the tray menu now, so it's easier to
  spot. On KDE the Dictation Service checkmark moved into the same column so
  everything still lines up.
- Close Preferences with the X after changing something and it asks if you
  want to apply it first. Before, it just threw your changes away without a
  word. I found that one the hard way.

Fixed, mostly found by testing on five different distros:

- Tap F9 and say nothing and Parakeet could type "Mm-hmm." It hears that in
  silence, apparently. It doesn't get typed anymore, and a dictation that
  comes up empty gives you the cancel beep so you know it heard you stop.
- Test Hotkeys could close the second it opened.
- Preferences fits on a 1366x768 or 1280x800 laptop screen with its buttons
  showing.
- If an old TalkType was still running, TuxTalk quietly didn't start. Now the
  old one steps aside. An old TalkType Flatpak gets stopped too, otherwise both
  of them typed every dictation twice.
- The hotkey test only says Working when TuxTalk can actually read your
  keyboard. Before, it could say Working and then the dictation key did
  nothing.
- A line break going into a terminal becomes a space, so a dictation can't run
  a command by itself.
- Model downloads try again on a bad connection, and ask before falling back
  to a smaller model.
- Cancel the password prompt for the typing fix or an update and it says
  cancelled instead of failed.
- On GNOME without the extension, dictating into a terminal pastes again.
- On KDE the setup windows show TuxTalk's icon instead of a generic W.
- The "You're All Set" window fits without scrolling.
- Restoring the clipboard puts the middle-click selection back too.

## [0.14.6] - 2026-10-11

Settings backup, CUDA where you'd look for it, and a first run fix for AMD and
Intel computers.

- On some computers the first run screen never showed the setup it
  recommends, the card that names your graphics card and asks your language.
  It only showed up on GNOME, with an NVIDIA card, or when something needed
  fixing first. So on KDE with AMD or Intel graphics and nothing to fix, you
  got the default setup without being asked anything, and if you speak a
  language Parakeet doesn't know, dictation came out wrong from the start.
  It shows on every computer now. This one had been there since 0.14.2.
- You can back up your settings. Preferences has a new Updates & Backup tab.
  Save Backup puts your settings, voice commands, Fix a Word words and stats
  in one file you can keep or load on another computer. Pick a backup folder
  once and Save and Load open right there.
- TalkType also keeps a copy of your settings each time it starts, if they
  changed, and holds on to the last 10. If a change or an update goes wrong,
  pick one under Earlier settings and go back. Your own backups are in that
  same list, newest first.
- Loading a backup on a computer that doesn't have the same graphics card
  keeps that computer's own Device setting. A backup from an NVIDIA machine
  won't leave you set to CUDA with no NVIDIA card.
- CUDA is listed under Device on NVIDIA computers now, same as Vulkan. Before,
  it only showed up after you found Download CUDA Libraries under Advanced.
  Picking it asks first, downloads NVIDIA's 1.4 GB of files with a progress
  bar and switches over.
- With Parakeet picked, the CUDA choice says "Parakeet runs on the processor",
  because Parakeet can't use CUDA. The warning under the settings is amber
  and bold now. In grey it was easy to miss.
- The Updates tab got tighter so the backup fits on it too. The update
  status only shows up once you've checked.
- If you're on Parakeet and pick CUDA, it now always asks which Whisper
  model you want, even when CUDA is already downloaded. Before, it only
  asked right after the download, and otherwise you ended up on CUDA with
  Parakeet still running on the processor.
- There's a Use Recommended button under Model and Device, so you can get
  back to what first run picked without going through the tray. Next to it,
  "What works with what?" shows which models run on the processor, Vulkan
  and CUDA, and which of those your computer has.
- Change a hotkey and TalkType offers to test it right away. On a lot of
  laptops the F keys change brightness or volume unless you hold Fn, and the
  test shows you that. If KDE already uses the key for one of its own
  shortcuts, it tells you. That warning only went in the log before.
- The hotkey lists say what F1, F5, F11 and F12 already do in most apps, so
  nobody picks F5 and has the browser reload every time they dictate.
- AI corrections understand stacked phrases. "Meet me at three o'clock.
  No, actually, make that four o'clock." types "Meet me at four o'clock."
  I checked it on the real model against ordinary sentences that start
  with "No", "Sorry" or "Actually", and it left them alone.
- Double-tap for hands-free and then say nothing, and it used to record
  until you pressed the key again. It stops after 10 seconds now and
  doesn't type anything.
- The bars indicator kept growing in silence until the room noise looked
  like talking. It stays low now and still fills up when you speak.
- Preferences scrollbars sit beside the page instead of on top of it, and a
  page that has more below fades at the bottom so you know to scroll.

## [0.14.5] - 2026-10-10

Smarter corrections, addresses you can say out loud, and rounded message boxes
on KDE.

- TalkType's small message boxes, like "You're Up to Date!", had square
  corners on KDE while every other TalkType window had KDE's rounded frame.
  They get the desktop's own frame now, with rounded corners and a title bar,
  on KDE, GNOME and X11 desktops alike.
- The hotkey test on the welcome screen never saw your keyboards directly.
  It called a function the keyboard library doesn't have, which skipped every
  device. The test still worked through the window itself, so nobody noticed,
  but now it reads the keys the same way dictation does.
- The Stats graph said "most: 1 words". It says "1 word" now.
- Saying an address with "dot" works every time. "Email me at john at gmail
  dot com" types john@gmail.com, and "look at github dot com" types
  github.com. Parakeet writes the word "dot" about one time in three, and
  then you got the words instead. It only happens where it reads as an
  address, so "a dot com company" stays as it is.
- A spoken email address comes out in lower case. Parakeet capitalizes names,
  so "send it to John at gmail.com" typed John@gmail.com.
- Addresses with more than one dot were split like sentences:
  "www.example.org" came out as "www. Example.org", and an email like
  bob@mail.example.com broke the same way. Fixed.
- When the speech model wrote "New line:" with a colon, the colon was left
  at the start of the new line. It goes with the command now.
- AI self-corrections now handle saying the whole thing again. "Send the
  report to Bob. Scratch that, send it to Jim." types "Send the report to
  Jim." Before, the AI got these right but the safety check that guards
  against its mistakes threw the answer away, so it was typed as spoken. In
  testing with the real model, restated sentences went from 2 out of 8 fixed
  to 6 out of 8, and the check still refuses an answer that keeps the wrong
  part or drops something you said.
- "Actually" works as a correction without a pause. Parakeet often writes
  "Actually book it for Tuesday" with no comma, and TalkType only counted
  "actually" with one, since it's usually just a word. Now a sentence opening
  with it counts when it repeats a word from the sentence before. Tested on
  the real model: 15 ordinary sentences like "Pick up milk. Actually pick up
  eggs too." were all left alone, and with one more example for the AI, 15
  of 16 corrections across all of today's tests were fixed.
- Switching the device to CPU, cancelling the download, then clicking OK
  again kept dictating on the graphics card, though Preferences said CPU.
  Cancelling a download now puts the device back as well as the model, so
  the next OK really switches.
- Downloading the CUDA libraries saved the switch to CUDA but never moved
  dictation onto it. Now it really switches. And since Parakeet can't use
  CUDA, switching it would have made it slower: on Parakeet you're asked
  which Whisper model to use on CUDA, from Tiny to Large-v3 with their
  download sizes, or you keep Parakeet as it is.
- If the device was CUDA but the CUDA files were gone (an interrupted
  download, a cleaned-up folder), every dictation crashed the service. Now it
  uses the processor and tells you to download CUDA again.

## [0.14.4] - 2026-10-10

Mostly things that came out of testing 0.14.3, plus a few older bugs that a
second review turned up.

- When a dictation can't be typed into the window, TalkType now tells you why
  and what fixes it. Usually it's the typing setup: after Fix Typing you have
  to restart the computer before typing works, and nothing said so. A Fedora
  user dictated for minutes with every word transcribed and none typed, and
  figured his laptop was too weak. If the typing helper has stopped, TalkType
  starts it again.
- The welcome screen said you could skip the typing setup and use Clipboard
  Paste instead. That was wrong, paste needs the same setup. It now says your
  dictations are still kept in Recent Dictations.
- Whisper models were loaded twice every time the dictation service started,
  once just to check the model was downloaded. Large-v3 starts a couple of
  seconds faster now and doesn't need the extra memory.
- Correcting yourself works better when you pause before "no wait". The
  speech model puts a period there and the AI read it as two sentences, so
  "Meet me at three. No wait, four o'clock." mostly came out unchanged. In
  testing it went from 4 out of 10 fixed to 8 out of 10. It's also stricter
  now, so it won't drop the "no wait" and keep the wrong time.
- "look at github.com" and the like turned into an email address. Fixed.
- A failed download of the AI model could be reported as finished.
- The Stats page fits without the Reset button half hidden under the edge,
  and so does Updates.
- Performance > Custom opens Preferences now, in the tray and in the GNOME
  menu. The GNOME menu didn't have Custom at all, so a custom setup showed no
  dot there. That needs extension version 16, and Check for Updates offers it.
- Long dropdown lists like the language list open as three columns, so they
  fit on the screen with your current choice showing.
- On the welcome screen, "Other options" was easy to miss. It's now a button
  that says what it's for: Change language, model or graphics card. The
  "Set it up" button isn't cut off at the bottom anymore either.
- In the AppImage, every emoji was blank on newer distros like Fedora,
  including the flags in the language list. It brought along an old copy of
  the library that draws the text, and that one can't draw today's color emoji
  font. It uses your system's copy now.
- Cancelling a model download in Preferences left the dropdown showing the
  model you cancelled, though the old one was still the one in use. It goes
  back now.
- After a model download, OK left Preferences open, so you had to click OK
  twice. OK closes now; Apply is the one that keeps the window open.

## [0.14.3] - 2026-10-10

Small one, mostly fixes. The main one came from Stefano on GNOME.

- On GNOME under Wayland, the dropdowns in Preferences couldn't be changed if
  the window was on a second monitor. The list was opening off screen where you
  couldn't see it. That's a GTK bug that never got fixed, so on Wayland the
  dropdowns open a different way now that the desktop itself places, and it
  works on any monitor. Thanks to Stefano Scipioni for tracking it down (#9).
- While fixing that I found GTK's normal dropdown is no good on KDE either. The
  first time you click one it opens squashed, with scroll arrows and the items
  cut in half, until you move the mouse. The new way doesn't do that. The list
  just drops down under the button.
- Ordinary sentences could get turned into email addresses. "Look at this. My
  car broke." came out as "Look@this.My car broke." because "my", "no", "it"
  and "in" are also the endings of some countries' web addresses. Spoken
  addresses like "john at gmail.com" still work.
- On KDE, TalkType's windows showed a generic "W" icon in the title bar and
  taskbar instead of TalkType's own. Every window was calling itself "python3",
  so KDE couldn't match it to the launcher.
- Opening Preferences straight to a tab, like Your Stats from the menu, showed
  the right page but left General highlighted on KDE.
- After a service restart on KDE, the log could say F8, F9 and Ctrl+Alt+V were
  already taken by KDE when they weren't. It checks again for about a second
  now before warning.
- Picking the Performance preset you're already on doesn't rerun the speed
  check and restart the service anymore. The GNOME menu sends a click even for
  the one with the dot next to it.
- First run on a graphics card shows one download window instead of two.
- New screenshots in the README and the software store listing. The old store
  ones were a year out of date.

## [0.14.2] - 2026-10-06

This one's mostly about setup. TalkType has a lot of settings now and it was
way too easy to end up on a slow combination without knowing it. I did it
myself, I ran Parakeet on the processor for weeks with a graphics card sitting
there doing nothing.

- First run picks a setup for you now. It looks at your graphics card and
  your language and shows one card that says what you'll get, something like
  "Parakeet on your NVIDIA GeForce RTX 4070 SUPER", and how big the download
  is. Click Set it up and that's exactly what gets downloaded. Other options
  lets you change the language, the model, or whether it uses the graphics
  card, and anything that won't work on your computer is greyed out with the
  reason. The separate model picker that came after the hotkey test is gone.
- AMD and Intel graphics get used at first run too now, through Vulkan.
  TalkType still checks the graphics card is really faster than your processor
  before it switches, and stays on the processor if it isn't. The big CUDA
  download isn't offered at first run anymore. It's still in Preferences.
- Parakeet is the default model for new installs.
- The Performance menu went from seven presets down to three: Recommended for
  this computer, Lightest and Battery saver. The old ones were named after
  models and half the time did something other than what the label said.
  Going back from Battery saver puts the auto-stop back to 5 minutes. The
  GNOME menu gets its presets from TalkType itself now, so it needs extension
  version 15, and Check for Updates will offer it.
- If you're already set up and there's a better setup for your computer, you
  get one notification about it after updating. Just the once, and nothing
  changes unless you pick it.
- The tray and GNOME menus show what's really running instead of just what the
  settings say. That turned up a few things that were quietly wrong. Large-v3
  on Vulkan was actually running as medium. AMD and Intel users were told
  large-v3 wouldn't run for them when it does. And Preferences warns you now
  when Parakeet can't do what your settings ask for.
- If a dictation doesn't make it into the window, TalkType tells you instead
  of failing silently. It's saved in Recent Dictations so you can paste it.
- The Voice Commands window and Help were behind. They never mentioned "no
  wait" or "scratch that" for correcting yourself, and Help still talked about
  a red indicator and menu items that don't exist anymore. Both are caught up,
  and they say the commands are English words whatever language you dictate in.
- The download sizes for the Whisper models were about half of what they
  really are. Small said 244 MB and downloads 486 MB. They're the real numbers
  now, everywhere they show up.

## [0.14.1] - 2026-10-04

Mostly keyboard fixes, and a lot of them came from guelz testing on a Swiss
keyboard.

- Typing mode works on keyboard layouts other than US English now. It used to
  send US key positions, so on a German or Swiss keyboard Y and Z came out
  swapped and umlauts couldn't be typed at all. TalkType reads the layout you
  have on and presses the keys that layout actually uses, accented letters
  included. If the layout has no way to type something, like Latin words on a
  Ukrainian keyboard, that dictation gets pasted instead. (#8)
- On X11, TalkType read the first layout in your list instead of the one you'd
  switched to, so Ukrainian came out as a row of 9s. It reads the active one
  now, and on X11 it can paste the text a layout can't type, which it couldn't
  do before.
- Pressing F8 also reached whatever app you were in, so a terminal showed a
  stray "~". On KDE and GNOME your hotkeys stay with TalkType while dictation is
  on, and go back to being normal keys when you turn it off. GNOME needs the
  updated extension (version 14), and Check for Updates will offer it.
- Dictations are marked so clipboard managers like Klipper leave them out of
  their history. There's also a new option to put back whatever you'd copied
  before the dictation. It's in Preferences, Advanced, under Text Injection,
  and it's off by default because I like being able to paste a dictation again
  when it lands in the wrong window. (#7)

## [0.14.0] - 2026-10-03

Parakeet can use your graphics card now, and dictating into a terminal works
on a lot more desktops.

- With the device set to Vulkan (any GPU), Parakeet runs on the graphics
  card. On my RTX 4070 Super a minute of talking takes about 0.2 seconds
  instead of 2, and it's just as accurate. Choosing Vulkan in Preferences
  downloads a copy of Parakeet made for the graphics engine (669 MB) and
  checks that your graphics card is really faster than your processor
  before it switches. The processor copy stays, so if the graphics card ever
  has trouble, TalkType goes back to it.
- Terminals need Ctrl+Shift+V to paste, so TalkType has to know when you're
  in one. That only worked on GNOME and KDE. Now it also works on Sway, i3,
  Hyprland and niri, and on X11 desktops like XFCE, MATE and Cinnamon.
  Hyprland is the one I couldn't try on a real machine, so if you're on
  Hyprland I'd like to hear whether dictating into a terminal works for you.
- Ghostty, GNOME Console, xfce4-terminal, Guake and more than a dozen other
  terminals were missing from TalkType's list and got the wrong paste. That's
  fixed on every desktop.
- On Vulkan, clicking OK in Preferences never closed the window. That's been
  there since 0.12.0 and it's fixed. The Device dropdown also closes now
  before the speed check pops up, instead of staying drawn on top of it.
- On the first-run screen, the Full and Light choices for an NVIDIA card
  stayed greyed out until you ticked the box above them, so it looked like
  Light couldn't be picked. Picking either one ticks the box for you now.
- A quick tap of the key with nothing said doesn't get typed out anymore.
  Parakeet would sometimes hear "Thank you." in that fraction of a second of
  background noise.
- Help has a link to the TalkType Discussions page, for questions or just
  telling me how it's going.

## [0.13.1] - 2026-10-03

The Performance presets know about Vulkan now.

- Picking Most Accurate from the tray menu used to need NVIDIA's CUDA
  libraries, and without them it either offered the 4.4 GB download or said
  it couldn't be done. Now an NVIDIA card gets the same Light (Vulkan) or Full
  (CUDA) choice as setup, and AMD or Intel graphics get offered Vulkan.
- If you're already set up with Vulkan, picking Balanced, Quality or Most
  Accurate keeps you on Vulkan. Before, it quietly moved you back to the
  processor because it didn't find CUDA.

## [0.13.0] - 2026-10-03

A much lighter way to use an NVIDIA graphics card.

- Until now, using an NVIDIA card meant downloading NVIDIA's CUDA libraries,
  about 1.4 GB. The Vulkan engine from 0.12.0 works on NVIDIA cards too, and
  on my RTX 4070 Super it was just as fast as CUDA: half a second for 11
  seconds of speech with the Large model, either way. It's a 24 MB download.
- When TalkType first sets up and finds an NVIDIA card, you now get to pick:
  Full (CUDA, 1.4 GB) like before, or Light (Vulkan, 24 MB). Full is still the
  default for now, since it's been in use a lot longer.
- In Preferences the device is now called Vulkan (any GPU), and it shows up
  on NVIDIA, AMD and Intel. If you have a graphics card plus graphics built
  into the processor, it uses the card.
- Picking the Large model without CUDA now offers Light (Vulkan) or Full
  (CUDA), instead of only the 4.4 GB CUDA download. The Light route is about
  1 GB all in, because the Large model is smaller in Vulkan's format too.
- If you're on AMD or Intel graphics, picking the Large model now offers to
  set up Vulkan, instead of saying it can't be done.

## [0.12.0] - 2026-10-03

TalkType keeps score now, if you want it to, and Whisper can use AMD and
Intel graphics.

### AMD and Intel graphics
- Until now only NVIDIA graphics cards could speed up the Whisper models. If
  your computer has AMD or Intel graphics, there's a new choice under Device
  in Preferences: AMD / Intel graphics.
- Picking it downloads a small graphics engine (24 MB) and the model in the
  format that engine uses, then times your graphics chip against your
  processor. TalkType only switches if the graphics chip is clearly faster,
  and tells you the numbers either way. The graphics built into some desktop
  processors is too small to help, and in that case it says so and keeps
  using the processor.
- Laptops with recent AMD or Intel graphics, and separate AMD or Intel
  graphics cards, are where this helps most.
- Parakeet isn't affected. It already runs fast on the processor.

### Your Stats
- Pick Your Stats from the tray menu (or Preferences, Stats tab) to see how
  many words you've dictated today, in the last 7 days and all time, how many
  dictations that was, how long you spent dictating, and about how much time
  it saved you over typing.
- There's a chart of the last two weeks, and it tells you how much faster you
  dictate than you type. Most people talk a lot faster than they type.
- Type in your own typing speed if you know it. Time saved goes by that
  instead of the usual 40 words a minute, so a fast typist doesn't get told
  they saved more time than they did.
- It only keeps the numbers, on your computer. It never saves what you said.
- You can turn it off or reset it from the same tab.

## [0.11.2] - 2026-10-02

A couple of fixes I found while testing Fix a Word on GNOME.

- If you set TalkType up before 0.10.1, launch at login might still be
  pointing at the AppImage you first downloaded, usually the one sitting in
  your Downloads folder. That means it started an old version at login, or
  nothing at all if you'd cleaned out Downloads, and on Ubuntu 26.04 that old
  version doesn't start at all. TalkType now notices this when it starts and
  points launch at login at the installed copy in ~/AppImages instead. If
  you turned launch at login off, it leaves it off.
- GNOME users: if TalkType's tray restarted while dictation kept running, the
  panel menu could stop working properly, Fix a Word included, and the panel
  icon could stop showing when you're recording. Fixed.
- The message you get when there's nothing to fix yet now points you to the
  right place in the menu.

## [0.11.1] - 2026-09-29

A small one, nothing changes in how TalkType works.

- The AppImage now has update information built in, so if you use
  AppImageUpdate or a manager like Gear Lever or AppImageLauncher, it can
  update TalkType for you and only downloads the parts that changed.
  TalkType's own Check for Updates works the same as before.

## [0.11.0] - 2026-09-29

You can teach TalkType words it keeps getting wrong now.

### Fix a Word
- If TalkType keeps writing "bamboo studio" when you mean BambuStudio, open
  Fix a Word from the tray menu. Pick the dictation, click the wrong word (or
  drag across a few), type the right spelling and click Always fix this. From
  then on it gets it right in every dictation.
- It works with every speech model, Parakeet included, because it fixes the
  words after they're heard.
- Your fixes show up in Preferences under Commands, where you can edit or
  remove them. There's a Fix a Word button there too.
- It warns you before you "fix" an everyday word like "four", since that
  would change it every single time you say it.
- If you want to paste the corrected sentence over the one that came out
  wrong, it can copy that for you too.

### Also
- If Preferences was already open behind another window, picking it from the
  tray again did nothing, and it looked like it wasn't opening at all. It
  comes to the front now. Same for Voice Commands and Fix a Word.
- Saving in Preferences could wipe out a voice command that was added while
  Preferences was open. Fixed.
- The text in Preferences was small in a few places and hard to read. It's
  normal size now.
- The smart quotes option in Preferences was missing the quotes it's supposed
  to show as an example.
- Preferences no longer shows GNOME extension settings on desktops that
  aren't GNOME.

## [0.10.3] - 2026-09-26

One more fix for systems that were missing a library.

### Fixes
- If your system didn't have PortAudio installed, the library TalkType uses to
  hear your microphone, TalkType popped up a window asking you to install it.
  A copy of PortAudio comes inside the AppImage now, along with the JACK
  library it needs, so it just works. If your system does have PortAudio,
  TalkType keeps using that one like it always has.

## [0.10.2] - 2026-09-26

The AppImage should now start on more systems.

### Fixes
- On Ubuntu 26.04 the AppImage wouldn't start at all unless you ran it with a
  special flag, and the menu entry and launch at login just silently did
  nothing. It was built with an old tool that needs a library called libfuse2,
  and 26.04 doesn't ship it anymore. It's built with the current tool now,
  which doesn't need libfuse2. I tested it on a clean 26.04 and it starts
  normally. It's also a bit smaller, 124 MB instead of 139.
- If your system didn't have the tray icon library (libayatana-appindicator3)
  installed, TalkType crashed as soon as it started. That library comes inside
  the AppImage now, and in the .deb and .rpm too.

## [0.10.1] - 2026-09-26

Mostly a fix for a stuck key I ran into while testing in a VM.

### Fixes
- Holding the dictation key could leave your desktop thinking that key was
  still held down, and it got worse by one every time you dictated. Most apps
  never notice. But a virtual machine window, a remote desktop session or a
  game does notice, and it starts repeating the key by itself. With F8 that
  meant a VM terminal filling up with tildes. TalkType now tells the desktop
  the key came back up before it takes over the keyboard, so it never gets
  out of step. If you already have a stuck key from an older version, logging
  out and back in clears it.
- Launch at login was pointing at whatever AppImage you ran setup from, which
  is usually the one sitting in Downloads. Clean out Downloads and TalkType
  quietly stopped starting at login. It points at the installed copy in
  ~/AppImages now.
- If you use Parakeet, the Device line in the menu says CPU now. Parakeet
  always runs on the CPU, so it was wrong for it to say cuda.
- The AI cleanup engine could get left running in the background after
  TalkType closed, sometimes for hours, holding on to about a gigabyte of
  memory. It gets shut down properly now, and anything left over from before
  gets cleaned up the next time TalkType starts.
- The welcome screen and the model tooltip in Preferences mention Parakeet
  now, not just Whisper.

## [0.10.0] - 2026-09-26

A hands-free option for the toggle key.

### Hands-free
- **Double-tap F9 (or whatever your toggle key is), talk, and just stop
  talking.** After a couple of seconds of quiet the recording ends and your
  text gets typed. No second key press needed. A short high beep lets you
  know the double-tap took.
- **A single tap works exactly like before.** It keeps recording until you
  tap again, however long you pause to think. So if you dictate long stuff,
  nothing changes for you unless you double-tap.
- It waits until you've actually started talking, a cough or a click doesn't
  count, and it learns how noisy your room is as it goes.
- It never cuts anything off the start or middle of what you said. The only
  audio it drops is the quiet bit at the end after you stopped.
- Off until you turn it on in Preferences under General, right below the
  toggle key. You can set the quiet time anywhere from half a second to ten
  seconds. Hold-to-talk isn't affected at all.

### Also
- On the Flatpak, if a toggle recording ended some other way (like pressing
  Esc), the next press of the toggle shortcut could do nothing. Fixed.

## [0.9.0] - 2026-09-26

New Dictation Cleanup options, and a handful of fixes for things that could go
wrong when a speech model wasn't downloaded yet.

### Dictation Cleanup
Both of these are off until you turn them on, in Preferences under Advanced.

- **Remove "um", "uh" and repeated words.** "Um, so the the van is ready"
  comes out as "So the van is ready". It's instant and there's nothing to
  download. It leaves alone the doubles people actually mean, like "that
  that" or "no, no, no".
- **Fix self-corrections with AI.** Say "order two boxes of screws, no wait,
  three boxes" and you get "Order three boxes of screws." A small AI model
  runs on your own computer to do it. It's a one-time 1.1 GB download when
  you turn it on, and it uses your graphics card if you have one (NVIDIA, AMD
  or Intel) or your processor if you don't.
- The AI only ever sees sentences where you corrected yourself, and TalkType
  doesn't just trust what it sends back. If the answer changes anything
  besides the correction, like rewording something or answering a question
  you dictated, it gets thrown out and your words go in exactly as you said
  them.

### Fixes
- **Cancel now means cancel.** If TalkType starts up and your speech model
  isn't downloaded, it asks first. On computers with an NVIDIA card, clicking
  Cancel was ignored and it downloaded anyway.
- **No more crash after that download.** When the model had to be downloaded
  at startup, the dictation service crashed right after the download
  finished.
- **Cancelling no longer leaves you without dictation.** TalkType switches to
  a model you already have, tells you which one, and keeps going. It only
  stops if you have no model downloaded at all.
- **Picking a preset or a text injection mode from the tray restarted
  dictation twice**, and briefly switched back to what you had before. It's
  once now.

## [0.8.0] - 2026-09-26

TalkType can now use NVIDIA's Parakeet model instead of Whisper. If you don't
have an NVIDIA graphics card this is the one to try. It's about as accurate as
Whisper large-v3, which was never usable without a GPU, and it runs on a plain
processor in well under a second.

### Parakeet
- New model choice in Preferences and on the first-run setup screen, and a new
  "Fast & Accurate" preset under Performance in the tray and the GNOME menu.
- It's a 670 MB download, same progress bar as the Whisper models. Nothing
  downloads unless you pick it.
- It handles English and 24 European languages and figures out which one you're
  speaking. It doesn't do Chinese, Japanese, Korean, Arabic and so on, so stick
  with a Whisper model for those.
- It always runs on the processor, even if you have an NVIDIA card, because it's
  already fast there.
- Spoken punctuation, custom commands and undo all work the same as with Whisper.

### Recent Dictations
- New "Recent Dictations" submenu right under Restart Service. It holds your last
  20 dictations. Hover over one to read the whole thing and click it to copy it,
  then paste wherever you want. Handy when a dictation lands in the wrong window
  or nowhere at all.
- The list is kept in memory only. It never touches the disk and it's gone when
  you log out. There's a Clear History item at the bottom if you want it gone
  sooner.
- In the GNOME panel menu each entry shows the first couple of lines and one
  click copies it.

### Also
- The last setup screen now has a link to the Discussions page. I'd like to hear
  how TalkType is working for people, good or bad.
- The GNOME extension is now version 10.

## [0.7.4] - 2026-09-05

Dictation into a terminal now works on KDE. It previously did nothing at all —
no text, no error, and TalkType played its usual "finished" beep as though it had
worked.

### Dictating into a terminal
- **Text now actually appears.** Terminals need Ctrl+Shift+V; plain Ctrl+V means
  something else entirely at a shell prompt, so nothing was inserted. TalkType
  knew this and had always sent the right keys — but only on GNOME, because the
  GNOME extension was the only thing that ever told it which window you were
  typing into. On KDE it never knew, so it always guessed "not a terminal".
  TalkType now asks KWin directly, so KDE gets the same treatment GNOME always
  had.
- **"new line" and "new paragraph" work in a terminal too.** Terminals have no
  "soft" Enter — Enter runs the command — so the keystroke TalkType sends for a
  line break was simply ignored and everything ran together on one line. In a
  terminal the line break is now part of the pasted text instead, which terminals
  insert normally. Everywhere else is unchanged: in a chat box a real line break
  would send your message, so those still get the keystroke.
- **Dictating into Claude Desktop is more reliable on KDE**, for the same reason —
  TalkType can now recognise it and use the input method that works with it.

### Note for terminal users
The line break relies on your shell's "bracketed paste" setting, which is on by
default in current versions of bash and zsh. If you have deliberately turned it
off, a dictated line break will run the command at that point instead of breaking
the line. Only affects dictation containing "new line" aimed at a terminal.

### Also
- Terminal recognition no longer depends on exact capitalisation, so terminals
  are identified consistently however your desktop reports them.

## [0.7.3] - 2026-09-05

This release is about settings that said they had been applied when they hadn't.
Several things you change in Preferences were never reaching the running
dictation service, and TalkType told you they had.

### Settings you change now actually take effect
- **Changing your hotkey works immediately again.** Picking a new record key (or
  switching between hold and toggle) saved correctly but the running service
  kept listening on the old key, with no hint anything was wrong. It now takes
  effect right away, and the old key stops working — as it always should have.
- **Custom voice commands take effect on your next dictation.** Adding or editing
  a command used to need a service restart; the Commands tab said so, while the
  Apply dialog claimed the opposite. No restart is needed now, and the tab says
  what is true.
- **Switching microphone actually switches microphone.** Choosing a different mic
  applied to the settings file but not to the running service, so dictation kept
  recording from the old device until the next restart.
- **Turning the auto-timeout on or off is respected immediately.** Unticking it
  used to leave the service still shutting itself down after the old interval.

### Custom commands are easier to get right
- **A command with a number in it now works either way it is heard.** Speech
  recognition decides on its own whether you said "one" or "1", and it is not
  consistent — so a command typed as "test phrase one" would quietly fail
  whenever it came through as "test phrase 1". Both spellings now match.

### Fixed
- **Cancelling a model download no longer leaves the wrong model saved.** If you
  picked a new model and cancelled or lost the download, Preferences kept the new
  name while the service went on using the old one — and trying again reported
  "your changes are already in effect" without switching.
- **Quitting no longer risks closing other TalkType windows.** The quit action
  matched too broadly and could take down the tray and Preferences along with the
  dictation service.
- **Dictating into Claude Desktop works again.** The app changed its identifier,
  so the workaround that makes text appear reliably in it had stopped running.
  (GNOME only — see below.)
- **Text typing can no longer hang forever** on setups that use `wtype`, and a
  package update that gets stuck waiting on your package manager now reports back
  instead of leaving the window frozen.
- **The update check no longer reverts settings.** Its once-a-day check could
  quietly undo anything you changed in Preferences while it was running.

### GNOME
- **Ready for GNOME 51.** The panel extension now declares support for GNOME 51,
  which ships on 16 September. Without this the extension would be disabled and,
  because stock GNOME has nowhere to show the fallback icon, you would have been
  left with no TalkType icon at all.

### Known limitation
- Terminal paste and the Claude Desktop fix rely on knowing which window has
  focus, which only the GNOME extension currently reports. On KDE and other
  desktops they stay inactive; support for those desktops is in progress.

## [0.7.2] - 2026-08-19

A small polish release for the AppImage, `.deb`, and `.rpm` builds. (A sandboxed
Flatpak edition is on its way to **Flathub** — see the README.)

### Fixed
- **The recording-indicator color picker now shows a visible checkmark** on the
  white and other light-colored swatches, so you can tell which color is selected.
- **Scrolling a Preferences or setup window no longer stalls** when the pointer is
  over a dropdown — the page scrolls as expected and the dropdown value is left
  alone (instead of you having to move the mouse off the dropdown first).

### Changed
- **Clearer update wording on `.deb`/`.rpm` installs:** the Updates tab now says
  plainly that TalkType downloads *and* installs updates for you (with your
  password), rather than implying you have to update through your distro yourself.

## [0.7.1] - 2026-08-16

This release fixes how TalkType updates itself, so that updating works correctly
no matter how you installed it — and makes the whole update experience
consistent across every desktop.

### Updating now matches how you installed
- **`.deb` / `.rpm` installs update through your package manager, in one click.**
  Before, "Check for Updates" on a Fedora or Debian install tried to download and
  run an AppImage — which failed with a confusing `libfuse.so.2` error and left
  you stuck. Now TalkType knows it was installed as a package: it downloads the
  new package, asks for your password once, and installs it properly with your
  system's own tools, so dependencies stay correct.
- **Arch (AUR) installs are pointed to the AUR helper** (`yay -S talktype-appimage`)
  instead of trying to update the wrong way.
- **AppImage installs keep updating in place**, exactly as before.
- TalkType picks the right method automatically based on how you installed — you
  don't have to think about it.

### One clear, consistent update window
- **"Check for Updates" goes straight to a single window** with your choices —
  Download & Install, or View on GitHub — instead of *also* opening the
  Preferences window on top of it.
- **The GNOME panel menu and the system-tray menu now behave identically.** Both
  open the same window; neither detours through Preferences.
- **The automatic daily check shows that same window** when an update is found,
  instead of a notification that was easy to miss.

### Fixed
- **TalkType now reliably restarts after an update.** The old restart could leave
  the app half-started and unresponsive — menus and windows would stop opening.
  It now shuts down cleanly and launches a fresh copy.
- **About, Help and Voice Commands windows now always open.** On some Wayland
  setups they could silently fail to appear.
- **The update window no longer hides the About / Help / Voice Commands windows**
  behind it.

## [0.7.0] - 2026-08-15

This release is about getting TalkType onto your computer the normal way and
making the very first run work reliably — whichever Linux you use.

### Install it the way your distribution expects
- **New `.deb` package** for Debian, Ubuntu and Linux Mint: `sudo apt install ./talktype_*_amd64.deb`
- **New `.rpm` package** for Fedora, RHEL and openSUSE: `sudo dnf install ./talktype-*.x86_64.rpm`
- **The Arch (AUR) package now pulls in the library it needs** so it no longer fails to start on a clean install.
- Each package adds a `talktype` command and an Applications menu entry and brings its own copies of the helper tools — nothing to install by hand first.

### Less than half the size it was
- **The download dropped from 306 MB to 135 MB.** TalkType was shipping PyTorch, an enormous library it never actually used — transcription runs on faster-whisper, and GPU acceleration uses its own CUDA libraries. Removing it cut ~170 MB with no change to how anything works, on CPU or GPU.

### A first run that just works, then gets out of your way
- **TalkType now starts itself when you log in.** After setup it's simply there in your system tray, ready — no launching it by hand. You can turn this off in Preferences → General, and the final setup screen tells you so.
- **The restart reminder waits until the end.** Some permissions only take effect after a restart, but you're now reminded once at the very end of setup — with a **"Restart Now"** button — instead of being nudged to reboot in the middle, before setup is finished.
- **On GNOME, the panel icon now appears on its own** after you install the extension and restart. Previously the extension was installed but never actually switched on, so there was no icon and no clue why.
- **If setup can't finish cleanly, it tells you** and doesn't leave you stuck part-way through.

### Fixed
- **TalkType would not start at all on Fedora.** The tray was built against an old system library Fedora doesn't ship, so the app quit the moment it launched. It now uses the current, maintained library every supported distribution provides.
- **Hotkeys did nothing on Fedora, with no error to explain why.** First-run setup checked only whether TalkType could *type*. On Fedora that permission is granted automatically while permission to *read your keyboard* is not, so setup was skipped and no key could ever be detected — while the app looked healthy. Setup now checks both, and says so plainly if it can't read the keyboard instead of failing silently.
- **Setup told you to log out when that often isn't enough.** A background session can keep old permissions alive, so hotkeys would still do nothing. It now tells you to restart, everywhere it asks.
- **Setup could run all over again after a restart.** Rebooting from the last setup screen could leave onboarding un-finished, so the next launch started the whole wizard over. It now records that setup is done before restarting.
- **Scrolling the mouse wheel over the model dropdown changed your model** — and could land on a GPU-only model and pop an error you never asked for. The dropdown now ignores the wheel, and the model you pick is always the one you get.
- **About and "Check for Updates" windows ignored your dark theme**, showing up light while the rest of the app was dark. They now match.
- **The setup window was taller than some screens**, leaving its buttons unreachable. It now fits the screen and scrolls when it has to.
- **Preferences could not be scrolled with the mouse wheel** over dropdowns and sliders.
- **The splash icon was missing** on installed (non-AppImage) versions.
- **"Check for Updates" flashed its result and vanished** before it could be read. The result window now stays until dismissed.
- **Some installed files had the wrong permissions**, so TalkType could fail to start for anyone but the user who installed it.

## [0.6.2] - 2026-08-14

### The recording indicator can now look four different ways
- **Alongside the original glowing orb, there are three new styles that react to your voice as you speak**: a Waveform, Frequency bars, and a Radial burst. Choose one under Preferences → Audio.
- **One colour control governs every style.** Match your desktop's accent colour, or pick your own from a colour picker that opens the moment you choose "Custom colour". The classic cyan is the first preset swatch, and a "Reset to classic cyan" link puts the original colour back in one click.
- **A soft dark backing** (Off / Soft / Medium / Strong) keeps the waveform, bars and radial styles readable over any wallpaper. The orb has its own background and ignores this — the setting greys out while the orb is selected, so that's clear at a glance.
- **A sensitivity slider** tunes how strongly the indicator reacts to your voice.
- All of these apply instantly, with no need to restart dictation.

### Your dictation stays private in the log
- **TalkType no longer writes what you dictate to its log file.** Previously every transcription was saved to the log in plain text, quietly building up a record on disk of everything you had said. The log now records only that a transcription happened and how long it was — never the words themselves.
- If you are troubleshooting a dictation problem, full logging can be turned back on under Preferences → Advanced → Privacy. It asks you to confirm in a warning first, so switching it on is always a deliberate, informed choice.
- A **"Clear log now"** button wipes the existing log whenever you want.
- The Text Injection help text no longer claims the app can avoid typing into password fields — no Linux app can reliably detect them on Wayland, so the honest guidance is simply to avoid dictating into them.

### Settings apply without restarting the service
- **Changing settings in Preferences no longer restarts dictation.** Almost any change used to trigger a ten-second model reload; now only changing the model or device does. Everything else — the indicator, punctuation, timeouts and the rest — takes effect on your very next dictation.

### Fixed
- **The recording indicator ignored its position setting.** The dictation service was being started from two different places that did not agree on settings, so where the indicator appeared depended on which one launched it. It now launches from a single place and honours the position you chose.

## [0.6.1] - 2026-08-13

### Preferences styling
- **The Preferences window's stylesheet had never actually applied.** It was attached in a way that could not reach the widgets inside the window, so around 70 style rules covering buttons, tabs, text fields, switches, sliders and scrollbars did nothing at all — the window fell back to the plain system theme. Those styles now render.
- **Accent colours follow your desktop.** They were fixed to a blue that clashed with any system not using a blue accent. Highlights — the selected tab, section headings, focused text fields, switches and checkboxes — now use whatever accent colour your desktop is set to.

## [0.6.0] - 2026-08-13

The largest release so far: three months of reliability work across dictation,
settings, and text handling. Several features that were advertised but quietly
did nothing now actually work.

**GNOME users should update the extension too.** Its version number was stuck at
5 through five rewrites, so the app told everyone they were up to date and never
offered the update. This release fixes that, and the newer extension is required
for the Claude Desktop paste fix below to reach you.

### Every dropdown in the app was unusable on Wayland
- **Dropdowns closed the instant you released the mouse button** — so you could not pick a model on the first-run setup screen, or change the model, device, language or hotkeys in Preferences. Only click-and-drag selected anything, which is not how anyone expects a dropdown to work. TalkType forced itself onto XWayland for the whole app, and under XWayland a GTK dropdown never latches open on a plain click. XWayland is now used only by the part that needs it (the recording indicator, which cannot position itself without it), so the windows you actually click run natively on Wayland.
- **Dropdown lists opened on top of the row above them** instead of below the button, which read as a rendering glitch. They now drop down as an ordinary list.

### Recording indicator position, and other desktops
- **The recording indicator's position could not be changed on Wayland.** The position dropdown and both offset boxes were greyed out with a note saying positioning "requires the GNOME extension". That was never true — positioning has nothing to do with the extension, and it works on any desktop that has XWayland, including KDE Plasma. The controls are now enabled whenever positioning genuinely works, and the warning only appears when it genuinely cannot.
- **"Restart Info" stayed clickable on desktops that are not GNOME**, where it explained how to press Alt+F2 and restart GNOME Shell — advice for software that isn't running. It is now greyed out alongside Install and Uninstall.
- **TalkType no longer refuses to dictate on systems without XWayland.** The dictation service asks for XWayland so the indicator can position itself, but now falls back to native Wayland instead of failing to start, giving a centred indicator rather than no dictation at all.

### Model and preset choices
- **The first-run setup screen offered fewer models than Preferences.** "Base" was missing from setup entirely, so new users picked from four models and later found five, with nothing indicating one had been hidden. Both screens now build from one list, and the models are ordered by size in both.
- **"Battery Saver" could never show as the selected preset in the GNOME menu.** It and "Fastest" are both tiny/CPU, and the extension compared only the model and device, so the first match always won. The setting applied correctly; only the dot was wrong. The extension now distinguishes them the same way the tray does.

### Onboarding
- **Added an "Open Preferences" button to the final setup screen**, so the settings are one click away instead of only being described in text.

### Dictation reliability
- **Hotkey silently stopped working after a USB blip, wireless-receiver glitch, or resume from suspend** — keyboards were detected once at startup and never again, so a device that dropped and came back was gone for the life of the process. TalkType now rescans every 3 seconds while idle. It never rescans mid-recording, which would let the hotkey leak into the app you're typing into.
- **System-wide keyboard and mouse lockups during recording** — TalkType takes an exclusive grab on input devices while recording. Several error paths lost the handle needed to release them, leaving the keyboard dead everywhere until the app was killed. Every exit path now releases, including when the microphone is busy, unplugged, or was changed over USB.
- **A keyboard unplugged mid-sentence left recording stuck on**, which also disabled the auto-timeout and the stranded-grab safety net.
- **The hotkey test in Preferences detected nothing** and pegged a CPU core while open.
- **The hotkey test could permanently disable GNOME's Alt+F8 / Alt+F7** window resize and move shortcuts — as a saved setting that survived reboots, with nothing pointing back at TalkType as the cause.
- **The hotkey dropdown showed F8 while the saved hotkey was actually blank**, so clicking OK saved a blank hotkey. The one screen you'd use to fix dead dictation couldn't fix it.

### Your settings stay put
A whole class of "TalkType reset itself and dictation stopped working" faults:
- **A microphone with a quote mark in its name wiped every setting**, hotkey included. A blank hotkey means dictation is silently dead.
- **An unreadable config file (wrong permissions) was mistaken for a damaged one and overwritten** — turning a working setup into a fresh install with nothing to recover from. An unreadable file is no longer treated as a damaged one.
- **Repairing a damaged config destroyed the backup it had just recovered from.**
- **A single transient read error could cache defaults and write them over a perfectly good settings file** five seconds after launch.
- **Custom commands were deleted** on any Apply in Preferences if the commands file was damaged.
- **TalkType's three processes could truncate each other's settings file** when writing at the same time.
- **Tray changes made while Preferences was open** are no longer discarded on Apply/OK.

### Text corrections
- `report.pdf` no longer becomes "report. Pdf" — filenames are protected.
- "meet at 9 a.m. tomorrow" no longer becomes "9 AM Tomorrow".
- "8 a.m. Tuesday" is no longer split into two sentences before a proper noun.
- "use it, i.e. the new one" no longer becomes "I.e.".
- "2024 was a good year" no longer becomes "2024 Was a good year" — same for prices, and email addresses are no longer capitalized.
- "here is the plan:" no longer collects a stray full stop.
- Silence no longer produces a lone ".".
- **"Ensure period at end of sentences" now works when unchecked** — it previously did nothing at all.
- Any dictation ending in "subscribe" no longer loses the word.
- Decimals, prices and abbreviations ("3.5", "$19.99", "U.S.") stay intact.
- After "undo that", the next words keep their capitals — "NASA" no longer becomes "nASA".
- **"Undo that" could delete an extra sentence** — often the whole dictation — when the previous sentence ended inside a quote or bracket. Those backspaces land in your live document, so this one mattered.

### Voice commands
- **A backslash in a custom command's replacement crashed every dictation**, even when that command's trigger phrase wasn't spoken.
- **One custom command could rewrite another's output.** Replacements are now final.
- **"delete everything" / "clear all"** wipes the whole input field.
- **"delete last 3 words"** — counted undo, using digits or number words, for words, sentences and paragraphs.
- "em dash" works again; "return" and "tab" no longer false-trigger mid-sentence.

### Text injection
- **Injection reported success even when it failed.** The two worst outcomes of that: the wrong text landing in your document, and the undo buffer recording text that never arrived — so a later "undo that" backspaced over writing you'd typed yourself.
- **On an X11 login, paste could insert whatever you'd copied earlier** — a URL, a password, a whole document — while reporting success. It now falls back to typing.
- **A failure partway through a long dictation** no longer leaves a partial copy followed by a complete second copy.
- **Claude Desktop paste works again.** An Electron update started rejecting synthetic Ctrl+V; affected apps are now routed to a fast type path. Within it, "tab" no longer submits the chat mid-dictation.
- Pasting no longer waits on two unbounded 25-second timeouts between releasing the hotkey and the text appearing.

### Features that didn't actually work
- **Changing the model from the tray or GNOME menu did nothing.** The change was written to a file the app has never read, and was gone by the restart it told you was required.
- **Model downloads failed in full if any single file failed** — including `README.md`, which is never loaded. A flaky fetch of a text file discarded a finished multi-gigabyte download.
- **"Battery Saver" could never show as the active preset** — the dot always jumped back to "Fastest".
- **"Launch at login" wrote its autostart file the moment you ticked the box**, so Cancel left it behind and the checkbox disagreed with reality from then on. It now applies on save.
- **Closing the download window left downloads running** with no window, no progress, and no way to stop them.
- **A failed CUDA download deleted the CUDA you already had** — including failures that happened before anything was downloaded.
- The tray no longer freezes for a second on Restart Service, or when switching presets.

### Security and integrity
- **The update check installed an AppImage whose checksum was missing** from a release that did publish checksums.
- **The GNOME extension installed an unverifiable zip** the same way — and that extension is JavaScript running in your shell. A missing checksum file (true of every release through v0.5.16) is now distinguished from a failed lookup.

### Under the hood
- The release build now fails loudly instead of shipping an AppImage whose PyTorch crashes on every machine without an NVIDIA card.
- Test suite grew from 223 to 361 tests.
- Removed two dead, non-working build scripts; the release toolchain is now tracked in the repository.

## [0.5.16] - 2026-05-09

### Bug Fixes
- **Words vanishing from longer dictations** — Disabled Whisper's VAD pre-filter that was trimming speech onsets after natural sentence-ending pauses. Phrases like "Eight hours later, we were standing in a kitchen with collapsed ceilings" no longer disappear after pauses. See [faster-whisper#925](https://github.com/SYSTRAN/faster-whisper/issues/925).
- **"period of time" mangled into "period. Of time"** — Command words like *period*, *comma*, *return*, *dash*, *quote* no longer get corrupted when used as ordinary English nouns. Phrases like "period of time", "in return", "tax return", "dash of salt", "great quote", and "comma operator" now transcribe correctly.
- **Standalone "i" not capitalized mid-sentence** — Whisper transcribes the pronoun "I" as lowercase when it appears mid-sentence; TalkType now automatically capitalizes it (also catches "i'll", "i'm", "i've", "i'd").
- Fixed *literal return* restoring as 'newline' instead of 'return'.
- Fixed time normalization to handle hours without minutes (e.g., "11 PM").

### New Features
- **Voice Commands Dialog** — Press Ctrl+Alt+V (configurable) to see a quick reference of all voice commands. Supports combo hotkeys.
- **Quoted Replacement Support for Custom Commands** — Custom commands can now use quoted strings for literal replacement (bypasses normalization).
- Enabled GitHub Discussions on the project repository.

### Improvements
- Increased Whisper `beam_size` from 1 to 5 (faster-whisper's default) for noticeably better decoding accuracy on the trade of ~0.5s extra inference time.
- D-Bus service refactor (internal).
- Added 18 new test cases for normalization patterns.

## [0.5.15] - 2026-03-22

### New Features
- **Performance Presets** — Choose from Battery Saver, Light, Balanced, Quality, or Most Accurate via the tray menu or GNOME extension
- **Unified CUDA + Model Download** — When selecting a preset that needs both CUDA libraries and a new model, a single download window handles both with clear progress bars and explanatory text
- **Smart Model Selection** — Large-v3 model is no longer grayed out; clicking it explains what's needed (CUDA download for NVIDIA users, or "NVIDIA required" for AMD/Intel) and offers to set it up

### Improvements
- **Onboarding** — Streamlined Setup Complete page with constrained model picker width, shorter labels, and dynamic button text ("Download and Get Started!" vs "Get Started!" based on cache state)
- **Hotkey Test** — Redesigned to be phantom-proof: keys show yellow "Holding..." on press and green "✓ Working!" on release, eliminating false positives from synthetic key events
- **CUDA Crash Loop Prevention** — Performance presets now verify CUDA availability before saving device=cuda, preventing repeated crashes when CUDA libraries aren't installed
- **CPU Fallback** — If CUDA fails at runtime, TalkType automatically falls back to CPU and persists the change to config so it doesn't crash again on restart
- **Preferences Consistency** — Model and preset selection in Preferences now behaves identically to the tray menu (click-to-explain instead of grayed-out)

### Bug Fixes
- Fixed large-v3 model selection showing a blocking confirmation dialog instead of offering CUDA download
- Fixed CUDA download from tray icon using a thread-blocking function that froze the UI
- Fixed double confirmation dialog when downloading CUDA from the tray menu
- Fixed GTK auto-repeat flooding the hotkey test with hundreds of key events when holding a key
- Fixed phantom F8 key events from evdev service termination appearing as false "Working!" results

## [0.5.14] - 2026-03-21

### Improvements
- Bumped version for internal testing

## [0.5.13] - 2026-02-18

### New Features
- **Always-Active Dual Hotkeys** — F8 (hold-to-talk) and F9 (tap-to-toggle) are now both active simultaneously
- Added "Restart Service" menu item to tray and GNOME extension

### Bug Fixes
- Fixed welcome dialog hotkey test false-positive from GNOME's Alt+F8 window-resize keybinding
- Fixed crash after model download (Python 3.10 f-string compatibility)
- Fixed "Setup Complete" screen text alignment

### Performance
- Config file cached — only re-read when changed on disk
- Regex patterns in auto-punctuation engine precompiled at startup

## [0.5.12] - 2026-02-17

### Bug Fixes
- Fixed audio device compatibility for non-standard sample rates

## [0.5.11] - 2026-02-13

### Bug Fixes
- Improved dictation accuracy and hallucination filtering
- Fixed longer paragraphs losing middle sentences during dictation
