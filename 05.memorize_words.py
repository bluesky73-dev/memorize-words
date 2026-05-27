#!/usr/bin/env python3
"""Streamlit 영어 단어 암기 앱 (Leitner 시스템) - GUI 버전

동작: 사이드바에서 모드를 선택하여 단어를 추가/조회/복습(퀴즈)/삭제합니다.
데이터 파일: vocab.json (같은 폴더)
"""
from __future__ import annotations

import json
import random
from dataclasses import dataclass, asdict
from datetime import datetime, date, timedelta
from pathlib import Path
from typing import List, Optional

import streamlit as st

VOCAB_FILE = Path(__file__).parent / "vocab.json"
BOX_INTERVAL_DAYS = {1: 1, 2: 2, 3: 4, 4: 8, 5: 16}


def today_date() -> date:
    return date.today()


def now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


def date_to_iso(d: date) -> str:
    return d.isoformat()


def iso_to_date(s: Optional[str]) -> Optional[date]:
    if not s:
        return None
    try:
        return date.fromisoformat(s.split("T")[0])
    except Exception:
        return None


@dataclass
class VocabItem:
    id: int
    word: str
    meaning: str
    example: Optional[str]
    box: int
    created_at: str
    last_review: Optional[str]
    next_review: Optional[str]
    correct_streak: int
    wrong_streak: int

    @staticmethod
    def from_dict(d: dict) -> "VocabItem":
        return VocabItem(
            id=int(d["id"]),
            word=d.get("word", "").strip(),
            meaning=d.get("meaning", "").strip(),
            example=d.get("example"),
            box=int(d.get("box", 1)),
            created_at=d.get("created_at", now_iso()),
            last_review=d.get("last_review"),
            next_review=d.get("next_review"),
            correct_streak=int(d.get("correct_streak", 0)),
            wrong_streak=int(d.get("wrong_streak", 0)),
        )

    def to_dict(self) -> dict:
        return asdict(self)


def load_vocab() -> List[VocabItem]:
    if not VOCAB_FILE.exists():
        return []
    try:
        with VOCAB_FILE.open("r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        return []
    items = [VocabItem.from_dict(d) for d in data]
    return items


def save_vocab(items: List[VocabItem]) -> None:
    data = [it.to_dict() for it in items]
    with VOCAB_FILE.open("w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def next_review_for_box(box: int) -> str:
    days = BOX_INTERVAL_DAYS.get(max(1, min(5, box)), 1)
    nr = today_date() + timedelta(days=days)
    return date_to_iso(nr)


def get_next_id(items: List[VocabItem]) -> int:
    if not items:
        return 1
    return max(it.id for it in items) + 1


def is_correct_answer(given: str, meaning: str) -> bool:
    a = (given or "").strip().lower()
    b = (meaning or "").strip().lower()
    if not a or not b:
        return False
    if a == b:
        return True
    if a in b or b in a:
        return True
    import re

    an = re.sub(r"[^a-z0-9 ]+", "", a)
    bn = re.sub(r"[^a-z0-9 ]+", "", b)
    return an == bn or an in bn or bn in an


# --- Streamlit UI ---

def show_add(items: List[VocabItem]):
    st.header("단어 추가")
    with st.form("add_form"):
        word = st.text_input("Word")
        meaning = st.text_input("Meaning")
        example = st.text_area("Example (optional)")
        submit = st.form_submit_button("추가")
        if submit:
            if not word.strip():
                st.warning("단어는 비어 있을 수 없습니다.")
            elif not meaning.strip():
                st.warning("뜻은 비어 있을 수 없습니다.")
            else:
                new = VocabItem(
                    id=get_next_id(items),
                    word=word.strip(),
                    meaning=meaning.strip(),
                    example=example.strip() or None,
                    box=1,
                    created_at=now_iso(),
                    last_review=None,
                    next_review=date_to_iso(today_date()),
                    correct_streak=0,
                    wrong_streak=0,
                )
                items.append(new)
                save_vocab(items)
                st.success(f"추가됨: id={new.id} word={new.word}")


def format_table_rows(items: List[VocabItem]):
    rows = []
    for it in items:
        rows.append({
            "id": it.id,
            "word": it.word,
            "meaning": it.meaning,
            "box": it.box,
            "next_review": it.next_review or "-",
        })
    return rows


def show_list(items: List[VocabItem], due_only: bool = False):
    if due_only:
        today = today_date()
        due = [it for it in items if (iso_to_date(it.next_review) is None) or (iso_to_date(it.next_review) <= today)]
        st.header("오늘 복습할 항목")
        if not due:
            st.info("⏰ 오늘 복습할 항목이 없습니다.")
            return
        st.table(format_table_rows(due))
    else:
        st.header("전체 단어 목록")
        rows = sorted(items, key=lambda x: (x.box, iso_to_date(x.next_review) or date.min, x.word.lower()))
        st.table(format_table_rows(rows))


def show_delete(items: List[VocabItem]):
    st.header("단어 삭제")
    if not items:
        st.info("단어장이 비어 있습니다.")
        return
    mapping = {f"{it.id}: {it.word}": it.id for it in items}
    choice = st.selectbox("삭제할 항목 선택", options=[""] + list(mapping.keys()))
    if choice:
        if st.button("삭제 확인"):
            target_id = mapping[choice]
            items = [x for x in items if x.id != target_id]
            save_vocab(items)
            st.success("삭제되었습니다.")
            st.experimental_rerun()


def prepare_quiz_pool(items: List[VocabItem]):
    today = today_date()
    due = [it for it in items if (iso_to_date(it.next_review) is None) or (iso_to_date(it.next_review) <= today)]
    others = [it for it in items if it not in due]
    random.shuffle(due)
    random.shuffle(others)
    return due + others


def show_quiz(items: List[VocabItem]):
    st.header("퀴즈")
    if not items:
        st.info("단어장이 비어 있습니다. 먼저 단어를 추가하세요.")
        return
    count = st.number_input("문제 수", min_value=1, max_value=100, value=10)

    if "quiz_pool" not in st.session_state or st.session_state.get("quiz_count") != count:
        st.session_state.quiz_pool = prepare_quiz_pool(items)
        st.session_state.quiz_index = 0
        st.session_state.quiz_count = count
        st.session_state.correct = 0
        st.session_state.asked = 0

    pool = st.session_state.quiz_pool
    idx = st.session_state.quiz_index
    if idx >= len(pool) or st.session_state.asked >= st.session_state.quiz_count:
        st.success(f"퀴즈 종료. 정답 {st.session_state.correct} / {st.session_state.asked}")
        if st.button("처음으로" ):
            st.session_state.pop("quiz_pool", None)
            st.session_state.pop("quiz_index", None)
            st.session_state.pop("quiz_count", None)
            st.session_state.pop("correct", None)
            st.session_state.pop("asked", None)
            st.experimental_rerun()
        return

    current = pool[idx]
    st.subheader(f"문제 {st.session_state.asked + 1}: {current.word}")
    ans = st.text_input("뜻을 입력하세요", key=f"ans-{idx}")
    if st.button("제출", key=f"submit-{idx}"):
        correct = is_correct_answer(ans, current.meaning)
        current.last_review = now_iso()
        if correct:
            old_box = current.box
            current.box = min(5, current.box + 1)
            current.correct_streak += 1
            current.wrong_streak = 0
            current.next_review = next_review_for_box(current.box)
            st.success(f"✅ 정답! box {old_box} → {current.box}. 다음 복습: {current.next_review}")
            st.session_state.correct += 1
        else:
            current.box = 1
            current.wrong_streak += 1
            current.correct_streak = 0
            current.next_review = next_review_for_box(1)
            st.error("❌ 오답.")
            st.write(f"정답: {current.meaning}")
            if current.example:
                st.write(f"예문: {current.example}")
            st.write(f"box 리셋 → 1. 다음 복습: {current.next_review}")
        st.session_state.asked += 1
        save_vocab(items)
        st.session_state.quiz_index += 1
        st.experimental_rerun()


def main():
    st.set_page_config(page_title="Memorize Words", layout="wide")
    st.title("영어 단어 암기 앱 (Leitner)")

    items = load_vocab()

    mode = st.sidebar.selectbox("모드", ["목록", "오늘 복습", "퀴즈", "단어 추가", "삭제"])

    if mode == "목록":
        show_list(items, due_only=False)
    elif mode == "오늘 복습":
        show_list(items, due_only=True)
    elif mode == "퀴즈":
        show_quiz(items)
    elif mode == "단어 추가":
        show_add(items)
    elif mode == "삭제":
        show_delete(items)


if __name__ == "__main__":
    main()
