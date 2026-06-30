"""
Excel management for B2B lead data.
Handles creation, dedup reading, and appending of leads.

Usage:
  python excel_manager.py create --path <filepath>
  python excel_manager.py read-domains --path <filepath>
  python excel_manager.py append --path <filepath> --data <json-string>

Output is always JSON for machine readability.
"""
import argparse
import json
import os
import sys
from datetime import datetime

try:
    import openpyxl
    from openpyxl.utils import get_column_letter
except ImportError:
    print(json.dumps({"ok": False, "error": "openpyxl not installed. Run: pip install openpyxl"}))
    sys.exit(1)

STANDARD_HEADERS = [
    "公司名称",
    "官网网址",
    "客户类型",
    "国家/地区",
    "核心业务描述",
    "联系方式",
    "匹配理由",
    "线索来源",
    "物理地址",
    "采集时间",
]


def create(args):
    """Create a new Excel workbook with standard headers."""
    path = args.path
    if os.path.exists(path):
        print(json.dumps({"ok": False, "error": f"File already exists: {path}"}))
        return

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "客户线索"
    ws.append(STANDARD_HEADERS)

    # Auto-adjust column widths
    for i, header in enumerate(STANDARD_HEADERS, 1):
        col_letter = get_column_letter(i)
        width = max(12, len(header) * 2 + 2)
        ws.column_dimensions[col_letter].width = min(width, 40)

    wb.save(path)
    print(json.dumps({"ok": True, "path": path, "headers": STANDARD_HEADERS}))


def read_domains(args):
    """Read all existing domains and company names from Excel for dedup."""
    path = args.path
    if not os.path.exists(path):
        print(json.dumps({"ok": False, "error": f"File not found: {path}"}))
        return

    wb = openpyxl.load_workbook(path)
    ws = wb.active
    domains = set()
    company_names = set()

    header_row = [cell.value for cell in ws[1]]
    headers = {h: i for i, h in enumerate(header_row)}

    url_col = headers.get("官网网址")
    name_col = headers.get("公司名称")

    for row in ws.iter_rows(min_row=2, values_only=True):
        row = list(row)
        # Extract domain from website column
        if url_col is not None:
            url = row[url_col] if url_col < len(row) else None
            if url and url not in ("待补充官网", "") and url is not None:
                domain = _extract_domain(str(url))
                if domain:
                    domains.add(domain)

        # Extract company name for namematched entries (no valid URL)
        if name_col is not None:
            name = row[name_col] if name_col < len(row) else None
            has_valid_url = url_col is not None and row[url_col] if url_col < len(row) else False
            has_valid_url = has_valid_url and row[url_col] not in ("待补充官网", "", None)
            if name and str(name).strip() and not has_valid_url:
                normalized = _normalize_company_name(str(name))
                if normalized:
                    company_names.add(normalized)

    result = {
        "ok": True,
        "domains": sorted(domains),
        "company_names": sorted(company_names),
        "domain_count": len(domains),
        "company_name_count": len(company_names)
    }
    print(json.dumps(result))


def append(args):
    """Append new leads to the Excel file."""
    path = args.path
    if not os.path.exists(path):
        print(json.dumps({"ok": False, "error": f"File not found: {path}. Create it first with 'create' command."}))
        return

    try:
        leads = json.loads(args.data)
    except json.JSONDecodeError as e:
        print(json.dumps({"ok": False, "error": f"Invalid JSON data: {e}"}))
        return

    if not isinstance(leads, list):
        leads = [leads]

    wb = openpyxl.load_workbook(path)
    ws = wb.active
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M")

    appended = 0
    for lead in leads:
        row = [
            lead.get("公司名称", ""),
            lead.get("官网网址", ""),
            lead.get("客户类型", ""),
            lead.get("国家/地区", ""),
            lead.get("核心业务描述", ""),
            lead.get("联系方式", ""),
            lead.get("匹配理由", ""),
            lead.get("线索来源", ""),
            lead.get("物理地址", ""),
            lead.get("采集时间", timestamp),
        ]
        ws.append(row)
        appended += 1

    wb.save(path)
    print(json.dumps({"ok": True, "appended": appended, "file": path}))


def _normalize_company_name(name):
    """Normalize company name for dedup matching."""
    name = name.strip().lower()
    # Remove common legal suffixes
    for suffix in [" ltda", " ltd", " co.", " corp", " inc", " llc", " gmbh", " s.a.", " s.a", " s.l.", " s.l",
                    " pty", " pte", " bhd", " sdn", " plc", " ag", " kg", " & co", " e.i.r.l", " sa de cv",
                    " s.r.l", " srl", " spa", " ab", " oy", " as", " a/s", " nv", " bv"]:
        name = name.rstrip(suffix).strip()
    # Normalize whitespace
    name = " ".join(name.split())
    return name if name else None


def _extract_domain(url):
    """Extract primary domain from a URL string."""
    url = url.strip().lower()
    # Remove protocol
    for prefix in ["https://", "http://", "ftp://"]:
        if url.startswith(prefix):
            url = url[len(prefix):]
    # Remove www. prefix
    if url.startswith("www."):
        url = url[4:]
    # Remove path/query/fragment
    for sep in ["/", "?", "#"]:
        idx = url.find(sep)
        if idx != -1:
            url = url[:idx]
    return url if url else None


def main():
    parser = argparse.ArgumentParser(description="B2B Lead Excel Manager")
    subparsers = parser.add_subparsers(dest="command", required=True)

    # create
    p_create = subparsers.add_parser("create", help="Create a new Excel workbook")
    p_create.add_argument("--path", required=True, help="File path for the new Excel file")

    # read-domains
    p_read = subparsers.add_parser("read-domains", help="Read existing domains from Excel")
    p_read.add_argument("--path", required=True, help="Path to the Excel file")

    # append
    p_append = subparsers.add_parser("append", help="Append new leads to Excel")
    p_append.add_argument("--path", required=True, help="Path to the Excel file")
    p_append.add_argument("--data", required=True, help="JSON string of lead(s) to append")

    args = parser.parse_args()

    if args.command == "create":
        create(args)
    elif args.command == "read-domains":
        read_domains(args)
    elif args.command == "append":
        append(args)


if __name__ == "__main__":
    main()
