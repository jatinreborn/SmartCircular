"""Hand-labelled synthetic circulars. Labels are independent of application code."""
from dataclasses import dataclass


# Letter, department, semester, CGPA
PROFILES = [
    ("A", "CSE", 5, 7.5), ("B", "CSE", 6, 8), ("C", "ECE", 5, 7),
    ("D", "ISE", 7, 8.5), ("E", "MECH", 8, 6.5), ("F", "AIML", 3, 9),
    ("G", "AIDS", 6, None), ("H", "ECE", 8, 7.51),
]


@dataclass(frozen=True)
class Case:
    name: str
    text: str
    recipients: str
    dates: str = ""  # YYYY-MM-DD:class
    branches: str = ""
    semesters: str = ""
    cgpa: str = ""
    documents: str = ""
    actions: str = ""
    state: str = "restricted"


DEV = [
    Case("Merit scholarship", "Circular dated 02/01/2027. CSE students in 5th semester. Minimum CGPA 7.5. Submit the income certificate by 15 January 2027.",
         "A", "2027-01-02:issue_date 2027-01-15:submission_deadline", "CSE", "5", ">=7.5",
         "Income certificate", "Submit the income certificate by 15 January 2027."),
    Case("Exam registration", "Semesters 5 to 8. Registration closes 15-01-2027. Exam date: 20-01-2027. Bring your hall ticket.",
         "ABCDEGH", "2027-01-15:submission_deadline 2027-01-20:exam_date", semesters="5678", documents="Hall ticket", actions="Bring your hall ticket."),
    Case("Internal assessment", "ECE students of V semester. Examination scheduled on 15.01.2027. Bring your college ID.",
         "C","2027-01-15:exam_date","ECE","5",documents="College ID card",actions="Bring your college ID."),
    Case("Placement drive", "Only ECE and ISE students. CGPA > 7.5. Apply before 15th January 2027. Interview scheduled for January 20, 2027.",
         "DH","2027-01-15:submission_deadline 2027-01-20:event_date","ECE ISE",cgpa=">7.5",actions="Apply before 15th January 2027."),
    Case("Internships", "Semester 5 and 6. Maximum CGPA 7.5. Upload your resume. Last date: 15 Jan 2027.",
         "AC","2027-01-15:submission_deadline",semesters="56",cgpa="<=7.5",documents="Resume",actions="Upload your resume."),
    Case("NSS camp", "All students are welcome. Programme will be conducted on 2027-02-12. Register by 2027-02-10.",
         "ABCDEFGH","2027-02-12:event_date 2027-02-10:submission_deadline",actions="Register by 2027-02-10.",state="unrestricted"),
    Case("Workshop", "All branches except CSE. Event date: 5 March 2027. Bring your ID card.",
         "CDEFGH","2027-03-05:event_date",documents="College ID card",actions="Bring your ID card."),
    Case("Hackathon", "Semester 5-8. CGPA between 6.5 and 8.5. Apply on or before 01/04/2027.",
         "ABCDEH","2027-04-01:submission_deadline",semesters="5678",cgpa=">=6.5 <=8.5",actions="Apply on or before 01/04/2027."),
    Case("Technical fest", "Mechanical Engineering students. Last date to apply: 20 March 2027; event date: 28 March 2027.",
         "E","2027-03-20:submission_deadline 2027-03-28:event_date","MECH"),
    Case("Project presentation", "VII and VIII semester students. Submit project report by 15 May 2027; presentation scheduled on 21 May 2027.",
         "DEH","2027-05-15:submission_deadline 2027-05-21:event_date",semesters="78",documents="Project report",actions="Submit project report by 15 May 2027; presentation scheduled on 21 May 2027."),
    Case("Fee payment", "Students of semester 6 and 8. Pay the tuition fee. Due date: 30/06/2027.",
         "BEGH","2027-06-30:submission_deadline",semesters="68",actions="Pay the tuition fee."),
    Case("Library", "Notification issued on 1 July 2027. The library has extended its reading hours.",
         "","2027-07-01:issue_date",state="missing"),
    Case("Lab induction", "Electronics and Communication Engineering. 5th and 6th semesters. Attend the workshop on 4 July 2027.",
         "C","2027-07-04:event_date","ECE","56",actions="Attend the workshop on 4 July 2027."),
    Case("Grant renewal", "CGPA not exceeding 8. Applications are invited until 8 August 2027. Documents required: mark sheet and bank passbook.",
         "ABCEH","2027-08-08:submission_deadline",cgpa="<=8",documents="Mark sheet|Bank passbook"),
    Case("Coding club", "Semesters 3, 5 and 7. CGPA ≥ 7.5. Register for the coding contest.",
         "ADF",semesters="357",cgpa=">=7.5",actions="Register for the coding contest."),
    Case("Unclear date", "Tentative schedule under review: 11 September 2027. Further instructions will follow.",
         "","2027-09-11:uncertain",state="missing"),
    Case("Bus service", "All branches. Bus route V will operate as usual. No documents required.",
         "ABCDEFGH",state="unrestricted"),
    Case("Recruitment", "Students with no active backlogs. Interview scheduled for 18 October 2027.",
         "","2027-10-18:event_date",state="unsupported"),
    Case("Invalid day", "Final-year students only. Apply by 31 February 2027.",
         "",actions="Apply by 31 February 2027.",state="unsupported"),
    Case("Scanned notice", "CSE and ECE. VI semester. Last date for submission :\n 15 / 11 / 2027. Upload your fee receipt.",
         "B","2027-11-15:submission_deadline","CSE ECE","6",documents="Fee receipt",actions="Upload your fee receipt."),
]

EVAL = [
    Case("Research assistantship", "Computer Science and Engineering students. CGPA greater than 7.5. Submit the application form by 02.12.2027.",
         "B","2027-12-02:submission_deadline","CSE",cgpa=">7.5",documents="Application form",actions="Submit the application form by 02.12.2027."),
    Case("Winter term", "Ref: circular dated 20 December 2026, registration closes 22 December 2027 and examination scheduled on 5 January 2028. All students may participate.",
         "ABCDEFGH","2026-12-20:issue_date 2027-12-22:submission_deadline 2028-01-05:exam_date",state="unrestricted"),
    Case("Verification", "3rd, 5th and 7th semester students. Document verification on 29 February 2028. Bring Aadhaar card and passport size photograph.",
         "ACDF","2028-02-29:event_date",semesters="357",documents="Aadhaar card|Passport-size photograph",actions="Bring Aadhaar card and passport size photograph."),
    Case("AI seminar", "AI & ML and AI & DS students. Event date: March 8, 2028. No fee required.",
         "FG","2028-03-08:event_date","AIML AIDS"),
    Case("Bridge course", "CGPA below 8. Register by 18/04/2028. The workshop will be held on 22/04/2028.",
         "ACEH","2028-04-18:submission_deadline 2028-04-22:event_date",cgpa="<8",actions="Register by 18/04/2028."),
    Case("Maintenance", "Date: 05 May 2028. The network will be unavailable overnight.",
         "","2028-05-05:issue_date",state="missing"),
    Case("Exchange programme", "CGPA not less than 7.5. Sem 5. Applications are invited until 1 June 2028.",
         "A","2028-06-01:submission_deadline",semesters="5",cgpa=">=7.5"),
    Case("Travel award", "All branches excluding semester 5. Submit a bonafide certificate by 10 Jul 2028.",
         "BDEFGH","2028-07-10:submission_deadline",documents="Bonafide certificate",actions="Submit a bonafide certificate by 10 Jul 2028."),
    Case("Sports quota", "Attendance at least 75% and marks above 60%. Selection trials on 4 August 2028.",
         "","2028-08-04:event_date",state="unsupported"),
    Case("Annual day", "Open to all students. Cultural programme on 1 September 2028. Participants must carry their identity card.",
         "ABCDEFGH","2028-09-01:event_date",documents="College ID card",actions="Participants must carry their identity card.",state="unrestricted"),
]
