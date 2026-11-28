import os
import re
import csv
import requests
from typing import List, Tuple, Dict
from PyPDF2 import PdfReader
import pandas as pd

# ----------------- 기본 경로 설정 -----------------
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PDF_DIR = os.path.join(BASE_DIR, "기출자료_PDF")

# 단어 목록: 파일 or 폴더 둘 다 지원
WORD_SOURCE = os.path.join(BASE_DIR, "week_words.txt")

OUTPUT_CSV = os.path.join(BASE_DIR, "단어_예문_정리_v3.csv")
OUTPUT_XLSX = os.path.join(BASE_DIR, "단어_예문_정리_v3.xlsx")

# 허용하는 굴절 접미사들 (의미 크게 안 바꾸는 형태)
INFLECTION_SUFFIXES = ("s", "es", "ed", "en", "ing", "er", "est")

# 문장 분리: . ? ! 뒤 공백 기준
SENT_SPLIT_REGEX = re.compile(r'(?<=[.?!])\s+')

# 문제 번호 형식: "18.", "19.", ... "45."
QUESTION_RE = re.compile(r'(?<!\d)(?P<num>\d{2})\.')


# ----------------- 번역 함수 -----------------
def translate_sentence(sentence: str) -> str:
    """Google Translate 비공식 API로 영어 → 한국어 번역."""
    sentence = sentence.strip()
    if not sentence or sentence.lower() == "none":
        return "none"

    try:
        url = "https://translate.googleapis.com/translate_a/single"
        params = {
            "client": "gtx",
            "sl": "en",
            "tl": "ko",
            "dt": "t",
            "q": sentence,
        }
        resp = requests.get(url, params=params, timeout=10)
        if resp.status_code != 200:
            return f"번역 오류 (Status: {resp.status_code})"

        data = resp.json()
        translated = data[0][0][0]

        translated = translated.strip()
        if translated.endswith(("?", "!")):
            translated = translated[:-1] + "."
        elif not translated.endswith("."):
            translated += "."

        return translated
    except requests.exceptions.Timeout:
        return "번역 오류 (Timeout)"
    except Exception:
        return "번역 오류"


# ----------------- 유틸 함수들 -----------------
def has_korean(text: str) -> bool:
    return bool(re.search(r"[가-힣]", text))


def split_into_sentences(text: str) -> List[str]:
    """본문을 문장 단위로 분리."""
    text = re.sub(r"\s+", " ", text).strip()
    if not text:
        return []
    sentences = SENT_SPLIT_REGEX.split(text)
    return [s.strip() for s in sentences if s.strip()]


def find_sentences(body_text: str, target_word: str):
    """
    한 지문(본문)에서 target_word가 들어간 문장을 1순위/2순위로 나눠 반환.

    - 먼저 본문에서 '처음 영어 알파벳(A~Z)이 나오는 지점' 이전은 버린다.
      → '18.다음 글의 목적으로 ...? Dear students, ...' 에서
         'Dear students, ...' 부분만 대상으로 삼기 위함.
    - 1순위: 원형 + 굴절 접미사(s, es, ed, en, ing, er, est)
    - 2순위: 파생 접미사까지 포함 (여전히 앞에 다른 글자가 붙으면 X)
      예) inflate → inflation, inflatable, inflated 등
    - 문장 안에 한글이 남아 있으면 그 문장은 버린다.
    - "(B)" 같은 라벨이 문장 안에 있으면
      '가장 마지막 라벨 뒤의 부분'만 사용한다.
      예) "문장1.(B) 문장2" → "문장2"
    - 같은 지문에서 연속으로 잡힌 문장 그룹에서는
      '가장 긴 문장 1개만' 남긴다.
    """

    # 0) 공백 정리
    text = re.sub(r"\s+", " ", body_text).strip()
    if not text:
        return [], []

    # 1) 처음 등장하는 영어 알파벳 위치 찾기
    m = re.search(r"[A-Za-z]", text)
    if not m:
        return [], []
    text = text[m.start():].strip()

    # 2) 문장 단위로 나누기
    sentences = [s.strip() for s in SENT_SPLIT_REGEX.split(text) if s.strip()]

    stem = re.escape(target_word.lower())

    # 1순위: 굴절 접미사 허용 (접두사 X)
    first_re = re.compile(
        rf"\b{stem}(?:s|es|ed|en|ing|er|est)?\b",
        re.IGNORECASE,
    )

    # 2순위: 파생 접미사까지 포함 (여전히 앞에 다른 글자가 붙으면 X)
    second_re = re.compile(
        rf"\b{stem}\w*\b",
        re.IGNORECASE,
    )

    first_hits = []
    second_hits = []

    for idx, raw in enumerate(sentences):
        # (A)(B)... 라벨이 문장 안에 있으면 가장 마지막 라벨 뒤만 사용
        parts = re.split(r"\([A-E]\)\s*", raw)
        sent = parts[-1].strip()
        if not sent:
            continue

        # 한글 섞이면 버림
        if has_korean(sent):
            continue

        if first_re.search(sent):
            first_hits.append((idx, sent))
        elif second_re.search(sent):
            second_hits.append((idx, sent))

    def merge_consecutive_hits(hit_list):
        """
        (인덱스, 문장) 리스트에서
        연속된 인덱스 그룹마다 '가장 긴 문장' 하나만 남긴다.
        """
        if not hit_list:
            return []

        merged = []
        current_group = [hit_list[0]]

        for prev, cur in zip(hit_list, hit_list[1:]):
            prev_idx, _ = prev
            cur_idx, _ = cur

            if cur_idx == prev_idx + 1:
                current_group.append(cur)
            else:
                longest = max(current_group, key=lambda x: len(x[1]))
                merged.append(longest[1])
                current_group = [cur]

        longest = max(current_group, key=lambda x: len(x[1]))
        merged.append(longest[1])

        return merged

    first_sentences = merge_consecutive_hits(first_hits)
    second_sentences = merge_consecutive_hits(second_hits)

    return first_sentences, second_sentences


# ----------------- PDF 처리 -----------------
def extract_text_from_pdf(path: str) -> str:
    """PyPDF2로 PDF에서 전체 텍스트 추출."""
    text = ""
    try:
        with open(path, "rb") as f:
            reader = PdfReader(f)
            for page in reader.pages:
                t = page.extract_text()
                if t:
                    text += t + "\n"
    except Exception as e:
        print(f"⚠️ PDF 오류: {os.path.basename(path)} ({e})")
    return text


def parse_source_from_filename(filename: str) -> str:
    """
    파일명에서 [년 + 월/수능] 정보 추출.
    예) 2025-3월 문제.pdf → '2025년 3월'
        2024-수능 문제.pdf → '2024년 수능'
    """
    name = os.path.splitext(filename)[0]

    m = re.search(r"(\d{4})-(\d{1,2})월", name)
    if m:
        year = int(m.group(1))
        month = int(m.group(2))
        return f"{year}년 {month}월"

    m2 = re.search(r"(\d{4})-수능", name)
    if m2:
        year = int(m2.group(1))
        return f"{year}년 수능"

    return name


def parse_pdf_text_to_sections(full_text: str, src_base: str) -> List[Dict]:
    """
    PDF 전체 텍스트에서 18~45번 각 문항의 '본문'만 추출.
    반환: [{ 'qnum': 18, 'body': "...", 'src_base': src_base }, ...]
    """
    sections = []

    text = re.sub(r"\s+", " ", full_text).strip()
    if not text:
        return sections

    # 18. 이 처음 등장하는 위치
    first_match = None
    for m in QUESTION_RE.finditer(text):
        num = int(m.group("num"))
        if num == 18:
            first_match = m
            break

    if not first_match:
        print(f"⚠️ 18번을 찾지 못했습니다: {src_base}")
        return sections

    text_from_18 = text[first_match.start():]

    matches = [m for m in QUESTION_RE.finditer(text_from_18)
               if 18 <= int(m.group("num")) <= 45]

    if not matches:
        print(f"⚠️ 18~45번 번호 패턴을 찾지 못했습니다: {src_base}")
        return sections

    for i, m in enumerate(matches):
        qnum = int(m.group("num"))
        start = m.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text_from_18)

        chunk = text_from_18[start:end].strip()
        if not chunk:
            continue

        # 선택지(①~⑤) 이후 제거
        chunk = re.split(r"[①②③④⑤]", chunk)[0].strip()
        if not chunk:
            continue

        sections.append(
            {
                "qnum": qnum,
                "body": chunk,
                "src_base": src_base,
            }
        )

    return sections


def get_sorted_pdf_files() -> List[str]:
    """파일명 기준 (연,월/수능) 최신순 정렬."""
    pdf_files = [f for f in os.listdir(PDF_DIR) if f.lower().endswith(".pdf")]

    def sort_key(filename: str):
        name = os.path.splitext(filename)[0]
        m = re.search(r"(\d{4})-(\d{1,2})월", name)
        if m:
            year = int(m.group(1))
            month = int(m.group(2))
            return (year, month, 1)  # 월 모의
        m2 = re.search(r"(\d{4})-수능", name)
        if m2:
            year = int(m2.group(1))
            return (year, 13, 2)  # 수능은 13월 취급
        return (0, 0, 0)

    return sorted(pdf_files, key=sort_key, reverse=True)


def build_pdf_sections() -> Tuple[List[str], Dict[str, List[Dict]]]:
    """모든 PDF를 읽어서 {파일명: [sections...]} 형태로 메모리에 캐싱."""
    pdf_files = get_sorted_pdf_files()
    sections_by_pdf: Dict[str, List[Dict]] = {}

    print("✨ PDF 읽는 중...")
    for pdf in pdf_files:
        path = os.path.join(PDF_DIR, pdf)
        src_base = parse_source_from_filename(pdf)
        text = extract_text_from_pdf(path)
        sections = parse_pdf_text_to_sections(text, src_base)
        sections_by_pdf[pdf] = sections
        print(f"  · {pdf} → 섹션 {len(sections)}개")

    return pdf_files, sections_by_pdf


# ----------------- 단어 목록 로드 -----------------
def load_word_list(path: str) -> Dict[str, List[str]]:
    """
    단어 목록 로드 (두 가지 방식 지원):

    1) path가 'week_words.txt'인 단일 파일일 때:
       - 파일 안에
         Week 1
         commit
         admit
         ...
         Week 2
         ...
       이런 형태라고 가정.

    2) path가 폴더일 때:
       - 그 폴더 안의 *.txt 파일들을 각각 하나의 Week로 보고,
         파일명(확장자 제외)을 Week 이름으로 사용.
    """
    word_map: Dict[str, List[str]] = {}

    if os.path.isfile(path):
        current_week = None
        with open(path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                if line.lower().startswith("week"):
                    current_week = line.strip()
                    word_map[current_week] = []
                elif current_week:
                    word_map[current_week].append(line.strip().lower())
        return word_map

    if os.path.isdir(path):
        folder = path
    else:
        folder = os.path.join(BASE_DIR, "week_words")
        if not os.path.isdir(folder):
            raise FileNotFoundError(
                f"단어 목록을 찾을 수 없습니다.\n"
                f" - 파일: {path}\n"
                f" - 폴더: {folder}\n"
                f"둘 중 하나가 존재해야 합니다."
            )

    for fname in sorted(os.listdir(folder)):
        if not fname.lower().endswith(".txt"):
            continue
        week_name = os.path.splitext(fname)[0]
        full_path = os.path.join(folder, fname)
        if not os.path.isfile(full_path):
            continue

        with open(full_path, "r", encoding="utf-8") as f:
            words = [ln.strip().lower() for ln in f if ln.strip()]
        word_map[week_name] = words

    return word_map


# ----------------- 기존 CSV 진행상황 로드 -----------------
def load_existing_progress(csv_path: str):
    """
    이미 존재하는 CSV에서 (Week, 단어) 세트를 읽어와서
    '이미 처리된 단어' 목록으로 사용.
    """
    completed = set()
    if not os.path.exists(csv_path):
        return completed

    try:
        with open(csv_path, "r", encoding="utf-8-sig", newline="") as f:
            reader = csv.reader(f)
            header = next(reader, None)
            for row in reader:
                if len(row) < 2:
                    continue
                week = row[0]
                word = row[1]
                completed.add((week, word))
    except Exception as e:
        print(f"⚠️ 기존 CSV 진행상황을 읽는 중 오류: {e}")

    return completed


# ----------------- 예문 찾기 -----------------
def get_examples_for_word(
    word: str,
    pdf_files: List[str],
    sections_by_pdf: Dict[str, List[Dict]],
) -> List[Tuple[str, str]]:
    """
    한 단어에 대해 최대 3개의 예문 (문장, 출처) 반환.
    - 최신 PDF → 오래된 PDF 순서
    - 1순위: 단어 원형+굴절형
    - 2순위: 파생 접미사 포함
    - Q27, Q28은 '마지막'에만 사용
    """
    first_priority: List[Tuple[str, str]] = []
    second_priority: List[Tuple[str, str]] = []

    for pass_idx in (1, 2):
        for pdf in pdf_files:
            sections = sections_by_pdf.get(pdf, [])
            for sec in sections:
                q = sec["qnum"]
                # 27, 28은 최후순위
                if pass_idx == 1 and q in (27, 28):
                    continue
                if pass_idx == 2 and q not in (27, 28):
                    continue

                body = sec["body"]
                p1, p2 = find_sentences(body, word)

                src_base = sec["src_base"]
                src_full = f"{src_base} {q}번"

                for sent in p1:
                    if len(first_priority) >= 3:
                        break
                    first_priority.append((sent, src_full))

                if len(first_priority) >= 3:
                    break

                for sent in p2:
                    if len(second_priority) + len(first_priority) >= 3:
                        break
                    second_priority.append((sent, src_full))

            if len(first_priority) >= 3:
                break

        if pass_idx == 1 and len(first_priority) >= 3:
            break

    combined = first_priority
    if len(combined) < 3:
        combined += second_priority[: 3 - len(combined)]

    return combined[:3]


# ----------------- 메인 실행 -----------------
def run():
    # 0) 기존 CSV 진행상황 로드
    print("📂 기존 CSV 진행상황 확인 중...")
    completed = load_existing_progress(OUTPUT_CSV)
    print(f"  · 이미 완료된 (Week, 단어) 개수: {len(completed)}")

    # 1) 단어 목록
    print("📚 단어 목록 로드 중...")
    word_map = load_word_list(WORD_SOURCE)
    weeks = list(word_map.keys())
    print(f"  · 총 {len(weeks)}개 Week")

    # 2) PDF 섹션 캐싱
    pdf_files, sections_by_pdf = build_pdf_sections()

    # 3) CSV 헤더: 파일 없을 때만 새로 생성
    if not os.path.exists(OUTPUT_CSV):
        with open(OUTPUT_CSV, "w", encoding="utf-8-sig", newline="") as f_csv:
            writer = csv.writer(f_csv)
            writer.writerow(["Week", "단어", "문장", "해석", "출처"])

    # 4) Week별 단어 처리
    for week in weeks:
        words = word_map[week]
        print(f"\n🧾 {week} 처리 중... (단어 {len(words)}개)")

        for idx, word in enumerate(words, start=1):
            if (week, word) in completed:
                print(f"  - {week} / {idx}/{len(words)} : {word}  (이미 처리됨 → 건너뜀)")
                continue

            print(f"  - {week} / {idx}/{len(words)} : {word}")

            examples = get_examples_for_word(word, pdf_files, sections_by_pdf)

            rows_for_this_word: List[List[str]] = []

            if not examples:
                rows_for_this_word.append([week, word, "none", "none", "none"])
            else:
                for sent, src in examples:
                    ko = translate_sentence(sent)
                    rows_for_this_word.append([week, word, sent, ko, f"[{src}]"])

            # CSV에 바로 append (중간 저장)
            with open(OUTPUT_CSV, "a", encoding="utf-8-sig", newline="") as f_csv:
                writer = csv.writer(f_csv)
                writer.writerows(rows_for_this_word)

    # 5) Excel 저장 (CSV 전체를 기반으로 Week별 시트 생성)
    print("\n💾 Excel 파일 저장 중...")
    df_all = pd.read_csv(OUTPUT_CSV, encoding="utf-8-sig")

    with pd.ExcelWriter(OUTPUT_XLSX, engine="openpyxl") as writer:
        for week, df_week in df_all.groupby("Week"):
            sheet_name = str(week).replace(" ", "_")
            df_week[["단어", "문장", "해석", "출처"]].to_excel(
                writer, sheet_name=sheet_name, index=False
            )

    print(f"\n✨ 모든 작업 완료!")
    print(f"   · CSV:  {OUTPUT_CSV}")
    print(f"   · XLSX: {OUTPUT_XLSX}")


if __name__ == "__main__":
    run()
