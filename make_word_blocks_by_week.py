import os
import pandas as pd

# ----------------- 경로 설정 -----------------
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# 우선순위: with_format → v3
XLSX_CANDIDATES = [
    os.path.join(BASE_DIR, "단어_예문_정리_v3_with_format.xlsx"),
    os.path.join(BASE_DIR, "단어_예문_정리_v3.xlsx"),
]

OUTPUT_TXT = os.path.join(BASE_DIR, "단어_예문_정리_by_week_and_word.txt")


def load_merged_dataframe():
    """
    여러 시트(Week별)가 있으면 전부 합쳐서 df로 만들고
    원래 입력된 순서 그대로 유지한다.
    """
    xlsx_path = None
    for cand in XLSX_CANDIDATES:
        if os.path.exists(cand):
            xlsx_path = cand
            break

    if xlsx_path is None:
        raise FileNotFoundError(
            "단어_예문_정리_v3_with_format.xlsx 또는 단어_예문_정리_v3.xlsx 를 찾을 수 없습니다."
        )

    print(f"📂 엑셀 로드: {xlsx_path}")
    sheets = pd.read_excel(xlsx_path, sheet_name=None)

    frames = []

    # 시트 순서 그대로 사용
    for sheet_name in sheets.keys():
        df = sheets[sheet_name]
        cols = df.columns

        col_week = next((c for c in cols if c.lower().startswith("week")), None)
        col_word = next((c for c in cols if "단어" in c), None)
        col_sent = next((c for c in cols if "문장" in c), None)
        col_ko   = next((c for c in cols if "해석" in c), None)
        col_src  = next((c for c in cols if "출처" in c), None)

        if not all([col_word, col_sent, col_ko, col_src]):
            print(f"⚠️ 시트 '{sheet_name}' 에서 '단어/문장/해석/출처' 컬럼을 찾지 못해 건너뜀.")
            continue

        df_sub = df[[col_word, col_sent, col_ko, col_src]].copy()
        df_sub.columns = ["단어", "문장", "해석", "출처"]

        # Week 값은 시트명 활용
        df_sub["Week"] = sheet_name.strip()

        frames.append(df_sub)

    merged = pd.concat(frames, ignore_index=True)

    # 기본 정리
    for col in ["단어", "문장", "해석", "출처", "Week"]:
        merged[col] = merged[col].astype(str).str.strip()

    return merged


def main():
    df = load_merged_dataframe()

    # valid rows only
    df = df[(df["문장"].str.lower() != "none") & (df["해석"].str.lower() != "none")]

    # Week 순서 유지 → unique() 그대로
    weeks = df["Week"].unique()

    lines = []

    for week in weeks:
        sub_week = df[df["Week"] == week]

        lines.append(f"===== {week} =====")
        lines.append("")

        # **단어 순서 유지**  
        words_in_order = sub_week["단어"].tolist()

        # 단어별 첫 등장 위치를 기준으로 순서 유지
        seen = set()
        ordered_unique_words = []
        for w in words_in_order:
            if w not in seen:
                seen.add(w)
                ordered_unique_words.append(w)

        for word in ordered_unique_words:
            sub_word = sub_week[sub_week["단어"] == word]

            lines.append(word)

            for _, row in sub_word.iterrows():
                src = row["출처"]
                sent = row["문장"]
                ko = row["해석"]

                lines.append(f"ex) {src} {sent}")
                lines.append(f"-> {ko}")
                lines.append("")

            lines.append("")

        lines.append("")

    with open(OUTPUT_TXT, "w", encoding="utf-8-sig", newline="\n") as f:
        f.write("\n".join(lines))

    print(f"✨ Week + 단어 원래 순서 그대로 TXT 생성 완료!")
    print(f"📄 {OUTPUT_TXT}")


if __name__ == "__main__":
    main()
