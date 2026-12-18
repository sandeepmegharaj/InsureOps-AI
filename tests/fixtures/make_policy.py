"""Generate a tiny, text-based synthetic PDF with the standard library only."""
from pathlib import Path


def make_pdf():
    pages = [
        ['SYNTHETIC DEMO - NOT AN OFFICIAL STAR HEALTH POLICY',
         'Synthetic Demo Health Plan / demo-1',
         'Clause 1. Waiting period',
         'This fictional fixture has a 30-day initial waiting period.',
         'Clause 2. Exclusions',
         'This fictional fixture excludes elective cosmetic procedures.'],
        ['SYNTHETIC DEMO - NOT AN OFFICIAL STAR HEALTH POLICY',
         'Clause 3. Document checklist',
         'The fictional checklist includes a completed claim form,',
         'an itemized hospital bill, and a discharge summary.',
         'No claim approval is guaranteed. These terms are invented for tests.']
    ]
    objects = [b'<< /Type /Catalog /Pages 2 0 R >>',
               b'<< /Type /Pages /Kids [4 0 R 6 0 R] /Count 2 >>',
               b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>']
    for i, lines in enumerate(pages):
        commands = ['BT /F1 12 Tf 48 750 Td 22 TL']
        for line in lines:
            safe = line.replace('\\', '\\\\').replace('(', '\\(').replace(')', '\\)')
            commands.append(f'({safe}) Tj T*')
        stream = ('\n'.join(commands) + '\nET').encode('ascii')
        objects.append(f'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 3 0 R >> >> /Contents {5 + i * 2} 0 R >>'.encode())
        objects.append(b'<< /Length ' + str(len(stream)).encode() + b' >>\nstream\n' + stream + b'\nendstream')
    result, offsets = b'%PDF-1.4\n', [0]
    for i, obj in enumerate(objects, 1):
        offsets.append(len(result))
        result += f'{i} 0 obj\n'.encode() + obj + b'\nendobj\n'
    start = len(result)
    result += f'xref\n0 {len(objects) + 1}\n0000000000 65535 f \n'.encode()
    result += b''.join(f'{offset:010d} 00000 n \n'.encode() for offset in offsets[1:])
    result += f'trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{start}\n%%EOF\n'.encode()
    return result


if __name__ == '__main__':
    output = Path(__file__).with_name('synthetic-policy.pdf')
    output.write_bytes(make_pdf())
    print(output)
