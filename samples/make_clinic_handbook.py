"""Builds samples/knowledge/clinic-patient-handbook.pdf: a realistic patient handbook for a made-up clinic
(Sunrise Community Clinic, Vijayawada; every name, number and rule is invented). Each section has its own specific
facts, so questions generated from it (Task 3 evaluation) have one clear answer.
    python samples/make_clinic_handbook.py"""
from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

SECTIONS = [
    ("Clinic timings", "The clinic is open from 8:00 am to 8:00 pm, Monday to Saturday. On Sundays only the emergency "
     "room and the pharmacy are open, from 9:00 am to 1:00 pm. The clinic is closed on Republic Day, Independence Day "
     "and Diwali, except for emergencies.",
     "Outpatient registration closes thirty minutes before closing time, at 7:30 pm. Patients who arrive after that are "
     "seen only if the case is urgent."),
    ("Registration", "New patients register at counter 1 on the ground floor. Registration costs Rs 100 and gives a "
     "patient card with a registration number that is valid for life.",
     "Please bring an Aadhaar card or any government photo identity card when you register. A lost patient card is "
     "replaced at counter 1 for Rs 30."),
    ("Doctor consultation fees", "A general physician consultation costs Rs 300. A specialist consultation costs "
     "Rs 600. A follow-up visit with the same doctor within 7 days of the first visit is free.",
     "Senior citizens aged 60 and above get 20 percent off every consultation fee on showing an age proof."),
    ("Booking appointments", "Appointments can be booked by calling 0866-245-7700 between 8 am and 6 pm, or through "
     "the WhatsApp number 98480 22110. Bookings open seven days in advance.",
     "Each patient may hold at most two future appointments at a time. Walk-in patients get a token at counter 2 and "
     "are seen after booked patients."),
    ("Rescheduling and missed appointments", "An appointment can be moved free of charge up to 2 hours before its "
     "time. A patient who misses three appointments in one month can book only by visiting the clinic in person for "
     "the next 30 days.", ""),
    ("Laboratory", "The laboratory is on the first floor and collects samples from 7:00 am to 11:00 am. Fasting blood "
     "tests need 10 to 12 hours of fasting; water is allowed.",
     "Most blood test reports are ready the same day by 5 pm. Thyroid and vitamin D reports take two working days."),
    ("Home sample collection", "Home sample collection is available within 8 km of the clinic for a fee of Rs 150 per "
     "visit. It is free for patients above 70 years of age.",
     "Home collection must be booked by 7 pm on the previous day by calling 0866-245-7701."),
    ("Lab test refunds", "A lab test cancelled before the sample is collected gets an 80 percent refund of the test "
     "amount. Once the sample has been collected, the test cannot be cancelled and there is no refund.",
     "Refunds are paid back to the original payment method within 5 working days. Cash payments are refunded at the "
     "billing counter."),
    ("Radiology and scans", "X-rays are done without an appointment between 8 am and 7 pm. Ultrasound and CT scans "
     "need an appointment. A CT scan costs Rs 3,500 and its report is given within 24 hours.",
     "For an abdominal ultrasound, drink one litre of water one hour before the scan and do not pass urine."),
    ("Pharmacy", "The pharmacy on the ground floor is open from 7:00 am to 10:00 pm every day, including Sundays. "
     "Medicines bought here can be returned within 7 days with the bill, if the strip is unopened.",
     "Antibiotics, insulin and other medicines kept in the refrigerator cannot be returned."),
    ("Billing and payment", "The billing counter accepts cash, UPI, debit cards and credit cards. Credit card "
     "payments above Rs 10,000 can be paid in three equal monthly instalments at no extra cost.",
     "A GST invoice is given on request at the billing counter. Bills are also sent by SMS to the registered mobile "
     "number."),
    ("Health insurance", "The clinic accepts cashless insurance from Star Health, ICICI Lombard and the Dr. YSR "
     "Aarogyasri scheme. Cashless approval for a planned procedure must be requested 48 hours in advance.",
     "For other insurers, the patient pays first and the insurance desk gives the documents needed to claim a "
     "reimbursement."),
    ("Emergency care", "The emergency room is open 24 hours a day, every day of the year. The ambulance number is "
     "108; the clinic's own ambulance can be called on 0866-245-7799.",
     "Emergency patients are treated first and registered afterwards. No advance payment is asked for in an "
     "emergency."),
    ("Maternity care", "Antenatal check-ups are held every Tuesday and Friday from 9 am to 1 pm. The full antenatal "
     "package of 8 visits costs Rs 4,000 and includes two ultrasound scans.",
     "Each mother can have one female attendant stay with her in the maternity ward."),
    ("Child health and vaccinations", "The vaccination clinic runs on Wednesdays and Saturdays from 9 am to 12 noon. "
     "Vaccines on the government schedule are free; optional vaccines are charged at cost.",
     "Please bring the child's vaccination card to every visit. A child with fever above 100 F is vaccinated on "
     "another day."),
    ("Dental care", "The dental clinic is open Monday to Saturday from 10 am to 6 pm. A dental check-up costs Rs 200 "
     "and a scaling and cleaning costs Rs 800.",
     "A root canal treatment needs three visits and costs Rs 4,500 for a front tooth."),
    ("Eye care", "Eye check-ups are on Mondays, Wednesdays and Fridays. A spectacle prescription test costs Rs 250. "
     "Pupil-dilating eye drops blur vision for about 4 hours, so do not drive yourself home after the test.", ""),
    ("Physiotherapy", "Physiotherapy sessions last 45 minutes. A single session costs Rs 450; a package of ten "
     "sessions costs Rs 4,000 and must be used within 90 days.",
     "A session cancelled less than 6 hours before its start time is not refunded and counts as used."),
    ("Diet and nutrition", "The dietician sees patients on Thursdays from 2 pm to 5 pm. A diet consultation costs "
     "Rs 350 and includes a printed 4-week meal plan in English, Telugu or Hindi.", ""),
    ("Visiting hours", "Visiting hours for admitted patients are 11 am to 12 noon and 5 pm to 7 pm. Only two visitors "
     "are allowed at a bedside at a time.",
     "Children below 12 years are not allowed in the wards, to protect them from infections."),
    ("Medical records", "A copy of medical records is given within 3 working days of a written request at counter 4. "
     "The first copy is free; further copies cost Rs 2 per page.",
     "Records are released only to the patient, or to someone carrying a signed authorisation letter from the patient."),
    ("Telemedicine", "Video consultations are available from 2 pm to 4 pm on weekdays for follow-up visits only. A "
     "video consultation costs Rs 250 and the prescription is sent on WhatsApp.", ""),
    ("Parking", "Free two-wheeler parking is available in the basement. Car parking costs Rs 20 for the first two "
     "hours and Rs 10 for every hour after that.", ""),
    ("Feedback and complaints", "Complaints can be written in the register at the main reception or emailed to "
     "care@sunriseclinic.example. Every complaint gets a reply within 3 working days.",
     "The patient relations officer, Mrs. K. Lakshmi, is available from 10 am to 5 pm on weekdays."),
]


def build(out: Path) -> Path:
    styles = getSampleStyleSheet()
    story = [Paragraph("Sunrise Community Clinic, Vijayawada", styles["Title"]),
             Paragraph("Patient handbook (sample document; the clinic and all details are made up)", styles["Italic"]),
             Spacer(1, 12)]
    for title, *paras in SECTIONS:
        story.append(Paragraph(title, styles["Heading2"]))
        for p in paras:
            if p:
                story.append(Paragraph(p, styles["BodyText"]))
                story.append(Spacer(1, 4))
    out.parent.mkdir(parents=True, exist_ok=True)
    SimpleDocTemplate(str(out), pagesize=A4, title="Sunrise Community Clinic - Patient handbook").build(story)
    return out


if __name__ == "__main__":
    print(build(Path(__file__).resolve().parent / "knowledge" / "clinic-patient-handbook.pdf"))
