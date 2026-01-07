"""
File extraction utilities for PDF, DOCX, and TXT files
"""
import io
from typing import Optional

try:
    from pypdf import PdfReader
    PDF_AVAILABLE = True
except ImportError:
    PDF_AVAILABLE = False

try:
    from docx import Document
    DOCX_AVAILABLE = True
except ImportError:
    DOCX_AVAILABLE = False


async def extract_text_from_file(file_content: bytes, filename: str) -> Optional[str]:
    """
    Extract text from uploaded file based on file extension
    Supports: .pdf, .docx, .txt
    """
    file_ext = filename.lower().split('.')[-1] if '.' in filename else ''
    
    if file_ext == 'pdf':
        if not PDF_AVAILABLE:
            raise ValueError("pypdf library not installed. Install with: pip install pypdf")
        
        try:
            pdf_file = io.BytesIO(file_content)
            reader = PdfReader(pdf_file)
            text_parts = []
            for page in reader.pages:
                text_parts.append(page.extract_text())
            return '\n\n'.join(text_parts)
        except Exception as e:
            raise ValueError(f"Error extracting text from PDF: {str(e)}")
    
    elif file_ext == 'docx':
        if not DOCX_AVAILABLE:
            raise ValueError("python-docx library not installed. Install with: pip install python-docx")
        
        try:
            docx_file = io.BytesIO(file_content)
            doc = Document(docx_file)
            text_parts = []
            for paragraph in doc.paragraphs:
                if paragraph.text.strip():
                    text_parts.append(paragraph.text)
            return '\n\n'.join(text_parts)
        except Exception as e:
            raise ValueError(f"Error extracting text from DOCX: {str(e)}")
    
    elif file_ext == 'txt':
        try:
            return file_content.decode('utf-8')
        except UnicodeDecodeError:
            try:
                return file_content.decode('latin-1')
            except Exception as e:
                raise ValueError(f"Error decoding text file: {str(e)}")
    
    else:
        raise ValueError(f"Unsupported file type: {file_ext}. Supported: .pdf, .docx, .txt")

