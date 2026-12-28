import os
import re
from pypdf import PdfReader
from pypdf.errors import PdfReadError
from langchain_text_splitters import RecursiveCharacterTextSplitter

UPLOAD_DIR = os.getenv("UPLOAD_DIR", "./uploads")
MAX_FILE_SIZE_MB = 20
MAX_FILE_SIZE_BYTES = MAX_FILE_SIZE_MB * 1024 * 1024


class DocumentProcessingError(Exception):
    """Raised for any recoverable document processing failure."""
    pass


def sanitize_filename(filename: str) -> str:
    basename = os.path.basename(filename.replace("\\", "/"))
    basename = re.sub(r"[^A-Za-z0-9._-]", "_", basename).strip("._")
    if not basename:
        raise DocumentProcessingError("A valid filename is required.")
    return basename


def ensure_upload_dir() -> None:
    os.makedirs(UPLOAD_DIR, exist_ok=True)


def uploaded_file_path(filename: str) -> str:
    ensure_upload_dir()
    return os.path.join(UPLOAD_DIR, sanitize_filename(filename))


def uploaded_user_file_path(user_id: str, filename: str) -> str:
    safe_user_id = re.sub(r"[^A-Za-z0-9_-]", "_", user_id)
    user_dir = os.path.join(UPLOAD_DIR, safe_user_id)
    os.makedirs(user_dir, exist_ok=True)
    return os.path.join(user_dir, sanitize_filename(filename))


def extract_text_from_pdf(file_path: str) -> str:
    try:
        reader = PdfReader(file_path)
    except PdfReadError:
        raise DocumentProcessingError("Could not read file — it may be corrupted or not a valid PDF.")

    if reader.is_encrypted:
        raise DocumentProcessingError("This PDF is password-protected and can't be processed.")

    text = ""
    for page in reader.pages:
        text += page.extract_text() or ""
    return text


def chunk_text(text: str, chunk_size: int = 1000, chunk_overlap: int = 150) -> list[str]:
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
    )
    return splitter.split_text(text)