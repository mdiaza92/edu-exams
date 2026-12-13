import argparse
import json
import logging
import re
import sys
import unicodedata
from datetime import datetime
from pathlib import Path

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import sync_playwright
from pptx import Presentation
from pypdf import PdfReader

logging.getLogger("pypdf").setLevel(logging.ERROR)

BASE_DIR = Path(__file__).resolve().parent.parent
PROFILE_DIR = BASE_DIR / ".pw-classroom-profile"
OUTPUT_DIR = BASE_DIR / "raw_classroom"

logger = logging.getLogger(__name__)

TARGET_COURSES = {
    "matematica": "https://classroom.google.com/c/Nzk0MDYxNDIwNTUz",
    "comunicacion": "https://classroom.google.com/c/Nzk0MDYzMTYwNTQ4",
    "ciencia_tecnologia": "https://classroom.google.com/c/Nzk0MDYzMjY5NDk2",
    "personal_social": "https://classroom.google.com/c/Nzk0MDYzMjc1ODYw",
}


def sanitize_filename(name: str) -> str:
    clean = (
        unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode("ascii")
    )
    clean = re.sub(r"[^\w.\- ()]", "_", clean)
    return re.sub(r"\s+", " ", clean).strip() or "archivo"


def dismiss_feedback_modal_if_open(page) -> None:
    try:
        dialog = page.get_by_role("dialog")
        if dialog.count() > 0 and dialog.first.is_visible():
            close_btn = dialog.first.get_by_role(
                "button", name=re.compile(r"cerrar|close", re.IGNORECASE)
            )
            if close_btn.count() > 0 and close_btn.first.is_visible():
                close_btn.first.click(timeout=800)
                page.wait_for_timeout(150)
    except PlaywrightError as exc:
        logger.debug("No se pudo cerrar modal: %s", exc)


def open_classwork_tab(page) -> bool:
    if page.is_closed():
        return False
    for label in ("Trabajo de clase", "Trabajo en clase", "Classwork"):
        tab = page.get_by_role("link", name=re.compile(label, re.IGNORECASE))
        if tab.count() > 0 and tab.first.is_visible():
            tab.first.click()
            page.wait_for_timeout(2800)
            return True
    return False


def get_iv_bimestre_region(page):
    """Localiza el bloque <div role='region' aria-label='Tema IV BIMESTRE'>."""
    region = page.locator("div[role='region'][aria-label*='IV BIMESTRE' i]")
    if region.count() > 0:
        return region.first
    return None


def expand_ver_mas_in_region(page, region) -> None:
    """Desplaza hasta el final de IV BIMESTRE y pulsa 'Ver más' mientras exista."""
    for _ in range(15):
        dismiss_feedback_modal_if_open(page)
        btns = region.locator("button, [role='button']").filter(
            has_text=re.compile(r"ver m[áa]s|view more", re.IGNORECASE)
        )
        if btns.count() == 0:
            break
        try:
            target_btn = btns.first
            if not target_btn.is_visible() or not target_btn.is_enabled():
                break
            target_btn.scroll_into_view_if_needed(timeout=2000)
            page.wait_for_timeout(300)
            if not target_btn.is_visible() or not target_btn.is_enabled():
                break
            target_btn.click(timeout=3000)
            page.wait_for_timeout(2000)
        except PlaywrightError as exc:
            logger.debug("Fin de 'Ver más' en IV BIMESTRE: %s", exc)
            break


def extract_drive_file_id(url: str) -> str | None:
    patterns = [
        r"/file/d/([a-zA-Z0-9_-]+)",
        r"/document/d/([a-zA-Z0-9_-]+)",
        r"/presentation/d/([a-zA-Z0-9_-]+)",
        r"/spreadsheets/d/([a-zA-Z0-9_-]+)",
        r"[?&]id=([a-zA-Z0-9_-]+)",
    ]
    for pat in patterns:
        m = re.search(pat, url)
        if m:
            return m.group(1)
    return None


def download_drive_attachment(
    context, url: str, dest_dir: Path, fallback_name: str
) -> Path | None:
    file_id = extract_drive_file_id(url)
    if not file_id:
        return None

    if "presentation/d/" in url:
        dl_url = f"https://docs.google.com/presentation/d/{file_id}/export/pptx"
    elif "document/d/" in url:
        dl_url = f"https://docs.google.com/document/d/{file_id}/export?format=pdf"
    elif "spreadsheets/d/" in url:
        dl_url = f"https://docs.google.com/spreadsheets/d/{file_id}/export?format=xlsx"
    else:
        dl_url = f"https://drive.google.com/uc?export=download&id={file_id}&confirm=t"

    try:
        resp = context.request.get(dl_url, timeout=30000)
        if not resp.ok:
            return None
        content_type = resp.headers.get("content-type", "")
        if "text/html" in content_type.lower():
            return None

        disp = resp.headers.get("content-disposition", "")
        fname_match = re.search(
            r'filename\*?=(?:UTF-8\'\')?"?([^";]+)"?', disp, re.IGNORECASE
        )
        if fname_match:
            filename = sanitize_filename(fname_match.group(1))
        else:
            ext = ".pptx" if "presentation" in dl_url else ".pdf"
            base = sanitize_filename(fallback_name)
            filename = (
                base
                if base.lower().endswith((".pdf", ".pptx", ".docx"))
                else f"{base}{ext}"
            )

        out_path = dest_dir / filename
        out_path.write_bytes(resp.body())
        return out_path
    except PlaywrightError as exc:
        logger.debug("Error descargando %s: %s", dl_url, exc)
        return None


def extract_text_from_file(path: Path) -> str:
    suffix = path.suffix.lower()
    try:
        if suffix == ".pdf":
            reader = PdfReader(str(path))
            pages = [(p.extract_text() or "").strip() for p in reader.pages]
            return "\n\n".join(t for t in pages if t)
        if suffix == ".pptx":
            prs = Presentation(str(path))
            chunks = []
            for slide in prs.slides:
                slide_lines = []
                for shape in slide.shapes:
                    if hasattr(shape, "text") and shape.text.strip():
                        slide_lines.append(shape.text.strip())
                if slide_lines:
                    chunks.append("\n".join(slide_lines))
            return "\n\n".join(chunks)
    except Exception as exc:  # noqa: BLE001
        return f"[No se pudo leer texto de {path.name}: {exc}]"
    return ""


def _collect_drive_links_from_locator(locator) -> list[tuple[str, str]]:
    """Extrae pares (label, full_href) de enlaces de Drive/Docs o detalles."""
    links: list[tuple[str, str]] = []
    seen: set[str] = set()
    for a in locator.locator("a[href]").all():
        try:
            href = (a.get_attribute("href") or "").strip()
            if not href or href in seen:
                continue
            full_href = (
                href
                if href.startswith("http")
                else f"https://classroom.google.com{href}"
            )
            if any(
                k in full_href
                for k in ("drive.google.com", "docs.google.com", "/m/", "/a/")
            ):
                seen.add(href)
                label = re.sub(
                    r"\s+",
                    " ",
                    (a.get_attribute("aria-label") or a.inner_text() or "").strip(),
                )
                links.append((label, full_href))
        except PlaywrightError:
            continue
    return links


def _fetch_drive_links_from_detail_page(
    context, detail_url: str
) -> list[tuple[str, str]]:
    """Abre una URL /m/.../details en una pestaña temporal y extrae adjuntos Drive/Docs."""
    detail_page = context.new_page()
    try:
        detail_page.goto(detail_url, wait_until="domcontentloaded", timeout=25000)
        detail_page.wait_for_timeout(1800)
        links = _collect_drive_links_from_locator(detail_page.locator("main"))
        if not any("drive.google.com" in u or "docs.google.com" in u for _, u in links):
            links = _collect_drive_links_from_locator(detail_page.locator("body"))
        return [
            (lbl, u)
            for lbl, u in links
            if "drive.google.com" in u or "docs.google.com" in u
        ]
    except PlaywrightError as exc:
        logger.debug("Error abriendo detalle %s: %s", detail_url, exc)
        return []
    finally:
        detail_page.close()


def _has_valid_extracted_attachments(topic: dict, course_dir: Path) -> bool:
    for att in topic.get("attachments", []):
        local_file = att.get("local_file")
        text = (att.get("extracted_text") or "").strip()
        if local_file and text and (course_dir / local_file).is_file():
            return True
    return False


def process_iv_bimestre(
    context, page, slug: str, url: str, *, only_missing: bool = True
) -> dict:
    course_dir = OUTPUT_DIR / slug / "iv_bimestre"
    course_dir.mkdir(parents=True, exist_ok=True)
    json_path = course_dir / "contenido_iv_bimestre.json"

    existing_by_id: dict[str, dict] = {}
    if only_missing and json_path.is_file():
        try:
            old_data = json.loads(json_path.read_text(encoding="utf-8"))
            for t in old_data.get("topics", []):
                if t.get("stream_item_id"):
                    existing_by_id[t["stream_item_id"]] = t
        except (json.JSONDecodeError, OSError):
            existing_by_id = {}
    elif not only_missing:
        for old_file in course_dir.iterdir():
            if old_file.is_file():
                old_file.unlink()

    page.goto(url, wait_until="domcontentloaded", timeout=25000)
    page.wait_for_timeout(1600)
    if "/sorry/" in page.url:
        input("Resuelve el CAPTCHA en el navegador y presiona ENTER...")

    if not open_classwork_tab(page):
        print(f"   [DIAG] No se abrió Trabajo de clase en {page.url}")
        return {"slug": slug, "url": url, "topics_count": 0, "topics": []}

    region = get_iv_bimestre_region(page)
    if region is None:
        print(f"   [DIAG] No se encontró la región 'Tema IV BIMESTRE' en {page.url}")
        return {"slug": slug, "url": url, "topics_count": 0, "topics": []}

    expand_ver_mas_in_region(page, region)

    stream_locator = region.locator("li[data-stream-item-id]")
    total_items = stream_locator.count()
    print(f"   [DIAG] Ítems detectados solo en IV BIMESTRE: {total_items}")

    topics_data = []
    seen_ids: set[str] = set()

    for i in range(total_items):
        item = stream_locator.nth(i)
        try:
            item_id = item.get_attribute("data-stream-item-id") or ""
            if not item_id or item_id in seen_ids:
                continue
            seen_ids.add(item_id)

            item.scroll_into_view_if_needed(timeout=1500)
            page.wait_for_timeout(200)
            if not item.is_visible():
                continue

            lines = [
                re.sub(r"\s+", " ", ln).strip()
                for ln in (item.inner_text() or "").splitlines()
                if ln.strip()
            ]
            clean_lines = [
                ln
                for ln in lines
                if ln.lower()
                not in {
                    "material",
                    "tarea",
                    "book",
                    "assignment",
                    "more_vert",
                    "más opciones",
                    "comment",
                }
            ]
            if not clean_lines:
                continue

            topic_title = clean_lines[0]
            order_idx = len(topics_data) + 1

            existing_topic = existing_by_id.get(item_id)
            if existing_topic and _has_valid_extracted_attachments(
                existing_topic, course_dir
            ):
                topics_data.append(
                    {
                        "order": order_idx,
                        "stream_item_id": item_id,
                        "title": topic_title,
                        "meta": clean_lines[1:4],
                        "attachments": existing_topic["attachments"],
                    }
                )
                print(
                    f"   [{order_idx:02d}] {topic_title} -> reutilizado ({len(existing_topic['attachments'])} adjunto(s))"
                )
                continue

            raw_links = _collect_drive_links_from_locator(item)
            has_drive = any(
                "drive.google.com" in u or "docs.google.com" in u for _, u in raw_links
            )
            if not has_drive:
                try:
                    item.click(position={"x": 140, "y": 24}, timeout=1200)
                    page.wait_for_timeout(600)
                    dismiss_feedback_modal_if_open(page)
                    raw_links = _collect_drive_links_from_locator(item)
                    has_drive = any(
                        "drive.google.com" in u or "docs.google.com" in u
                        for _, u in raw_links
                    )
                except PlaywrightError as exc:
                    logger.debug("No se pudo expandir tarjeta %s: %s", topic_title, exc)

            if not has_drive:
                detail_urls = [u for _, u in raw_links if "/m/" in u or "/a/" in u]
                for d_url in detail_urls[:1]:
                    drive_from_detail = _fetch_drive_links_from_detail_page(
                        context, d_url
                    )
                    if drive_from_detail:
                        raw_links = drive_from_detail + raw_links
                        break

            attachments = []
            for label, full_href in raw_links:
                if (
                    "drive.google.com" not in full_href
                    and "docs.google.com" not in full_href
                ):
                    attachments.append(
                        {
                            "label": label,
                            "url": full_href,
                            "local_file": None,
                            "extracted_text": "",
                        }
                    )
                    continue
                prefix = f"{order_idx:02d}_{sanitize_filename(topic_title)[:45]}"
                saved_path = download_drive_attachment(
                    context, full_href, course_dir, prefix
                )
                extracted_text = (
                    extract_text_from_file(saved_path) if saved_path else ""
                )
                attachments.append(
                    {
                        "label": label,
                        "url": full_href,
                        "local_file": saved_path.name if saved_path else None,
                        "extracted_text": extracted_text,
                    }
                )

            topics_data.append(
                {
                    "order": order_idx,
                    "stream_item_id": item_id,
                    "title": topic_title,
                    "meta": clean_lines[1:4],
                    "attachments": attachments,
                }
            )
            print(
                f"   [{order_idx:02d}] {topic_title} -> {len(attachments)} enlace(s)/adjunto(s)"
            )
        except PlaywrightError as exc:
            logger.debug("Error leyendo stream item %d en %s: %s", i, slug, exc)
            continue

    result = {
        "slug": slug,
        "url": url,
        "synced_at": datetime.now().isoformat(),
        "topics_count": len(topics_data),
        "topics": topics_data,
    }
    json_path.write_text(
        json.dumps(result, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return result


def run() -> None:
    parser = argparse.ArgumentParser(description="Sincroniza IV Bimestre de Classroom.")
    parser.add_argument(
        "--no-prompt",
        action="store_true",
        help="No espera confirmación manual antes de navegar.",
    )
    parser.add_argument(
        "--fresh",
        action="store_true",
        help="Borra descargas previas y vuelve a descargar todo.",
    )
    parser.add_argument(
        "--courses",
        nargs="+",
        choices=list(TARGET_COURSES.keys()),
        default=["matematica", "comunicacion"],
        help="Cursos a sincronizar.",
    )
    args = parser.parse_args()

    PROFILE_DIR.mkdir(exist_ok=True)
    OUTPUT_DIR.mkdir(exist_ok=True)

    with sync_playwright() as p:
        context = p.chromium.launch_persistent_context(
            user_data_dir=str(PROFILE_DIR),
            headless=False,
            accept_downloads=True,
            args=["--disable-blink-features=AutomationControlled"],
        )
        page = context.pages[0] if context.pages else context.new_page()
        page.goto("https://classroom.google.com/", wait_until="domcontentloaded")

        if not args.no_prompt and sys.stdin.isatty():
            input(
                "\nVerifica que la sesión de Edward esté activa en Classroom y presiona ENTER..."
            )
        else:
            page.wait_for_timeout(2000)

        for slug in args.courses:
            url = TARGET_COURSES[slug]
            print(f"\n=== Extrayendo IV BIMESTRE de: {slug.upper()} ===")
            res = process_iv_bimestre(
                context, page, slug, url, only_missing=not args.fresh
            )
            print(f"Total temas procesados en {slug}: {res.get('topics_count', 0)}")

        context.close()


if __name__ == "__main__":
    run()
