"""Reproducible synthetic upload documents; no real customer content."""
from pathlib import Path
import zipfile
from xml.sax.saxutils import escape

ROOT=Path(__file__).resolve().parents[1]/'public'
DEST=ROOT/'demo-files'
DEST.mkdir(exist_ok=True)


def pdf(lines):
    stream=b'BT /F1 11 Tf 50 790 Td 16 TL\n'
    for line in lines:
        safe=line.replace('\\','\\\\').replace('(','\\(').replace(')','\\)')
        stream+=('('+safe+') Tj T*\n').encode('cp1252')
    stream+=b'ET'
    objects=[b'<< /Type /Catalog /Pages 2 0 R >>',b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
             b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>',
             b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>',b'<< /Length '+str(len(stream)).encode()+b' >>\nstream\n'+stream+b'\nendstream']
    result=b'%PDF-1.4\n';offsets=[0]
    for i,obj in enumerate(objects,1):
        offsets.append(len(result));result+=f'{i} 0 obj\n'.encode()+obj+b'\nendobj\n'
    xref=len(result);result+=f'xref\n0 {len(objects)+1}\n0000000000 65535 f \n'.encode()
    result+=b''.join(f'{offset:010d} 00000 n \n'.encode() for offset in offsets[1:])
    return result+f'trailer << /Size {len(objects)+1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF'.encode()


def docx(path,lines):
    xml='<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'+''.join('<w:p><w:r><w:t>'+escape(line)+'</w:t></w:r></w:p>' for line in lines)+'</w:body></w:document>'
    with zipfile.ZipFile(path,'w',zipfile.ZIP_DEFLATED) as z:
        z.writestr('[Content_Types].xml','<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>')
        z.writestr('_rels/.rels','<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>')
        z.writestr('word/document.xml',xml)


for name,contract,version,days,suffix in [('Nimbo','NIM-047','v3',60,'pdf'),('Aurora','AUR-012','v1',30,'docx'),('Sol','SOL-031','v2',90,'pdf'),('Delta','DEL-022','v1',45,'docx')]:
    lines=['VÉRTICE / MINUTA FICTÍCIA / SEM VALIDADE JURÍDICA',f'Contrato: {contract}',f'Versao: {version}','Tipo: servicos','Unidade: juridico','Jurisdicao: BR',
           f'Cláusula 1 - Contraparte: {name} Serviços.', 'Cláusula 2 - Valor: R$ 95.000,00.',f'Cláusula 3 - Retencao de dados: {days} dias.',
           'Cláusula 4 - Renovacao automatica: Nao.','Cláusula 5 - Multa rescisoria: R$ 8.000,00.',
           'Cláusula 6 - Limite de responsabilidade: R$ 150.000,00.','Cláusula 7 - Aprovacao exigida: Diretoria juridica.']
    path=DEST/f'{contract}_{version}_{name}.{suffix}'
    if suffix=='pdf':path.write_bytes(pdf(lines))
    else:docx(path,lines)
(DEST/'ILE-009_v1_Digitalizacao_ilegivel.pdf').write_bytes(pdf([]))
with zipfile.ZipFile(ROOT/'batch-fixtures.zip','w',zipfile.ZIP_DEFLATED) as z:
    for path in sorted(DEST.iterdir()):z.write(path,path.name)
print('Cinco arquivos fictícios e pacote ZIP gerados.')
