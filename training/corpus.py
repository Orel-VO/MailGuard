import hashlib
import io
import re
import unicodedata
import zipfile

import pandas as pd
from sklearn.model_selection import train_test_split

from .email_data import LANG, MANIFEST, download, fetch, prepare, records

SEED = 42
SMS_URL = "https://archive.ics.uci.edu/static/public/228/sms+spam+collection.zip"


def sms_data(cache):
    path = cache / "sms.zip"
    if not path.exists():
        download(SMS_URL, path)
    with zipfile.ZipFile(path) as archive:
        raw = archive.read("SMSSpamCollection")
    if hashlib.sha256(raw).hexdigest() != MANIFEST["sms_sha256"]:
        raise ValueError("SMS dataset checksum mismatch")
    data = pd.read_csv(
        io.BytesIO(raw), sep="\t", header=None, names=["label", "message"]
    )
    data["label"] = data.label.map({"ham": 0, "spam": 1})
    return data.dropna()


def split(data):
    return train_test_split(data, test_size=0.2, stratify=data.label, random_state=SEED)


def template(text):
    text = unicodedata.normalize("NFKC", text).casefold()
    text = re.sub(r"https?://\S+|www\.\S+|\S+@\S+", " ", text)
    text = re.sub(r"\d+", "0", text)
    return " ".join(re.findall(r"\w+", text))[:160]


def unique(frame):
    consistent = frame.groupby("key").label.transform("nunique") == 1
    return frame[consistent & frame.key.ne("")].drop_duplicates("key")


def partition(mail, sms):
    sms_train, sms_test = split(sms)
    sms_train = sms_train.assign(source="sms", lang="en")
    mail = mail.assign(key=mail.message.map(template))
    external = mail.source.isin(["enron", "archive_test", "alt_test"])
    pool = pd.concat(
        [mail[~external], sms_train.assign(key=sms_train.message.map(template))],
        ignore_index=True,
    )
    pool = unique(pool[~pool.key.isin(sms_test.message.map(template))])
    groups = []
    for (source, lang), group in pool.groupby(["source", "lang"]):
        cap = {"ru_aux": 12000, "archive_train": 2000 if lang == "en" else 5000}.get(
            source, len(group)
        )
        groups.append(group.sample(min(len(group), cap), random_state=SEED))
    pool = pd.concat(groups, ignore_index=True)
    tuning_pool = pool[pool.source.ne("sms")]
    strata = (
        tuning_pool.source
        + "-"
        + tuning_pool.lang
        + "-"
        + tuning_pool.label.astype(str)
    )
    train, val = train_test_split(
        tuning_pool, test_size=0.2, stratify=strata, random_state=SEED
    )
    train = pd.concat([train, pool[pool.source.eq("sms")]], ignore_index=True)
    held = unique(mail[external & ~mail.key.isin(pool.key)])
    excluded = set(pool.key) | set(held.key) | set(sms_test.message.map(template))
    return train, val, held[held.source == "enron"], excluded


def datasets(cache):
    mail = prepare(cache)
    train, val, test, excluded = partition(mail, sms_data(cache))
    path = fetch(cache, "train.jsonl")
    extra = pd.DataFrame(records(path), columns=["message", "label", "source"])
    extra["key"] = extra.message.map(template)
    extra = unique(extra[~extra.key.isin(excluded)])
    extra = extra.sample(min(len(extra), 9000), random_state=SEED)
    extra = extra[
        extra.message.map(
            lambda text: (
                getattr(LANG.detect_language_of(text[:1000]), "name", "") == "ENGLISH"
            )
        )
    ]
    extra = extra.assign(source="enron_train", lang="en")
    fit, validation = split(extra)
    train = pd.concat([train, fit], ignore_index=True)
    val = pd.concat([val, validation], ignore_index=True)
    if set(train.key) & set(val.key) or set(test.key) & (set(train.key) | set(val.key)):
        raise ValueError("Overlapping message templates")
    return train, val, test
