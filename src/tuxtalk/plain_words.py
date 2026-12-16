"""Lists and dates put the way a sentence says them, for what TuxTalk tells people."""

from .i18n import tr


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
