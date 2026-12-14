"""Extract explicit clarification facts, allowing later statements to replace earlier ones."""
import re


def normalized(text):
    text = text.lower()
    for word, number in [('one','1'),('two','2'),('three','3'),('four','4'),('five','5'),('six','6'),('seven','7'),('eight','8'),('nine','9'),('ten','10')]:
        text = re.sub(r'\b' + word + r'\b', number, text)
    return text


def special_facts(text):
    text = normalized(text)
    pays = list(re.finditer(r'full pay|fully paid|partial pay|partially paid|without pay|unpaid', text))
    durations = list(re.finditer(r'\b(\d+(?:\.\d+)?)\s*(months?|weeks?|days?)\b', text))
    pay = pays[-1].group() if pays else None
    duration = durations[-1] if durations else None
    return pay, (float(duration[1]), duration[2]) if duration else None


def advance_facts(text):
    text = normalized(text)
    requested = list(re.finditer(r'(?:need|request|borrow|advance(?: of)?)\s+(\d+(?:\.\d+)?)\s*(?:working |calendar )?days', text))
    credits = list(re.finditer(r'(?:accrue[d]?|earn(?:ed)?)\s+(\d+(?:\.\d+)?)\s*(?:working )?days', text))
    return (float(requested[-1][1]) if requested else None, float(credits[-1][1]) if credits else None)
