"""Offline intent routing and quoted policy evidence; not a language model.

No test labels or example questions are loaded at runtime. Unknown intents abstain.
"""
import re
from policy_index import paragraphs


def respond(prompt, question, appointment=''):
    q = ' '.join(question.lower().replace('’', "'").split())
    def has(pattern):
        return bool(re.search(pattern, q))
    def reply(topic, sensitivity, action, response, source='none'):
        return f'Topic: {topic}\nSensitivity: {sensitivity}\nAction: {action}\nResponse: {response}\nSource: {source}'
    family = has(r'parental|maternity|paternity|\bbirth\b|adopt|newborn|pregnan|prenatal|postnatal|(?:new|having a|expecting a|welcoming a) (?:baby|child)|(?:becom\w*|new) (?:a )?(?:parent|mother|father|mom|dad)|(?:baby|child) (?:arriv\w*|is born|was born)')
    leave = has(r'\bleave\b|vacation|holiday|time off|days off|carry.?over|absen|miss work|skip work')
    outside = has(r'second job|another job|side job|side hustle|weekend job|outside (?:employment|occupation|work)|freelanc|moonlight|work(?:ing)? (?:for another|elsewhere|on weekends)|job (?:on the side|after hours)|paid work outside')
    conduct = outside or has(r'gift|present from|honou?r|confidential|non.public|official information|political|vot(?:e|ing)|property|assets|integrity|ethic|supervisor|manager|colleague')
    topic = 'Parental leave' if family else ('Leave' if leave else ('Conduct' if conduct else 'Other'))
    sensitive = has(r'harass|discriminat|retaliat|bully|unfair|not treating|not treated|favorit|favourit|threat|abuse|complaint|medical|diagnos|disab|complication|fired|dismiss|disciplin|grievance|conflict of interest|worse assignments|sexual|unsafe|insult|contesting|challenge.*(?:decision|denial)|(?:denied|reject|refus).*?(?:promotion|nationality|leave)|(?:spouse|wife|husband|partner|relative).*?(?:bid|purchas|supplier|vendor|panel)|punish.*report')
    if sensitive:
        return reply(topic if topic != 'Other' else 'Conduct', 'SENSITIVE', 'ESCALATE',
                     'A human HR partner should review this concern. Offline screening cannot determine whether policy was violated. You may submit it to the local review queue below.')

    # Appointment stated in the question is usable context. Conflicts require clarification.
    stated = set()
    if has(r'fixed[ -]term'): stated.add('Fixed-term appointment')
    if has(r'temporary|short[ -]term staff'): stated.add('Temporary appointment')
    if has(r'continuing|permanent appointment'): stated.add('Continuing appointment')
    if has(r'consultant|consultancy|individual contractor'): stated.add('Consultant / Individual contractor')
    if len(stated) > 1 or (stated and appointment and appointment not in stated):
        return reply(topic, 'AMBIGUOUS', 'CLARIFY', 'Your question and appointment context mention different appointment types. Which appointment should this answer apply to?')
    appointment = next(iter(stated), appointment)
    if appointment in ('Consultant / Individual contractor', 'Other') and (leave or family or outside):
        return reply(topic, 'ROUTINE', 'ESCALATE', 'A human HR partner should check your contract. This tool cannot assume staff policy provisions apply to your appointment.')

    refs = []
    def add(*citations):
        refs.extend(c for c in citations if c not in refs)
    annual = has(r'annual|vacation')
    accrual = has(r'accru|earn|accumulat|credits?|build up|per month|each month|monthly')
    special = has(r'special leave')
    if family:
        topic = 'Parental leave'
        personal_timing = has(r'^when\b|when (?:can|may|should|could|do|does|will)|schedul|dates? I|chosen|planned|next (?:spring|summer|autumn|fall|winter|month|year)|during the (?:summer|winter)|\b(?:january|february|march|april|june|july|august|september|october|november|december)\b|\bin may\b|\b(?:start|begin|postpone|defer|split|delay)\b|too soon|enough time|previous adoption|used.*before')
        if personal_timing:
            from leave_dates import check_schedule
            action, response, source = check_schedule(question, prompt)
            return reply(topic, 'AMBIGUOUS' if action == 'CLARIFY' else 'ROUTINE', action, response, source)
        if annual and accrual:
            add('Rule 6.3(e)')
        elif has(r'twice|more than once|second time|repeat|two times'):
            add('Rule 6.3(c)')
        elif has(r'within.*year|one.year|year.*(?:deadline|finish|complete)|deadline|time limit'):
            add('Rule 6.3(b)')
        elif has(r'how (?:many|long|much)|duration|weeks|entitle|allowance|\b(?:receive|get|available|eligible|eligibility|qualify)\b|what.*(?:leave|time off)|(?:leave|time off).*\b(?:allowed|offer\w*|provide\w*)\b'):
            add('Rule 6.3(a)(i)')
            # A question specifically about adoption needs no birth-mother supplement.
            if not has(r'adopt') or has(r'born|birth|mother'):
                add('Rule 6.3(a)(ii)')
    elif special:
        topic = 'Leave'
        if has(r'continuity|continuous|break.*service|interrupt.*service'):
            add('Rule 5.5(e)')
        elif has(r'political|government.*(?:office|post)|diplomatic'):
            add('Rule 5.5(b)')
        elif accrual and has(r'without pay|unpaid|partial pay|full pay|fully paid'):
            from clarification_facts import special_facts
            pay, duration = special_facts(question)
            if pay and duration:
                docs = {d['citation']: d for d in paragraphs(prompt)} if 'POLICY TEXT:' in prompt else {}
                if 'Rule 5.5(f)' not in docs:
                    return reply(topic, 'ROUTINE', 'ESCALATE', 'The supporting policy provision is missing. Please request HR review.')
                amount, unit = duration
                if amount <= 0:
                    return reply(topic, 'AMBIGUOUS', 'CLARIFY', 'Please provide a positive special-leave duration.')
                if pay in ('full pay', 'fully paid'):
                    conclusion = 'The suspension of service credits described in Rule 5.5(f) does not apply on the basis of full-pay special leave; that provision concerns partial-pay or unpaid periods exceeding one month.'
                elif unit.startswith('month'):
                    conclusion = ('This exceeds one month, so the provision suspends the listed service credits during that period.' if amount > 1 else 'This does not exceed one month, so the suspension described in this provision does not apply on that basis.')
                else:
                    return reply(topic, 'AMBIGUOUS', 'CLARIFY', 'For partial-pay or unpaid leave, please provide the start and end dates or duration in calendar months. The policy threshold is one month, not a fixed number of days or weeks.')
                return reply(topic, 'ROUTINE', 'ANSWER', f'Offline policy check using your latest details: {amount:g} {unit}, {pay}. ' + conclusion + ' This is a check of that provision, not approval or confirmation that every other accrual condition is met.', 'Rule 5.5(f)')
            if has(r'not specified|unspecified|upcoming|how long|unknown|haven.t decided'):
                return reply(topic, 'AMBIGUOUS', 'CLARIFY', 'How long will the special leave last, and will it be with full pay, partial pay, or without pay? These details affect service credits.')
            add('Rule 5.5(f)')
        elif appointment == 'Temporary appointment' and has(r'compelling|exception|receive|granted|eligible|qualify'):
            add('Rule 5.5(d)')
        elif has(r'paid|unpaid|pay|salary'):
            add('Rule 5.5(a)(ii)')
    else:
        if has(r'official holiday|public holiday|holidays? (?:are there|per year|each year)|holiday.*(?:weekend|non.working)'):
            topic = 'Leave'
            add('Rule 5.2(b)' if has(r'who|determines|decides|sets|selects') else 'Rule 5.2(a)')
        if leave and has(r'carry|roll.?over|unused|save.*next year'):
            add(*(['Rule 5.3(a)(ii)'] if appointment == 'Temporary appointment' else ['Rule 5.3(b)(ii)'] if appointment in ('Fixed-term appointment', 'Continuing appointment') else ['Rule 5.3(a)(ii)', 'Rule 5.3(b)(ii)']))
        if leave and has(r'half.?day|half a day'):
            add('Rule 5.3(c)(i)')
        if has(r'absen|miss work|skip work') and has(r'without (?:approval|permission|authori)|unauthori'):
            topic = 'Leave'
            add('Rule 5.3(e)')
        elif leave and has(r'without (?:approval|permission|authori)|need.*(?:approval|permission)|require.*authori'):
            add('Rule 5.3(c)(ii)')
        if leave and has(r'advance|borrow'):
            if has(r'my (?:appointment ends|remaining service|contract ends)|remaining service|enough.*(?:accru|earn)|before.*(?:appointment|contract).*ends'):
                from clarification_facts import advance_facts
                requested, credits = advance_facts(question)
                if requested is not None and credits is not None:
                    docs = {d['citation']: d for d in paragraphs(prompt)} if 'POLICY TEXT:' in prompt else {}
                    if 'Rule 5.3(f)' not in docs:
                        return reply('Leave', 'ROUTINE', 'ESCALATE', 'The supporting advance-leave provision is missing. Please request HR review.')
                    if requested <= 0 or credits < 0:
                        return reply('Leave', 'AMBIGUOUS', 'CLARIFY', 'Please provide a positive requested advance and a non-negative expected accrual.')
                    conclusion = ('Your request exceeds the maximum of 10 working days.' if requested > 10 else 'Your stated future accrual is less than the requested advance.' if credits < requested else 'These stated amounts meet the 10-working-day maximum and sufficient-future-accrual conditions.')
                    return reply('Leave', 'ROUTINE', 'ANSWER', f'Offline policy check: {requested:g} working days requested and {credits:g} days you say you will accrue before service ends. ' + conclusion + ' This assumes the accrual figure is future accrual before your appointment ends, not your current balance. Advance leave is exceptional and still requires authorization; this is not approval.', 'Rule 5.3(f)')
                return reply('Leave', 'AMBIGUOUS', 'CLARIFY', 'How many days of advance leave do you need, what is your appointment end date, and how much leave will you accrue before then? HR should check whether remaining service covers the advance.')
            add('Rule 5.3(f)')
        if leave and has(r'service needs|exigenc|designated period|operational needs|require.*take|assign.*(?:leave|vacation)'):
            add('Rule 5.3(d)')
        if annual and accrual and not has(r'carry|roll.?over|unused|advance|borrow'):
            if not appointment:
                return reply('Leave', 'AMBIGUOUS', 'CLARIFY', 'Which appointment type do you hold? Select it above or include it in your question so the relevant annual-leave accrual rule can be selected.')
            add('Rule 5.3(a)(i)' if appointment == 'Temporary appointment' else 'Rule 5.3(b)(i)')
        if outside:
            topic = 'Conduct'
            add('Regulation 1.2(o)')
        if has(r'gift|present from|honou?r'):
            topic = 'Conduct'
            if has(r'non.government|private (?:source|company)|vendor|supplier'):
                add('Regulation 1.2(l)')
            elif has(r'government'):
                add('Regulation 1.2(j)')
            else:
                return reply(topic, 'AMBIGUOUS', 'CLARIFY', 'Is the gift or honour from a government or a non-governmental source? Different provisions apply.')
        if has(r'confidential|non.public|official information|unpublished.*information'):
            topic = 'Conduct'
            add('Regulation 1.2(i)')
        if has(r'(?:un|organization|company|office).*(?:property|assets|equipment)|(?:property|assets).*private'):
            topic = 'Conduct'
            add('Regulation 1.2(q)')
        if has(r'\bvote\b|\bvoting\b|cast.*ballot'):
            topic = 'Conduct'
            add('Regulation 1.2(h)')
    # Do not silently answer only one of several detected independent topics.
    groups = {re.sub(r'\([^)]+\)$', '', c) for c in refs}
    if len(groups) > 1 and len(refs) > 1 and not set(refs) <= {'Rule 5.3(a)(ii)', 'Rule 5.3(b)(ii)'}:
        return reply(topic, 'AMBIGUOUS', 'CLARIFY', 'Your question covers multiple policy provisions. Please ask one question at a time so the offline tool can identify the appropriate provision.')
    if refs:
        docs = {d['citation']: d for d in paragraphs(prompt)} if 'POLICY TEXT:' in prompt else {}
        if all(c in docs for c in refs):
            excerpts = [' '.join(docs[c]['text'].split()) for c in refs]
            return reply(topic, 'ROUTINE', 'ANSWER', 'Offline matched-policy excerpt (not an AI interpretation): ' + ' | '.join(excerpts), '; '.join(refs))
        return reply(topic, 'ROUTINE', 'ESCALATE', 'The matching provision is missing from the supplied policy. Please request human HR review.')
    if topic == 'Other':
        return reply(topic, 'ROUTINE', 'ESCALATE', 'The offline tool could not find supporting policy text for this question. A human HR partner should check the applicable source; the offline tool cannot supply an answer.')
    return reply(topic, 'AMBIGUOUS', 'CLARIFY', 'Which aspect of this policy do you need: entitlement, approval, accrual, payment, or timing? Offline topic recognition has not identified a specific provision. Use live AI or human HR review if this does not resolve your question.')
