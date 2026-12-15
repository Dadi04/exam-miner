import time

from google import genai
from google.genai import types, errors
from pydantic import BaseModel

from exam_miner.core.config import SubjectConfig
from exam_miner.core.models import Classification, ExtractedProblemDraft, Problem

class _ExtractionResponse(BaseModel):
    problems: list[ExtractedProblemDraft]

class _BatchClassificationItem(BaseModel):
    problem_id: str
    area_id: str
    subarea_id: str
    tags: list[str]
    confidence: float
    reasoning: str

class _BatchClassificationResponse(BaseModel):
    classifications: list[_BatchClassificationItem]

class GeminiLLMProvider:
    def __init__(self, api_key: str, extract_model: str = "gemini-3.5-flash-lite", classify_model: str = "gemini-3.5-flash-lite", 
                 gemini_extract_rpm: int = 10, gemini_classify_rpm: int = 10) -> None:
        if not api_key:
            raise ValueError("GEMINI_API_KEY is not set")
        self._client = genai.Client(api_key=api_key)
        self._extract_model = extract_model
        self._classify_model = classify_model
        self._gemini_extract_rpm = gemini_extract_rpm
        self._gemini_classify_rpm = gemini_classify_rpm

        self._last_call: dict[str, float] = {}
        self._max_retries: int = 5

    def extract_problems(self, page_images: list[bytes], subject: SubjectConfig) -> list[ExtractedProblemDraft]:
        contents = []
        for img in page_images:
            contents.append(types.Part.from_bytes(data=img, mime_type=self._detect_mime(img)))
        contents.append(self._build_extract_prompt(subject))

        response = self._generate_with_retry(
            self._extract_model,
            self._gemini_extract_rpm,
            contents, 
            types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=_ExtractionResponse,
                temperature=0.0
            )
        )
        if not response.text:
            return []
        return _ExtractionResponse.model_validate_json(response.text).problems

    def classify_problem(self, problem: Problem, subject: SubjectConfig) -> Classification: 
        results = self.classify_problems_batch([problem], subject)
        if not results:
            raise ValueError(f"No valid classification returned for {problem.id}")
        return results[0]

    def classify_problems_batch(self, problems: list[Problem], subject: SubjectConfig) -> list[Classification]:
        if not problems:
            return []
        prompt = self._build_classify_prompt(problems, subject)

        response = self._generate_with_retry(
            self._classify_model,
            self._gemini_classify_rpm,
            prompt, 
            types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=_BatchClassificationResponse,
                temperature=0.0
            )
        )
        if not response.text:
            raise ValueError(f"Empty classification response for this batch")

        valid_ids = {p.id for p in problems}
        seen_ids: set[str] = set()

        classifications: list[Classification] = []
        batch = _BatchClassificationResponse.model_validate_json(response.text).classifications
        for item in batch:
            problem_id = item.problem_id.strip()
            area_id=item.area_id.strip().lower()
            subarea_id=item.subarea_id.strip().lower()

            if problem_id not in valid_ids or problem_id in seen_ids:
                continue
            if (area_id, subarea_id) not in subject.valid_pairs():
                continue
            seen_ids.add(problem_id)
            
            classification = Classification(
                problem_id=item.problem_id,
                area_id=area_id,
                subarea_id=subarea_id,
                tags=item.tags,
                confidence=item.confidence,
                reasoning=item.reasoning
            )
            classifications.append(classification)
        return classifications

    def _wait_for_rate_limit(self, model: str, rpm: int) -> None:
        if rpm <= 0:
            return
        min_interval = 60.0 / rpm
        last = self._last_call.get(model)
        if last:
            elapsed = time.monotonic() - last
            if elapsed < min_interval:
                time.sleep(min_interval - elapsed)
        self._last_call[model] = time.monotonic()

    def _generate_with_retry(self, model: str, rpm: int, contents: object, config: types.GenerateContentConfig):
        for attempt in range(1, self._max_retries + 1):
            self._wait_for_rate_limit(model, rpm)
            try:
                return self._client.models.generate_content(model=model, contents=contents, config=config)
            except errors.APIError as e:
                if e.code not in {502, 503, 504} or attempt == self._max_retries:
                    raise
    
    @staticmethod
    def _format_hierarchy(subject: SubjectConfig) -> list[str]:
        hierarchy = []
        for area in subject.hierarchy:
            for subarea in area.subareas:
                hierarchy.append(f"Area {area.name} with id {area.id} and subarea {subarea.name} with id {subarea.id} and description: {subarea.description}")
        return hierarchy

    @staticmethod
    def _detect_mime(image_bytes: bytes) -> str:
        if image_bytes.startswith(b"\xff\xd8\xff"):
            return "image/jpeg"
        return "image/png"

    @staticmethod
    def _build_extract_prompt(subject: SubjectConfig) -> str:
        prompt = f"""
            You are extracting exam problems from scanned or digital exam pages for the course "{subject.name}" (language: {subject.language})

            Rules:
            1. Extract every distinct exam problem verbatim, preserving the original language, script (Cyrillic/Latin), mathematical notation and code formatting.
               Pay close attention to Serbian Cyrillic characters (љ, њ, ђ, ћ, џ, ж, ш, ч).
               Wrap inline code expressions in backticks with an optional language tag like `code`{{c}} (e.g. c, ada, go, pascal).
               Wrap multi-line code snippets in fenced markdown code blocks (```lang) preserving indentation.
               If two code snippets or processes are displayed side-by-side in two columns, 
               transcribe the ENTIRE left column first, then the ENTIRE right column. Never interleave lines across columns.
            2. Do NOT solve, summarize, translate or rephrase the problem.
            3. IMPORTANT: Some pages are printed 2-up (two identical copies of the same exam side by side for cutting). 
               If the same problems appear duplicated on the page, extract each problem ONLY ONCE.
            4. For each problem, extract:
                - number: the problem number (1, 2, 3, ...)
                - part: section label if present (e.g. "K", "I", "K1", "K2"), otherwise null
                - points: point value if present (e.g. 20 from "(20)"), otherwise null
                - text: full problem statement without the leading number/points/part label
               Keep sub-questions (a), b), c)...) together inside the same problem's text, do NOT split them into separate problems. 
               part is ONLY for exam-level section labels (like "K", "I", "K1", "K2"), NEVER sub-question letters ("a", "b").
            5. Ignore exam headers, dates, duration note and general instructions at the top or bottom of the page.
        """.strip()
        return prompt
    
    @classmethod
    def _build_classify_prompt(cls, problems: list[Problem], subject: SubjectConfig) -> str:
        hierarchy = "\n".join(cls._format_hierarchy(subject))

        problem_blocks: list[str] = []
        for p in problems:
            section = f" (Exam section: {p.part})" if p.part else ""
            problem_blocks.append(f"--- PROBLEM_ID: {p.id}{section} ---\n{p.text}")
        problems_text = "\n\n".join(problem_blocks)

        prompt = f"""
            You are classifying exam problems for the course "{subject.name}" (language: {subject.language}).

            Allowed hierarchy:
            {hierarchy}

            Rules:
            1. For EACH problem below, choose ONLY ONE primary pair (area_id, subarea_id) from the allowed hierarchy.
               IMPORTANT: Use ONLY exact area_id and subarea_id values listed above (never display names or invented IDs).
            2. Return EXACTLY one classification item for EVERY PROBLEM_ID listed below. Copy each problem_id identically without modifying it.
            3. Give an honest confidence score in the range [0.0, 1.0]:
               - >= 0.9 when the problem explicitly names the required technique/topic,
               - < 0.7 when the problem combines multiple subareas or is unclear.
            4. Attach 0-3 short tags for more precise categorization.
            4. Write a short reasoning (1-2 sentences in {subject.language}).

            Problems to classify:
            {problems_text}
        """.strip()
        return prompt