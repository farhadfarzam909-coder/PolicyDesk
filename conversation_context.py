"""Keep offline clarification context focused; preserve full history separately."""
import re


def employee_text(text):
    # A pasted five-line result is not a new employee fact.
    return '\n'.join(line for line in text.splitlines()
                     if not re.match(r'^\s*(Topic|Sensitivity|Action|Response|Source)\s*:', line, re.I)).strip()


def combine(previous, current):
    current = employee_text(current)
    # A self-contained question starts a new intent within the conversation.
    if re.match(r'^(how|what|who|when|which|can|could|may|must|is|are|does|do|will)\b', current, re.I):
        if re.search(r'leave|vacation|holiday|employment|job|gift|parental|maternity|paternity|salary', current, re.I):
            return current
    return employee_text(previous) + '\nAdditional details: ' + current
