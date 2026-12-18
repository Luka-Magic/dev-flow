"""子の性格(persona)とひとこと(say)。flow で検める決まりと、行に載せる形を出す(純粋関数)。

記録の形:
  {"kind": "persona", "tone": <口調>, "note": <性格の説明 | null>}
  {"kind": "say", "text": <ひとこと>, "stage": <書いたときの段階のキー | null>}
行には最後の(形の正しい)記録を {tone, note} / {text, stage} として載せる。無ければ null。
"""
from __future__ import annotations

TONES: tuple[str, ...] = ("polite", "cheerful", "cool", "careful")
MAX_NOTE = 120  # 性格の説明(1〜2 文)
MAX_SAY = 60  # ひとこと(1〜2 文)


def fold(text: str) -> str:
    """空白・改行を 1 つの空白にまとめる。"""
    return " ".join(text.split())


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


def persona_of(lines: list[dict]) -> dict | None:
    """最後の persona の記録 → {tone, note}。口調が 4 つのどれでもない記録は飛ばす。"""
    for line in reversed(lines):
        if line.get("kind") == "persona" and line.get("tone") in TONES:
            note = line.get("note")
            return {"tone": line["tone"], "note": note if isinstance(note, str) and note.strip() else None}
    return None


def line_of(lines: list[dict]) -> dict | None:
    """最後の say の記録 → {text, stage}。中身の無い記録は飛ばす。段階が文字列でなければ None。"""
    for line in reversed(lines):
        text = line.get("text")
        if line.get("kind") == "say" and isinstance(text, str) and text.strip():
            stage = line.get("stage")
            return {"text": text, "stage": stage if isinstance(stage, str) else None}
    return None
