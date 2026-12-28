"""Lists, dates and times put the way a sentence says them, for what TuxTalk tells people."""

import locale

from tuxtalk.i18n import tr


def listed(items) -> str:
    """*items*, one or more, as a sentence lists them: "a", "a and b",
    "a, b and c"."""
    if len(items) == 1:
        return items[0]
    return tr("{first} and {last}").format(first=", ".join(items[:-1]), last=items[-1])


def date_said(day, short=False) -> str:
    """*day* (a date) as a sentence says it in the windows' language:
    "December 14, 2026", or "Dec 14, 2026" when *short*. The month names
    are TuxTalk's own: strftime's follow the region, not the language the
    windows are in, and gave "Okt" beside English words."""
    if short:
        months = (tr("Jan"), tr("Feb"), tr("Mar"), tr("Apr"), tr("May"), tr("Jun"),
                  tr("Jul"), tr("Aug"), tr("Sep"), tr("Oct"), tr("Nov"), tr("Dec"))
    else:
        months = (tr("January"), tr("February"), tr("March"), tr("April"), tr("May"),
                  tr("June"), tr("July"), tr("August"), tr("September"), tr("October"),
                  tr("November"), tr("December"))
    return tr("{month} {day}, {year}").format(month=months[day.month - 1], day=day.day,
                                              year=day.year)


def uses_24_hour_clock() -> bool:
    """Whether this computer's region shows 21:50 rather than 9:50 PM.

    Read from the region setting (LC_TIME), which KDE and GNOME both set
    from their own Region settings: en_US formats times as %r (with AM/PM),
    de_DE, en_GB and fr_FR as %T. The time-of-day codes that need AM/PM are
    %r, %I, %l and %p; anything else is a 24-hour clock.
    """
    try:
        locale.setlocale(locale.LC_TIME, "")    # GTK has done this already; harmless again
        fmt = locale.nl_langinfo(locale.T_FMT)
    except (locale.Error, AttributeError, ValueError):
        return False
    return not any(code in fmt for code in ("%r", "%I", "%l", "%p"))


def clock_said(when, twenty_four=None) -> str:
    """The time of day of *when* (a datetime): "9:50 PM", or "21:50" where
    the region uses a 24-hour clock (or *twenty_four* says so)."""
    if twenty_four is None:
        twenty_four = uses_24_hour_clock()
    return f"{when:%H:%M}" if twenty_four else f"{when:%-I:%M %p}"
