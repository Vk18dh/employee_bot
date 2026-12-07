"""Generate synthetic, non-confidential PDF, DOCX, and TXT HR sample documents."""

from pathlib import Path
import sys

from docx import Document

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))
from app.ingestion.extractors import extract_segments  # pylint: disable=wrong-import-position

SAMPLE_DIR = Path(__file__).resolve().parent.parent / "sample_documents"


def _create_handbook_docx(target_path: Path) -> None:
    """Create synthetic Remote Work and Employee Benefits Handbook DOCX."""
    doc = Document()
    doc.add_heading("Remote Work and Employee Benefits Handbook (2026)", level=1)

    doc.add_heading("1. Work From Home and Hybrid Policy", level=2)
    doc.add_paragraph(
        "Eligible full-time employees who have completed their 90-day probation period may work "
        "from home up to 2 days per week with manager approval. Core collaboration hours are "
        "10:00 AM to 4:00 PM in the team primary time zone. Employees working remotely must "
        "maintain reliable broadband internet and a quiet workspace. Up to 14 consecutive remote "
        "days per year may be approved for temporary domestic travel with prior director sign-off."
    )

    doc.add_heading("2. Employee Benefits Package", level=2)
    doc.add_paragraph(
        "Full-time employees receive comprehensive benefits starting on the first day of the "
        "month following hire: (a) Medical, dental, and vision insurance with 85% employer "
        "premium coverage for employees and 70% for dependents; (b) 401(k) / retirement plan "
        "match of 100% up to 4% of base salary; (c) Annual wellness and home-office stipend of "
        "600 USD per calendar year; (d) Annual learning and professional certification budget of "
        "1,200 USD; (e) Employee Assistance Program (EAP) providing confidential counseling."
    )

    doc.add_heading("3. Resignation Notice Period and Offboarding", level=2)
    doc.add_paragraph(
        "Permanent full-time employees must provide a written resignation notice period of 60 "
        "calendar days (or 30 calendar days if still within the 90-day probation period). Notice "
        "must be submitted to the reporting manager and Human Resources via the HR portal. Unused "
        "annual leave cannot be substituted to shorten the mandatory notice period without "
        "written VP approval, and unused accrued annual leave up to 10 days is paid out."
    )

    doc.add_heading("4. Business Travel and Expense Reimbursement", level=2)
    doc.add_paragraph(
        "Approved business travel expenses are reimbursed within 14 business days when submitted "
        "with itemized receipts in the Expense Portal within 30 days of travel. Daily meal "
        "per diem is capped at 65 USD for domestic travel and 90 USD for international travel. "
        "Economy class airfare is standard for flights under 6 hours."
    )
    doc.save(str(target_path))


def _create_conduct_docx(target_path: Path) -> None:
    """Create synthetic Code of Conduct and Workplace Policies DOCX."""
    doc = Document()
    doc.add_heading("Employee Code of Conduct and Workplace Policies (2026)", level=1)

    doc.add_heading("1. Standard Working Hours and Compensatory Time Off", level=2)
    doc.add_paragraph(
        "Standard full-time working hours are 40 hours per week, Monday through Friday "
        "(9:30 AM to 6:00 PM including a 30-minute lunch break). Exempt and non-exempt staff "
        "who work pre-approved hours on a public holiday or weekend outage receive 1 day of "
        "compensatory time off (comp-off) to be used within 60 calendar days."
    )

    doc.add_heading("2. Dress Code and Workplace Respect", level=2)
    doc.add_paragraph(
        "Business casual attire is expected for in-office days, and smart business attire is "
        "required for external client meetings. The company enforces a zero-tolerance policy "
        "against harassment, discrimination, or retaliation. Concerns may be reported "
        "confidentially to Human Resources or through the Ethics Helpline within 48 hours."
    )

    doc.add_heading("3. Performance Reviews and Probation", level=2)
    doc.add_paragraph(
        "New hires complete a 90-day probation period with a formal check-in at Day 45 and "
        "confirmation review at Day 85. Annual performance appraisals take place every January, "
        "with mid-year goal calibration in July. Salary merit adjustments take effect April 1."
    )

    doc.add_heading("4. Information Security and Asset Return", level=2)
    doc.add_paragraph(
        "Company laptops, security badges, and access tokens remain company property and must "
        "be returned on or before the employee last working day. Employees must use company-issued "
        "VPN and multi-factor authentication when accessing internal systems remotely."
    )
    doc.save(str(target_path))


def _build_page_objects(
    lines: list[str], content_id: int, page_id: int
) -> tuple[bytes, bytes]:
    """Build PDF content stream and page object bytes for one page."""
    cmds = ["BT", "/F1 11 Tf", "50 750 Td", "16 TL"]
    for idx, line in enumerate(lines):
        escaped = line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        cmds.append(f"({escaped}) Tj" if idx == 0 else f"T* ({escaped}) Tj")
    cmds.append("ET")
    stream_bytes = "\n".join(cmds).encode("latin-1")
    content_obj = (
        f"{content_id} 0 obj\n<< /Length {len(stream_bytes)} >>\nstream\n".encode("latin-1")
        + stream_bytes
        + b"\nendstream\nendobj\n"
    )
    page_obj = (
        f"{page_id} 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        f"/Resources << /Font << /F1 3 0 R >> >> /Contents {content_id} 0 R >>\nendobj\n"
    ).encode("latin-1")
    return content_obj, page_obj


def _assemble_xref_pdf(all_objs: list[bytes]) -> bytes:
    """Serialize PDF objects with computed byte-offset xref table."""
    pdf = bytearray(b"%PDF-1.4\n")
    offsets: list[int] = [0]
    for obj in all_objs:
        offsets.append(len(pdf))
        pdf.extend(obj)

    xref_pos = len(pdf)
    pdf.extend(f"xref\n0 {len(all_objs) + 1}\n0000000000 65535 f \n".encode("latin-1"))
    for off in offsets[1:]:
        pdf.extend(f"{off:010d} 00000 n \n".encode("latin-1"))
    trailer = (
        f"trailer\n<< /Size {len(all_objs) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n"
    )
    pdf.extend(trailer.encode("latin-1"))
    return bytes(pdf)


def _build_pdf_bytes(pages_lines: list[list[str]]) -> bytes:
    """Build a valid multi-page PDF 1.4 byte stream using standard Helvetica Type1 font."""
    catalog_obj = b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n"
    font_obj = b"3 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n"
    page_ids: list[str] = []
    page_objs: list[bytes] = []
    next_id = 4

    for lines in pages_lines:
        content_obj, page_obj = _build_page_objects(lines, next_id, next_id + 1)
        page_ids.append(f"{next_id + 1} 0 R")
        page_objs.extend([content_obj, page_obj])
        next_id += 2

    pages_header = (
        f"2 0 obj\n<< /Type /Pages /Kids [{' '.join(page_ids)}] "
        f"/Count {len(page_ids)} >>\nendobj\n"
    )
    return _assemble_xref_pdf([catalog_obj, pages_header.encode("latin-1"), font_obj, *page_objs])


def _create_leave_pdf(target_path: Path) -> None:
    """Create 2-page synthetic Leave and Attendance Policy PDF."""
    page1 = [
        "EMPLOYEE LEAVE AND ATTENDANCE POLICY (2026)",
        "Effective Date: 2026-01-01 | Policy Owner: Human Resources",
        "",
        "1. Annual Leave Policy",
        "Full-time employees are entitled to 20 days of paid annual leave per calendar year,",
        "accrued monthly at 1.67 days per month. Up to 5 unused annual leave days may carry",
        "over into the next calendar year and must be used before March 31.",
        "",
        "2. Sick Leave Policy",
        "Employees receive 12 days of paid sick leave per calendar year for personal illness",
        "or medical appointments. Sick leave exceeding 2 consecutive business days requires a",
        "licensed medical certificate submitted to HR within 3 business days of return.",
        "Unused sick leave does not carry over or convert to cash payout.",
    ]
    page2 = [
        "3. Late Arrival and Attendance Policy",
        "Standard office start time is 9:30 AM local time, with a 15-minute grace period",
        "until 9:45 AM. Arrivals after 9:45 AM without prior manager notice are marked late.",
        "If an employee records 3 late arrivals within a rolling 30-day period, the manager",
        "conducts a coaching check-in; 5 or more late arrivals in a quarter may result in a",
        "formal written attendance warning and half-day leave deduction per additional instance.",
        "",
        "4. Leave Approval Procedure",
        "Step 1: Submit a leave request in the HR Portal specifying dates and backup coverage.",
        "Step 2: Advance notice required: at least 2 business days for 1-3 day leaves, and",
        "at least 7 calendar days for leaves exceeding 3 consecutive days.",
        "Step 3: Reporting managers must approve or decline requests within 2 business days.",
        "Emergency sick leave must be reported to the manager before 10:00 AM on day one.",
    ]
    target_path.write_bytes(_build_pdf_bytes([page1, page2]))


def _create_parental_special_leave_pdf(target_path: Path) -> None:
    """Create 2-page synthetic Parental and Special Leave Policy PDF."""
    page1 = [
        "PARENTAL AND SPECIAL LEAVE POLICY (2026)",
        "Effective Date: 2026-01-01 | Policy Owner: Human Resources",
        "",
        "1. Maternity Leave",
        "Eligible birth mothers receive up to 26 weeks of paid maternity leave at 100% base",
        "salary. Up to 8 weeks may be taken prior to the expected delivery date. Employees",
        "should notify HR at least 30 calendar days before the planned leave start date.",
        "",
        "2. Paternity and Partner Leave",
        "New fathers and non-birth partners receive 15 business days of paid paternity leave",
        "to be used within 6 months of childbirth or placement. Leave may be taken as a single",
        "block or split into two segments with manager coordination.",
    ]
    page2 = [
        "3. Bereavement Leave",
        "Employees are granted up to 5 paid business days of bereavement leave following the",
        "loss of an immediate family member (spouse, partner, parent, child, or sibling),",
        "and 2 paid business days for extended family members.",
        "",
        "4. Marriage and Sabbatical Leave",
        "Full-time employees receive 3 paid business days of marriage leave once during",
        "employment. After 5 consecutive years of full-time service, employees may apply for",
        "a 4-week paid sabbatical once every 5 years with director and HR approval.",
    ]
    target_path.write_bytes(_build_pdf_bytes([page1, page2]))


def _create_payroll_onboarding_txt(target_path: Path) -> None:
    """Create synthetic Payroll, Referral Bonus, and Onboarding FAQ TXT."""
    content = (
        "PAYROLL, REFERRALS, AND ONBOARDING FAQ (2026)\n"
        "Effective Date: 2026-01-01\n"
        "Policy Category: General HR\n\n"
        "1. Payroll Schedule and Direct Deposit\n"
        "Salaries are paid on the last business day of every calendar month via direct bank\n"
        "deposit. Payslips and annual tax statements are downloadable from the Payroll Portal.\n"
        "Bank account updates submitted after the 20th of the month apply to the next cycle.\n\n"
        "2. Employee Referral Bonus Program\n"
        "Employees who refer candidates hired into full-time open roles receive a referral\n"
        "bonus of 1,500 USD (or local equivalent), paid after the referred new hire completes\n"
        "the 90-day probation period. HR and Hiring Managers for the role are not eligible.\n\n"
        "3. Learning and Certification Reimbursement\n"
        "Requests to use the 1,200 USD annual learning budget must be pre-approved in the HR\n"
        "Portal before purchase and reimbursed upon proof of payment or completion.\n"
    )
    target_path.write_text(content, encoding="utf-8")


def main() -> int:
    """Create synthetic DOCX, PDF, and TXT sample files and verify text extraction."""
    SAMPLE_DIR.mkdir(parents=True, exist_ok=True)
    _create_handbook_docx(SAMPLE_DIR / "Remote_Work_and_Benefits_Handbook.docx")
    _create_conduct_docx(SAMPLE_DIR / "Code_of_Conduct_and_Workplace_Ethics.docx")
    _create_leave_pdf(SAMPLE_DIR / "Leave_and_Attendance_Policy_2026.pdf")
    _create_parental_special_leave_pdf(SAMPLE_DIR / "Parental_and_Special_Leave_Policy_2026.pdf")
    _create_payroll_onboarding_txt(SAMPLE_DIR / "Onboarding_and_Payroll_FAQ.txt")

    for path in sorted(SAMPLE_DIR.iterdir()):
        if not path.is_file():
            continue
        segments = extract_segments(path.name, path.read_bytes())
        print(f"{path.name}: segments={len(segments)} pages={[s.page_number for s in segments]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
