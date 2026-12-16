"""Uploaded documents: what is accepted, and attaching them to checklists."""
from __future__ import annotations

import zipfile
from pathlib import Path

from django.db.models import Sum

from ..models import ChecklistItem, Document, DocumentTemplate, SiteConfig

SIGNATURES = {".pdf": b"%PDF-", ".png": b"\x89PNG\r\n\x1a\n", ".jpg": b"\xff\xd8\xff", ".jpeg": b"\xff\xd8\xff",
              ".docx": b"PK\x03\x04"}


class UploadError(Exception):
    pass


def kinds() -> list[str]:
    return list(dict.fromkeys(DocumentTemplate.objects.values_list("name", flat=True)))


def check(owner, upload) -> None:
    """Refuse the wrong type (by name AND content), too big, or over the person's storage."""
    config = SiteConfig.load()
    suffix = Path(upload.name).suffix.lower()
    if suffix not in SIGNATURES:
        raise UploadError("Upload a PDF, Word (.docx), JPG or PNG file.")
    if upload.size > config.upload_max_mb * 1024 * 1024:
        raise UploadError(f"That file is over {config.upload_max_mb} MB.")
    used = Document.objects.filter(owner=owner).aggregate(total=Sum("size"))["total"] or 0
    if used + upload.size > config.upload_quota_mb * 1024 * 1024:
        raise UploadError("Your storage is full. Delete a document you no longer need.")
    upload.seek(0)
    good = upload.read(8).startswith(SIGNATURES[suffix])
    if good and suffix == ".docx":
        try:
            upload.seek(0)
            good = "word/document.xml" in zipfile.ZipFile(upload).namelist()
        except zipfile.BadZipFile:
            good = False
    upload.seek(0)
    if not good:
        raise UploadError("That file is not really the type its name says.")


def add(owner, upload, kind: str) -> Document:
    check(owner, upload)
    document = Document.objects.create(owner=owner, kind=kind, name=Path(upload.name).name[-160:], file=upload,
                                       size=upload.size)
    if kind:  # fill every checklist line of that name that has nothing yet
        ChecklistItem.objects.filter(application__owner=owner, name=kind, document=None).update(
            document=document, done=True)
    return document


def fill(application) -> None:
    """Attach the newest matching document to each empty line of an application."""
    newest = {}
    for document in Document.objects.filter(owner=application.owner).exclude(kind="").order_by("id"):
        newest[document.kind] = document
    for item in application.items.filter(document=None, name__in=newest):
        item.document, item.done = newest[item.name], True
        item.save(update_fields=["document", "done"])
