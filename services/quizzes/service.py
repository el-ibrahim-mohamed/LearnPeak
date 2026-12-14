from google.genai import Client, types
import mimetypes
import json
from firebase_admin.db import Reference
from qdrant_client.models import FieldCondition, Filter, MatchAny
import time
import uuid
from config import *
from services.rag.helpers import pick_publisher

# Upper bounds for textbook text sent to the model (characters)
MAX_BOOK_SOURCE_CHARS = 250_000
MAX_QUESTION_PAGES_CHARS = 150_000

QUIZ_QUESTION_TYPES = ("mcq", "true_or_false", "fill_in_the_blank")


class QuizzesService:
    """Quiz generation and correction"""

    def __init__(self, gemini_client: Client, rag_service=None):
        self.client = gemini_client
        self.rag_service = rag_service

    # ------------------------------------------------------------------
    # Textbook retrieval (the student's preferred external book only)
    # ------------------------------------------------------------------

    def _book_filter(
        self,
        user: dict | None,
        grade: str,
        subject: str,
        units: list[int],
        lessons: list[int],
        page_type: str | None = None,
    ) -> Filter:
        """
        Filter for the student's external book: the preferred publisher (or the
        grade's default), the chosen units/lessons, and optionally one page type.
        """
        conditions = [
            FieldCondition(key="category", match=MatchAny(any=["external_book"])),
            FieldCondition(key="grade", match=MatchAny(any=[grade])),
            FieldCondition(key="subject", match=MatchAny(any=[subject])),
        ]

        publisher = pick_publisher(user, grade, subject) or (
            DEFAULT_PUBLISHERS.get(grade, {}).get(subject)
        )
        if publisher:
            conditions.append(
                FieldCondition(key="book_publisher", match=MatchAny(any=[publisher]))
            )

        if page_type:
            conditions.append(
                FieldCondition(key="page_type", match=MatchAny(any=[page_type]))
            )
        if units:
            conditions.append(
                FieldCondition(key="unit_num", match=MatchAny(any=list(units)))
            )
        if lessons:
            conditions.append(
                FieldCondition(key="lesson_num", match=MatchAny(any=list(lessons)))
            )

        return Filter(must=conditions)

    def _fetch_book_text(self, query_filter: Filter, max_chars: int) -> str:
        """Fetches every matching chunk and formats it page by page, capped by size."""
        chunks = self.rag_service.deduplicate_chunks(
            self.rag_service.scroll(query_filter)
        )
        if not chunks:
            return ""

        text = self.rag_service.format_search_results(chunks)
        if len(text) <= max_chars:
            return text

        # Cut at a page boundary so no page is sent half-way
        pages = text.split("\n\n" + "-" * 50 + "\n\n")
        kept, size = [], 0
        for page in pages:
            if kept and size + len(page) > max_chars:
                break
            kept.append(page)
            size += len(page)
        return ("\n\n" + "-" * 50 + "\n\n").join(kept)

    def get_book_sources(
        self,
        user: dict | None,
        grade: str,
        subject: str,
        units: list[int],
        lessons: list[int],
    ) -> str:
        """Textbook content for "Generate Quiz" mode ("" when nothing matches)."""
        return self._fetch_book_text(
            self._book_filter(user, grade, subject, units, lessons),
            MAX_BOOK_SOURCE_CHARS,
        )

    def get_question_pages(
        self,
        user: dict | None,
        grade: str,
        subject: str,
        units: list[int],
        lessons: list[int],
    ) -> str:
        """Only the questions pages of the external book, for "Extract Questions" mode."""
        return self._fetch_book_text(
            self._book_filter(
                user, grade, subject, units, lessons, page_type="questions"
            ),
            MAX_QUESTION_PAGES_CHARS,
        )

    # ------------------------------------------------------------------
    # Model call
    # ------------------------------------------------------------------

    def _generate_json(self, contents: list):
        """Runs the models in order until one answers; returns the parsed JSON."""
        for model in GEMINI_LITE_FIRST:
            try:
                response = self.client.models.generate_content(
                    model=model,
                    contents=contents,
                    config={"response_mime_type": "application/json"},
                )
                return json.loads(response.text)
            except Exception as e:
                print(e)
                continue

        raise RuntimeError("Failed to generate quiz with all available models.")

    def generate_quiz(
        self,
        title: str,
        number_of_questions: int,
        difficulty: str,
        book_text: str = "",
        text: str = "",
        audios: list[dict] = [],
        videos: list[dict] = [],
        youtube_videos_urls: list[str] = [],
        files: list[dict] = [],
        web_urls: list[str] = [],
        custom_instructions: str = "",
    ):
        """"""
        
        title = title.strip()
        book_text = book_text.strip()
        text = text.strip()
        custom_instructions = custom_instructions.strip()

        # --- 1. Build the main prompt ---
        prompt = f"""You are a quiz generator tool for students.

========================

Quiz Information:
Title: {title}
Number of Questions: {number_of_questions}
Difficulty: {difficulty}

========================

Question Types to Include:
1. Multiple Choice Questions (MCQ) - 4 choices each (majority)
2. True or False questions (some)
3. Fill in the Blank questions (a few)

========================

Source Rules:

You may receive two categories of sources:

1. BOOK SOURCE
This is content taken directly from the student's selected curriculum textbook.
Treat it as the primary curriculum source.

2. EXTERNAL SOURCES
These are additional materials provided by the user, such as text, audio,
video, YouTube videos, files, or websites.

Use the available sources to create accurate questions.
Do not invent facts that are not supported by the provided sources.

If both BOOK SOURCE and EXTERNAL SOURCES are available, use both.
Prioritize the BOOK SOURCE when the sources conflict because it represents
the student's curriculum textbook.

========================

Your Task:
Generate only the quiz questions with answers and provide your response like this sample JSON format:

{{
    "quiz_questions": {{
        "q1": {{
            "type": "mcq",
            "question": "What is the main function of mitochondria?",
            "choices": [
                "Energy production",
                "Protein synthesis",
                "DNA replication",
                "Waste removal"
            ],
            "correct_answer": "Energy production"
        }},
        "q2": {{
            "type": "true_or_false",
            "question": "Photosynthesis occurs in animal cells.",
            "correct_answer": "False"
        }},
        "q3": {{
            "type": "fill_in_the_blank",
            "question": "The process of cell division is called _____.",
            "correct_answer": "mitosis"
        }}
    }}
}}

Important:
- Generate exactly {number_of_questions} questions.
- MCQs must have exactly 4 choices.
- The correct answer must exactly match one of the choices for MCQs.
- True/False answers must be exactly "True" or "False".
- Fill-in-the-blank answers should be concise.
- Do not include quiz information in the JSON response.
- Do not include explanations outside the requested JSON structure.
"""

        if custom_instructions:
            prompt += f"""
            ========================

            Custom instructions from the user:
            {custom_instructions}
            """

        # --- 2. Add BOOK SOURCE ---
        if book_text:
            prompt += f"""
            ========================

            BOOK SOURCE:
            The following content was retrieved from the student's curriculum textbook.

            {book_text}
            """

        # --- 3. Add EXTERNAL SOURCES ---
        external_text_sources = []

        if text:
            external_text_sources.append(f"TEXT SOURCE:\n{text}")

        if youtube_videos_urls:
            youtube_text = "YOUTUBE VIDEO URLS:\n"
            youtube_text += "\n".join(youtube_videos_urls)
            external_text_sources.append(youtube_text)

        if web_urls:
            website_text = "WEBSITE URLS:\n"
            website_text += "\n".join(web_urls)
            external_text_sources.append(website_text)

        if external_text_sources:
            prompt += """
            ========================

            EXTERNAL SOURCES:

            """ + "\n\n".join(external_text_sources)

        # Build the final contents only AFTER the prompt is complete.
        contents = [prompt]

        # --- 4. Add binary external sources ---
        for audio in audios:
            mime_type, _ = mimetypes.guess_type(audio["name"])
            contents.append(
                types.Part.from_bytes(
                    data=audio["bytes"],
                    mime_type=mime_type,
                )
            )

        for video in videos:
            mime_type, _ = mimetypes.guess_type(video["name"])
            contents.append(
                types.Part.from_bytes(
                    data=video["bytes"],
                    mime_type=mime_type,
                )
            )

        for file in files:
            mime_type, _ = mimetypes.guess_type(file["name"])
            contents.append(
                types.Part.from_bytes(
                    data=file["bytes"],
                    mime_type=mime_type,
                )
            )

        # --- 5. Generate quiz ---
        return self._generate_json(contents)["quiz_questions"]

    def extract_questions(
        self,
        title: str,
        number_of_questions: int,
        difficulty: str,
        question_pages: str,
        custom_instructions: str = "",
    ) -> dict:
        """
        Selects real questions from the book's questions pages (no new questions
        are written). Returns fewer than requested when the pages hold fewer
        suitable questions; raises RuntimeError when none are usable.
        """
        title = title.strip()
        custom_instructions = custom_instructions.strip()

        prompt = f"""You are a question extraction tool for students.

========================

Quiz Information:
Title: {title}
Maximum Number of Questions: {number_of_questions}
Difficulty: {difficulty}

========================

Source:
The text below comes from the QUESTION PAGES (exercises, exams and revision)
of the student's curriculum textbook. Every page starts with a header line like
"=== ... | Unit 2 | Lesson 1 | Page 45 ===". The text was produced by OCR, so it
may contain small noise.

Your Task:
SELECT real questions that already exist in these pages. Do NOT write new
questions and do NOT rephrase them, except to clean OCR noise and to put them in
the supported formats below. Keep the original language of each question.

Selection rules:
- Cover DIFFERENT ideas: IF the user didn't instruct to focus on a specific idea,
  no two selected questions may test the same fact or skill. Spread the selection
  across pages, units and lessons whenever possible.
- Only select questions that fit one of these types:
  1. "mcq": use the book's own choices (2 to 4 choices).
  2. "true_or_false": answer must be exactly "True" or "False".
  3. "fill_in_the_blank": the question must contain a blank (_____) and the
     answer should be concise.
- Skip questions that depend on a picture, diagram, graph or table that is not
  in the text, essay or open-ended questions, matching, drawing, and questions
  that OCR damaged beyond understanding.
- Use the book's answer if it is shown. Otherwise solve the question yourself,
  and skip it if you are not sure of the answer.
- For a question with several parts, only take a part that makes sense alone,
  and include any context it needs.
- If the difficulty is not "Auto", prefer questions near that difficulty.
- Return {number_of_questions} questions. If the pages contain fewer
  suitable questions, return fewer. Never invent questions to reach the number.
- "source_page" is the page number from the page's header.

Respond only with JSON in this format:

{{
    "quiz_questions": {{
        "q1": {{
            "type": "mcq",
            "question": "...",
            "choices": ["...", "...", "...", "..."],
            "correct_answer": "...",
            "source_page": 45
        }},
        "q2": {{
            "type": "true_or_false",
            "question": "...",
            "correct_answer": "True",
            "source_page": 46
        }},
        "q3": {{
            "type": "fill_in_the_blank",
            "question": "... _____ ...",
            "correct_answer": "...",
            "source_page": 47
        }}
    }}
}}

For MCQs the correct answer must exactly match one of the choices.
"""

        if custom_instructions:
            prompt += f"""
========================

Custom instructions from the user:
{custom_instructions}
"""

        prompt += f"""
========================

QUESTION PAGES:

{question_pages}
"""

        result = self._generate_json([prompt])
        raw = result.get("quiz_questions", result) if isinstance(result, dict) else result

        questions = self._validate_questions(raw, number_of_questions)
        if not questions:
            raise RuntimeError("No usable questions were found in the questions pages.")

        return questions

    @staticmethod
    def _validate_questions(raw, limit: int) -> dict:
        """Keeps only well-formed questions and renumbers them q1, q2, ..."""
        items = raw.values() if isinstance(raw, dict) else (raw or [])
        valid = []

        for item in items:
            if not isinstance(item, dict):
                continue

            question_type = item.get("type")
            question = str(item.get("question") or "").strip()
            answer = str(item.get("correct_answer") or "").strip()

            if question_type not in QUIZ_QUESTION_TYPES or not question or not answer:
                continue

            clean = {"type": question_type, "question": question}

            if question_type == "mcq":
                choices = [
                    str(c).strip() for c in (item.get("choices") or []) if str(c).strip()
                ]
                # Snap the answer to the exact choice text (ignoring case/spacing)
                match = next(
                    (c for c in choices if c.casefold() == answer.casefold()), None
                )
                if len(choices) < 2 or match is None:
                    continue
                clean["choices"] = choices
                answer = match

            elif question_type == "true_or_false":
                answer = answer.capitalize()
                if answer not in ("True", "False"):
                    continue

            clean["correct_answer"] = answer

            page = item.get("source_page")
            if isinstance(page, (int, float)) or str(page).isdigit():
                clean["source_page"] = int(page)

            valid.append(clean)

        return {f"q{i + 1}": q for i, q in enumerate(valid[:limit])}

    @staticmethod
    def _normalize_tf_answer(answer: str | None) -> str | None:
        if answer is None:
            return None
        cleaned = str(answer).strip().casefold()
        if cleaned in {"true", "صح"}:
            return "True"
        if cleaned in {"false", "خطأ"}:
            return "False"
        return str(answer).strip()

    def grade_quiz(self, quiz_questions: dict, answers: list) -> dict:
        graded_questions = {}
        incorrect_questions = {}

        for q_id, answer in zip(quiz_questions, answers):
            question_obj = quiz_questions[q_id]
            expected = question_obj["correct_answer"]

            if question_obj.get("type") == "true_or_false":
                is_correct = self._normalize_tf_answer(answer) == self._normalize_tf_answer(expected)
            else:
                is_correct = (answer or "").strip() == str(expected).strip()

            if is_correct:
                graded_questions[q_id] = True
            else:
                incorrect_questions[q_id] = {
                    "question": question_obj["question"],
                    "user_answer": answer,
                    "correct_answer": expected,
                }

        # Instant return when every question was answered correctly
        if not incorrect_questions:
            return graded_questions

        prompt = f"""You are a quiz grading tool.
Here are the incorrect answers of the user in the form of a dict:
{json.dumps(incorrect_questions, ensure_ascii=False)}

Your Task:
Provide a review on each wrong answer in the same language as that question with:
1. explaining the correct answer
2. explaining why the user's answer is wrong not roughly (if there was an answer)
3. bolding the exact correct answer (markdown)
The review should be brief in 1-3 lines.

Your output should be in a JSON structure like this sample:
{{
    "q3": "Your review here",
    "q7": "Your review here"
}}
"""

        quiz_grading = None
        for model in GEMINI_LITE_FIRST:
            try:
                response = self.client.models.generate_content(
                    model=model,
                    contents=[prompt],
                    config={"response_mime_type": "application/json"},
                )
                quiz_grading = json.loads(response.text)
                break  # Stop as soon as a fast model succeeds
            except Exception as e:
                print(f"[grade_quiz] {model} error: {e}")
                continue

        if isinstance(quiz_grading, dict):
            for q_id, review in quiz_grading.items():
                if q_id in incorrect_questions:
                    graded_questions[q_id] = review

        return graded_questions


class QuizzesHistory:
    def __init__(self, root_ref: Reference):
        self.root_ref = root_ref

    def save_quiz(
        self,
        user_uid: str,
        quiz_info: dict,
        quiz_questions: dict,
    ) -> str:
        quiz_id = str(uuid.uuid4())

        quizzes_ref = self.root_ref.child(
            f"users/{user_uid}/history/quizzes"
        )

        quiz_saving_data = {
            "id": quiz_id,
            "created_at": time.time(),
            "quiz_info": quiz_info,
            "quiz_questions": quiz_questions,
        }

        quizzes_ref.child(quiz_id).set(quiz_saving_data)

        return quiz_id

    def save_quiz_grading(
        self,
        user_uid: str,
        quiz_id: str,
        grading_data: dict,
    ) -> str:
        grading_id = str(uuid.uuid4())

        gradings_ref = self.root_ref.child(
            f"users/{user_uid}/history/quizzes/{quiz_id}/submit_gradings"
        )

        grading_saving_data = {
            "id": grading_id,
            "grading_data": grading_data,
            "created_at": time.time(),
        }

        gradings_ref.child(grading_id).set(grading_saving_data)

        return grading_id

    def get_saved_quizzes(self, user_uid: str) -> list[dict]:
        quizzes_ref = self.root_ref.child(
            f"users/{user_uid}/history/quizzes"
        )

        quizzes_dict: dict = quizzes_ref.get()

        quizzes = []

        if quizzes_dict:
            for quiz_id, quiz in quizzes_dict.items():
                quizzes.append({
                    "id": quiz_id,
                    **quiz,
                })

            quizzes.sort(
                key=lambda x: x.get("created_at", 0),
                reverse=True,
            )

        return quizzes

    def rename_quiz(
        self,
        user_uid: str,
        quiz_id: str,
        new_title: str,
    ):
        self.root_ref.child(
            f"users/{user_uid}/history/quizzes/{quiz_id}/quiz_info"
        ).update({"title": new_title})

    def delete_quiz(
        self,
        user_uid: str,
        quiz_id: str,
    ):
        self.root_ref.child(
            f"users/{user_uid}/history/quizzes/{quiz_id}"
        ).delete()

