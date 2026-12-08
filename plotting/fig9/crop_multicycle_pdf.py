"""Crop outer white margins without rasterizing the delivered vector PDF."""
import argparse, hashlib, json
from pathlib import Path
from PIL import Image, ImageChops
import pypdfium2 as pdfium
from pypdf import PdfReader, PdfWriter
from pypdf.generic import RectangleObject

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    assert args.source.resolve() != args.output.resolve(), 'Keep original PDF'
    reader = PdfReader(args.source); assert len(reader.pages) == 1
    page = reader.pages[0]; assert page.rotation == 0
    original_box = list(map(float, page.mediabox)); assert original_box[:2] == [0, 0]
    doc = pdfium.PdfDocument(str(args.source)); scale = 8
    image = doc[0].render(scale=scale).to_pil().convert('RGB')
    bbox = ImageChops.difference(image, Image.new('RGB', image.size, 'white')).getbbox()
    assert bbox is not None
    width, height = original_box[2:]; left, top, right, bottom = bbox
    box = [max(0, left/scale-1), max(0, height-bottom/scale-1),
           min(width, right/scale+1), min(height, height-top/scale+1)]
    content = page.get_contents().get_data(); page.mediabox = RectangleObject(box)
    page.cropbox = RectangleObject(box); writer = PdfWriter(); writer.add_page(page)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('wb') as stream: writer.write(stream)
    cropped = PdfReader(args.output).pages[0]
    assert cropped.get_contents().get_data() == content, 'PDF drawing stream changed'
    assert cropped.extract_text() == page.extract_text(), 'PDF text changed'
    digest = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
    result = dict(source=str(args.source.resolve()), source_sha256=digest(args.source),
                  output_sha256=digest(args.output), original_box=original_box, cropped_box=box,
                  ink_bbox_pixels=bbox, raster_scale=scale, padding_points=1,
                  vector_content_unchanged=True, cropped_size_points=[box[2]-box[0], box[3]-box[1]])
    args.output.with_suffix('.crop.json').write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps(result, indent=2))
if __name__ == '__main__':
    main()

