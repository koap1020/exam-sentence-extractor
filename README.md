# Exam Sentence Extractor

A Python tool that automatically compiles example sentences from 10 years of past
English exams — turning a task that took three assistants ~216 hours into a ~5-minute run.

Built while working as an administrative assistant at an English academy, using AI as a build partner.

## Problem
For every word in the academy's vocabulary book, assistants had to manually search (Ctrl+F)
10 years of past-exam passages to find sentences containing that word, with the source.
By hand, this took three people ~3 days (~216 hours) of repetitive work.

## What it does
- Reads past-exam PDFs and extracts each question's passage (Q18–45).
- For each target word (organized by weekly vocab lists), finds up to 3 example sentences,
  prioritizing base/inflected forms over derived forms.
- Tags each sentence with its exact source (e.g., "2024 수능 23번").
- Auto-translates each sentence (EN→KO) and exports to CSV + a week-by-week Excel file.
- `make_word_blocks_by_week.py` reformats the result into a clean, one-click copy-paste text block.

## Result
- ~216 hours of manual work → under 5 minutes, with no errors.
- Freed the team for higher-value work (material review, planning).
- Added a "ready-to-paste" output format based on colleagues' feedback.

## Tech
Python · Pandas · Regular Expressions · PyPDF2 · openpyxl

## Usage
1. `pip install -r requirements.txt`
2. Put exam PDFs in a `기출자료_PDF/` folder and a `week_words.txt` word list (not included).
3. Run `python main_extractor.py`, then `python make_word_blocks_by_week.py`.

## Note
Exam PDFs, word lists, and generated outputs are intentionally excluded (copyright + input data).
Only the source code is shared here.
