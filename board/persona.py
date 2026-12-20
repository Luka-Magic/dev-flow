"""子の性格(persona)とひとこと(say)。flow で検める決まりと、行に載せる形を出す(純粋関数)。

記録の形:
  {"kind": "persona", "tone": <口調>, "note": <性格の説明 | null>}
  {"kind": "say", "text": <ひとこと>, "stage": <書いたときの段階のキー | null>}
行には最後の(形の正しい)記録を {tone, note} / {text, stage} として載せる。無ければ null。
"""
from __future__ import annotations

import time
import unicodedata
from datetime import datetime, timezone

TONES: tuple[str, ...] = ("polite", "cheerful", "cool", "careful", "hot", "kansai", "logical", "mellow", "senior", "sleepy")
MAX_NOTE = 120  # 性格の説明(1〜2 文)
MAX_SAY = 60  # ひとこと(1〜2 文)
SCENES = ("absent", "stuck", "full", "grill", "waiting", "work")  # 一言を書いた場面(pixel-agents の字幕の場面)
MAX_SPEECH = 120  # 会話への短い返事(flow speech)。目安は 1〜2 文・60 字、受け取る側(pixel-agents)の上限が 120 字


def fold(text: str) -> str:
    """制御文字(改行・ESC など)を空白に替え、空白を 1 つにまとめる。"""
    shown = "".join(" " if unicodedata.category(ch) == "Cc" else ch for ch in text)
    return " ".join(shown.split())


def check_tone(tone: str) -> str:
    if tone not in TONES:
        raise ValueError(f"知らない口調: {tone!r}(使えるもの: {' / '.join(TONES)})")
    return tone


def check_note(note: str | None) -> str | None:
    """性格の説明。無い・空白だけなら None。長すぎれば ValueError。"""
    folded = fold(note or "")
    if len(folded) > MAX_NOTE:
        raise ValueError(f"性格の説明は {MAX_NOTE} 字まで({len(folded)} 字ある)")
    return folded or None


def check_say(text: str) -> str:
    folded = fold(text)
    if not folded:
        raise ValueError("ひとことが空")
    if len(folded) > MAX_SAY:
        raise ValueError(f"ひとことは {MAX_SAY} 字まで({len(folded)} 字ある)")
    return folded


def check_scene(scene: str) -> str:
    """字幕の場面か(6 つのどれか)。違えば断る。"""
    if scene not in SCENES:
        raise ValueError(f"場面は {' / '.join(SCENES)} のどれか({scene!r} は使えない)")
    return scene


def check_speech(text: str) -> str:
    folded = fold(text)
    if not folded:
        raise ValueError("返事が空")
    if len(folded) > MAX_SPEECH:
        raise ValueError(f"返事は {MAX_SPEECH} 字まで({len(folded)} 字ある。目安は 1〜2 文・60 字)")
    return folded


def shown(value: object, limit: int) -> str | None:
    """記録から読んだ文を、書くときと同じ形(fold)にして limit 字で切る。文字列でない・空なら None。"""
    if not isinstance(value, str):
        return None
    return fold(value)[:limit] or None


def persona_of(lines: list[dict]) -> dict | None:
    """最後の persona の記録 → {tone, note}。口調が 4 つのどれでもない記録は飛ばす。"""
    for line in reversed(lines):
        if line.get("kind") == "persona" and line.get("tone") in TONES:
            return {"tone": line["tone"], "note": shown(line.get("note"), MAX_NOTE)}
    return None


def written_at(line: dict) -> str | None:
    """記録の ts(ローカル時刻)を ISO 8601・UTC に。読めなければ None。"""
    try:
        epoch = time.mktime(time.strptime(str(line.get("ts")), "%Y-%m-%dT%H:%M:%S"))
    except (ValueError, OverflowError):
        return None
    return datetime.fromtimestamp(epoch, timezone.utc).isoformat()


def line_of(lines: list[dict]) -> dict | None:
    """最後の say の記録 → {text, stage} と、場面が 6 つのどれかなら scene も。中身の無い記録は飛ばす。段階が文字列でなければ None。"""
    for line in reversed(lines):
        text = shown(line.get("text"), MAX_SAY) if line.get("kind") == "say" else None
        if text:
            stage = line.get("stage")
            got = {"text": text, "stage": stage if isinstance(stage, str) else None}
            at = written_at(line)
            got = {**got, "at": at} if at else got
            return {**got, "scene": line["scene"]} if line.get("scene") in SCENES else got
    return None
