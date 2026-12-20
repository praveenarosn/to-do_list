import os
import io
from pathlib import Path
from typing import Union
import pypdf
import docx

def extract_text_from_file(filename: str, content: bytes) -> str:
    """
    Extract text from .txt, .pdf, or .docx files.
    """
    ext = Path(filename).suffix.lower()
    
    if ext in [".txt", ".md", ".log", ".rtf"]:
        try:
            return content.decode("utf-8")
        except UnicodeDecodeError:
            return content.decode("latin-1", errors="ignore")
            
    elif ext == ".pdf":
        text_parts = []
        pdf_reader = pypdf.PdfReader(io.BytesIO(content))
        for page_idx, page in enumerate(pdf_reader.pages):
            page_text = page.extract_text()
            if page_text:
                text_parts.append(page_text.strip())
        return "\n\n".join(text_parts)
        
    elif ext in [".docx", ".doc"]:
        doc = docx.Document(io.BytesIO(content))
        paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]
        # Also extract from tables if any
        for table in doc.tables:
            for row in table.rows:
                row_text = " | ".join([cell.text.strip() for cell in row.cells if cell.text.strip()])
                if row_text:
                    paragraphs.append(row_text)
        return "\n\n".join(paragraphs)
        
    else:
        raise ValueError(f"Unsupported file format: {ext}. Please upload .txt, .pdf, or .docx files.")
