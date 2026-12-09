"""Add the Thugile & Threads watermark to PNG and JPEG copies in a sibling folder."""

import argparse
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps, PngImagePlugin


TEXT = "thugile & threads"
SUPPORTED_EXTENSIONS = {".png", ".jpg", ".jpeg"}
ARIAL_PATHS = (Path("C:/Windows/Fonts/arial.ttf"), Path("/mnt/c/Windows/Fonts/arial.ttf"))


def watermark(source, destination, font_path):
    with Image.open(source) as image:
        image_format = image.format
        oriented = ImageOps.exif_transpose(image) if image_format == "JPEG" else image
        photo = oriented.convert("RGBA")
        font = ImageFont.truetype(str(font_path), photo.width * 36 / 1024)
        left, top, _, bottom = font.getbbox(TEXT)
        position = (photo.width * 16 / 1024 - left, (photo.height - top - bottom) / 2)

        overlay = Image.new("RGBA", photo.size)
        ImageDraw.Draw(overlay).text(position, TEXT, font=font, fill="white")
        result = Image.alpha_composite(photo, overlay)

        options = {
            key: oriented.info[key]
            for key in ("icc_profile", "exif", "dpi")
            if key in oriented.info
        }
        output = BytesIO()
        if image_format == "JPEG":
            if "xmp" in oriented.info:
                options["xmp"] = oriented.info["xmp"]
            result.convert("RGB").save(output, format="JPEG", quality=95, **options)
        else:
            metadata = PngImagePlugin.PngInfo()
            for key, value in image.text.items():
                if isinstance(value, PngImagePlugin.iTXt):
                    metadata.add_itxt(key, value, value.lang, value.tkey)
                else:
                    metadata.add_text(key, value)
            result.save(output, format="PNG", pnginfo=metadata, **options)

    with destination.open("xb") as file:
        file.write(output.getbuffer())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Folder containing the original PNG, JPG, or JPEG images")
    parser.add_argument("--font", type=Path, help="Path to Arial Regular (arial.ttf)")
    args = parser.parse_args()

    source = args.source.resolve()
    if not source.is_dir():
        parser.error(f"Folder does not exist: {source}")
    photos = sorted(
        path for path in source.iterdir()
        if path.is_file() and path.suffix.lower() in SUPPORTED_EXTENSIONS
    )
    if not photos:
        parser.error(f"No PNG, JPG, or JPEG files found in {source}")
    font_path = args.font or next((p for p in ARIAL_PATHS if p.is_file()), None)
    if font_path is None or not font_path.is_file():
        parser.error("Arial Regular was not found. Pass --font with the path to arial.ttf.")

    output = source.with_name(f"{source.name}-Watermarked")
    output.mkdir(exist_ok=True)
    for photo in photos:
        try:
            watermark(photo, output / photo.name, font_path)
        except FileExistsError:
            print(f"Skipped existing copy: {photo.name}")
        else:
            print(f"Watermarked: {photo.name}")
    print(f"Output: {output}")


if __name__ == "__main__":
    main()
