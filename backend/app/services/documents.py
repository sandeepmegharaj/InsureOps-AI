import hashlib
import io
import logging
import re
from langchain_text_splitters import MarkdownHeaderTextSplitter, RecursiveCharacterTextSplitter


class PDFValidationError(ValueError):
    pass


def extract_pdf(data: bytes, max_bytes: int):
    if len(data) > max_bytes:
        raise PDFValidationError('PDF exceeds the configured size limit')
    if not data.startswith(b'%PDF-'):
        raise PDFValidationError('A valid PDF is required')
    try:
        import pymupdf
        import pymupdf4llm
    except (ImportError, OSError):
        logging.getLogger(__name__).warning('Native PDF engine unavailable; using pypdf text extraction')
        return extract_pdf_text(data)
    try:
        with pymupdf.open(stream=data, filetype='pdf') as doc:
            if doc.is_encrypted or not 0 < len(doc) <= 500:
                raise PDFValidationError('Encrypted, empty, or over-500-page PDFs are unsupported')
            sparse = [i + 1 for i, page in enumerate(doc) if len(page.get_text().strip()) < 40]
            if sparse:
                return [], f'OCR or manual review required for pages: {sparse[:30]}'
            pages = pymupdf4llm.to_markdown(doc, page_chunks=True)
            return [{'page_number': i + 1, 'text': page['text']} for i, page in enumerate(pages)], None
    except PDFValidationError:
        raise
    except Exception as exc:
        raise PDFValidationError('PDF is damaged or could not be processed') from exc


def extract_pdf_text(data):
    """Page-preserving fallback for text PDFs when native libraries cannot load."""
    from pypdf import PdfReader
    try:
        doc = PdfReader(io.BytesIO(data))
        if doc.is_encrypted or not 0 < len(doc.pages) <= 500:
            raise PDFValidationError('Encrypted, empty, or over-500-page PDFs are unsupported')
        pages = [{'page_number': i + 1, 'text': page.extract_text() or ''}
                 for i, page in enumerate(doc.pages)]
        sparse = [page['page_number'] for page in pages if len(page['text'].strip()) < 40]
        if sparse:
            return [], f'OCR or manual review required for pages: {sparse[:30]}'
        return pages, None
    except PDFValidationError:
        raise
    except Exception as exc:
        raise PDFValidationError('PDF is damaged or could not be processed') from exc


def chunk_pages(pages, size=1400, overlap=200):
    headers = MarkdownHeaderTextSplitter(
        headers_to_split_on=[('#', 'h1'), ('##', 'h2'), ('###', 'h3')], strip_headers=False)
    recursive = RecursiveCharacterTextSplitter(chunk_size=size, chunk_overlap=overlap)
    chunks = []
    for page in pages:
        for section in headers.split_text(page['text']):
            heading = ' / '.join(section.metadata.values())
            match = re.search(r'\b(?:clause|section)\s+([\w.()-]+)', heading, re.I)
            for content in recursive.split_text(section.page_content):
                chunks.append({'ordinal': len(chunks), 'page_number': page['page_number'],
                    'section_heading': heading or None, 'clause': match.group(1) if match else None,
                    'content': content})
    return chunks


def content_hash(data):
    return hashlib.sha256(data).hexdigest()
