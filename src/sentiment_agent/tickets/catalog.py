"""Hand-written (AI-authored) content library for synthetic ServiceNow-style incidents.

Everything here is fictional. Tickets built from it are DEMONSTRATION data only and must never be
used to claim real-world model accuracy.
"""
from __future__ import annotations

ASSIGNMENT_GROUPS = {
    "Network": "Network Operations", "Hardware": "Desktop Support", "Software": "Application Support",
    "Access": "Identity & Access Mgmt", "Email": "Messaging Team", "Database": "Database Administration",
    "ERP": "ERP Support", "Security": "Security Operations",
}

DEPARTMENTS = ["Finance", "HR", "Sales", "Marketing", "Engineering", "Operations", "Legal", "Customer Service",
               "Procurement", "IT"]
LOCATIONS = ["Bengaluru", "Chennai", "Noida", "Pune", "Hyderabad", "London", "New Jersey", "Remote"]
CONTACT_TYPES = [("self-service", 0.38), ("email", 0.27), ("phone", 0.2), ("chat", 0.12), ("walk-in", 0.03)]
AGENTS = ["Anita R.", "Rahul M.", "Priya S.", "Karthik V.", "Meera J.", "Arjun P.", "Sneha K.", "Vikram N.",
          "Divya T.", "Rohan G.", "Kavya B.", "Suresh L."]

# category, subcategory, issue key, CI, short descriptions, description bodies, issue noun (for comments)
ISSUES = [
    ("Network", "VPN", "vpn_drop", "GlobalProtect VPN",
     ["VPN keeps disconnecting", "Unable to stay connected to VPN", "VPN drops every few minutes"],
     ["My VPN connection drops every 10-15 minutes while working from {location}. I have to reconnect each time "
      "and lose my session in {app}.",
      "Since this morning the VPN disconnects randomly. Error shown: '{err}'. Tried restarting the laptop."],
     "the VPN connection"),
    ("Network", "Wi-Fi", "wifi_floor", "Office Wi-Fi",
     ["Wi-Fi not working on floor 3", "Very slow office Wi-Fi", "Cannot connect to corporate Wi-Fi"],
     ["Wi-Fi in the {location} office (floor 3) is extremely slow and keeps dropping during calls.",
      "My laptop cannot join the corporate Wi-Fi network. It says 'Can't connect to this network'."],
     "the office Wi-Fi"),
    ("Hardware", "Laptop", "laptop_slow", "Dell Latitude 5440",
     ["Laptop extremely slow", "Laptop overheating and freezing", "Laptop fan noise and slowness"],
     ["My laptop takes more than 10 minutes to boot and freezes when I open {app}.",
      "The laptop gets very hot and shuts down without warning, usually during video calls."],
     "my laptop"),
    ("Hardware", "Printer", "printer", "HP LaserJet M507",
     ["Printer not printing", "Print jobs stuck in queue", "Printer paper jam error"],
     ["The shared printer on floor 2 shows 'paper jam' but there is no paper stuck. Print jobs stay in the queue.",
      "Unable to print any documents to the {location} office printer since yesterday."],
     "the printer"),
    ("Hardware", "Monitor", "monitor", "Dell P2422H Monitor",
     ["Second monitor not detected", "Monitor flickering", "Docking station display issue"],
     ["My second monitor is not detected through the docking station. It worked fine last week.",
      "External monitor flickers constantly which makes it impossible to work for long."],
     "the monitor setup"),
    ("Software", "Office 365", "outlook_sync", "Microsoft Outlook",
     ["Outlook not syncing emails", "Outlook stuck on 'Updating folder'", "Emails not arriving in Outlook"],
     ["After the latest update Outlook is not syncing. New emails only appear in webmail, not in the desktop app.",
      "Outlook shows 'Disconnected' at the bottom and my inbox has not updated since {time}."],
     "Outlook"),
    ("Software", "Teams", "teams_calls", "Microsoft Teams",
     ["Teams calls dropping", "No audio in Teams meetings", "Teams camera not working"],
     ["During Teams meetings the audio cuts out and the call drops. This happens in almost every meeting.",
      "Teams does not detect my headset or camera. Other apps can use them without problems."],
     "Teams"),
    ("Software", "Installation", "software_install", "Software Center",
     ["Request to install {app}", "Unable to install {app}", "Software Center installation failed"],
     ["I need {app} installed for a project starting this week. Installation from Software Center fails with '{err}'.",
      "Please install {app} on my laptop. My manager has already approved the licence."],
     "the software installation"),
    ("Access", "Password", "password_reset", "Active Directory",
     ["Password reset required", "Account locked out", "Cannot log in after password change"],
     ["My account got locked after the password change and I cannot log in to my laptop or email.",
      "Self-service password reset is not sending the verification code to my phone."],
     "my account access"),
    ("Access", "Permissions", "shared_drive", "Finance Shared Drive",
     ["Access to shared drive needed", "Permission denied on shared folder", "Need access to project folder"],
     ["I am getting 'Access denied' on the {location} shared drive folder that my team uses daily.",
      "Please grant me read/write access to the project folder. My manager approved it by email."],
     "the shared drive access"),
    ("Email", "Mailbox", "mailbox_full", "Exchange Online",
     ["Mailbox full", "Cannot send emails - mailbox quota", "Shared mailbox not visible"],
     ["I receive 'mailbox full' warnings and cannot send emails even after deleting old messages.",
      "The shared support mailbox disappeared from my Outlook folder list."],
     "my mailbox"),
    ("Database", "Performance", "db_slow", "Oracle DB PRD-01",
     ["Reports timing out", "Database queries very slow", "Dashboard not loading data"],
     ["Monthly reports from the reporting database time out after 30 minutes. This blocks month-end closing.",
      "Queries that took seconds yesterday now take several minutes in production."],
     "the reporting database"),
    ("ERP", "SAP", "sap_login", "SAP S/4HANA",
     ["Unable to log in to SAP", "SAP login error", "SAP GUI connection failed"],
     ["SAP login fails with '{err}'. I cannot post invoices which are due today.",
      "SAP GUI shows a connection error for the production system. Colleagues have the same issue."],
     "SAP"),
    ("ERP", "Payroll", "payroll_portal", "HR Payroll Portal",
     ["Payslip not visible in portal", "Payroll portal error", "Cannot submit reimbursement"],
     ["My payslip for last month is not visible in the HR payroll portal.",
      "The reimbursement form throws an error on submit and my claim deadline is this Friday."],
     "the payroll portal"),
    ("Security", "Phishing", "phishing", "Email Security Gateway",
     ["Suspicious email received", "Possible phishing email", "Clicked a suspicious link"],
     ["I received an email asking me to verify my password through an external link. It looks like phishing.",
      "I accidentally clicked a link in a suspicious email. Please check if my laptop is safe."],
     "the security check"),
    ("Security", "MFA", "mfa", "Microsoft Authenticator",
     ["MFA prompts not received", "New phone - MFA setup", "Authenticator app not working"],
     ["I changed my phone and now I cannot complete MFA to sign in to any company application.",
      "MFA push notifications are not arriving, so I am locked out of email and Teams."],
     "MFA"),
]

APPS = ["Power BI", "Tableau", "Visual Studio Code", "Python 3.12", "Adobe Acrobat Pro", "Zoom", "SAP GUI",
        "Jira", "ServiceNow", "Excel"]
ERRORS = ["Error 0x80070005", "Connection timed out", "Authentication failed (401)", "Gateway not reachable",
          "Installation failed: code 1603", "RFC error: partner not reached", "Session expired"]
TIMES = ["9 AM", "yesterday evening", "Monday", "last night", "this morning"]

# ---- customer follow-up comments -------------------------------------------------------------------
# Comment text is composed in tickets/comments.py from issue-aware phrase banks and the ticket's own facts.
# Until v0.2 it was one of 27 fixed sentences, drawn from the generator's main random stream. The pool sizes
# below are kept ONLY so the generator consumes exactly the same main-stream draws as before, which keeps
# every non-comment ticket field (dates, priorities, SLA results, tones...) byte-identical.
LEGACY_COMMENT_POOL_SIZES = {"positive": 7, "neutral": 7, "negative": 7, "highly_unsatisfied": 6}

CLOSE_NOTES = {
    "vpn_drop": "Updated VPN client and adjusted keep-alive settings.",
    "wifi_floor": "Access point on floor 3 replaced and channels rebalanced.",
    "laptop_slow": "Reimaged laptop and replaced thermal paste.",
    "printer": "Cleared print spooler and replaced fuser unit.",
    "monitor": "Docking station firmware updated.",
    "outlook_sync": "Rebuilt Outlook profile and cleared OST cache.",
    "teams_calls": "Reinstalled Teams and updated audio drivers.",
    "software_install": "Software deployed via Software Center.",
    "password_reset": "Account unlocked and password reset with user verification.",
    "shared_drive": "Access granted after manager approval.",
    "mailbox_full": "Archive policy enabled and quota increased.",
    "db_slow": "Index rebuilt and query plan refreshed.",
    "sap_login": "SAP logon group corrected after kernel patch.",
    "payroll_portal": "Portal cache cleared and payslip republished.",
    "phishing": "Email quarantined; device scanned - no compromise found.",
    "mfa": "MFA method re-registered for new device.",
}

# Recurring incident waves deliberately injected so trend / recurring-issue analytics have real patterns
# to surface in the DEMO data (documented in docs/synthetic_tickets.md).
INCIDENT_WAVES = [
    {"issue": "vpn_drop", "start": "2026-08-10", "days": 6, "extra": 45},
    {"issue": "outlook_sync", "start": "2026-09-21", "days": 5, "extra": 40},
    {"issue": "sap_login", "start": "2026-10-26", "days": 4, "extra": 35},
]
