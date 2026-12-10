import gzip
import hashlib
import json
import re
import shutil
import tarfile
import tempfile
import urllib.request
from email import policy
from email.parser import BytesParser
from pathlib import Path

import pandas as pd
import py7zr
from bs4 import BeautifulSoup
from contracts import MAX_LENGTH
from lingua import LanguageDetectorBuilder
from py7zr.io import BytesIOFactory

MANIFEST = json.loads(
    Path(__file__).with_name("sources.json").read_text(encoding="utf8")
)
LANG = LanguageDetectorBuilder.from_all_languages().with_low_accuracy_mode().build()
FIRST_NATIVE_ROW = 36000


def download(url, path):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        pending = Path(tmp.name)
    try:
        with (
            urllib.request.urlopen(url, timeout=180) as response,
            pending.open("wb") as target,
        ):
            shutil.copyfileobj(response, target)
        pending.replace(path)
    finally:
        pending.unlink(missing_ok=True)


def fetch(directory, name):
    source = MANIFEST["mail"][name]
    path = directory / name
    if not path.exists():
        download(source["url"], path)
    with path.open("rb") as stream:
        actual = hashlib.file_digest(stream, "sha256").hexdigest()
    if actual != source["sha256"]:
        raise ValueError(f"Dataset checksum mismatch: {path}")
    return path


def decode(data, charset):
    for encoding in (charset, "utf-8", "cp1251", "latin-1"):
        if encoding:
            try:
                return data.decode(encoding)
            except (LookupError, UnicodeError):
                pass
    return ""


def mail_text(raw, mailing_list=False):
    msg = BytesParser(policy=policy.default).parsebytes(raw)
    subject = str(msg.get("Subject", ""))
    subject = re.sub(
        r"(?i)^\s*(?:(?:re|fw|fwd)\s*:\s*|\[(?:comm|devel)\]\s*)+", "", subject
    )
    part = msg.get_body(preferencelist=("plain", "html"))
    text = ""
    if part is not None:
        data = part.get_payload(decode=True) or b""
        text = decode(
            data, part.get_content_charset() or ("koi8-r" if mailing_list else None)
        )
        if part.get_content_type() == "text/html":
            soup = BeautifulSoup(text, "html.parser")
            for tag in soup.select("script,style,head,template,noscript"):
                tag.decompose()
            text = soup.get_text(" ", strip=True)
    return (subject + "\n" + text).strip()[:MAX_LENGTH]


def raw_messages(path):
    if path.suffix == ".bz2":
        with tarfile.open(path, "r:bz2") as archive:
            for member in archive:
                if member.isfile() and re.match(r"^\d+\.", Path(member.name).name):
                    yield archive.extractfile(member).read()
    elif path.suffix == ".gz":
        yield from re.split(rb"(?m)^From [^\n]+\n", gzip.decompress(path.read_bytes()))[
            1:
        ]
    else:
        factory = BytesIOFactory(limit=4_000_000)
        with py7zr.SevenZipFile(path) as archive:
            if path.stem in {"2008", "2016"}:
                archive.extract(targets=archive.getnames()[:18000], factory=factory)
            elif archive.archiveinfo().uncompressed > 600_000_000:
                raise ValueError("Archive larger than expected")
            else:
                archive.extractall(factory=factory)
        for item in factory.products.values():
            item.seek(0)
            yield item.read()


def records(path):
    if path.name == "df.csv":
        data = (
            pd.read_csv(path).iloc[FIRST_NATIVE_ROW:].dropna(subset=["text", "is_spam"])
        )
        for row in data.itertuples():
            yield str(row.text)[:MAX_LENGTH], int(row.is_spam), "ru_aux"
    elif path.name in {"test.jsonl", "train.jsonl"}:
        with path.open(encoding="utf-8") as stream:
            for line in stream:
                row = json.loads(line)
                yield (
                    (
                        str(row["subject"] or "") + "\n" + str(row["message"] or "")
                    ).strip()[:MAX_LENGTH],
                    int(row["label"]),
                    "enron",
                )
    else:
        if path.suffix == ".bz2":
            source, label = "apache", int("_spam" in path.name)
        elif path.suffix == ".gz":
            source, label = (
                ("alt_test" if path.name.startswith("devel-") else "alt_train"),
                0,
            )
        else:
            source, label = (
                (
                    "archive_train"
                    if path.stem in {"2008", "2022", "2023"}
                    else "archive_test"
                ),
                1,
            )
        skipped = 0
        for raw in raw_messages(path):
            try:
                text = mail_text(raw, path.suffix == ".gz")
            except (
                ValueError,
                LookupError,
                TypeError,
                AttributeError,
                IndexError,
                RecursionError,
            ):
                skipped += 1
                continue
            yield text, label, source
        if skipped:
            print(path.name, "unparseable", skipped, flush=True)


def filtered_records(path):
    russian_only = path.name in {"2008.7z", "2016.7z"}
    for text, label, source in records(path):
        if len(text.strip()) < 12:
            continue
        if russian_only and not re.search("[а-яА-Я]{3}", text):
            continue
        lang = LANG.detect_language_of(text[:1000])
        code = lang.iso_code_639_1.name.lower() if lang else ""
        if code not in ("ru", "en"):
            continue
        if (
            russian_only or source in ("ru_aux", "alt_train", "alt_test")
        ) and code != "ru":
            continue
        if source in ("apache", "enron") and code != "en":
            continue
        yield dict(message=text, label=label, source=source, lang=code)


def prepare(directory):
    directory.mkdir(parents=True, exist_ok=True)
    frames = []
    for name, source in MANIFEST["mail"].items():
        if name == "train.jsonl":
            continue
        path = fetch(directory, name)
        digest = source["sha256"]
        cache = directory / f"{name}.{digest[:12]}.jsonl.gz"
        if not cache.exists():
            with tempfile.TemporaryDirectory(dir=directory) as tmp:
                pending = Path(tmp) / cache.name
                with gzip.open(pending, "wt", encoding="utf8") as stream:
                    for row in filtered_records(path):
                        print(json.dumps(row, ensure_ascii=False), file=stream)
                pending.replace(cache)
        frame = pd.read_json(cache, lines=True)
        if not frame.empty:
            print(f"{name}: {len(frame)}", flush=True)
            frames.append(frame)
    return pd.concat(frames, ignore_index=True)
