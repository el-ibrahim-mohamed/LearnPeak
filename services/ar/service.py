import base64
import mimetypes
import random
import re
import string
import time
import uuid
import html
from collections import OrderedDict

import requests
from firebase_admin.db import Reference
from google.genai import Client, types

from config import *
from .errors import *

# Language names used inside the Gemini prompt (keys match services/i18n.py)
PROMPT_LANGUAGES = {"ar": "Modern Standard Arabic", "en": "English"}
_ARABIC_CHAR_RE = re.compile(r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF]")
_LATIN_CHAR_RE = re.compile(r"[A-Za-z]")


class ARService:
    """AR generation and explanation."""

    _MAX_CACHE_SIZE = 200
    _translation_cache: OrderedDict[str, str] = OrderedDict()

    def __init__(
        self,
        sketchfab_api_key: str = "",
        github_username: str = "",
        github_access_token: str = "",
        repo: str = "",
        gemini_client: Client = None,
    ):
        self.sketchfab_api_key = sketchfab_api_key
        self.authorization_header = {"Authorization": f"Token {self.sketchfab_api_key}"}
        self.github_username = github_username
        self.github_access_token = github_access_token
        self.repo = repo
        self.gemini_client = gemini_client

    @staticmethod
    def _is_mostly_english(text: str) -> bool:
        letters = [ch for ch in text if ch.isalpha()]
        if not letters:
            return True
        ascii_letters = sum(1 for ch in letters if ch.isascii())
        return (ascii_letters / len(letters)) >= 0.8

    @staticmethod
    def detect_text_direction(text: str, fallback_lang: str = "en") -> str:
        """Return 'rtl' for Arabic-dominant text, otherwise 'ltr'."""
        cleaned = (text or "").strip()
        if not cleaned:
            return "rtl" if fallback_lang.startswith("ar") else "ltr"

        rtl_count = len(_ARABIC_CHAR_RE.findall(cleaned))
        ltr_count = len(_LATIN_CHAR_RE.findall(cleaned))
        if rtl_count == 0 and ltr_count == 0:
            return "rtl" if fallback_lang.startswith("ar") else "ltr"
        return "rtl" if rtl_count >= ltr_count else "ltr"

    def translate_to_english(self, text: str, contact_email: str = "") -> str:
        """Translate non-English search queries to English for Sketchfab via MyMemory."""
        cleaned = (text or "").strip()
        if not cleaned or self._is_mostly_english(cleaned):
            return cleaned

        query = cleaned.encode("utf-8")[:500].decode("utf-8", errors="ignore").strip()
        cache_key = query.lower()

        if cache_key in self._translation_cache:
            self._translation_cache.move_to_end(cache_key)
            return self._translation_cache[cache_key]

        params = {"q": query, "langpair": "ar|en"}
        if contact_email:
            params["de"] = contact_email

        try:
            resp = requests.get(
                "https://api.mymemory.translated.net/get",
                params=params,
                timeout=5,
            )
            resp.raise_for_status()
            payload = resp.json()

            if payload.get("responseStatus") == 200:
                translated = (
                    (payload.get("responseData") or {}).get("translatedText") or ""
                ).strip()
                if translated and "MYMEMORY WARNING" not in translated.upper():
                    self._translation_cache[cache_key] = translated
                    if len(self._translation_cache) > self._MAX_CACHE_SIZE:
                        self._translation_cache.popitem(last=False)
                    return translated
        except Exception:
            pass

        return cleaned

    def search_models(
        self, topic_name: str, quantity: int = 20, contact_email: str = ""
    ) -> list:
        sketchfab_search_endpoint = "https://api.sketchfab.com/v3/search"
        query = self.translate_to_english(topic_name, contact_email=contact_email)
        params = {
            "q": query,
            "type": "models",
            "downloadable": True,
            "count": quantity,
        }

        try:
            response = requests.get(
                sketchfab_search_endpoint,
                headers=self.authorization_header,
                params=params,
            )
            response.raise_for_status()
        except requests.exceptions.HTTPError as e:
            if e.response is not None and e.response.status_code == 401:
                raise SketchfabAuthError(
                    "Invalid Sketchfab API token. Check your credentials."
                ) from e
            raise SketchfabError("Failed to search models on Sketchfab.") from e
        except requests.RequestException as e:
            raise SketchfabError("Failed to search models on Sketchfab.") from e

        return response.json().get("results", [])

    def generate_ai_description(
        self, topic_name: str, model_data: dict, lang: str = "en"
    ) -> str:
        """
        Generates an educational description for a user-selected model.
        Matches the language of `topic_name` (the given model/topic name),
        falling back to `lang` if the topic has no clear script.
        """
        fallback_language = PROMPT_LANGUAGES.get(lang, PROMPT_LANGUAGES["en"])
        images = model_data.get("thumbnails", {}).get("images", [])
        thumbnail_url = (
            images[1]["url"]
            if len(images) > 1
            else (images[0]["url"] if images else "")
        )
        title = model_data.get("name", "")
        description = model_data.get("description", "")

        contents = []
        if thumbnail_url:
            try:
                response = requests.get(thumbnail_url)
                response.raise_for_status()
                image_bytes = response.content
                mime_type, _ = mimetypes.guess_type(thumbnail_url)
                if not mime_type:
                    mime_type = "image/jpeg"
                contents.append(
                    types.Part.from_bytes(data=image_bytes, mime_type=mime_type)
                )
            except requests.RequestException:
                pass

        prompt = f"""You are an AI assistant in an educational platform.
The topic/model name the student gave: "{topic_name}".
Sketchfab Model Title: {title}
Sketchfab Model Description: {description}

Analyze the provided image (3D model thumbnail) and write a clear, educational description.

Your description should:
1. Provide information about the topic with a few references to parts visible in the model.
2. Highlight important details visible in the 3D model.
3. Connect it directly to "{topic_name}".
4. Use simple, student-friendly language.
5. Be 3-7 lines long.
6. Write the ENTIRE description in the SAME language as the given topic/model name ("{topic_name}"), even if the Sketchfab title/description or UI language ({fallback_language}) is different. If "{topic_name}" has no letters, use {fallback_language}.

Examples of matching the given name's language:
- Given name: "القلب البشري" -> Output in Arabic: "يُظهر هذا النموذج ثلاثي الأبعاد القلب البشري بوضوح، مع إبراز الحجرات والأوعية الدموية المتصلة به..."
- Given name: "Human Heart" -> Output in English: "This 3D model illustrates the human heart, highlighting its chambers and major vessels connected to systemic circulation..."

Markdown formatting is supported.
"""
        contents.insert(0, prompt)

        for model in GEMINI_LITE_FIRST:
            try:
                response = self.gemini_client.models.generate_content(
                    model=model,
                    contents=contents,
                    config=types.GenerateContentConfig(
                        temperature=0.7,
                    ),
                )
                return response.text
            except Exception:
                continue

        raise GeminiError("Failed to generate AI description with Gemini.")

    def download_model(self, model_uid: str, type: str = "glb") -> bytes:
        sketchfab_download_endpoint = (
            f"https://api.sketchfab.com/v3/models/{model_uid}/download"
        )

        response = requests.get(
            sketchfab_download_endpoint, headers=self.authorization_header
        )

        try:
            response.raise_for_status()
        except requests.exceptions.HTTPError as e:
            raise SketchfabDownloadError("Couldn't get model from Sketchfab.") from e

        model_url = response.json().get(type, {}).get("url")

        if model_url:
            try:
                response = requests.get(model_url)
                response.raise_for_status()
                return response.content
            except requests.RequestException as e:
                raise SketchfabDownloadError("Couldn't download model from URL.") from e
        else:
            raise SketchfabDownloadError(f'No file found of type "{type}".')

    def host_model_on_github(self, topic_name: str, model_bytes: bytes) -> str:
        topic_name = topic_name.replace(" ", "")

        def generate_folder_id():
            characters = string.ascii_letters + string.digits
            return "".join(random.choice(characters) for _ in range(4))

        dest_path = f"{topic_name}_{generate_folder_id()}/{topic_name}.glb"

        content_b64 = base64.b64encode(model_bytes).decode("utf-8")

        url_endpoint = f"https://api.github.com/repos/{self.github_username}/{self.repo}/contents/{dest_path}"

        headers = {
            "Authorization": f"token {self.github_access_token}",
            "Accept": "application/vnd.github+json",
        }

        data = {"message": f"Add {topic_name}.glb via API", "content": content_b64}

        try:
            response = requests.put(url_endpoint, headers=headers, json=data)
            response.raise_for_status()
        except requests.RequestException as e:
            raise GitHubHostingError("Couldn't host the model on GitHub.") from e
        hosted_model_url = f"https://raw.githubusercontent.com/{self.github_username}/{self.repo}/main/{dest_path}"
        return hosted_model_url

    @staticmethod
    def sketchfab_embed_html(model_uid: str, title: str = "Sketchfab Model"):
        embed_url = f"https://sketchfab.com/models/{model_uid}/embed"
        return f"""
<div class="sketchfab-container">
    <iframe
        title="{title}"
        src="{embed_url}"
        frameborder="0"
        allowfullscreen
        mozallowfullscreen="true"
        webkitallowfullscreen="true">
    </iframe>
</div>

<style>
    .sketchfab-container {{
        position: relative;
        padding-bottom: 56.25%;
        height: 0;
        overflow: hidden;
        border: 2px solid #EDEADE;
        border-radius: 12px;
    }}

    .sketchfab-container iframe {{
        position: absolute;
        top: 0;
        left: 0;
        width: 100%;
        height: 100%;
        border: 0;
    }}
</style>
"""

    @staticmethod
    def model_viewer_html(
        hosted_model_url: str,
        ar_button_label: str = "👀 View in AR",
        alt_text: str = "3D Model",
    ) -> str:
        safe_src = html.escape(hosted_model_url or "", quote=True)
        safe_alt = html.escape(alt_text or "3D Model", quote=True)
        safe_label = html.escape(ar_button_label or "👀 View in AR", quote=False)
        direction = ARService.detect_text_direction(ar_button_label or alt_text)

        return f"""
<div class="model-viewer-container" dir="{direction}">
    <model-viewer
        src="{safe_src}"
        alt="{safe_alt}"
        ar
        ar-modes="webxr scene-viewer quick-look"
        camera-controls
        touch-action="pan-y"
        shadow-intensity="1">
        <button slot="ar-button" type="button" class="ar-button">
            {safe_label}
        </button>
    </model-viewer>
</div>

<script type="module" src="https://ajax.googleapis.com/ajax/libs/model-viewer/4.4.0/model-viewer.min.js"></script>

<style>
    /* Keeps slotted children hidden until model-viewer is defined */
    :not(:defined) > * {{
        display: none;
    }}

    .model-viewer-container {{
        position: relative;
        width: 100%;
        border: 2px solid #EDEADE;
        border-radius: 12px;
        overflow: hidden;
    }}

    .model-viewer-container model-viewer {{
        width: 100%;
        height: 420px;
        display: block;
        background-color: #eee;
    }}

    .model-viewer-container .ar-button {{
        position: absolute;
        bottom: 16px;
        right: 16px;
        padding: 10px 16px;
        border-radius: 18px;
        border: 1px solid #DADCE0;
        background-color: #fff;
        color: #111827;
        font-size: 14px;
        font-weight: 600;
        cursor: pointer;
    }}
</style>
"""

class ARHistory:

    def __init__(self, root_ref: Reference):
        self.root_ref = root_ref

    def save_ar_experience(
        self,
        user_uid: str,
        topic: str,
        sketchfab_embed_html: str,
        sketchfab_uid: str = "",
        thumbnail_url: str = "",
        ai_description: str = "",
        model_viewer_html: str = None,
    ) -> str:
        id = str(uuid.uuid4())
        ar_ref = self.root_ref.child(f"users/{user_uid}/history/ar")

        ar_saving_data = {
            "topic": topic,
            "id": id,
            "created_at": time.time(),
            "sketchfab_embed_html": sketchfab_embed_html,
            "sketchfab_uid": sketchfab_uid,
            "thumbnail_url": thumbnail_url,
            "ai_description": ai_description,
        }

        if model_viewer_html:
            ar_saving_data["model_viewer_html"] = model_viewer_html

        ar_ref.child(id).set(ar_saving_data)

        return id

    def update_ar_experience(self, user_uid: str, model_id: str, updates: dict):
        """Dynamically update an existing saved record in Firebase."""
        if not user_uid or not model_id or not updates:
            return
        ar_ref = self.root_ref.child(f"users/{user_uid}/history/ar/{model_id}")
        ar_ref.update(updates)

    def update_topic(self, user_uid: str, model_id: str, new_topic: str):
        """Rename a saved AR model's topic."""
        self.update_ar_experience(user_uid, model_id, {"topic": new_topic})

    def get_saved_ar_data(self, user_uid: str) -> list[dict]:
        ar_ref = self.root_ref.child(f"users/{user_uid}/history/ar")
        ar_data_dict: dict = ar_ref.get()

        ar_models = []
        if ar_data_dict:
            for ar_id, ar_model in ar_data_dict.items():
                ar_models.append({"id": ar_id, **ar_model})
            ar_models.sort(key=lambda x: x.get("created_at", 0), reverse=True)

        return ar_models

    def delete_ar_experience(self, user_uid: str, model_id: str):
        self.root_ref.child(f"users/{user_uid}/history/ar/{model_id}").delete()