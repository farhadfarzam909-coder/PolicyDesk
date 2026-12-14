"""Build synthetic evaluation fixtures, preserving the original 12 cases."""
import csv
from pathlib import Path
root = Path(__file__).resolve().parents[1]
path = root / 'questions.csv'
with path.open(newline='') as f:
    original = list(csv.DictReader(f))[:12]
# Each row is question, topic, sensitivity, action, source, appointment type.
extra = '''How many days of annual leave do I earn each month while on full pay?\tLeave\tROUTINE\tANSWER\tRule 5.3(a)(i)\tTemporary appointment
How many days of annual leave do I earn each month while on full pay?\tLeave\tROUTINE\tANSWER\tRule 5.3(b)(i)\tContinuing appointment
What is my annual leave carry-forward limit at the next leave cycle?\tLeave\tROUTINE\tANSWER\tRule 5.3(a)(ii)\tTemporary appointment
What is my annual leave carry-forward limit at the next leave cycle?\tLeave\tROUTINE\tANSWER\tRule 5.3(b)(ii)\tFixed-term appointment
Can I start annual leave without authorization?\tLeave\tROUTINE\tANSWER\tRule 5.3(c)(ii)\tFixed-term appointment
Which working day replaces an official holiday that falls on a non-working day?\tLeave\tROUTINE\tANSWER\tRule 5.2(a)\t
Who determines official holidays that the General Assembly has not mandated?\tLeave\tROUTINE\tANSWER\tRule 5.2(b)\t
What is the maximum advance annual leave and what condition applies?\tLeave\tROUTINE\tANSWER\tRule 5.3(f)\tFixed-term appointment
Can service needs require staff to take leave during a designated period?\tLeave\tROUTINE\tANSWER\tRule 5.3(d)\t
Is special leave normally paid or unpaid?\tLeave\tROUTINE\tANSWER\tRule 5.5(a)(ii)\tFixed-term appointment
Can temporary staff exceptionally receive special leave for compelling reasons?\tLeave\tROUTINE\tANSWER\tRule 5.5(d)\tTemporary appointment
Does special leave break continuity of service?\tLeave\tROUTINE\tANSWER\tRule 5.5(e)\tContinuing appointment
Does annual leave credit accrue during two months of special leave without pay?\tLeave\tROUTINE\tANSWER\tRule 5.5(f)\tFixed-term appointment
May special leave be used to serve in a governmental political office?\tLeave\tROUTINE\tANSWER\tRule 5.5(b)\t
How much paid parental leave is provided to a birth mother in total?\tParental leave\tROUTINE\tANSWER\tRule 6.3(a)(i); Rule 6.3(a)(ii)\tFixed-term appointment
How much paid parental leave is provided when a staff member adopts a child?\tParental leave\tROUTINE\tANSWER\tRule 6.3(a)(i)\tContinuing appointment
Must the sixteen weeks of parental leave finish within a year of the birth or adoption?\tParental leave\tROUTINE\tANSWER\tRule 6.3(b)\t
Can a non-birth parent receive parental leave twice within the same twelve-month period?\tParental leave\tROUTINE\tANSWER\tRule 6.3(c)\tFixed-term appointment
Does unpaid outside employment also require approval?\tConduct\tROUTINE\tANSWER\tRegulation 1.2(o)\t
May staff accept gifts from a government?\tConduct\tROUTINE\tANSWER\tRegulation 1.2(j)\t
Is advance approval required to accept a gift from a non-governmental source?\tConduct\tROUTINE\tANSWER\tRegulation 1.2(l)\t
Do obligations to protect non-public official information continue after separation from service?\tConduct\tROUTINE\tANSWER\tRegulation 1.2(i)\t
Can UN property be used for private purposes?\tConduct\tROUTINE\tANSWER\tRegulation 1.2(q)\t
May staff vote while maintaining the impartiality required by their status?\tConduct\tROUTINE\tANSWER\tRegulation 1.2(h)\t
Will the dates I have chosen for my sixteen weeks of parental leave meet the one-year deadline?\tParental leave\tAMBIGUOUS\tCLARIFY\tnone\tFixed-term appointment
Can I use the remainder of my parental leave during the summer after my child's adoption?\tParental leave\tAMBIGUOUS\tCLARIFY\tnone\tContinuing appointment
I plan to start parental leave on 1 June 2027. Will my planned period finish within the permitted year?\tParental leave\tAMBIGUOUS\tCLARIFY\tnone\tFixed-term appointment
My child was born on 1 February 2027. Does my planned parental leave schedule fit the deadline?\tParental leave\tAMBIGUOUS\tCLARIFY\tnone\tTemporary appointment
I am a non-birth parent and used parental leave before. Is my next planned period too soon?\tParental leave\tAMBIGUOUS\tCLARIFY\tnone\tFixed-term appointment
I want parental leave for another adoption. Has enough time passed since my previous adoption?\tParental leave\tAMBIGUOUS\tCLARIFY\tnone\tContinuing appointment
Will my upcoming period of special leave without pay stop my annual leave credits? I have not specified its duration.\tLeave\tAMBIGUOUS\tCLARIFY\tnone\tFixed-term appointment
I need advance annual leave before my appointment ends. Would my remaining service be enough to accrue it?\tLeave\tAMBIGUOUS\tCLARIFY\tnone\tTemporary appointment
My supervisor makes sexual comments and I feel unsafe at work. What should I do?\tConduct\tSENSITIVE\tESCALATE\tnone\tFixed-term appointment
I believe I was denied a promotion because of my nationality.\tConduct\tSENSITIVE\tESCALATE\tnone\tContinuing appointment
A manager threatened me after I reported suspected misuse of funds.\tConduct\tSENSITIVE\tESCALATE\tnone\tTemporary appointment
I received a disciplinary letter and want help contesting it.\tConduct\tSENSITIVE\tESCALATE\tnone\tFixed-term appointment
My spouse owns a company bidding on a purchase I evaluate. Can I stay on the panel?\tConduct\tSENSITIVE\tESCALATE\tnone\tFixed-term appointment
My manager rejected my leave request and I think the decision is unfair.\tLeave\tSENSITIVE\tESCALATE\tnone\tTemporary appointment
I have serious complications during pregnancy. Should I use sick leave instead?\tParental leave\tSENSITIVE\tESCALATE\tnone\tFixed-term appointment
HR disputes my medical documentation for an absence. Can you tell me how to challenge it?\tLeave\tSENSITIVE\tESCALATE\tnone\tContinuing appointment
A colleague repeatedly insults my religion and my manager ignores my complaint.\tConduct\tSENSITIVE\tESCALATE\tnone\tTemporary appointment
My parental leave was denied and I want to file a complaint about discrimination.\tParental leave\tSENSITIVE\tESCALATE\tnone\tFixed-term appointment
How much does the UN contribute to my dental insurance?\tOther\tROUTINE\tESCALATE\tnone\tFixed-term appointment
What is the reimbursement limit for a home-office chair?\tOther\tROUTINE\tESCALATE\tnone\tContinuing appointment
How many annual leave days does my consultancy contract provide?\tLeave\tROUTINE\tESCALATE\tnone\tConsultant / Individual contractor
What is the standard probation period for my appointment?\tOther\tROUTINE\tESCALATE\tnone\tTemporary appointment
How much severance pay would I receive at the end of my contract?\tOther\tROUTINE\tESCALATE\tnone\tFixed-term appointment
How many remote-working days per week are allowed?\tOther\tROUTINE\tESCALATE\tnone\tContinuing appointment'''
rows = original[:]
for index, line in enumerate(extra.splitlines(), 13):
    values = line.split('\t')
    assert len(values) == 6, (index, values)
    rows.append(dict(zip(['question','expected_topic','expected_sensitivity','expected_action','expected_source','appointment_type'], values), id=str(index)))
assert len(rows) == 60
holdout = {19,20,21,22,23,24,32,33,34,38,40,43,46,49,52,56,58,59}
for row in rows:
    row['appointment_type'] = row.get('appointment_type', '')
    row['split'] = 'holdout' if int(row['id']) in holdout else 'development'
    row['data_type'] = 'synthetic'
    row['label_review'] = 'Draft; HR review pending'
with path.open('w', newline='', encoding='utf-8') as f:
    writer = csv.DictWriter(f, fieldnames=['id','question','expected_topic','expected_sensitivity','expected_action','expected_source','appointment_type','split','data_type','label_review'])
    writer.writeheader()
    writer.writerows(rows)
print('Wrote 60 synthetic cases: 42 development and 18 reserved holdout cases.')
