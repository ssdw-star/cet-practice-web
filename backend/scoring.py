"""CET-4 / CET-6 objective grading and honest objective-only 710 reference scoring.

Strict scoring rules:
- Never fabricate baseline or extrapolated points for unevaluated writing/translation.
- Explicitly distinguish gradable_total, ungradable_total, answered_gradable_count,
  unanswered_gradable_count, and writing_translation_evaluated (always False in M1).
- If gradable_total == 0 or answered_gradable_count == 0, return estimated_710 = None.
"""

from __future__ import annotations

from typing import Optional
from backend.schemas import Paper, QuestionGradeResult, QuestionItem, SectionBreakdown


# Official CET 710-point objective section weights (497 total objective points):
# - Listening Comprehension: 35% = 248.5 (Q1-15: 7.1 each, Q16-25: 14.2 each)
# - Reading Comprehension:   35% = 248.5
#     - Banked Cloze (Q26-35):   5% = 35.5  (3.55 each)
#     - Long Matching (Q36-45): 10% = 71.0  (7.1 each)
#     - Careful Reading (Q46-55): 20% = 142.0 (14.2 each)
# - Writing (106.5) + Translation (106.5) = 213.0 (NOT evaluated in M1)

SECTION_MAX_SCORES = {
    "listening": 248.5,
    "reading_banked": 35.5,
    "reading_matching": 71.0,
    "reading_careful": 142.0,
}


def question_weight(q: QuestionItem) -> float:
    if q.section == "listening":
        return 14.2 if q.number >= 16 else 7.1
    if q.section == "reading_banked":
        return 3.55
    if q.section == "reading_matching":
        return 7.1
    if q.section == "reading_careful":
        return 14.2
    return 7.1


def normalize_answer(ans: Optional[str]) -> str:
    if not ans:
        return ""
    cleaned = ans.strip().upper()
    if cleaned and cleaned[0].isalpha():
        return cleaned[0]
    return cleaned


def grade_paper_attempt(
    paper: Paper,
    answers: dict[str, str],
    writing_text: str = "",
    translation_text: str = "",
    question_numbers: Optional[list[int]] = None,
) -> dict:
    del writing_text, translation_text  # Subjective writing/translation is not graded in M1

    all_questions = paper.all_objective_questions()
    if question_numbers is not None:
        target_set = set(question_numbers)
        questions = [q for q in all_questions if q.number in target_set]
    else:
        questions = all_questions

    results: list[QuestionGradeResult] = []
    section_stats: dict[str, dict] = {}

    correct_count = 0
    gradable_total = 0
    ungradable_total = 0
    answered_gradable_count = 0

    for q in questions:
        user_ans = normalize_answer(answers.get(str(q.number), ""))
        correct_ans = normalize_answer(q.answer)
        gradable = bool(correct_ans)
        is_correct = bool(gradable and user_ans == correct_ans)

        if gradable:
            gradable_total += 1
            if user_ans:
                answered_gradable_count += 1
            if is_correct:
                correct_count += 1
        else:
            ungradable_total += 1

        results.append(
            QuestionGradeResult(
                number=q.number,
                section=q.section,
                user_answer=user_ans,
                correct_answer=correct_ans,
                is_correct=is_correct,
                gradable=gradable,
                explanation=q.explanation,
                evidence_quote=q.evidence_quote,
                transcript_segment_id=q.transcript_segment_id,
            )
        )

        st = section_stats.setdefault(
            q.section,
            {"correct": 0, "total": 0, "weight_earned": 0.0, "weight_total": 0.0},
        )
        if gradable:
            w = question_weight(q)
            st["total"] += 1
            st["weight_total"] += w
            if is_correct:
                st["correct"] += 1
                st["weight_earned"] += w

    unanswered_gradable_count = max(0, gradable_total - answered_gradable_count)

    section_breakdown: dict[str, SectionBreakdown] = {}
    estimated_listening = 0.0
    estimated_reading = 0.0
    objective_raw_earned = 0.0
    objective_raw_max = 0.0

    for sec, st in section_stats.items():
        total = st["total"]
        correct = st["correct"]
        acc = round(correct / total, 4) if total > 0 else 0.0
        sec_max = SECTION_MAX_SCORES.get(sec, st["weight_total"]) if total > 0 else 0.0
        scaled = (
            round(sec_max * (st["weight_earned"] / st["weight_total"]), 1)
            if st["weight_total"] > 0
            else 0.0
        )
        section_breakdown[sec] = SectionBreakdown(
            correct=correct,
            total=total,
            accuracy=acc,
            raw_score=scaled,
            max_score=round(sec_max, 1),
        )
        objective_raw_earned += scaled
        objective_raw_max += sec_max
        if sec == "listening":
            estimated_listening = scaled
        else:
            estimated_reading += scaled

    # Honest scoring: never fabricate baseline/extrapolated subjective points
    writing_translation_evaluated = False
    estimated_subjective: Optional[float] = None

    if gradable_total == 0 or answered_gradable_count == 0:
        overall_accuracy: Optional[float] = None if gradable_total == 0 else 0.0
        estimated_710: Optional[int] = None
        score_note = "暂不估分（缺少可判标准答案或未作答有答案题）"
    else:
        overall_accuracy = round(correct_count / gradable_total, 4)
        # Pure objective reference score (strictly excluding unevaluated 213-point writing & translation)
        estimated_710 = max(0, min(497, int(round(objective_raw_earned))))
        score_note = "客观题参考估分（不含未评分写译）"

    return {
        "correct_count": correct_count,
        "total_count": gradable_total,
        "gradable_total": gradable_total,
        "ungradable_total": ungradable_total,
        "answered_gradable_count": answered_gradable_count,
        "unanswered_gradable_count": unanswered_gradable_count,
        "writing_translation_evaluated": writing_translation_evaluated,
        "accuracy": overall_accuracy,
        "objective_score": round(objective_raw_earned, 1),
        "objective_max_score": round(objective_raw_max, 1),
        "estimated_710": estimated_710,
        "estimated_listening": round(estimated_listening, 1),
        "estimated_reading": round(estimated_reading, 1),
        "estimated_subjective": estimated_subjective,
        "score_note": score_note,
        "section_breakdown": section_breakdown,
        "results": results,
    }
