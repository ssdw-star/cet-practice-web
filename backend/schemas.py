"""Standardized Pydantic schemas for CET-4 / CET-6 papers, attempts, mistakes, and vocab."""

from __future__ import annotations

from typing import Literal, Optional
from pydantic import BaseModel, Field


LevelType = Literal["CET4", "CET6"]
CoverageType = Literal["full_paper", "listening_only", "partial"]
SourceType = Literal["local", "public_web", "fixture"]
SectionType = Literal[
    "listening",
    "reading_banked",
    "reading_matching",
    "reading_careful",
]
ReasonTagType = Literal["", "没听清", "生词", "定位偏", "干扰项"]


class SourceMeta(BaseModel):
    source_type: SourceType = "local"
    source_ref: str = ""
    usage_scope: str = "local_personal_only"


class WritingSection(BaseModel):
    directions: str = ""
    prompt: str = ""
    sample_essay: str = ""
    explanation: str = ""


class QuestionItem(BaseModel):
    number: int
    section: SectionType
    prompt: str = ""
    options: dict[str, str] = Field(default_factory=dict)
    answer: str = ""
    explanation: str = ""
    transcript_segment_id: Optional[str] = None
    evidence_quote: Optional[str] = None
    passage_id: Optional[str] = None


class TranscriptSegment(BaseModel):
    id: str
    label: str = ""
    speaker: str = ""
    text: str = ""
    translation: str = ""
    question_numbers: list[int] = Field(default_factory=list)
    start_sec: Optional[float] = None
    end_sec: Optional[float] = None
    evidence_quote: Optional[str] = None


class ListeningSection(BaseModel):
    directions: str = ""
    questions: list[QuestionItem] = Field(default_factory=list)
    transcript_segments: list[TranscriptSegment] = Field(default_factory=list)


class ReadingBankedSection(BaseModel):
    directions: str = ""
    passage: str = ""
    word_bank: dict[str, str] = Field(default_factory=dict)
    questions: list[QuestionItem] = Field(default_factory=list)


class MatchingParagraph(BaseModel):
    label: str
    text: str


class ReadingMatchingSection(BaseModel):
    directions: str = ""
    title: str = ""
    paragraphs: list[MatchingParagraph] = Field(default_factory=list)
    questions: list[QuestionItem] = Field(default_factory=list)


class CarefulPassage(BaseModel):
    id: str
    label: str
    text: str
    translation: str = ""


class ReadingCarefulSection(BaseModel):
    directions: str = ""
    passages: list[CarefulPassage] = Field(default_factory=list)
    questions: list[QuestionItem] = Field(default_factory=list)


class TranslationSection(BaseModel):
    directions: str = ""
    source_text: str = ""
    reference_translation: str = ""
    explanation: str = ""


class Paper(BaseModel):
    id: str
    level: LevelType
    year: int
    month: int
    set_no: int
    title: str
    coverage: CoverageType = "partial"
    has_audio: bool = False
    has_transcript: bool = False
    audio_filename: Optional[str] = None
    source_meta: SourceMeta = Field(default_factory=SourceMeta)
    writing: Optional[WritingSection] = None
    listening: Optional[ListeningSection] = None
    reading_banked: Optional[ReadingBankedSection] = None
    reading_matching: Optional[ReadingMatchingSection] = None
    reading_careful: Optional[ReadingCarefulSection] = None
    translation: Optional[TranslationSection] = None

    def all_objective_questions(self) -> list[QuestionItem]:
        items: list[QuestionItem] = []
        if self.listening:
            items.extend(self.listening.questions)
        if self.reading_banked:
            items.extend(self.reading_banked.questions)
        if self.reading_matching:
            items.extend(self.reading_matching.questions)
        if self.reading_careful:
            items.extend(self.reading_careful.questions)
        return sorted(items, key=lambda q: q.number)


class PaperSummary(BaseModel):
    id: str
    level: LevelType
    year: int
    month: int
    set_no: int
    title: str
    coverage: CoverageType
    has_audio: bool
    has_transcript: bool
    audio_filename: Optional[str] = None
    source_meta: SourceMeta
    objective_question_count: int = 0
    answer_count: int = 0
    section_counts: dict[str, int] = Field(default_factory=dict)
    attempts_count: int = 0
    best_accuracy: Optional[float] = None
    best_estimated_710: Optional[int] = None
    last_attempt_at: Optional[str] = None
    last_accuracy: Optional[float] = None


class AttemptCreateRequest(BaseModel):
    paper_id: str
    mode: Literal["practice", "exam", "mistakes_review"] = "practice"
    duration_sec: int = 0
    answers: dict[str, str] = Field(default_factory=dict)
    writing_text: str = ""
    translation_text: str = ""
    question_numbers: Optional[list[int]] = None


class QuestionGradeResult(BaseModel):
    number: int
    section: SectionType
    user_answer: str
    correct_answer: str
    is_correct: bool
    gradable: bool = True
    explanation: str = ""
    evidence_quote: Optional[str] = None
    transcript_segment_id: Optional[str] = None


class SectionBreakdown(BaseModel):
    correct: int
    total: int
    accuracy: float
    raw_score: float = 0.0
    max_score: float = 0.0


class AttemptRecord(BaseModel):
    id: int
    paper_id: str
    paper_title: str
    level: LevelType
    mode: str
    submitted_at: str
    duration_sec: int
    correct_count: int
    total_count: int
    gradable_total: int = 0
    ungradable_total: int = 0
    answered_gradable_count: int = 0
    unanswered_gradable_count: int = 0
    writing_translation_evaluated: bool = False
    accuracy: Optional[float] = None
    objective_score: float = 0.0
    objective_max_score: float = 0.0
    estimated_710: Optional[int] = None
    estimated_listening: float = 0.0
    estimated_reading: float = 0.0
    estimated_subjective: Optional[float] = None
    score_note: str = ""
    section_breakdown: dict[str, SectionBreakdown]
    answers: dict[str, str]
    results: list[QuestionGradeResult]
    writing_text: str = ""
    translation_text: str = ""


class MistakeRecord(BaseModel):
    id: int
    paper_id: str
    paper_title: str
    level: LevelType
    question_number: int
    section: SectionType
    prompt: str
    options: dict[str, str] = Field(default_factory=dict)
    user_answer: str
    correct_answer: str
    explanation: str
    evidence_quote: Optional[str] = None
    reason_tag: str = ""
    note: str = ""
    mastered: bool = False
    wrong_count: int = 1
    created_at: str
    updated_at: str


class MistakePatchRequest(BaseModel):
    reason_tag: Optional[ReasonTagType] = None
    note: Optional[str] = None
    mastered: Optional[bool] = None


class VocabCreateRequest(BaseModel):
    word: str
    context_sentence: str = ""
    paper_id: str = ""
    paper_title: str = ""
    question_number: Optional[int] = None
    meaning_note: str = ""


class VocabRecord(BaseModel):
    id: int
    word: str
    context_sentence: str
    paper_id: str
    paper_title: str
    question_number: Optional[int] = None
    meaning_note: str
    created_at: str


class UnlockRequest(BaseModel):
    token: Optional[str] = None
    pin: Optional[str] = None
