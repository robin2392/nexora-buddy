"""Fictional policy content for Nexora Technologies. ASCII only (PDF core fonts are latin-1).

Each document: file, kind (pdf|docx|txt), title, page_per_section (PDF), sections [(heading, [paragraphs])].
Paragraphs starting with "- " are rendered as bullets.
"""

DOCUMENTS = [
    # ------------------------------------------------------------------ general (all roles)
    {
        "file": "company-handbook.pdf", "kind": "pdf", "page_per_section": True,
        "title": "Nexora Technologies - Company Handbook",
        "sections": [
            ("1. Welcome to Nexora Technologies", [
                "Nexora Technologies is a fictional software company founded in 2014. Our headquarters is in Bengaluru and our engineering centre is in Kochi. We build workforce-automation software for mid-sized enterprises.",
                "Our values are: Customer first, Own it, Keep learning, and Respect always.",
                "Nexora has four departments: Human Resources, Information Technology, Engineering and Administration. Every employee belongs to exactly one department and reports to a named manager.",
            ]),
            ("2. Working at Nexora", [
                "Standard office hours are 09:30 to 18:00, Monday to Friday. Core collaboration hours are 10:00 to 16:00, when everyone is expected to be reachable.",
                "Access to the office is by ID badge. Visitors must be registered at reception by their host and wear a visitor pass at all times.",
                "The dress code is business casual. Client-facing staff should dress formally on customer visit days.",
                "Nexora observes 12 public holidays and 2 floating holidays each year. The holiday calendar is published by Human Resources every December.",
                "Salaries are paid on the last working day of every month. Expense claims must be submitted within 30 days of the expense, with receipts, through the finance portal.",
            ]),
            ("3. Code of Conduct", [
                "Nexora has zero tolerance for harassment, discrimination or bullying. Complaints of sexual harassment are handled by the Internal Committee under the POSH Act and are kept strictly confidential.",
                "Employees must declare any conflict of interest to their manager and Human Resources. Gifts from customers or vendors worth more than INR 2,000 must be declared and may not be accepted without approval.",
                "Customer data and source code are confidential. Never share them outside Nexora, and never post about internal matters on social media.",
                "Report any suspected breach of this code to Human Resources at hr@nexora.example. Retaliation against someone who reports in good faith is a disciplinary offence.",
            ]),
            ("4. Benefits and Support", [
                "- Health insurance: INR 5 lakh family floater cover, active from the first day of employment.",
                "- Learning budget: INR 25,000 per employee per year for courses, books and certifications.",
                "- Referral bonus: INR 30,000 when a referred candidate completes 6 months at Nexora.",
                "- Annual health check-up and a confidential 24x7 employee assistance programme for counselling.",
                "- Subsidised lunch in the cafeteria on office days.",
                "Contacts: Human Resources hr@nexora.example (ext 2100). IT Helpdesk it-helpdesk@nexora.example (ext 2200). Administration and facilities admin@nexora.example (ext 2300).",
            ]),
        ],
    },
    {
        "file": "leave-policy.pdf", "kind": "pdf", "page_per_section": False,
        "title": "Nexora Technologies - Leave Policy (v3.0)",
        "sections": [
            ("1. Purpose and Scope", [
                "This policy explains the leave entitlements of all permanent Nexora employees and how to apply for leave. It is owned by Human Resources.",
            ]),
            ("2. Types of Leave", [
                "- Annual leave: 24 working days per calendar year, accruing at 2 days per month.",
                "- Sick leave: 10 working days per year. A medical certificate is required for sick leave longer than 2 consecutive days.",
                "- Casual leave: 6 days per year, with a maximum of 3 consecutive days at a time.",
                "- Public holidays: 12 fixed holidays and 2 floating holidays per year, as per the published calendar.",
            ]),
            ("3. Special Leave", [
                "- Maternity leave: 26 weeks of paid leave for eligible employees.",
                "- Paternity leave: 10 working days, to be taken within 6 months of the child's birth.",
                "- Bereavement leave: 5 days on the death of an immediate family member.",
                "- Marriage leave: 5 days, once during employment.",
            ]),
            ("4. Applying for Leave", [
                "Apply through the HR portal. Your reporting manager approves leave requests. Give at least 3 working days notice for leave of 3 days or more, and at least 2 weeks notice for leave longer than 5 days.",
                "Leave longer than 15 consecutive days also needs approval from Human Resources.",
                "If you are unwell and cannot give notice, inform your manager before 10:00 on the first day of absence.",
            ]),
            ("5. Carry Forward and Encashment", [
                "Up to 10 days of unused annual leave can be carried forward to the next year and must be used by 31 March. Any balance above 10 days lapses at the end of December.",
                "Leave cannot be encashed during employment. On leaving Nexora, up to 10 days of unused annual leave are encashed in the final settlement.",
            ]),
            ("6. New Joiners and Probation", [
                "Annual leave accrues from your date of joining, pro-rated for the first year. New joiners may take accrued leave from the first month with manager approval, but cannot take more than the balance accrued so far.",
                "Sick leave for the first year is pro-rated by the number of months worked.",
            ]),
            ("7. Unapproved Absence", [
                "Absence for more than 3 consecutive days without approval or notice is treated as absence without leave. It is unpaid and may lead to disciplinary action under the HR Policy.",
            ]),
        ],
    },
    {
        "file": "work-from-home-policy.txt", "kind": "txt", "page_per_section": False,
        "title": "Nexora Technologies - Work From Home Policy (v1.4)",
        "sections": [
            ("1. Hybrid Working Model", [
                "Nexora follows a hybrid model: 3 days in the office and 2 days working from home each week. Tuesday, Wednesday and Thursday are the anchor days when all team members come to the office.",
                "The first Tuesday of every month is the company all-hands day. Working from home is not permitted on all-hands days.",
            ]),
            ("2. New Joiners", [
                "During the first 30 days, new joiners work from the office full time so that onboarding, training and equipment set-up can be completed in person.",
            ]),
            ("3. Additional Work From Home", [
                "Working from home on days beyond the standard 2 days per week needs approval from your reporting manager. Up to 10 additional work-from-home days are allowed per quarter.",
                "Working from a different city for a longer period is allowed up to 15 days per year and needs approval from both your manager and Human Resources.",
            ]),
            ("4. Availability and Security", [
                "When working from home you must be online on Slack and reachable during core hours, 10:00 to 16:00.",
                "You must connect through the Nexora VPN with multi-factor authentication. Do not use public Wi-Fi without the VPN, and never store company data on personal devices.",
            ]),
            ("5. Home Office Support", [
                "After completing probation, employees receive a one-time home office allowance of INR 15,000 for a desk, chair or similar items. A monthly internet reimbursement of INR 1,000 is available to all employees who work from home at least 8 days per month.",
            ]),
        ],
    },
    {
        "file": "it-policy.docx", "kind": "docx", "page_per_section": False,
        "title": "Nexora Technologies - IT Policy (v2.2)",
        "sections": [
            ("1. Acceptable Use", [
                "Company systems are for business use. Limited personal use is allowed if it does not affect work or security. Never install unlicensed software and never share your credentials with anyone, including colleagues and IT staff.",
            ]),
            ("2. Accounts and Multi-Factor Authentication", [
                "Every employee receives a company email account in the format first.last@nexora.example, plus Slack and VPN access, on the first day of joining.",
                "Multi-factor authentication (MFA) using an authenticator app is mandatory for email, Slack, VPN and all internal systems.",
                "Passwords must be at least 14 characters long. Passwords are changed only when there is a suspicion of compromise. Use the company password manager.",
                "If you lose access to your MFA device, contact the IT Helpdesk. Your identity will be verified before MFA is reset.",
            ]),
            ("3. VPN", [
                "The Nexora VPN client must be used whenever you work outside the office network. The client is pre-installed on company laptops.",
            ]),
            ("4. Requesting Software Access", [
                "Standard tools such as VS Code, Slack, Zoom, GitHub, Jira and Confluence are pre-approved for the relevant roles. All other software access must be requested.",
                "To request software access, raise a software access request through Nexora Buddy or the IT portal. State the software name and a clear business justification. Requests are assigned to the IT team for approval.",
                "IT aims to respond within 2 business days. Software with a licence cost above INR 50,000 per year also needs approval from your manager and department head.",
            ]),
            ("5. Data Classification", [
                "Company information is classified as Public, Internal, Confidential or Restricted. Confidential and Restricted data must not be copied to personal email, personal cloud storage or removable media.",
            ]),
            ("6. Reporting Incidents", [
                "Report a lost or stolen device to the IT Helpdesk within 2 hours. Report phishing emails by using the Report Phishing button in your mail client. Do not click links or open attachments in suspicious messages.",
                "The IT Helpdesk is staffed from 09:00 to 19:00 on working days at it-helpdesk@nexora.example, ext 2200.",
            ]),
        ],
    },
    {
        "file": "asset-policy.docx", "kind": "docx", "page_per_section": False,
        "title": "Nexora Technologies - Asset Policy (v1.6)",
        "sections": [
            ("1. Standard Issue", [
                "Every new employee is issued a 14-inch business laptop with 16 GB RAM, an ID badge and a headset. Engineers receive a laptop with 32 GB RAM. Standard equipment is collected from the IT desk on Floor 2 on or before the first day of joining.",
                "Each employee is entitled to one company laptop at a time. A second laptop is not permitted. If your laptop is being repaired, IT can lend you a loaner laptop for up to 14 days.",
            ]),
            ("2. Requesting Additional Assets", [
                "Additional assets include external monitors, keyboards, mice, docking stations and laptop stands. Mobile phones are issued only to employees on the on-call rota.",
                "To request an asset, raise an asset request through Nexora Buddy or the IT portal. State the asset type and a business justification. Requests are approved by the IT team.",
                "Assets costing more than INR 25,000 also need manager approval. After approval, delivery takes about 5 business days.",
            ]),
            ("3. Care and Loss", [
                "Employees must take reasonable care of company assets. Report loss, theft or damage to IT within 24 hours. An employee may be held responsible for loss or damage caused by negligence.",
            ]),
            ("4. Refresh and Return", [
                "Laptops are refreshed every 3 years. When you leave Nexora, all assets must be returned to IT by your last working day. The final settlement may be held until assets are returned.",
            ]),
        ],
    },
    {
        "file": "employee-onboarding-guide.pdf", "kind": "pdf", "page_per_section": True,
        "title": "Nexora Technologies - Employee Onboarding Guide",
        "sections": [
            ("1. Before and on Your First Day", [
                "Welcome to Nexora! Before your first day, Human Resources will send your offer documents and the e-signature pack. Please sign the employment contract and policy acknowledgements as soon as possible.",
                "On day one, report to reception at 09:30. You will meet your HR partner, receive your ID badge and collect your laptop from the IT desk on Floor 2. Administration will walk you through the office and allocate your desk.",
                "Your onboarding checklist is available in Nexora Buddy. It lists every task, who owns it and whether it is complete.",
            ]),
            ("2. Your Onboarding Checklist", [
                "- Sign the employment contract and policy acknowledgements (Human Resources).",
                "- Submit your bank details and tax forms, needed for your first payroll (Human Resources).",
                "- Collect your laptop and ID badge (IT).",
                "- Set up email, Slack and VPN with multi-factor authentication (IT).",
                "- Complete Information Security awareness training within your first week (IT).",
                "- Complete Code of Conduct and POSH training within your first two weeks (Human Resources).",
                "- Meet your manager to agree your 30-60-90 day goals (your department).",
                "- Office tour and desk allocation (Administration).",
            ]),
            ("3. Introduction Meetings", [
                "In your first two weeks you will have introduction meetings with Human Resources, your manager and your team. You will also be paired with an onboarding buddy who answers day-to-day questions.",
                "Introduction meetings are booked with Human Resources. You can ask Nexora Buddy to book one by giving the meeting type and your preferred date. Human Resources reviews the request and confirms the slot.",
            ]),
            ("4. Probation and Reviews", [
                "The probation period is 6 months. Your manager holds a formal review with you at 3 months and at 6 months. Confirmation of employment is communicated by Human Resources after the 6-month review.",
                "If you have questions at any point, ask your buddy, your manager, Human Resources at hr@nexora.example, or the Nexora Buddy assistant.",
            ]),
        ],
    },
    # ------------------------------------------------------------------ HR only
    {
        "file": "hr-policy.docx", "kind": "docx", "page_per_section": False,
        "title": "Nexora Technologies - HR Policy (CONFIDENTIAL - HR only)",
        "sections": [
            ("1. Compensation Bands", [
                "This section is confidential to Human Resources. Salary bands are annual fixed pay in INR lakh per annum (LPA).",
                "- L1 Associate Engineer: 4.5 to 7 LPA.",
                "- L2 Software Engineer: 7 to 12 LPA.",
                "- L3 Senior Engineer: 12 to 20 LPA.",
                "- L4 Lead Engineer: 20 to 32 LPA.",
                "- L5 Engineering Manager: 28 to 45 LPA.",
                "Annual increments range from 6 to 12 percent depending on the performance rating. The variable bonus is up to 10 percent of fixed pay and is paid in April.",
            ]),
            ("2. Performance Management", [
                "Performance is rated on a scale of 1 to 5 once a year. Employees rated 1 or 2 are placed on a Performance Improvement Plan (PIP) lasting 60 days. HR partners must review every PIP before it starts.",
            ]),
            ("3. Disciplinary Procedure", [
                "Disciplinary action follows four steps: verbal warning, written warning, final written warning and termination. Gross misconduct such as fraud, harassment or data theft may lead to immediate suspension pending investigation.",
                "Every disciplinary case must be documented by the HR partner and reviewed by the HR Manager before any written warning is issued.",
            ]),
            ("4. Separation", [
                "The notice period is 60 days for confirmed employees and 30 days during probation. HR may waive part of the notice period with written approval of the HR Manager. Background verification is completed within 30 days of joining.",
            ]),
            ("5. Grievances and Employee Data", [
                "Grievances are first raised with the reporting manager and escalated to the HR partner within 5 working days if unresolved. Harassment complaints go directly to the Internal Committee.",
                "Employee personal data, including salary, medical and disciplinary records, may only be accessed by authorised HR staff and must never be shared by email without encryption.",
            ]),
            ("6. HR Approval Authority", [
                "HR approves introduction meeting requests, leave exceptions beyond 15 consecutive days and changes to reporting lines. Compensation changes need approval from the HR Manager and the Finance Head.",
            ]),
        ],
    },
    # ------------------------------------------------------------------ IT only
    {
        "file": "it-security-runbook.txt", "kind": "txt", "page_per_section": False,
        "title": "Nexora Technologies - IT Security Operations Runbook (INTERNAL - IT only)",
        "sections": [
            ("1. Incident Severity and Response Times", [
                "- P1 Critical (outage or confirmed data breach): respond within 15 minutes, update every 30 minutes.",
                "- P2 High (major service degraded): respond within 1 hour.",
                "- P3 Medium (single-user or minor issue): respond within 1 business day.",
                "- P4 Low (request or question): respond within 3 business days.",
                "A P1 incident must be declared by the on-call IT engineer in the incident channel and the IT Support Lead must be informed immediately.",
            ]),
            ("2. Break-Glass Administrator Account", [
                "Break-glass administrator credentials are stored in the IT vault. Use requires dual authorisation from two IT staff members and a recorded reason. The credentials must be rotated within 24 hours of any use.",
            ]),
            ("3. MFA Reset Verification", [
                "Before resetting MFA for a user, the helpdesk engineer must verify identity through a video call with the user and confirmation from the user's reporting manager. Log the ticket number and the verifier in the service desk.",
            ]),
            ("4. Privileged Access Reviews", [
                "Administrator and privileged access is reviewed every quarter. Accounts with no sign-in for 60 days are disabled. Departing employees have all accounts disabled within 1 hour of their exit time.",
            ]),
            ("5. Patching and Backups", [
                "Servers are patched in the maintenance window every Saturday from 22:00 to 02:00 IST. Critical security patches may be applied out of band with approval of the IT Support Lead.",
                "Backups run nightly. A restore test is performed monthly and its result is recorded in the service desk.",
            ]),
            ("6. Asset Wiping", [
                "Returned laptops are wiped using the standard secure-erase procedure and re-imaged before being reissued. Record the asset tag and wipe confirmation in the asset register.",
            ]),
        ],
    },
]
