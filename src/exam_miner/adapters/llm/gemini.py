import time

from google import genai
from google.genai import types, errors
from pydantic import BaseModel

from exam_miner.core.config import SubjectConfig
from exam_miner.core.models import Classification, ExtractedProblemDraft, Problem

class _ExtractionResponse(BaseModel):
    problems: list[ExtractedProblemDraft]

class _ClassificationResponse(BaseModel):
    area_id: str
    subarea_id: str
    tags: list[str]
    confidence: float
    reasoning: str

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
        prompt = self._build_classify_prompt(problem, subject)

        response = self._generate_with_retry(
            self._classify_model,
            self._gemini_classify_rpm,
            prompt, 
            types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=_ClassificationResponse,
                temperature=0.0
            )
        )
        if not response.text:
            raise ValueError(f"Empty classification response for {problem.id}")
        
        json_response = _ClassificationResponse.model_validate_json(response.text)
        area_id=json_response.area_id.strip().lower()
        subarea_id=json_response.subarea_id.strip().lower()
        if (area_id, subarea_id) not in subject.valid_pairs():
            raise ValueError(f"Invalid classification pair: ({area_id}, {subarea_id})")
        
        return Classification(
            problem_id=problem.id,
            area_id=area_id,
            subarea_id=subarea_id,
            tags=json_response.tags,
            confidence=json_response.confidence,
            reasoning=json_response.reasoning
        )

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
    def _build_classify_prompt(cls, problem: Problem, subject: SubjectConfig) -> str:
        hierarchy = str(cls._format_hierarchy(subject))
        prompt = f"""
            You are classifying exam problem using hierarchy: {hierarchy} for the course "{subject.name}" (language: {subject.language})

            Rules:
            1. Choose only one primary pair (area_id, subarea_id) in the given hierarchy.
               IMPORTANT: Use ONLY exact area_id and subarea_id values listed above (never display names or invented IDs).
            2. Give honest confidence score in the range [0.0, 1.0], 
               give confidence score >= 0.9 when the problem explicitly names the required technique/topic,
               give confidence score < 0.7 when the problem text combines 2 subareas or it is not clear which subarea it is.
            3. Attach 0-3 short tags for a more precise classification of the problem.
            4. Write a short reasoning of your classification (1-2 sentences in {subject.language}).

            Problem text: {problem.text}
            Exam section: {problem.part}
        """.strip()
        return prompt