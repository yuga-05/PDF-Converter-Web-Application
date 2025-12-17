import os
import subprocess
import uuid
from pypdf import PdfReader, PdfWriter, PdfMerger

# Extended allowed types
ALLOWED_IN = {
    '.doc', '.docx', '.ppt', '.pptx', '.xls', '.xlsx',
    '.pdf', '.jpg', '.jpeg', '.png'
}


# -------------------------
# Helpers
# -------------------------

def ensure_dir(path):
    os.makedirs(path, exist_ok=True)


def random_filename(filename: str) -> str:
    """Generate a random filename with same extension as the input file."""
    ext = os.path.splitext(filename)[1]
    return uuid.uuid4().hex + ext


# -------------------------
# OFFICE → PDF
# -------------------------

def convert_office_to_pdf(input_path: str, output_dir: str) -> str:
    ensure_dir(output_dir)

    cmd = [
        r"C:\\Program Files\\LibreOffice\\program\\soffice.exe",
        "--headless",
        "--convert-to", "pdf",
        "--outdir", output_dir,
        input_path
    ]

    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

    if proc.returncode != 0:
        raise RuntimeError(f"Office→PDF failed:\n{proc.stderr.decode()}")

    base = os.path.splitext(os.path.basename(input_path))[0]
    output = os.path.join(output_dir, base + ".pdf")

    # Sometimes LibreOffice outputs uppercase/lowercase variations
    if not os.path.exists(output):
        for f in os.listdir(output_dir):
            if f.lower().startswith(base.lower()) and f.lower().endswith(".pdf"):
                return os.path.join(output_dir, f)

        raise RuntimeError("LibreOffice did not produce a PDF output.")

    return output


# -------------------------
# MERGE PDF
# -------------------------

def merge_pdfs(file_paths: list, output_path: str) -> str:
    merger = PdfMerger()

    for fp in file_paths:
        merger.append(fp)

    merger.write(output_path)
    merger.close()

    return output_path


# -------------------------
# SPLIT PDF
# -------------------------

def split_pdf(pdf_path: str, pages: list, output_path: str) -> str:
    reader = PdfReader(pdf_path, strict=False)
    writer = PdfWriter()

    for p in pages:
        idx = p - 1
        if idx < 0 or idx >= len(reader.pages):
            raise IndexError(f"Page {p} is out of range")
        writer.add_page(reader.pages[idx])

    with open(output_path, "wb") as f:
        writer.write(f)

    return output_path


# -------------------------
# Allowed file check
# -------------------------

def allowed_file(filename):
    ext = os.path.splitext(filename)[1].lower()
    return ext in ALLOWED_IN
