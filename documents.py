"""Local text extraction, never macros, OCR, external relationships or remote URLs."""
import io
import json
import subprocess
import sys
import zipfile
from pathlib import Path
from xml.etree import ElementTree

MAX_FILE = 5 * 1024 * 1024


class DocumentLimitError(ValueError):
    """A readable document exceeds policy; do not retain it as unreadable."""


def extract_document(name, content):
    if not 0 < len(content) <= MAX_FILE:
        raise ValueError('Arquivo vazio ou maior que 5 MB')
    suffix = Path(name).suffix.lower()
    if suffix == '.docx':
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            if len(archive.infolist()) > 1000 or sum(i.file_size for i in archive.infolist()) > 20 * 1024 * 1024:
                raise ValueError('DOCX excede o limite de expansão')
            info = archive.getinfo('word/document.xml')
            if info.file_size > 1024 * 1024:
                raise ValueError('Texto DOCX muito extenso')
            root = ElementTree.fromstring(archive.read(info))
        ns = {'w':'http://schemas.openxmlformats.org/wordprocessingml/2006/main'}
        lines = [''.join(t.text or '' for t in p.findall('.//w:t',ns)).strip() for p in root.findall('.//w:p',ns)]
        if sum(map(len,lines))>100000:
            raise ValueError('Texto excede o limite de demonstração')
        if sum(bool(line) for line in lines)>1000:
            raise DocumentLimitError('DOCX excede 1000 parágrafos com texto; divida o arquivo antes do envio.')
        return [{'text':line,'locator':f'Parágrafo {i+1}','paragraph':i+1,'page':None} for i,line in enumerate(lines) if line]
    if suffix != '.pdf' or not content.startswith(b'%PDF-'):
        raise ValueError('Envie um PDF ou DOCX válido')
    # PDF decompression/parser work is isolated with memory, CPU and wall-clock limits.
    result = subprocess.run([sys.executable, str(Path(__file__).resolve()), '--pdf'], input=content, capture_output=True, timeout=10)
    if result.returncode:
        raise ValueError('Não foi possível extrair o PDF com segurança')
    return json.loads(result.stdout)


if __name__ == '__main__':
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (512*1024*1024,512*1024*1024))
    resource.setrlimit(resource.RLIMIT_CPU, (6,6))
    from pypdf import PdfReader
    reader = PdfReader(io.BytesIO(sys.stdin.buffer.read(MAX_FILE+1)), strict=True)
    if reader.is_encrypted or len(reader.pages) > 80:
        raise ValueError('PDF protegido ou extenso')
    segments, total = [], 0
    for page_number,page in enumerate(reader.pages,1):
        text = page.extract_text() or ''
        total += len(text)
        if total > 100000:
            raise ValueError('Texto excede o limite de demonstração')
        for paragraph,line in enumerate(text.splitlines(),1):
            if line.strip():
                segments.append({'text':line.strip(),'locator':f'Página {page_number} · §{paragraph}','page':page_number,'paragraph':paragraph})
    print(json.dumps(segments,ensure_ascii=False))
