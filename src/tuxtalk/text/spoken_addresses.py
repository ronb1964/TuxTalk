"""
Email and web addresses in dictated text: "ron at gmail dot com" written as
ron@gmail.com, "https colon slash slash github.com" as https://github.com,
an address with a scheme, port or path held whole while normalize_text's
mark rules run, a dictation that is only an address told apart (typed with
no full stop, issue #44), and the gaps the punctuation passes open inside
one closed again.
"""
import re


# Country endings (.no .it .my .in .us ...) are also words that start
# sentences, so they only count written joined to the domain ("example.de");
# with spaces around the dot ("gmail. com") only endings that can't be words
# do. Otherwise "Look at this. My car" would become "Look@this.My car".
_EMAIL_TLDS_SAFE = "com|org|net|edu|gov|io"
_EMAIL_TLDS_ALL = (_EMAIL_TLDS_SAFE + "|co|uk|ca|de|fr|us|au|jp|cn|in|br|mx|ru|kr|es|it|nl|se|"
                   "no|fi|pl|cz|hu|ro|gr|pt|ie|nz|za|ae|il|tr|th|vn|ph|id|my|sg|hk|tw|"
                   "ar|cl|pe|info|dev|be|ch|eu|bg|app|ai|me|tv|at|dk")
# The same endings make "go to" a web address (address, below).
ADDRESS_ENDINGS = frozenset(_EMAIL_TLDS_ALL.split("|"))
# A name may be said with its marks between two of its words: "john dot doe",
# "jane underscore smith", "john no space doe" (as in Dragon). The speech
# model writes "no space" as one word as often ("Nospace", "no-space"), so
# the marks are looked up with spaces and hyphens taken out.
_SPOKEN_NAME_MARKS = {"dot": ".", "underscore": "_", "dash": "-", "hyphen": "-", "nospace": ""}
_NAME_MARK = r"\s+(?i:dot|underscore|dash|hyphen|no[\s-]*space)\s+"
_RE_NAME_MARK = re.compile(_NAME_MARK)
_EMAIL_NAME = r"(?<![\w'’])((?:[a-zA-Z0-9._-]+" + _NAME_MARK + r")*[a-zA-Z0-9._-]+)"
# Case-sensitive: endings are lowercase, and "three.No" is a missed space.
_RE_EMAIL_JOINED = re.compile(
    _EMAIL_NAME + r"\s+at\s+([a-zA-Z0-9-]+(?:\.[a-zA-Z0-9-]+)*\.(?:" + _EMAIL_TLDS_ALL + r"))\b"
)
_RE_EMAIL_AT_WORD = re.compile(
    _EMAIL_NAME + r"\s+at\s+([a-zA-Z0-9.-]+?)\s*\.\s*(" + _EMAIL_TLDS_SAFE + r")\b",
    re.IGNORECASE
)
# A gap the punctuation passes opened inside an address ("john@gmail. Com").
# Space is required next to the dot (a joined ending is already part of the
# address), and the ending must be one that can't start a sentence, so
# "john@gmail.com. It was great" keeps its full stop. "co" counts only before
# "uk". The ending alone ignores case: the capitalization pass wrote "Com".
_RE_EMAIL_SPLIT_TLD = re.compile(
    r"(@[\w-]+(?:\.[\w-]+)*)(?:\s+\.\s*|\.\s+)"
    r"((?i:" + _EMAIL_TLDS_SAFE + r"|uk|co(?=\s*\.\s*uk\b)))\b"
)
_RE_EMAIL_AT_SPACE = re.compile(r"@\s+")
_RE_ENDS_IN_TLD = re.compile(r"\.(?:" + _EMAIL_TLDS_ALL + r")$")
# A dot in an email address's name ("john.doe@gmail.com").
_RE_IN_MAILBOX = re.compile(r"\.[\w.+-]*@")
# A dot written joined to a lowercase web ending is part of an address, and
# so is one followed by more lowercase parts that end in one ("www.example.org").
_RE_JOINED_TLD = re.compile(r"\.(?:[a-z0-9-]+\.)*(?:" + _EMAIL_TLDS_ALL + r")\b")

# Words that come before "at" in ordinary speech ("look at github.com", "we
# arrived at example.com") and are never the mailbox name of a spoken address.
_NOT_EMAIL_NAMES = frozenset({
    "look", "looks", "looked", "looking", "arrive", "arrives", "arrived", "arriving", "be",
    "is", "are", "was", "were", "am", "been", "it", "here", "there", "online", "live", "lives",
    "lived", "posted", "hosted", "available", "found", "located", "based", "meet", "met",
    "stay", "stays", "stayed", "staying", "visit", "visited", "work", "works", "worked",
    "working", "sign", "signed", "log", "logged", "up", "in", "on", "out", "me", "us", "you",
    "him", "her", "them"
})
_DETERMINERS = frozenset({"the", "a", "an", "this", "that", "these", "those", "my", "your", "our",
                          "their", "his", "her", "its"})


# A spoken "dot" inside an address: "gmail dot com", "www dot example dot
# org". Parakeet writes the word about one time in three; this makes it come
# out the same as "gmail.com". Only before an ending that can't be a word, and
# only where it reads as an address: after "at" (an email), with two dots, or
# at the end of a clause. "Dot com" is also a description ("a dot com
# company", "the dot com days"), and those stay words.
_RE_SPOKEN_DOT_DOMAIN = re.compile(
    r"(?<![\w'’])((?!dot\b)[a-z0-9][a-z0-9-]*(?:\s+dot\s+(?!dot\b)[a-z0-9][a-z0-9-]*)*)"
    r"\s+dot\s+(" + _EMAIL_TLDS_SAFE + r")\b",
    re.IGNORECASE
)
# A "www" Parakeet left half-joined: "www dot youtube.com", with the "dot"
# glued on ("www dotyoutube.com"), cut to its "d" after a fourth w
# ("wwwwdgoogle.com"; after three, "wwwdropbox.com" is the address's own d)
# or a fourth w ("wwww dot youtube.com"), the rest already written as an address.
# Only before one, so "www" alone stays. After "www dot" the name may be two
# words, as Parakeet writes "you tube" ("www dot you tube dot com").
_RE_WWW_HALF_JOINED = re.compile(
    r"(?<![\w'’])(?:[wW]{3,4}(?![wW])(?:\s*(?i:dot)\s*|\.\s+)((?i:[a-z0-9-]+)\s+)?|[wW]{4}d)"
    r"((?i:[a-z0-9-]+(?:\.[a-z0-9-]+)*)\.(?:" + _EMAIL_TLDS_ALL + r"))\b")
_NOT_DOMAIN_WORDS = _DETERMINERS | {"and", "or", "of"}
_RE_AFTER_AT = re.compile(r"(?i)\bat\s+$")
_RE_CLAUSE_GOES_ON = re.compile(
    r"(?i)\s*($|[.,!?;:)\]\"'”’§]|(for|to|and|or|if|when|so|but|please|today|"
    r"tomorrow|now|instead|too|as|with|from|slash|forward\s+slash|colon)\b)")
# A scheme, port or path said with an address: "https colon slash slash
# github.com", "localhost colon 8080", "github.com slash ronb1964". Parakeet
# writes these words as said. A path part is one word, and a host comes
# before it, so "and slash or" stays words. With a scheme, port or path said,
# a host counts in any case ("Localhost colon 8080" starting a dictation) and
# is written in lower case; the path keeps its own.
_HOST_NAME = (r"(?i:localhost|\d{1,3}(?:\.\d{1,3}){3}|[\w-]+(?:\.[\w-]+)*\.(?:"
              + _EMAIL_TLDS_ALL + r"))\b")
_HOST = r"(?<![\w.@-])" + _HOST_NAME
_SLASH_WORD = r"(?i:(?:forward\s+)?slash)"
_SLASH = r"\s+" + _SLASH_WORD + r"\s+"
_RE_SPOKEN_SCHEME = re.compile(r"(?<![\w'’])((?i:https?))\s+(?i:colon)" + _SLASH
                               + _SLASH_WORD + r"\s+(?=" + _HOST_NAME + ")")
# After a spoken scheme the host is an address whatever its ending, so a
# spoken "dot" joins before one that is also a word: "https colon slash slash
# tuxtalk dot app", where "tuxtalk dot app" alone stays words.
_RE_SPOKEN_DOTS_AFTER_SCHEME = re.compile(
    r"(?<![\w'’])((?i:https?)\s+(?i:colon)" + _SLASH + _SLASH_WORD + r"\s+)"
    r"((?i:[a-z0-9-]+(?:\s+dot\s+[a-z0-9-]+)*\s+dot\s+(?:" + _EMAIL_TLDS_ALL + r")))\b")
_RE_SPOKEN_DOT = re.compile(r"(?i)\s+dot\s+")
_RE_SPOKEN_PORT = re.compile("(" + _HOST + r")\s+(?i:colon)\s+(\d{1,5})\b")
_RE_SPOKEN_PATH = re.compile("(" + _HOST + r")((?::\d+)?(?:/[\w.-]+)*)((?:" + _SLASH
                             + r"[\w-]+(?:\.[\w-]+)*)+)")
_RE_SAID_SLASH = re.compile(_SLASH)
_RE_PATH_PART = re.compile(r"(?<=/)[^/]+")
_HIGHEST_PORT = 65535
# A web address with a scheme, port or path, written by the engine or joined
# above: held whole while the mark rules run (hold_web_addresses), so a
# path's "comma" or "period" stays part of it.
_RE_WEB_ADDRESS = re.compile(r"(?<![\w.@/-])(?:(?i:https?)://)?" + _HOST_NAME
                             + r"(?::\d+)?(?:/[\w-]+(?:\.[\w-]+)*)*/?")


def _join_spoken_web(text: str) -> str:
    """Spoken dots in *text*'s addresses written as dots ("gmail dot com"),
    a half-joined "www" joined to the address after it, then a spoken
    scheme, port and path ("https://", ":8080", "/downloads")."""
    text = _RE_SPOKEN_DOTS_AFTER_SCHEME.sub(
        lambda m: m.group(1) + _RE_SPOKEN_DOT.sub(".", m.group(2)).lower(), text)
    text = _RE_SPOKEN_DOT_DOMAIN.sub(_join_spoken_dots, text)
    text = _RE_WWW_HALF_JOINED.sub(_join_www, text)
    text = _RE_SPOKEN_SCHEME.sub(lambda m: m.group(1).lower() + "://", text)
    text = _RE_SPOKEN_PORT.sub(_join_port, text)
    return _RE_SPOKEN_PATH.sub(lambda m: m.group(1).lower() + m.group(2)
                               + _path_case(_RE_SAID_SLASH.sub("/", m.group(3))), text)


def _path_case(path: str) -> str:
    """*path*, joined from a spoken "slash" ("/Ronb1964/TuxTalk"), with each
    part whose one capital is its first letter written small. Speech has no
    capitals: that one is the engine's, writing a username as a name or a
    sentence start. A part with more ("TuxTalk", "FAQ") was spelled so on
    purpose, by the engine or by Your Words, and is kept, as is a path the
    engine or a snippet wrote with its slashes: a link may need its case."""
    return _RE_PATH_PART.sub(
        lambda m: m.group().lower() if m.group()[1:] == m.group()[1:].lower() else m.group(),
        path)


def _join_port(m):
    """"localhost colon 8080" -> "localhost:8080"; a number no port can
    have stays as said."""
    host, port = m.groups()
    return f"{host.lower()}:{port}" if int(port) <= _HIGHEST_PORT else m.group(0)


def _held_web(i: int) -> str:
    """The placeholder for the *i*th held address: letters only, which no
    rule for numbers or times reads."""
    return "__WEB" + "".join(chr(ord("A") + int(d)) for d in str(i)) + "__"


def hold_web_addresses(text: str):
    """*text* with each web address that has a scheme, port or path swapped
    for a placeholder, and the addresses. A bare host is left: "Wait.No" is
    a missed space as often as "example.com" is an address."""
    held = []

    def hold(m):
        if not re.search("[:/]", m.group()):
            return m.group()
        held.append(m.group())
        return _held_web(len(held) - 1)
    return _RE_WEB_ADDRESS.sub(hold, text), held


def restore_web_addresses(text: str, held) -> str:
    """The addresses hold_web_addresses held, back in their places."""
    for i, address in enumerate(held):
        text = text.replace(_held_web(i), address)
    return text


def _join_www(m):
    """"www dot you tube.com" -> "www.youtube.com"; one with an ordinary
    word before the name ("www dot and example.com") stays as it is."""
    first, address = m.groups()
    first = (first or "").strip().lower()
    if first in _NOT_DOMAIN_WORDS:
        return m.group(0)
    return "www." + first + address.lower()


def _join_spoken_dots(m):
    """"gmail dot com" -> "gmail.com" where it reads as an address."""
    labels, tld = m.groups()
    words = labels.split()
    if words[0].lower() in _NOT_DOMAIN_WORDS:
        return m.group(0)
    s = m.string
    if not (_RE_AFTER_AT.search(s, 0, m.start()) or len(words) > 1
            or _RE_CLAUSE_GOES_ON.match(s, m.end())):
        return m.group(0)
    return _RE_SPOKEN_DOT.sub(".", labels).lower() + "." + tld.lower()


def _join_email(m):
    """"ron at example.de" -> "ron@example.de", unless "ron" is an ordinary word.
    Lower case, as addresses are written: Parakeet capitalizes names ("John")."""
    name, domain = m.groups()
    return _email_or_said(m, name, domain)


def _join_spaced_email(m):
    """"ron at gmail. com" -> "ron@gmail.com", unless "ron" is an ordinary word."""
    name, domain, tld = m.groups()
    return _email_or_said(m, name, f"{domain}.{tld}")


def _email_or_said(m, name, domain):
    """*m*, "name at domain", as the email it says: the name with its
    spoken marks written out (_spoken_name), or only its last word when
    another word in it is an ordinary one ("put a dot here at ..."); as it
    was said when that word is ordinary too, or follows "the", "my" and
    the like ("the news at bbc.co.uk", "my team at example.com")."""
    head = ""
    if any(word.lower() in _NOT_NAME_WORDS for word in _RE_NAME_MARK.split(name)[:-1]):
        head, _, name = name.rpartition(" ")
        head += " "
    before = (m.string[:m.start()] + head).split()
    if name.lower() in _NOT_EMAIL_NAMES or (before and before[-1].lower() in _DETERMINERS):
        return m.group(0)
    return head + f"{_spoken_name(name)}@{domain}".lower()


def _spoken_name(name):
    """A mailbox name as said, written out: "john dot doe" -> "john.doe"."""
    return _RE_NAME_MARK.sub(
        lambda m: _SPOKEN_NAME_MARKS[re.sub(r"[\s-]", "", m.group().lower())], name)


# A dictation that is only an address goes into a To: box or an address bar
# (issue #44): it's typed as the address alone, with no full stop after it.
# Its name is one word, or words joined by spoken marks: "john doe at ..."
# could as well be "ssh john at ..." or "it's john at ...". A country ending
# counts in lower case only, as in the passes above: "Wait.No." is a missed
# space, not an address.
_ADDRESS_ENDING = r"(?:(?i:" + _EMAIL_TLDS_SAFE + r")|" + _EMAIL_TLDS_ALL + r")"
_RE_EMAIL_ALONE = re.compile(
    r"((?:[\w.+-]+" + _NAME_MARK + r")*[\w.+-]+)\s+(?i:at)\s+"
    r"([A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\." + _ADDRESS_ENDING + r")")
_RE_EMAIL_WRITTEN = re.compile(
    r"[\w.+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\." + _ADDRESS_ENDING)
# A local host only with a scheme, port or path: "localhost" alone is a word.
_LOCAL_HOST = r"(?:localhost|\d{1,3}(?:\.\d{1,3}){3})"
_RE_WEB_ALONE = re.compile(
    r"(?:(?i:https?://)" + _LOCAL_HOST + "|" + _LOCAL_HOST + r"(?=:\d|/\w)"
    r"|(?:(?i:https?://))?[\w-]+(?:\.[\w-]+)*\." + _ADDRESS_ENDING + r")(?::\d+)?(?:/\S*)?")
_RE_SPACED_ENDING = re.compile(r"\.\s+((?i:" + _EMAIL_TLDS_SAFE + r"))\b")
_NOT_NAME_WORDS = _NOT_EMAIL_NAMES | {"i", "we", "they", "he", "she", "the", "a", "an", "to", "and",
                                        "my", "our"}


def join_spoken_addresses(text: str) -> str:
    """A spoken address joined ("gmail dot com", "ron at example.de"), before
    the space-after-period pass can split it. Spoken dots go first."""
    text = _join_spoken_web(text)
    return _RE_EMAIL_JOINED.sub(_join_email, text)


def finish_addresses(text: str) -> str:
    """Spoken addresses the earlier passes left apart, joined: "ron at
    gmail. com" and "ron@gmail. Com" are both ron@gmail.com."""
    text = _RE_EMAIL_AT_WORD.sub(_join_spaced_email, text)
    return _fix_email_spacing(text)


def split_scheme(address: str) -> tuple[str, str]:
    """*address*'s "https://" as written, "" for none, and what follows it."""
    scheme = re.match(r"(?i:https?://)?", address)[0]
    return scheme, address[len(scheme):]


_ADDRESS = re.compile(r"[a-z0-9-]+(\.[a-z0-9-]+)+(/\S*)?")
_GO_TO = re.compile(r"^\s*(?:go\s+to|open)\s+(?P<rest>.+)$", re.IGNORECASE)


def ends_sentence_in_path(page: str, slash: str = _SLASH_WORD) -> bool:
    """Whether a sentence ends in the path or query of *page*, a web address
    as said, its path started by a "/" or by *slash* said: the words after
    it are no part of the address ("example.com/a?b=c. Slash secret",
    "example.com/a?b=c? Dot secret", any quote or bracket after the mark).
    Chinese and Japanese sentence marks end it with no space after them,
    as no address has them."""
    start = re.search(rf"/|\s{slash}\s", page, re.IGNORECASE)
    return bool(start and re.search(r"[.!?…][^\w\s]*\s|[。！？]", page[start.start():]))


def address(said: str) -> str | None:
    """The web address *said* is ("youtube dot com" -> https://youtube.com,
    "reddit dot com slash r slash linux" with its path), or None. Only the
    scheme and the host are lowercased: a path or a query may be
    case-sensitive (a reset link's token). A period with spaces joins only
    what comes before the path: in a path or query it ends a sentence,
    which stays out of the address ("example.com/a?b=c. Secret" is none)."""
    scheme, text = split_scheme(said.strip().rstrip(".!?,"))
    if ends_sentence_in_path(text):
        return None
    text = _RE_SAID_SLASH.sub("/", _RE_SPOKEN_DOT.sub(".", text))
    host, slash, path = text.partition("/")
    host = re.sub(r"(?i)^www ", "www.", re.sub(r"\s*\.\s*", ".", host))
    text = host.lower() + slash + path
    if not _ADDRESS.fullmatch(text):
        return None
    if host.lower().split(".")[-1] not in ADDRESS_ENDINGS:
        return None
    return (scheme.lower() or "https://") + text


def opened_address(raw: str) -> str | None:
    """The web address "go to youtube dot com" or "open reddit.com, please"
    opens, or None."""
    m = _GO_TO.match(re.sub(r"(?i)^\s*please\s+|\s+please\W*$", "", raw))
    return address(m["rest"]) if m else None


def is_address(word: str) -> bool:
    """Whether *word* is written as an email or web address."""
    return "@" in word or "://" in word or bool(_RE_JOINED_TLD.search(word))


def dot_in_address(s: str, i: int) -> bool:
    """Whether the period at *i* in *s* is part of an address: a domain's,
    written joined ("example.com"), or one in an email's name ("john.doe@")."""
    return bool(_RE_JOINED_TLD.match(s, i) or _RE_IN_MAILBOX.match(s, i))



def address_alone(text: str) -> str | None:
    """*text*, a whole dictation as the engine wrote it, as the one address
    it says ("Doe at gmail dot com." -> "doe@gmail.com", "github dot com."
    -> "github.com"), or None when it says anything else. A web address
    keeps its case: a path may need it."""
    said = _join_spoken_web(text.strip())
    said = _RE_SPACED_ENDING.sub(r".\1", said).rstrip(".").rstrip()
    web = said
    said = said.rstrip("!?")     # an email's; a web address's may be its path's
    m = _RE_EMAIL_ALONE.fullmatch(said)
    if m:
        name = m.group(1)
        if any(word.lower() in _NOT_NAME_WORDS for word in _RE_NAME_MARK.split(name)):
            return None
        return f"{_spoken_name(name)}@{m.group(2)}".lower()
    if _RE_EMAIL_WRITTEN.fullmatch(said):
        return said.lower()     # written with its @ by the engine, or a snippet
    return web if _RE_WEB_ALONE.fullmatch(web) else None


def _close_tld_gap(m):
    """Join the ending to the address, unless the address is already complete
    and the "ending" is capitalized: that is a new sentence ("bob@work.com.
    Net profit was up"), not a split address ("john@gmail. Net"). "Uk" after
    ".co" is still the address: the "co." before it got it capitalized."""
    address, tld = m.groups()
    if (tld != tld.lower() and _RE_ENDS_IN_TLD.search(address)
            and not (tld.lower() == "uk" and address.lower().endswith(".co"))):
        return m.group(0)
    return f"{address}.{tld.lower()}"


def _fix_email_spacing(text: str) -> str:
    """Close the gaps the punctuation passes open inside an address:
    "john@gmail. Com" -> "john@gmail.com", "a@b. co. uk" -> "a@b.co.uk"."""
    text = _RE_EMAIL_AT_SPACE.sub("@", text)
    while True:
        fixed = _RE_EMAIL_SPLIT_TLD.sub(_close_tld_gap, text)
        if fixed == text:
            return text
        text = fixed
