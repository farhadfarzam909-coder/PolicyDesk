"""Deterministic calendar check, not an eligibility or leave-approval decision."""
import calendar
from datetime import date
import re

MONTHS = {name.lower(): n for n in range(1, 13) for name in (calendar.month_name[n], calendar.month_abbr[n])}
MONTH = '|'.join(sorted(MONTHS, key=len, reverse=True))
DATES = re.compile(r'\b(?:(?P<iso>\d{4}-\d{2}-\d{2})|(?P<month>' + MONTH + r')\s+(?P<day>\d{1,2})(?:st|nd|rd|th)?\s*,?\s*(?P<year>\d{4}))\b', re.I)


def check_schedule(text, prompt):
    from conversation_context import employee_text
    text = employee_text(text).lower()
    slots = {}
    previous_end = 0
    for match in DATES.finditer(text):
        prefix = text[previous_end:match.start()]
        previous_end = match.end()
        roles = list(re.finditer(r'born|birth|adoption|adopted|start|begin|\bfrom\b|\bend\b|\buntil\b|\bthrough\b|\bto\b', prefix))
        if not roles:
            continue
        role = roles[-1].group()
        slot = 'event' if role in ('born','birth','adoption','adopted') else 'start' if role in ('start','begin','from') else 'end'
        try:
            value = date.fromisoformat(match['iso']) if match['iso'] else date(int(match['year']), MONTHS[match['month'].lower()], int(match['day']))
        except ValueError:
            return ('CLARIFY', 'One of the supplied dates is invalid. Please give the birth or adoption date, leave start date, and leave end date using month, day, and year.', 'none')
        slots[slot] = value
    if len(slots) < 3:
        missing = [label for slot, label in [('event','birth or adoption date'),('start','leave start date'),('end','leave end date')] if slot not in slots]
        return ('CLARIFY', 'Please supply the ' + ', '.join(missing) + ' with the year (for example, November 1, 2026). I will check the calendar window, not approve leave or determine individual eligibility.', 'none')
    event, start, end = (slots[k] for k in ('event','start','end'))
    if end < start:
        return ('CLARIFY', 'The leave end date is before the start date. Please correct the dates.', 'none')
    if not ('provided that it is completed during that year' in prompt and 'Sixteen weeks of parental leave' in prompt):
        return ('ESCALATE', 'The policy needed for this calendar check is missing. Please request human review.', 'none')
    anniversary = date(event.year + 1, event.month, min(event.day, calendar.monthrange(event.year + 1, event.month)[1]))
    days = (end - start).days + 1
    source = 'Rule 6.3(a)(i); Rule 6.3(b)'
    if start < event:
        return ('CLARIFY', 'The proposed leave starts before the birth or adoption. Are you asking about a birth mother’s prenatal leave? The standard post-event calendar check cannot establish that entitlement.', 'none')
    if end == anniversary:
        return ('CLARIFY', 'Your end date is exactly on the one-year anniversary. HR should confirm the applicable boundary and date-counting convention before you rely on this schedule.', 'none')
    within = end < anniversary
    length = days <= 112
    response = (f'Offline calendar check: birth/adoption {event.isoformat()}, leave {start.isoformat()} to {end.isoformat()} ({days} calendar days including both dates). '
                + ('The proposed period is within the first year and does not exceed the standard 16 weeks.' if within and length else
                   'The proposed period ' + ('extends beyond the first-year window' if not within else 'is within the first year') + (' and exceeds the standard 16 weeks.' if not length else ' and does not exceed the standard 16 weeks.'))
                + ' This checks dates only, not eligibility, remaining leave or approval. A statement about no leave this calendar or business year does not establish the policy’s rolling 12-month restriction; birth-mother provisions can also differ.')
    return ('ANSWER', response, source)
