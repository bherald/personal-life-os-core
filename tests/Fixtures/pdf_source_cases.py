"""Original synthetic PDF text/pixels; no private or third-party document bytes."""
from pathlib import Path
import zlib


def pdf(path, pages, image=None):
    objects = [b'<< /Type /Catalog /Pages 2 0 R >>', b'', b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>']
    kids = []
    for content in pages:
        page_id = len(objects) + 1
        kids.append(str(page_id).encode() + b' 0 R')
        resources = b'/Font << /F1 3 0 R >>'
        if image is not None:
            resources += b' /XObject << /Scan ' + str(page_id + 2).encode() + b' 0 R >>'
        objects.append(b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << ' + resources + b' >> /Contents ' + str(page_id + 1).encode() + b' 0 R >>')
        objects.append(b'<< /Length ' + str(len(content)).encode() + b' >>\nstream\n' + content + b'\nendstream')
        if image is not None:
            compressed = zlib.compress(image)
            objects.append(b'<< /Type /XObject /Subtype /Image /Width 120 /Height 30 /ColorSpace /DeviceGray /BitsPerComponent 8 /Filter /FlateDecode /Length ' + str(len(compressed)).encode() + b' >>\nstream\n' + compressed + b'\nendstream')
    objects[1] = b'<< /Type /Pages /Kids [' + b' '.join(kids) + b'] /Count ' + str(len(kids)).encode() + b' >>'
    result = bytearray(b'%PDF-1.4\n% synthetic PLOS citation fixture, original work\n')
    offsets = [0]
    for i, obj in enumerate(objects, 1):
        offsets.append(len(result));result.extend(str(i).encode()+b' 0 obj\n'+obj+b'\nendobj\n')
    xref = len(result);result.extend(b'xref\n0 '+str(len(objects)+1).encode()+b'\n0000000000 65535 f \n')
    for offset in offsets[1:]:result.extend(f'{offset:010} 00000 n \n'.encode())
    result.extend(b'trailer\n<< /Size '+str(len(objects)+1).encode()+b' /Root 1 0 R >>\nstartxref\n'+str(xref).encode()+b'\n%%EOF\n')
    path.write_bytes(result)


def make(directory):
    directory.mkdir(parents=True, exist_ok=True)
    pdf(directory/'ordinary.pdf', [b'BT /F1 14 Tf 48 720 Td (Synthetic record alpha) Tj 0 -24 Td (Exact evidence on page one.) Tj ET', b'BT /F1 14 Tf 48 720 Td (Synthetic record beta) Tj 0 -24 Td (Independent evidence on page two.) Tj ET'])
    pdf(directory/'layout.pdf', [b'BT /F1 14 Tf 48 720 Td (LEFT COLUMN ALPHA) Tj 0 -24 Td (Left evidence first.) Tj 0 -24 Td (Left evidence second.) Tj ET BT /F1 14 Tf 330 720 Td (RIGHT COLUMN BETA) Tj 0 -24 Td (Right evidence first.) Tj 0 -24 Td (Right evidence second.) Tj ET'])
    glyphs = {'S':['11111','10000','10000','11111','00001','00001','11111'], 'C':['11111','10000','10000','10000','10000','10000','11111'], 'A':['01110','10001','10001','11111','10001','10001','10001'], 'N':['10001','11001','11001','10101','10011','10011','10001'], 'E':['11111','10000','10000','11111','10000','10000','11111'], 'D':['11110','10001','10001','10001','10001','10001','11110']}
    raster=bytearray([255]*3600)
    for i,letter in enumerate('SCANNED'):
        for y,row in enumerate(glyphs[letter]):
            for x,value in enumerate(row):
                if value=='1':raster[(10+y)*120+5+i*8+x]=0
    pdf(directory/'scanned.pdf', [b'q 480 0 0 120 48 600 cm /Scan Do Q'], bytes(raster))

if __name__=='__main__':
    import sys
    make(Path(sys.argv[1]))
