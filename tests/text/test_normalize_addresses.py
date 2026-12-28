"""Email and web addresses said aloud (normalize_text, prepare_text): joined
into one where they are addresses, and ordinary sentences with "at" or
"dot" in them left alone."""
import pytest

from tuxtalk.service import live_settings as live
from tuxtalk.text.normalize import LINE_BREAK, normalize_text

# The email rule turns "name at domain.tld" into name@domain.tld. Country
# endings like .no .it .in .my .us are also English words that start sentences,
# so "Look at this. My car broke." must not become "Look@this.My car broke."
# A space around the dot may only count for endings that can't be words.
@pytest.mark.parametrize("said", [
    "Meet me at three. No wait, four o'clock.",
    "Look at this. My car broke.",
    "We met at church. It was nice.",
    "I'll be at home. In the morning I leave.",
    "We arrived at noon. Us and the kids.",
    "Stop at the bank. Es is closed.",
])
def test_sentence_after_at_is_not_an_email(said):
    assert "@" not in normalize_text(said)


@pytest.mark.parametrize("said, expected", [
    ("email john at gmail.com", "Email john@gmail.com."),
    ("email john at gmail. com", "Email john@gmail.com."),
    ("ron at example . org please", "ron@example.org please."),
    ("send it to ron at example.de", "Send it to ron@example.de."),
    ("Write to sales at acme.co today", "Write to sales@acme.co today."),
])
def test_spoken_email_addresses_still_join(said, expected):
    assert normalize_text(said) == expected


# The space-after-the-dot fix for email endings must not run on all text, or a
# sentence starting with "Net", "Co" or "De" gets glued to the one before it.
@pytest.mark.parametrize("said", [
    "That's it. Net profit was up.",
    "I left early. Co-workers stayed.",
])
def test_tld_space_fix_only_touches_email_addresses(said):
    out = normalize_text(said)
    assert ". " in out and ".net" not in out.lower() and ".co" not in out.lower()


def test_tld_space_fix_still_joins_a_split_address():
    assert normalize_text("write to john@gmail. Com today") == "Write to john@gmail.com today."
    assert normalize_text("mail a@b. co. uk now") == "Mail a@b.co.uk now."
    assert normalize_text("mail a@b. Co. Uk now") == "Mail a@b.co.uk now."
    assert normalize_text("write to john@gmail. Net today") == "Write to john@gmail.net today."


# The space-fix must not take every country ending (it, in, my, no, us) across
# a spaced dot, or the sentence after an address is glued into it:
# "john@gmail.com. It was great" -> "john@gmail.com.it was great".
@pytest.mark.parametrize("said, expected", [
    ("send it to john@gmail.com. it was great",
     "Send it to john@gmail.com. It was great."),
    ("reach me at bob@work.com. my phone is off",
     "Reach me at bob@work.com. My phone is off."),
    ("email john@gmail.com period No thanks", "Email john@gmail.com. No thanks."),
    ("write to anna@example.de. it is ok", "Write to anna@example.de. It is ok."),
    ("email bob at work dot com. no rush", "Email bob@work.com. No rush."),
    ("my email is john at gmail dot com period in the morning",
     "My email is john@gmail.com. In the morning."),
    # "Net" and "Gov" are endings too, but a finished address doesn't take
    # a second capitalized one.
    ("email bob@work.com. Net profit was up",
     "Email bob@work.com. Net profit was up."),
    ("email bob at work dot com. gov contracts too",
     "Email bob@work.com. Gov contracts too."),
])
def test_sentence_after_an_email_address_stays_a_sentence(said, expected):
    assert normalize_text(said) == expected


def test_missed_space_before_a_capital_is_still_a_sentence_break():
    """Endings are lowercase; "it.It" is a transcriber's missed space."""
    assert normalize_text("I like it.It was good") == "I like it. It was good."
    assert normalize_text("meet me at three.No wait") == "Meet me at three. No wait."


@pytest.mark.parametrize("said", [
    "look at github.com/ron",
    "we arrived at example.com",
    "the docs are at example.org",
    "I'm at example.net all day",
])
def test_an_ordinary_word_before_at_is_not_an_email_name(said):
    """In a spoken address the word before "at" is a mailbox name, never
    "look", "arrived" or "are"."""
    assert "@" not in normalize_text(said)


def test_mailbox_names_that_are_words_still_work():
    assert normalize_text("write to sales at acme.com") == "Write to sales@acme.com."
    assert normalize_text("email contact at example.org") == "Email contact@example.org."


# Parakeet writes a spoken "dot" in an address as the word about one time in
# three ("john at gmail dot com"), the rest as "gmail.com". Said the same way,
# it should come out the same way.
@pytest.mark.parametrize("said, expected", [
    ("Email me at john at gmail dot com.", "Email me at john@gmail.com."),
    ("Email me at John at Gmail dot com.", "Email me at john@gmail.com."),
    ("look at github dot com", "Look at github.com."),
    ("go to www dot example dot org for the details", "Go to www.example.org for the details."),
    ("write to sales at acme dot net today", "Write to sales@acme.net today."),
    ("the docs are at docs dot python dot org", "The docs are at docs.python.org."),
    ("visit example dot com for more", "Visit example.com for more."),
    ("my email is ron at example dot com if you need it", "My email is ron@example.com if you need it."),
])
def test_a_spoken_dot_in_an_address_becomes_a_dot(said, expected):
    assert normalize_text(said) == expected


@pytest.mark.parametrize("said", [
    "the dot com bubble burst in 2000",
    "it was a dot com company",
    "put a dot on the map",
    "connect the dots",
    "click the red dot",
    "dot com",
    "I remember the dot com days",
    "dot dot dot",
    "it was a big dot com company",
    "the early dot com days were wild",
    "we survived the old dot com crash",
])
def test_an_ordinary_dot_stays_a_word(said):
    out = normalize_text(said)
    assert ".com" not in out and ".on" not in out
    assert "dot" in out.lower() or out == "…" or out.startswith("…")


# Every dot in an address is protected, not only the one before the ending, so
# an address with more parts isn't split like a sentence ("www. Example.org").
@pytest.mark.parametrize("said, expected", [
    ("go to www.example.org for the details", "Go to www.example.org for the details."),
    ("the docs are at docs.python.org", "The docs are at docs.python.org."),
    ("email me at bob at mail.example.com", "Email me at bob@mail.example.com."),
    ("see news.bbc.co.uk", "See news.bbc.co.uk."),
])
def test_an_address_with_more_parts_stays_whole(said, expected):
    assert normalize_text(said) == expected


def test_a_missed_space_is_still_a_sentence_break():
    assert normalize_text("I left early.then I came back") == "I left early. Then I came back."


# Parakeet capitalizes a name ("John at gmail.com"), but an address is written
# in lower case, not "John@gmail.com".
@pytest.mark.parametrize("said, expected", [
    ("Send the plans to John at gmail.com.", "Send the plans to john@gmail.com."),
    ("Email me at John at Gmail dot com.", "Email me at john@gmail.com."),
    ("write to Sales at Acme. com today", "Write to sales@acme.com today."),
])
def test_a_spoken_address_is_lower_case(said, expected):
    assert normalize_text(said) == expected


# Parakeet writes a username after a spoken "slash" like a name ("github.com
# slash Ronb1964"), and the engine's capital isn't the user's: speech has none.
@pytest.mark.parametrize("said, expected", [
    ("My code is at github.com slash Ronb1964 if you want it.",
     "My code is at github.com/ronb1964 if you want it."),
    ("Go to Reddit.com slash r slash Linux now.", "Go to reddit.com/r/linux now."),
    ("Open https colon slash slash github dot com slash Ronb1964 please.",
     "Open https://github.com/ronb1964 please."),
    ("Try localhost colon 8080 slash Admin first.", "Try localhost:8080/admin first."),
], ids=["mid-sentence", "more parts", "after a scheme", "after a port"])
def test_a_spoken_path_loses_the_engines_capital(said, expected):
    assert normalize_text(said) == expected


@pytest.mark.parametrize("said, expected", [
    ("See github.com slash ronb1964 slash TuxTalk today.",
     "See github.com/ronb1964/TuxTalk today."),
    ("Read example.com slash FAQ first.", "Read example.com/FAQ first."),
    ("Open Github.com/Ronb1964/TuxTalk now.", "Open Github.com/Ronb1964/TuxTalk now."),
], ids=["inner capital", "all capitals", "written with its slashes"])
def test_a_path_spelled_with_capitals_on_purpose_keeps_them(said, expected):
    assert normalize_text(said) == expected


# An address said on its own goes into a To: box or an address bar (issue
# #44): it's the address alone, with no full stop after it. Its name is one
# word or words joined by spoken marks; "john doe at ..." could as well be
# "ssh john at ..." or "it's john at ...", which stay as they were.
def _whole(said, **kwargs):
    from tuxtalk.service.dictation_text import prepare_text
    return prepare_text(said, True, True, True, **kwargs, settings=live)


@pytest.mark.parametrize("said, expected", [
    ("Doe at gmail dot com.", "doe@gmail.com"),
    ("John no space doe at gmail dot com.", "johndoe@gmail.com"),
    ("John dot doe at gmail dot com.", "john.doe@gmail.com"),
    ("John.doe at gmail dot com.", "john.doe@gmail.com"),
    ("Jane underscore smith at example dot org", "jane_smith@example.org"),
    ("Doe at gmail. com.", "doe@gmail.com"),
    ("github dot com.", "github.com"),
    ("Www dot example dot org.", "www.example.org"),
    ("https://github.com/RonB1964/TuxTalk", "https://github.com/RonB1964/TuxTalk"),
    ("John@gmail.com.", "john@gmail.com"),
    ("https://example.com/Reset/AbC!", "https://example.com/Reset/AbC!"),
    ("Github.com slash Ronb1964.", "github.com/ronb1964"),
], ids=["one word", "no space", "dot", "written dot", "underscore", "spaced ending",
        "web address", "www", "a path keeps its capitals", "written with its @",
        "a path keeps its last mark", "a spoken path in small letters"])
def test_an_address_said_alone_is_the_address_and_nothing_else(said, expected):
    assert _whole(said) == expected + " "


# Parakeet half-joins a spoken "www" address (issue #61): the name and
# ending written as one ("youtube.com"), the "dot" after "www" a word,
# sometimes glued on, and "www" now and then with a fourth w.
@pytest.mark.parametrize("said", ["www dot youtube.com", "Www dot youtube.com.",
                                  "www dotyoutube.com", "wwww dot youtube.com",
                                  "wwwwdyoutube.com",
                                  "www dot youtube dot com", "www dot you tube dot com",
                                  "Www dot you tube.com."])
def test_a_half_written_www_address_alone_is_the_address(said):
    assert _whole(said) == "www.youtube.com "


def test_www_before_an_ordinary_word_and_an_address_stays_words():
    assert normalize_text("type www dot and example.com") == "Type www dot and example.com."


def test_a_half_written_www_address_joins_inside_a_sentence():
    assert (normalize_text("go to www dot youtube.com for the video")
            == "Go to www.youtube.com for the video.")
    assert normalize_text("wwwwdotgoogle dot com.") == "www.google.com."


@pytest.mark.parametrize("said", ["wwwdropbox.com", "wwwdocs.python.org"])
def test_an_address_glued_to_three_ws_keeps_its_own_d(said):
    """A bare "d" is a cut "dot" only after a fourth w: "www.ropbox.com"."""
    assert normalize_text(said).rstrip(".").lower() == said


@pytest.mark.parametrize("said", ["I am done period, it is time to go",
                                  "I am done full stop, it is time to go"])
def test_the_engines_comma_after_a_spoken_period_goes(said):
    """It typed "I am done. , it is time to go."."""
    assert normalize_text(said) == "I am done. It is time to go."


@pytest.mark.parametrize("said", ["the dot youtube.com sent", "put a dot github.com"])
def test_a_dot_before_an_address_after_an_ordinary_word_stays_a_word(said):
    assert "dot" in normalize_text(said)


@pytest.mark.parametrize("said", ["John Nospace doe at gmail dot com.",
                                  "john nospace doe at gmail dot com",
                                  "John no-space doe at gmail dot com.",
                                  "John No Space doe at gmail dot com."])
def test_no_space_joins_the_name_however_the_engine_wrote_it(said):
    """Issue #48: Parakeet often writes "no space" as one word, and the name
    came out "John Nospace doe@gmail.com"."""
    assert _whole(said) == "johndoe@gmail.com "


@pytest.mark.parametrize("said, typed", [
    ("New line John Nospace Doe at gmail.com.", LINE_BREAK + "johndoe@gmail.com"),
    ("New line, doe at gmail dot com.", LINE_BREAK + "doe@gmail.com"),
    ("New paragraph. Doe at gmail dot com.", LINE_BREAK * 2 + "doe@gmail.com"),
    ("New line new line github dot com.", LINE_BREAK * 2 + "github.com"),
])
def test_an_address_after_a_spoken_line_break_still_stands_alone(said, typed):
    """Starting a new line, then saying the address, gave it a full stop: the
    dictation as a whole wasn't the address alone."""
    assert _whole(said) == typed + " "


@pytest.mark.parametrize("said, typed", [
    ("return@example.com", "return@example.com "),
    ("Return at example dot com.", "return@example.com "),
    ("newline.com", "newline.com "),
    ("return.example.com", "return.example.com "),
    ("Return to.com.", "Return to.com. "),
    ("New line of.com.", "New line of.com. "),
], ids=["named return", "said return at", "newline domain", "return subdomain",
        "return to", "a new line of"])
def test_an_address_starting_with_a_command_word_is_still_the_address(said, typed):
    assert _whole(said) == typed


@pytest.mark.parametrize("said, typed", [
    ("My email.", "Ron@Example.com "),
    ("New line my email.", LINE_BREAK + "Ron@Example.com "),
])
def test_a_quoted_snippet_for_your_address_loses_the_engines_full_stop(monkeypatch, said, typed):
    """A real quoted snippet: the engine's full stop sits outside it."""
    monkeypatch.setattr(live, "commands", {"my email": '"Ron@Example.com"'})
    assert _whole(said) == typed


def test_a_snippet_holding_the_words_new_line_is_typed_as_written(monkeypatch):
    from tuxtalk.service import dictation_text
    monkeypatch.setattr(dictation_text, "apply_custom_commands",
                        lambda raw, settings: ("§CMDLIT_0§", {"§CMDLIT_0§": "New line Ron@Example.com"}))
    assert _whole("My email.").startswith("New line Ron@Example.com")


def test_german_line_breaks_before_an_address_with_german_commands(monkeypatch):
    monkeypatch.setattr(live, "command_language", "de")
    assert _whole("Neue Zeile john no space doe at gmail dot com") == LINE_BREAK + "johndoe@gmail.com "


def test_a_sentence_after_a_spoken_line_break_keeps_its_full_stop():
    assert _whole("New line please contact john at gmail dot com.") == (
        LINE_BREAK + "Please contact john@gmail.com. ")


def test_nospace_outside_an_address_stays_a_word():
    assert normalize_text("there is nospace left") == "There is nospace left."


@pytest.mark.parametrize("said, expected", [
    ("John doe at gmail dot com.", "John doe@gmail.com. "),
    ("It's john at gmail dot com.", "It's john@gmail.com. "),
    ("Please contact john at gmail dot com.", "Please contact john@gmail.com. "),
    ("We arrived at example dot com.", "We arrived at example.com. "),
    ("Wait.No.", "Wait. No. "),
    ("Dinner at eight.No.", "Dinner at eight. No. "),
    ("Put a dot here at example.com.", "Put a dot here at example.com. "),
    ("Send it to john dot doe at gmail dot com.", "Send it to john.doe@gmail.com. "),
], ids=["two words", "it's", "an instruction", "ordinary words", "a missed space",
        "a missed space after at", "a dot that's a word", "dot in a sentence"])
def test_anything_more_than_an_address_stays_a_sentence(said, expected):
    assert _whole(said) == expected


def test_a_snippet_for_your_own_address_gets_no_period(monkeypatch):
    """Help suggests a snippet ("my email") for your own address."""
    from tuxtalk.service import dictation_text
    monkeypatch.setattr(dictation_text, "apply_custom_commands",
                        lambda raw, settings: ("ron@example.com", {}))
    assert _whole("My email.") == "ron@example.com "


def test_a_quoted_snippet_for_your_address_is_typed_as_written_with_no_period(monkeypatch):
    from tuxtalk.service import dictation_text
    monkeypatch.setattr(dictation_text, "apply_custom_commands",
                        lambda raw, settings: ("§CMDLIT_0§", {"§CMDLIT_0§": "Ron@Example.com"}))
    assert _whole("My email.") == "Ron@Example.com "


def test_ssh_in_a_terminal_keeps_its_command():
    assert _whole("ssh john at example dot com", app_kind="terminal") == "ssh john@example.com "


def test_a_type_at_pause_phrase_may_be_part_of_a_sentence():
    """"Send it to" (pause) "john at gmail dot com.": the sentence's period stays."""
    assert _whole("John at gmail dot com.", whole=False) == "john@gmail.com. "


# Parakeet writes a spoken scheme, port and path as words (issue #61):
# "github.com slash ronb1964". Each is joined to the address it follows.
@pytest.mark.parametrize("said, typed", [
    ("The download is at example.org slash downloads.",
     "The download is at example.org/downloads."),
    ("Post it on reddit.com slash r slash Linux.", "Post it on reddit.com/r/linux."),
    ("See example dot com forward slash help.", "See example.com/help."),
    ("The link is https colon slash slash github.com.", "The link is https://github.com."),
    ("Open http colon slash slash localhost colon 3000 in the browser.",
     "Open http://localhost:3000 in the browser."),
    ("Check out Tuckstock.app for the details.", "Check out Tuckstock.app for the details."),
    # A path part named like a mark stays part of the path; a mark after it is a mark.
    ("Visit example.com slash comma today.", "Visit example.com/comma today."),
    ("Go to example.com slash docs comma then log in.", "Go to example.com/docs, then log in."),
    ("Open https colon slash slash GitHub.com slash ronb1964 please.",
     "Open https://github.com/ronb1964 please."),
    # After a scheme, a spoken "dot" joins before an ending that is also a word.
    ("The site is https colon slash slash tuxtalk dot app.", "The site is https://tuxtalk.app."),
    ("Read https colon slash slash bbc dot co dot uk today.", "Read https://bbc.co.uk today."),
])
def test_a_spoken_path_scheme_and_port_join_the_address(said, typed):
    assert _whole(said) == typed + " "


@pytest.mark.parametrize("said, typed", [
    ("github.com slash ronb1964 slash TuxTalk", "github.com/ronb1964/TuxTalk"),
    ("https colon slash slash github.com slash ronb1964", "https://github.com/ronb1964"),
    ("localhost colon 8080", "localhost:8080"),
    ("192.168.1.10 colon 8080 slash admin", "192.168.1.10:8080/admin"),
    ("http colon slash slash localhost slash docs", "http://localhost/docs"),
    ("192.168.1.10 slash admin", "192.168.1.10/admin"),
    ("localhost colon 9", "localhost:9"),
    # The engine's capitals: the host in lower case, and a path part's
    # first one, which speech can't have given it.
    ("Localhost colon 8080", "localhost:8080"),
    ("GITHUB.COM slash Ron", "github.com/ron"),
    ("https colon slash slash tuxtalk dot app", "https://tuxtalk.app"),
    ("Https colon slash slash Claude dot ai slash New", "https://claude.ai/new"),
    ("https colon forward slash forward slash www dot example dot me colon 8080",
     "https://www.example.me:8080"),
])
def test_an_address_with_a_path_or_port_said_alone_gets_no_period(said, typed):
    assert _whole(said) == typed + " "


def test_an_um_in_a_path_is_part_of_the_address(monkeypatch):
    monkeypatch.setattr(live, "remove_fillers", True)
    assert _whole("see example.com slash um today") == "See example.com/um today. "


@pytest.mark.parametrize("said, typed", [
    ("and slash or", "And slash or."),
    ("The ratio is 3 colon 1.", "The ratio is 3: 1."),
    ("localhost colon 99999", "Localhost: 99999."),     # no port is that high
])
def test_slash_and_colon_in_ordinary_words_are_typed_as_in_any_sentence(said, typed):
    assert _whole(said) == typed + " "


def test_a_scheme_with_no_host_after_it_makes_no_address():
    assert "://" not in _whole("I said https colon slash slash")


@pytest.mark.parametrize("said, typed", [
    # "App", "me" and "tv" are words too: with no scheme said, the words stay.
    ("Go to tuxtalk dot app", "Go to tuxtalk dot app."),
    ("I said https colon slash slash my dot thing", "I said https: slash slash my dot thing."),
])
def test_a_spoken_dot_with_no_address_ending_or_scheme_stays_a_word(said, typed):
    assert _whole(said) == typed + " "


@pytest.mark.parametrize("said", ["Read the news at bbc.co.uk", "Send it to the team at support.com",
                                  "Ask my brother at example.org"])
def test_a_name_after_the_or_my_is_no_mailbox(said):
    assert "@" not in _whole(said)


def test_a_name_after_another_word_is_still_a_mailbox():
    assert _whole("Email my friend john at gmail dot com") == "Email my friend john@gmail.com. "

