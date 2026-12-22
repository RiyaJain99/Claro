"""
DEMO MAILBOX for the RAG features.

Demo mode (no credentials.json) only had six inbox emails, which is too few
to show search working. "Sync for search" in demo mode loads this larger,
fictional mailbox instead: more inbox emails, emails the user "sent", and
the text of two PDF attachments.

Everything here is made up. Companies and people are fictional.
"""

from app.gmail_service import MOCK_EMAILS

DEMO_EXTRA_EMAILS = [
    {
        "id": "msg_007",
        "threadId": "thread_001",
        "subject": "Re: Q3 planning meeting moved to Monday 10:00",
        "sender": "sarah.chen@techcorp.com",
        "recipient": "me@domain.com",
        "date": "Fri, 07 Aug 2026 16:05:00 +0000",
        "snippet": "Quick update: the Q3 planning meeting is now on Monday, Aug 10 at 10:00 AM in Conference Room B.",
        "body": "Hi team,\n\nQuick update: the Q3 planning meeting is now on Monday, Aug 10 at 10:00 AM in Conference Room B. A Zoom link is in the calendar invite for anyone remote.\n\nPlease review the roadmap PDF from my earlier email before the meeting.\n\nThanks,\nSarah",
    },
    {
        "id": "msg_008",
        "threadId": "thread_008",
        "subject": "Your AWS bill for July 2026 has been paid",
        "sender": "no-reply@aws-billing.example.com",
        "recipient": "me@domain.com",
        "date": "Mon, 03 Aug 2026 06:30:00 +0000",
        "snippet": "Your July 2026 bill of $842.17 was charged to your default payment method.",
        "body": "Hello,\n\nYour July 2026 bill of $842.17 was charged to your default payment method on Aug 3, 2026. No action is needed.\n\nTop services: EC2 ($512.40), RDS ($221.09), S3 ($108.68).\n\nAWS Billing",
    },
    {
        "id": "msg_009",
        "threadId": "thread_009",
        "subject": "Invoice #INV-2026-091 - Payment received",
        "sender": "billing@cloudservices.io",
        "recipient": "me@domain.com",
        "date": "Mon, 03 Aug 2026 12:00:00 +0000",
        "snippet": "Thank you! We received your payment of $310.00 for invoice #INV-2026-091.",
        "body": "Hi there,\n\nThank you! We received your payment of $310.00 for invoice #INV-2026-091 (Object Storage, July). This invoice is now fully paid.\n\nCloudServices Billing Team",
    },
    {
        "id": "msg_010",
        "threadId": "thread_010",
        "subject": "Offer letter: Data Science Intern - Nimbus Analytics",
        "sender": "hr@nimbusanalytics.example.com",
        "recipient": "me@domain.com",
        "date": "Tue, 04 Aug 2026 10:45:00 +0000",
        "snippet": "Congratulations! We are pleased to offer you the Data Science Intern role. Please accept by Aug 14, 2026.",
        "body": "Dear Sam,\n\nCongratulations! We are pleased to offer you the Data Science Intern role at Nimbus Analytics. The stipend is Rs 40,000 per month and the joining date is Sept 1, 2026.\n\nPlease accept the offer by Aug 14, 2026 by replying to this email. The full offer letter is attached.\n\nWarm regards,\nMeera Iyer\nHR, Nimbus Analytics",
    },
    {
        "id": "msg_011",
        "threadId": "thread_011",
        "subject": "Interview schedule: Kestrel AI - Technical Round 2",
        "sender": "priya.nair@kestrel-ai.example.com",
        "recipient": "me@domain.com",
        "date": "Wed, 05 Aug 2026 13:20:00 +0000",
        "snippet": "Your technical round 2 is scheduled for Wednesday, Aug 12 at 3:00 PM IST on Google Meet.",
        "body": "Hi Sam,\n\nYour technical round 2 with Kestrel AI is scheduled for Wednesday, Aug 12 at 3:00 PM IST on Google Meet. It will last 60 minutes and cover machine learning fundamentals and a short coding exercise in Python.\n\nThe interviewer is Arjun Mehta, Senior ML Engineer.\n\nBest,\nPriya Nair\nTalent Team, Kestrel AI",
    },
    {
        "id": "msg_012",
        "threadId": "thread_012",
        "subject": "Library notice: overdue book",
        "sender": "library@university.example.edu",
        "recipient": "me@domain.com",
        "date": "Tue, 04 Aug 2026 08:00:00 +0000",
        "snippet": "The book 'Designing Data-Intensive Applications' was due on Aug 2. A fine of Rs 10 per day applies.",
        "body": "Dear student,\n\nThe book 'Designing Data-Intensive Applications' by Martin Kleppmann was due on Aug 2, 2026. A fine of Rs 10 per day applies until it is returned to the Central Library.\n\nCentral Library",
    },
    {
        "id": "msg_013",
        "threadId": "thread_002",
        "subject": "RESOLVED: Incident #48291 Database connection timeout",
        "sender": "alerts@pagerduty.com",
        "recipient": "me@domain.com",
        "date": "Fri, 07 Aug 2026 09:25:00 +0000",
        "snippet": "Incident #48291 was resolved at 09:20 UTC after the replica pool was scaled from 3 to 6 instances.",
        "body": "[RESOLVED]\nIncident #48291 on db-primary-02 was resolved at 09:20 UTC.\n\nResolution: the read replica pool was scaled from 3 to 6 instances and a slow analytics query was moved to the reporting replica. Latency is back under 300ms.\n\nResolved by: on-call engineer Kiran Rao",
    },
    {
        "id": "msg_014",
        "threadId": "thread_014",
        "subject": "Team offsite in Goa - travel details",
        "sender": "ops@techcorp.com",
        "recipient": "me@domain.com",
        "date": "Thu, 06 Aug 2026 11:10:00 +0000",
        "snippet": "Our team offsite will be in Goa from Sept 18 to Sept 20. Flights and rooms at Seabreeze Resort are booked.",
        "body": "Hi everyone,\n\nOur team offsite will be in Goa from Sept 18 to Sept 20, 2026. Flights from Bengaluru and rooms at the Seabreeze Resort are booked for everyone. Tickets will be shared closer to the date.\n\nPlease tell us about any dietary requirements by Aug 25.\n\nOps Team",
    },
    {
        "id": "msg_015",
        "threadId": "thread_015",
        "subject": "Re: Enterprise evaluation - follow-up question",
        "sender": "david.k@enterpriseclient.org",
        "recipient": "sales@domain.com",
        "date": "Thu, 06 Aug 2026 15:40:00 +0000",
        "snippet": "One more question from our compliance team: can our data be hosted in the EU?",
        "body": "Hello again,\n\nOne more question from our compliance team: can our data be hosted in the EU? Several of our offices are in Germany and France.\n\nThanks,\nDavid Kaplan\nIT Security Director",
    },
    {
        "id": "msg_016",
        "threadId": "thread_016",
        "subject": "Electricity bill for July",
        "sender": "billing@citypower.example.com",
        "recipient": "me@domain.com",
        "date": "Wed, 05 Aug 2026 07:15:00 +0000",
        "snippet": "Your electricity bill of Rs 2,340 for July is due on Aug 20, 2026.",
        "body": "Dear customer,\n\nYour electricity bill of Rs 2,340 for July (412 units) is due on Aug 20, 2026. Pay online to avoid a late fee.\n\nCityPower",
    },
    {
        "id": "msg_017",
        "threadId": "thread_017",
        "subject": "Hackathon results: your team placed 2nd!",
        "sender": "events@devfest.example.org",
        "recipient": "me@domain.com",
        "date": "Mon, 03 Aug 2026 18:00:00 +0000",
        "snippet": "Congratulations to team Byte Brigade for placing 2nd out of 64 teams. Prize: Rs 25,000.",
        "body": "Hi Byte Brigade,\n\nCongratulations on placing 2nd out of 64 teams at DevFest Hack 2026 with your project 'GreenRoute'. The prize of Rs 25,000 will be transferred within two weeks.\n\nDevFest Team",
    },
    {
        "id": "msg_018",
        "threadId": "thread_018",
        "subject": "Elective course registration closes Friday",
        "sender": "academics@university.example.edu",
        "recipient": "me@domain.com",
        "date": "Mon, 03 Aug 2026 09:00:00 +0000",
        "snippet": "Registration for Fall electives closes on Friday, Aug 14 at 5:00 PM.",
        "body": "Dear students,\n\nRegistration for Fall electives closes on Friday, Aug 14 at 5:00 PM on the student portal. Popular choices this term: Deep Learning, Cloud Computing and Information Retrieval.\n\nOffice of Academics",
    },
    {
        "id": "msg_019",
        "threadId": "thread_019",
        "subject": "Security alert: new sign-in on Windows",
        "sender": "no-reply@accounts.example.com",
        "recipient": "me@domain.com",
        "date": "Sun, 02 Aug 2026 21:30:00 +0000",
        "snippet": "We noticed a new sign-in to your account from Chrome on Windows in Pune, India.",
        "body": "We noticed a new sign-in to your account from Chrome on Windows in Pune, India on Aug 2 at 9:30 PM. If this was you, no action is needed.",
    },
]

DEMO_SENT_EMAILS = [
    {
        "id": "sent_001",
        "threadId": "thread_s001",
        "subject": "Re: Pricing for 120 seats",
        "recipient": "procurement@acmecorp.example.com",
        "date": "Sun, 12 Jul 2026 10:30:00 +0000",
        "body": "Hi Laura,\n\nThanks for your interest. Our enterprise pricing sheet is attached. The Enterprise plan is $18 per user per month, billed annually, and includes single sign-on and priority support.\n\nHappy to set up a demo whenever suits you.\n\nBest,\nSam",
    },
    {
        "id": "sent_002",
        "threadId": "thread_s002",
        "subject": "Product FAQ: Enterprise features",
        "recipient": "team@domain.com",
        "date": "Tue, 30 Jun 2026 14:00:00 +0000",
        "body": "Hi team,\n\nFor customer questions, here are the agreed answers:\n- Single sign-on: SAML 2.0 with Okta and Azure AD, Enterprise plan only.\n- Compliance: our SOC2 Type II report is available under NDA.\n- Data hosting: us-east-1 by default, and eu-west-1 (Ireland) for customers who need EU hosting.\n\nBest,\nSam",
    },
    {
        "id": "sent_003",
        "threadId": "thread_001",
        "subject": "Re: Q3 Product Roadmap Review & Resource Allocation",
        "recipient": "sarah.chen@techcorp.com",
        "date": "Fri, 07 Aug 2026 10:02:00 +0000",
        "body": "Hi Sarah,\n\nThanks for sharing the roadmap. I'm free tomorrow between 2 and 4 pm for the sync.\n\nBest,\nSam",
    },
    {
        "id": "sent_004",
        "threadId": "thread_009",
        "subject": "Re: Invoice #INV-2026-091",
        "recipient": "billing@cloudservices.io",
        "date": "Mon, 03 Aug 2026 11:20:00 +0000",
        "body": "Hello,\n\nPayment for invoice #INV-2026-091 has been processed today. Please confirm once it's received.\n\nBest,\nSam",
    },
    {
        "id": "sent_005",
        "threadId": "thread_011",
        "subject": "Re: Interview availability",
        "recipient": "priya.nair@kestrel-ai.example.com",
        "date": "Wed, 05 Aug 2026 12:10:00 +0000",
        "body": "Hi Priya,\n\nWednesday, Aug 12 at 3:00 PM IST works well for me. Looking forward to it.\n\nBest,\nSam",
    },
    {
        "id": "sent_006",
        "threadId": "thread_014",
        "subject": "Re: Team offsite in Goa - travel details",
        "recipient": "ops@techcorp.com",
        "date": "Thu, 06 Aug 2026 12:00:00 +0000",
        "body": "Hi Ops team,\n\nThanks for organising this. I'm vegetarian, no other requirements.\n\nBest,\nSam",
    },
]

# Text of PDF attachments, one string per page.
DEMO_ATTACHMENTS = {
    "msg_001": [
        {
            "filename": "Q3_Roadmap.pdf",
            "size_bytes": 186412,
            "pages": [
                "Q3 2026 Product Roadmap - Overview\nGoal: launch the AI Email Agent public beta on Sept 15, 2026 and reach 500 weekly active users by the end of Q3.\nOwner: Sarah Chen, VP of Product.",
                "Open decisions before Monday's planning meeting\n1. Finalise resource allocation for the AI Email Agent module: 2 backend engineers and 1 frontend engineer.\n2. Agree the backend API scaling plan, including database connection pooling.\n3. Approve the Groq LLM integration budget, capped at $400 per month.",
                "Timeline\nAug 10: Q3 planning meeting\nAug 24: internal alpha\nSept 15: public beta launch\nRisks: LLM rate limits during peak hours; hiring the second backend engineer.",
            ],
        }
    ],
    "msg_010": [
        {
            "filename": "Offer_Letter_Nimbus.pdf",
            "size_bytes": 94208,
            "pages": [
                "Nimbus Analytics - Internship Offer\nRole: Data Science Intern\nDuration: 6 months, Sept 1, 2026 to Feb 28, 2027\nLocation: Bengaluru (hybrid, 3 days in office)\nStipend: Rs 40,000 per month",
                "Documents to bring on day one: signed offer letter, college ID card, and a no-objection certificate from your university.",
            ],
        }
    ],
}


def demo_inbox_emails():
    """All demo inbox emails: the original six plus the extras above."""
    return list(MOCK_EMAILS) + DEMO_EXTRA_EMAILS
