"""Convert a photo or a folder of photos to full-size WebP files."""

import argparse
from io import BytesIO
from pathlib import Path
from xml.etree import ElementTree as ET

from PIL import Image, ImageOps


INPUT_EXTENSIONS = {
    ".avif", ".bmp", ".gif", ".heic", ".heif", ".ico", ".jfif",
    ".jpeg", ".jpg", ".png", ".tif", ".tiff",
}
XMP = "adobe:ns:meta/"
RDF = "http://www.w3.org/1999/02/22-rdf-syntax-ns#"
DC = "http://purl.org/dc/elements/1.1/"


def image_xmp(info):
    """Carry PNG text fields into standard XMP fields when no XMP already exists."""
    existing = info.get("xmp") or info.get("XML:com.adobe.xmp")
    if existing:
        return existing.encode("utf-8") if isinstance(existing, str) else existing

    fields = {"Title": "title", "Description": "description", "Copyright": "rights"}
    if not any(info.get(key) for key in fields):
        return None
    for prefix, namespace in (("x", XMP), ("rdf", RDF), ("dc", DC)):
        ET.register_namespace(prefix, namespace)
    root = ET.Element(f"{{{XMP}}}xmpmeta")
    rdf = ET.SubElement(root, f"{{{RDF}}}RDF")
    description = ET.SubElement(rdf, f"{{{RDF}}}Description", {f"{{{RDF}}}about": ""})
    for key, tag in fields.items():
        if value := info.get(key):
            field = ET.SubElement(description, f"{{{DC}}}{tag}")
            alternatives = ET.SubElement(field, f"{{{RDF}}}Alt")
            localized = ET.SubElement(
                alternatives, f"{{{RDF}}}li", {"{http://www.w3.org/XML/1998/namespace}lang": "x-default"}
            )
            localized.text = str(value)
    return ET.tostring(root, encoding="utf-8")


def convert_image(source, destination, quality, lossless):
    with Image.open(source) as image:
        image.load()
        options = {"format": "WEBP", "quality": quality, "method": 5, "lossless": lossless}
        if xmp := image_xmp(image.info):
            options["xmp"] = xmp
        if image.mode in {"RGB", "RGBA", "P"} and (profile := image.info.get("icc_profile")):
            options["icc_profile"] = profile

        if getattr(image, "is_animated", False):
            options["save_all"] = True
            options["loop"] = image.info.get("loop", 0)
            durations = []
            for index in range(image.n_frames):
                image.seek(index)
                durations.append(image.info.get("duration", 100))
            image.seek(0)
            options["duration"] = durations
            converted = image
        else:
            oriented = ImageOps.exif_transpose(image)
            if exif := oriented.info.get("exif"):
                options["exif"] = exif
            has_alpha = "A" in oriented.getbands() or "transparency" in oriented.info
            converted = oriented.convert("RGBA" if has_alpha else "RGB")
        output = BytesIO()
        converted.save(output, **options)

    with destination.open("xb") as file:
        file.write(output.getbuffer())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="A photo or a folder of photos")
    parser.add_argument(
        "output", nargs="?", type=Path,
        help="Folder for WebP copies (default: beside the source images)",
    )
    parser.add_argument("--quality", type=int, default=84, help="Quality from 0 to 100 (default: 84)")
    parser.add_argument("--lossless", action="store_true", help="Use lossless WebP encoding")
    args = parser.parse_args()
    if not 0 <= args.quality <= 100:
        parser.error("--quality must be between 0 and 100")
    if args.source.is_dir():
        sources = sorted(
            path for path in args.source.iterdir()
            if path.is_file() and path.suffix.lower() in INPUT_EXTENSIONS
        )
    elif args.source.is_file():
        sources = [args.source]
    else:
        parser.error(f"Source does not exist: {args.source}")
    if not sources:
        parser.error(f"No supported image files found in {args.source}")

    output_folder = args.output
    if output_folder is None:
        output_folder = args.source if args.source.is_dir() else args.source.parent
    destinations = [output_folder / source.with_suffix(".webp").name for source in sources]
    if len({p.name.casefold() for p in destinations}) != len(destinations):
        parser.error("Some input files have the same name without their extension. Rename them first.")
    output_folder.mkdir(parents=True, exist_ok=True)
    converted = skipped = failed = 0
    for source, destination in zip(sources, destinations):
        try:
            convert_image(source, destination, args.quality, args.lossless)
            converted += 1
        except FileExistsError:
            print(f"Skipped existing output: {destination.name}")
            skipped += 1
        except (OSError, ValueError) as error:
            print(f"Could not convert {source.name}: {error}")
            failed += 1
    print(f"Converted {converted}, skipped {skipped}, failed {failed}. Output: {output_folder.resolve()}")
    return bool(failed)


if __name__ == "__main__":
    raise SystemExit(main())

