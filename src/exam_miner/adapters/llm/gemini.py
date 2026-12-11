from google import genai
from google.genai import types
from pydantic import BaseModel

from exam_miner.core.config import SubjectConfig
from exam_miner.core.models import Classification, ExtractedProblemDraft, Problem

class _ExtractionResponse(BaseModel):
    problems: list[ExtractedProblemDraft]

class GeminiLLMProvider:
    def __init__(self, api_key: str, extract_model: str = "gemini-3.5-flash-lite", classify_model: str = "gemini-3.5-flash-lite") -> None:
        if not api_key:
            raise ValueError("GEMINI_API_KEY is not set")
        self._client = genai.Client(api_key=api_key)
        self._extract_model = extract_model
        self._classify_model = classify_model

    def extract_problems(self, page_images: list[bytes], subject: SubjectConfig) -> list[ExtractedProblemDraft]:
        contents = []
        for img in page_images:
            contents.append(types.Part.from_bytes(data=img, mime_type=self._detect_mime(img)))
        contents.append(self._build_extract_prompt(subject))

        response = self._client.models.generate_content(
            model=self._extract_model,
            contents=contents,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=_ExtractionResponse,
                temperature=0.0
            ),
        )
        if not response.text:
            return []
        return _ExtractionResponse.model_validate_json(response.text).problems

    def classify_problem(self, problem: Problem, subject: SubjectConfig) -> Classification: 
        raise NotImplementedError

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
               Wrap code snippets in fenced markdown code blocks (```) preserving indentation.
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