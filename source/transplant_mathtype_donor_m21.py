"""Replace M21 OMML displays and inline tokens with verified desktop-MathType objects."""
from __future__ import annotations

import copy
import hashlib
import json
import re
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from lxml import etree

BASE = Path(__file__).resolve().parent
TARGET = BASE / "Manuscript_M21_Submission_Base.docx"
DONOR = BASE.parent / "debug_mt" / "equation_donor_m21.docx"
OUTPUT = BASE / "Manuscript_M21_Submission_MathType.docx"
REPORT = BASE / "Mathtype_Transplant_M21.json"
SCALE = 0.77  # 11 pt MathType source displayed at the manuscript's 8.5 pt body size.

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
M = "http://schemas.openxmlformats.org/officeDocument/2006/math"
V = "urn:schemas-microsoft-com:vml"
O = "urn:schemas-microsoft-com:office:office"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
W14 = "http://schemas.microsoft.com/office/word/2010/wordml"
P = "http://schemas.openxmlformats.org/package/2006/relationships"
CT = "http://schemas.openxmlformats.org/package/2006/content-types"
NS = {"w": W, "m": M, "v": V, "o": O, "r": R, "w14": W14, "pr": P, "ct": CT}


def q(ns: str, name: str) -> str:
    return f"{{{ns}}}{name}"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read_package(path: Path) -> tuple[dict[str, bytes], etree._Element, etree._Element, etree._Element]:
    with ZipFile(path) as archive:
        files = {name: archive.read(name) for name in archive.namelist()}
    document = etree.fromstring(files["word/document.xml"])
    rels = etree.fromstring(files["word/_rels/document.xml.rels"])
    content_types = etree.fromstring(files["[Content_Types].xml"])
    return files, document, rels, content_types


def donor_objects() -> list[dict]:
    files, document, rels, _ = read_package(DONOR)
    relmap = {item.get("Id"): item for item in rels.findall(q(P, "Relationship"))}
    result = []
    for obj in document.xpath("//w:object", namespaces=NS):
        image = obj.find(".//" + q(V, "imagedata"))
        ole = obj.find(".//" + q(O, "OLEObject"))
        if image is None or ole is None:
            raise ValueError("Donor object lacks image or OLE relationship")
        image_rel = relmap[image.get(q(R, "id"))]
        ole_rel = relmap[ole.get(q(R, "id"))]
        image_part = "word/" + image_rel.get("Target").lstrip("/")
        ole_part = "word/" + ole_rel.get("Target").lstrip("/")
        image_data = files[image_part]
        ole_data = files[ole_part]
        if len(image_data) <= 416 or len(ole_data) <= 3072:
            raise ValueError("Donor object appears blank")
        result.append({
            "xml": copy.deepcopy(obj),
            "run": copy.deepcopy(obj.getparent()),
            "image": image_data,
            "ole": ole_data,
            "image_sha256": sha(image_data),
            "ole_sha256": sha(ole_data),
        })
    if len(result) != 13:
        raise ValueError(f"Expected 13 donor objects, found {len(result)}")
    if len({item["ole_sha256"] for item in result}) != 13:
        raise ValueError("Donor OLE payloads are not distinct")
    if len({item["image_sha256"] for item in result}) != 13:
        raise ValueError("Donor WMF previews are not distinct")
    return result


def next_rid(rels: etree._Element) -> str:
    numbers = []
    for item in rels.findall(q(P, "Relationship")):
        match = re.fullmatch(r"rId(\d+)", item.get("Id", ""))
        if match:
            numbers.append(int(match.group(1)))
    return f"rId{max(numbers, default=0) + 1}"


def add_content_type(content_types: etree._Element, extension: str, content_type: str) -> None:
    for item in content_types.findall(q(CT, "Default")):
        if item.get("Extension") == extension:
            if item.get("ContentType") != content_type:
                raise ValueError(f"Unexpected content type for .{extension}")
            return
    item = etree.SubElement(content_types, q(CT, "Default"))
    item.set("Extension", extension)
    item.set("ContentType", content_type)


def scaled_object(item: dict, index: int, image_rid: str, ole_rid: str, first: bool) -> etree._Element:
    obj = copy.deepcopy(item["xml"])
    obj.attrib.pop(q(W14, "anchorId"), None)
    for shape_type in list(obj.findall(q(V, "shapetype"))):
        obj.remove(shape_type)
    if first:
        original = item["xml"].find(q(V, "shapetype"))
        if original is None:
            raise ValueError("First donor object lacks the required VML shape type")
        obj.insert(0, copy.deepcopy(original))

    shape = obj.find(q(V, "shape"))
    ole = obj.find(q(O, "OLEObject"))
    image = obj.find(".//" + q(V, "imagedata"))
    if shape is None or ole is None or image is None:
        raise ValueError("Incomplete MathType object")
    shape_id = f"_x0000_iM21{index:02d}"
    shape.set("id", shape_id)
    ole.set("ShapeID", shape_id)
    ole.set("ObjectID", f"_19261124{index:02d}")
    ole.set(q(R, "id"), ole_rid)
    image.set(q(R, "id"), image_rid)
    style = shape.get("style", "")
    match = re.fullmatch(r"width:([0-9.]+)pt;height:([0-9.]+)pt", style)
    if not match:
        raise ValueError(f"Unexpected donor shape style: {style}")
    width, height = (float(match.group(1)) * SCALE, float(match.group(2)) * SCALE)
    shape.set("style", f"width:{width:.2f}pt;height:{height:.2f}pt")
    return obj


def object_run(obj: etree._Element, donor: dict) -> etree._Element:
    run = etree.Element(q(W, "r"))
    rpr = donor["run"].find(q(W, "rPr"))
    if rpr is not None:
        run.append(copy.deepcopy(rpr))
    run.append(obj)
    return run


def write_package(files: dict[str, bytes], output: Path) -> None:
    temporary = output.with_suffix(".tmp.docx")
    with ZipFile(TARGET) as source, ZipFile(temporary, "w", ZIP_DEFLATED, compresslevel=6) as archive:
        names = set(source.namelist())
        for info in source.infolist():
            archive.writestr(info, files.get(info.filename, source.read(info.filename)))
        for name, data in files.items():
            if name not in names:
                archive.writestr(name, data)
    temporary.replace(output)


def display_latex(source: Path) -> list[str]:
    equations = []
    lines = source.read_text(encoding="utf-8").splitlines()
    index = 0
    while index < len(lines):
        line = lines[index].strip()
        if line.startswith("$$"):
            latex = line[2:-2] if line.endswith("$$") else line[2:]
            if not line.endswith("$$"):
                index += 1
                while index < len(lines) and "$$" not in lines[index]:
                    latex += " " + lines[index].strip()
                    index += 1
                latex += " " + lines[index].split("$$")[0].strip()
            equations.append(latex.strip())
        index += 1
    return equations


def main() -> None:
    donor = donor_objects()
    files, document, rels, content_types = read_package(TARGET)
    add_content_type(content_types, "bin", "application/vnd.openxmlformats-officedocument.oleObject")
    add_content_type(content_types, "wmf", "image/x-wmf")

    omaths = document.xpath("//m:oMath", namespaces=NS)
    tokens = document.xpath("//w:t[starts-with(text(), 'MTINLINE')]", namespaces=NS)
    if len(omaths) != 8 or tokens:
        raise ValueError(f"Expected 8 OMML displays and no inline tokens, found {len(omaths)} and {len(tokens)}")
    target_latex = display_latex(BASE / "Manuscript_M21.md")
    if len(target_latex) != 8:
        raise ValueError("M21 source does not contain eight display equations")

    mappings = []
    # Donor order: layer, J_H, static feasibility, acceptance, return, record,
    # hash, old reservation, five inline objects. M21 uses the first six and 11-12.
    donor_indices = [0, 1, 2, 3, 4, 5, 10, 11]
    targets = [(f"display {i + 1}", element) for i, element in enumerate(omaths)]

    for index, (label, target) in enumerate(targets, start=1):
        donor_index = donor_indices[index - 1]
        item = donor[donor_index]
        image_name = f"imageM21_{index:02d}.wmf"
        ole_name = f"oleObjectM21_{index:02d}.bin"
        image_part = "word/media/" + image_name
        ole_part = "word/embeddings/" + ole_name
        if image_part in files or ole_part in files:
            raise FileExistsError(f"Replacement part already exists: {index}")
        files[image_part] = item["image"]
        files[ole_part] = item["ole"]

        image_rid = next_rid(rels)
        image_rel = etree.SubElement(rels, q(P, "Relationship"))
        image_rel.set("Id", image_rid)
        image_rel.set("Type", R + "/image")
        image_rel.set("Target", "media/" + image_name)
        ole_rid = next_rid(rels)
        ole_rel = etree.SubElement(rels, q(P, "Relationship"))
        ole_rel.set("Id", ole_rid)
        ole_rel.set("Type", R + "/oleObject")
        ole_rel.set("Target", "embeddings/" + ole_name)

        obj = scaled_object(item, index, image_rid, ole_rid, first=index == 1)
        run = object_run(obj, item)
        if label.startswith("display"):
            target.getparent().replace(target, run)
        else:
            target.getparent().replace(target, run)
        mappings.append({
            "target": label,
            "target_latex": target_latex[index - 1],
            "donor": donor_index + 1,
            "shape_id": f"_x0000_iM21{index:02d}",
            "image_part": image_part,
            "ole_part": ole_part,
            "image_bytes": len(item["image"]),
            "ole_bytes": len(item["ole"]),
            "image_sha256": item["image_sha256"],
            "ole_sha256": item["ole_sha256"],
            "display_scale": SCALE,
        })

    files["word/document.xml"] = etree.tostring(document, xml_declaration=True, encoding="UTF-8", standalone=True)
    files["word/_rels/document.xml.rels"] = etree.tostring(rels, xml_declaration=True, encoding="UTF-8", standalone=True)
    files["[Content_Types].xml"] = etree.tostring(content_types, xml_declaration=True, encoding="UTF-8", standalone=True)
    write_package(files, OUTPUT)

    check_files, check_doc, check_rels, _ = read_package(OUTPUT)
    objects = check_doc.xpath("//w:object", namespaces=NS)
    if len(objects) != 8 or check_doc.xpath("//m:oMath", namespaces=NS):
        raise ValueError("Post-transplant object or OMML count is incorrect")
    if check_doc.xpath("//w:t[starts-with(text(), 'MTINLINE')]", namespaces=NS):
        raise ValueError("Inline placeholder remains")
    if len(check_doc.xpath("//v:shapetype", namespaces=NS)) != 1:
        raise ValueError("Expected exactly one VML shape type definition")
    relmap = {item.get("Id"): item for item in check_rels.findall(q(P, "Relationship"))}
    ole_hashes, image_hashes = [], []
    for obj in objects:
        ole = obj.find(q(O, "OLEObject"))
        image = obj.find(".//" + q(V, "imagedata"))
        ole_part = "word/" + relmap[ole.get(q(R, "id"))].get("Target")
        image_part = "word/" + relmap[image.get(q(R, "id"))].get("Target")
        ole_data, image_data = check_files[ole_part], check_files[image_part]
        if len(ole_data) <= 3072 or len(image_data) <= 416:
            raise ValueError("Blank MathType object after transplant")
        ole_hashes.append(sha(ole_data)); image_hashes.append(sha(image_data))
    if len(set(ole_hashes)) != 8 or len(set(image_hashes)) != 8:
        raise ValueError("Transplanted objects are not distinct")

    report = {
        "status": "pass",
        "source": TARGET.name,
        "source_sha256": sha(TARGET.read_bytes()),
        "donor": str(DONOR),
        "output": OUTPUT.name,
        "output_sha256": sha(OUTPUT.read_bytes()),
        "mathtype_progid": "Equation.DSMT4",
        "display_equations": 8,
        "inline_equations": 0,
        "objects": 8,
        "native_omml": 0,
        "placeholders": 0,
        "source_point_size": 11,
        "display_scale": SCALE,
        "effective_display_point_size": round(11 * SCALE, 2),
        "distinct_ole_payloads": len(set(ole_hashes)),
        "distinct_wmf_previews": len(set(image_hashes)),
        "mappings": mappings,
    }
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    base_report_path = BASE / "Manuscript_M21_Submission_Base.build.json"
    if base_report_path.exists():
        base_report = json.loads(base_report_path.read_text(encoding="utf-8"))
        base_report["document"] = OUTPUT.name
        base_report["native_display_omml_pending_mathType"] = 0
        base_report["mathtype_ole_objects"] = 8
        base_report["mathtype_transplant_report"] = REPORT.name
        base_report["intentional_adaptations"] = [
            item.replace("Numbered display OMML converted to MathType by the M21 converter",
                         "Numbered displays and complex inline expressions replaced by verified desktop MathType donor objects")
            for item in base_report.get("intentional_adaptations", [])
        ]
        (BASE / "Manuscript_M21_Submission.build.json").write_text(
            json.dumps(base_report, ensure_ascii=False, indent=2), encoding="utf-8")
        (BASE / "Manuscript_M21_MathType.build.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({key: value for key, value in report.items() if key != "mappings"}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
