"""子のいまの調子(feeling)。flow status で検める決まりと、行に載せる形を出す(純粋関数)。

記録の形:
  {"kind": "status", "state": <ok | stuck>, "mood": <good | unsure | tired | null>, "note": <一言 | null>}
行には、新しい方から見て最初の(state が正しい)記録を {state, mood, note, ts} として載せる。無ければ null。
"""
from __future__ import annotations

from persona import fold, shown, written_at

STATES: tuple[str, ...] = ("ok", "stuck")
MOODS: tuple[str, ...] = ("good", "unsure", "tired")
MAX_NOTE = 60  # 一言(1〜2 文)


def check_state(state: str | None) -> str:
    if state not in STATES:
        raise ValueError(f"状態は {' / '.join(STATES)} のどれか({state!r} は使えない)")
    return state


def check_mood(mood: str | None) -> str | None:
    """気分。無ければ None。3 語以外は ValueError。"""
    if mood is not None and mood not in MOODS:
        raise ValueError(f"気分は {' / '.join(MOODS)} のどれか({mood!r} は使えない)")
    return mood


def check_note(note: str | None) -> str | None:
    """一言。まとめて(fold)返す。空なら None。長すぎれば ValueError。"""
    folded = fold(note or "")
    if len(folded) > MAX_NOTE:
        raise ValueError(f"一言は {MAX_NOTE} 字まで({len(folded)} 字ある)")
    return folded or None


def feeling_of(lines: list[dict]) -> dict | None:
    """新しい方から見て最初の、state が正しい status 記録 → {state, mood, note, ts}。無ければ None。"""
    for line in reversed(lines):
        if line.get("kind") == "status" and line.get("state") in STATES:
            mood = line.get("mood")
            return {"state": line["state"], "mood": mood if mood in MOODS else None,
                    "note": shown(line.get("note"), MAX_NOTE), "ts": written_at(line)}
    return None
