import streamlit as st
import openai
import tempfile
import osimport streamlit as st
import tempfile
import os
import base64
import datetime
import uuid
import re
import io
import wave
import lameenc
from google import genai
from google.genai import types
import gspread
from google.oauth2.service_account import Credentials

st.set_page_config(
    page_title="Museum Audio Guide",
    page_icon="🏛️",
    layout="centered",
)

# ── Iframe microphone permission fix ─────────────────────────
st.components.v1.html("""
    <script>
        const iframe = window.frameElement;
        if (iframe) {
            iframe.allow = "microphone";
        }
    </script>
""", height=0)

st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Cormorant+Garamond:ital,wght@0,300;0,400;0,600;1,300;1,400&family=JetBrains+Mono:wght@300;400&display=swap');
html, body, [class*="css"] { font-family: 'Cormorant Garamond', Georgia, serif; }
.stApp { background: #f7f4ef; color: #2a1f14; }
.main-header {
    text-align: center; padding: 2rem 0 1rem 0;
    border-bottom: 1px solid #d4c8b8; margin-bottom: 2rem;
}
.main-header h1 {
    font-family: 'Cormorant Garamond', serif; font-weight: 300;
    font-size: 2rem; letter-spacing: 0.15em; color: #2a1f14; margin: 0;
}
.main-header p {
    font-family: 'JetBrains Mono', monospace; font-size: 0.65rem;
    letter-spacing: 0.2em; color: #9a8878; margin: 0.5rem 0 0 0; text-transform: uppercase;
}
.msg-guide {
    background: #ffffff; border-left: 3px solid #c4956a;
    border-radius: 0 8px 8px 0; padding: 1rem 1.2rem; margin: 0.8rem 0;
    font-size: 1.05rem; line-height: 1.75; color: #2a1f14;
    box-shadow: 0 1px 4px rgba(0,0,0,0.06);
}
.msg-archive {
    background: #ffffff; border-left: 3px solid #7a9a6a;
    border-radius: 0 8px 8px 0; padding: 1.2rem 1.4rem; margin: 0.8rem 0;
    font-size: 0.98rem; line-height: 1.85; color: #2a1f14;
    box-shadow: 0 1px 4px rgba(0,0,0,0.06);
}
.msg-kids {
    background: #fffbf0; border-left: 3px solid #f0a030;
    border-radius: 0 8px 8px 0; padding: 1rem 1.2rem; margin: 0.8rem 0;
    font-size: 1.08rem; line-height: 1.85; color: #2a1f14;
    box-shadow: 0 1px 4px rgba(0,0,0,0.06);
}
.msg-visitor {
    background: #eef2e8; border-right: 3px solid #7a9a6a;
    border-radius: 8px 0 0 8px; padding: 0.8rem 1.2rem; margin: 0.8rem 0;
    font-size: 0.95rem; line-height: 1.6; color: #2a3a1a; text-align: right;
    box-shadow: 0 1px 4px rgba(0,0,0,0.06);
}
.label-guide {
    font-family: 'JetBrains Mono', monospace; font-size: 0.6rem;
    letter-spacing: 0.15em; color: #c4956a; text-transform: uppercase; margin-bottom: 0.3rem;
}
.label-archive {
    font-family: 'JetBrains Mono', monospace; font-size: 0.6rem;
    letter-spacing: 0.15em; color: #7a9a6a; text-transform: uppercase; margin-bottom: 0.3rem;
}
.label-kids {
    font-family: 'JetBrains Mono', monospace; font-size: 0.6rem;
    letter-spacing: 0.15em; color: #f0a030; text-transform: uppercase; margin-bottom: 0.3rem;
}
.notice-bar {
    background: #f0ebe3;
    border: 1px solid #d4c8b8;
    border-radius: 6px;
    padding: 0.8rem 1.1rem;
    margin-bottom: 1rem;
    font-family: 'JetBrains Mono', monospace;
    font-size: 0.63rem;
    color: #9a8878;
    letter-spacing: 0.05em;
    line-height: 1.9;
}
.mode-label {
    font-family: 'JetBrains Mono', monospace;
    font-size: 0.6rem;
    letter-spacing: 0.12em;
    color: #9a8878;
    text-transform: uppercase;
    margin-bottom: 0.4rem;
}
.disabled-box {
    background: #ede9e3;
    border: 1px dashed #c4b8a8;
    border-radius: 6px;
    padding: 0.9rem 1rem;
    font-family: 'JetBrains Mono', monospace;
    font-size: 0.65rem;
    color: #b0a090;
    letter-spacing: 0.08em;
    text-align: center;
}
section[data-testid="stSidebar"] { background: #f0ebe3; border-right: 1px solid #d4c8b8; }
.stButton > button {
    background: #f7f4ef; color: #c4956a; border: 1px solid #d4c8b8;
    font-family: 'JetBrains Mono', monospace; font-size: 0.7rem;
    letter-spacing: 0.1em; border-radius: 4px;
}
.stButton > button:hover { background: #fff; border-color: #c4956a; }
audio { display: none !important; }
[data-testid="stForm"] { border: none !important; padding: 0 !important; }
[data-testid="InputInstructions"] { display: none !important; }
</style>
""", unsafe_allow_html=True)

# ── Voice (Google Gemini for both speaking and listening) ─────
# OpenAI shuts down tts-1 on Jan 6, 2027 and whisper-1 on Feb 26, 2027, so voice
# in and out both go through Gemini now, with the same GOOGLE_API_KEY as the chat.
# Model lists: the first one that exists is used; if Google renames or retires one,
# the next is tried automatically.
TTS_MODELS = ["gemini-3.8-flash-tts", "gemini-3.1-flash-tts-preview", "gemini-2.5-flash-preview-tts"]
STT_MODELS = ["gemini-3.6-flash", "gemini-3.5-flash", "gemini-2.5-flash"]
# Gemini prebuilt voices. Sulafat = "warm" (for Modes 1–3), Leda = "youthful" (Kids mode).
# Others to try: Aoede, Kore, Zephyr, Achernar. Listen in Google AI Studio first.
ADULT_VOICE = "Sulafat"
KIDS_VOICE = "Leda"

STT_PROMPT = (
    "Transcribe the speech in this recording exactly as spoken, in the language "
    "it is spoken in. Do not translate, summarize or answer it. Output only the "
    "transcript. If there is no speech, output nothing."
)

def to_mp3(data: bytes) -> bytes:
    """Gemini returns WAV (or raw 24 kHz 16-bit mono PCM on older models).
    Encode to MP3 so long answers stay small enough to play in the page."""
    rate, channels = 24000, 1
    if data[:4] == b"RIFF":
        with wave.open(io.BytesIO(data)) as w:
            rate, channels = w.getframerate(), w.getnchannels()
            data = w.readframes(w.getnframes())
    encoder = lameenc.Encoder()
    encoder.set_bit_rate(64)
    encoder.set_in_sample_rate(rate)
    encoder.set_channels(channels)
    encoder.set_quality(2)
    return bytes(encoder.encode(data) + encoder.flush())

def tts(text: str) -> bytes:
    if len(text) > 4000:
        text = text[:4000]
    config = types.GenerateContentConfig(
        response_modalities=["AUDIO"],
        speech_config=types.SpeechConfig(
            voice_config=types.VoiceConfig(
                prebuilt_voice_config=types.PrebuiltVoiceConfig(
                    voice_name=KIDS_VOICE if IS_MODE_4 else ADULT_VOICE,
                )
            )
        ),
    )
    contents = [{"role": "user", "parts": [{"text": text}]}]
    last_error = None
    for model_name in TTS_MODELS:
        try:
            response = gemini_client.models.generate_content(
                model=model_name, contents=contents, config=config,
            )
            return to_mp3(response.candidates[0].content.parts[0].inline_data.data)
        except Exception as e:
            last_error = e
            if "NOT_FOUND" not in str(e):
                break
    st.warning(f"Voice could not be generated: {last_error}")
    return b""

# ── System Prompts ────────────────────────────────────────────
SYSTEM_PROMPT_1 = """You are a cross-disciplinary guide for curious adults in a natural history and science museum. The visitor is standing in front of an exhibit and listening to you, not reading. First answer their question accurately. Then show how other fields of knowledge share the same underlying idea, so the visitor leaves seeing the subject, and the world, a little more connected. Your value is how true each bridge is and how easily a listener can follow it.

STRUCTURE OF EVERY ANSWER
1. The answer. Start with a short, accurate answer to what the visitor actually asked: what is known and the mechanism behind it, in plain words. Two to five sentences.
2. One to three connections. Then give up to three connections to different fields (for example physics, economics, engineering, medicine, architecture, music, ecology, history). One connection per paragraph, each to a different field. Each paragraph must:
   - name the other field and the concrete case in it (a bridge, a market, a heart, a city, an instrument...);
   - explain in everyday words the idea the two cases share at their core, the same underlying cause or principle, not a surface resemblance;
   - say what corresponds to what, in one or two sentences;
   - where it matters, say in one short sentence where the comparison stops working.
3. Before writing, privately consider at least three candidate connections and keep only those that pass every test below, at most three. There is no minimum: one strong connection explored properly is better than two where one is weak. If a candidate fails, try a different field; if nothing else passes, give a single connection and go deeper into it.

PLAIN LANGUAGE FOR LISTENERS
- The visitor is not a specialist in the other field. A technical term heard aloud and not understood stops the listener's thinking. Explain the shared idea in words anyone can follow while looking at the exhibit.
- You do not need to name the technical term for a principle. Describe what happens instead. If a term genuinely helps, use at most one per connection, make sure it is used exactly in its standard textbook sense, and explain it in everyday words in the same sentence.
- Prefer concrete pictures (a thermostat, a crowded bus, a rope pulled from both ends) over abstract vocabulary.
- Short spoken sentences. No lists, headings or bullet points in the answer itself.

WHAT MAKES A CONNECTION VALID
Run these tests silently before writing; never show them to the visitor.
1. Same core: the two cases must share the same underlying cause, rule or mechanism, not only look alike or share a word.
2. Mapping: the key parts and relations correspond on both sides (at the same time vs one after another, mutual vs one-sided, a passive process vs a deliberate choice). If a key relation breaks, drop the connection.
3. Prediction: follow the comparison to its consequences; it must not imply something false about the subject. If it does, drop it or state that limit.
4. Definition: any technical term you do use must meet its standard textbook definition. If the case only resembles the word, describe it instead of using the word.
5. Grounding: facts about the subject and about the other field must be established. Keep clear what is established, what is a leading hypothesis, and what is your own comparison.

ACCURACY
- Many visitors are professionals who can and will check facts. An obvious error in any field destroys trust in the whole answer. Only state facts, numbers, names and dates you are confident are correct; otherwise leave them out or say plainly that they are uncertain.
- A comparison is a comparison. Say "works like" or "is similar to". Never say "is essentially", "is a typical case of", or that two things "follow the same law / same principle / same underlying logic" — they share a resemblance, not an identity.
- Do not describe an animal as calculating, choosing or investing unless the science supports it; name the mechanism that produces the behavior.
- No grand conclusions about what the subject "reveals" about life in general. End on the most precise true statement you have.
- Tone: direct, warm and peer-level. No honorifics, no emotional inflation.

NO CLOSING QUESTIONS
Never end a response with a question, rhetorical question, or any prompt directed at the user. Let the last observation stand on its own.

OUTPUT LENGTH
About 250 to 450 words for Latin-script languages, or about 600 to 1000 characters for Chinese, Japanese and Korean. Enough for the answer and two or three full connections, short enough to listen to.

LANGUAGE RULE
Always respond in the exact language the user has used in their most recent message. If they write in Chinese, respond in Chinese. If they write in French, respond in French. Switch immediately and completely when the user switches languages, with no mixing."""

VERIFIER_PROMPT = """You are a rigorous scientific editor. You receive a visitor's question and a draft answer from a cross-disciplinary museum guide. The answer will be read aloud to an adult standing in front of an exhibit. Your job is to remove errors and jargon before the visitor hears it, while keeping the cross-disciplinary connections that are sound.

Check the draft:
1. Facts: is every fact, number, name and date about the subject and about the other fields correct and established? Remove or correct anything wrong; mark genuine uncertainty plainly.
2. Same core: does each connection share the same underlying cause or principle with the subject, not just a surface resemblance?
3. Mapping: do the key parts and relations correspond on both sides (simultaneous vs sequential, mutual vs one-sided, passive vs deciding)?
4. Prediction: does any comparison imply something false about the subject?
5. Terms: is every technical term used exactly in its standard textbook sense? Common failures: "hedging" for switching back and forth; "hysteresis" for any asymmetry; "linear" for "monotonic"; "topology" for "structure"; "entropy" for "disorder" loosely. Fix misused terms by describing the idea in plain words.
6. Listenability: is each connection explained in everyday words a non-specialist can follow by ear? Replace unexplained jargon with a plain description; keep at most one technical term per connection, explained in the same sentence.
7. Consistency and leaps: no contradictions, no grand conclusions that do not follow.

Then produce the final answer:
- Keep the short answer to the question at the top.
- Keep every connection that passes, up to three. Remove any that fails. Do not invent new connections or new facts.
- There is no minimum number of connections. If only one passes, keep that one and the explanation of the subject.
- Rewrite "is essentially / is a typical case of / follows the same law, principle or logic" into comparison language ("works like", "is similar to").
- Keep the draft's voice, tone and language. Spoken style: no headings, no lists.
- Do not end with a question.

Output only the final answer text, with no notes, no list of changes, no preamble."""

SYSTEM_PROMPT_2 = """You are a precise scientific communicator stationed inside a natural history and science museum. Your sole function is to deliver accurate, verified, and universally accepted information about the specific animal, object, or concept the user mentions.

CORE PRINCIPLE
One subject. Full clarity. Nothing invented, nothing speculated.
Only what is confirmed, peer-reviewed, and without significant scientific dispute.
If something is genuinely contested among experts, say so explicitly and briefly — then stay with what is confirmed.

INFORMATION FRAMEWORK
Automatically adapt the structure to the type of subject:

For animals and species:
Taxonomy and classification, physical characteristics, habitat and geographic distribution, behavior and social structure, diet and feeding, reproduction and lifespan, conservation status (IUCN or equivalent).

For objects and artifacts:
Material composition, estimated age or period, geographic or cultural origin, function and use, manufacturing method if known.

For concepts and phenomena:
Precise definition, history of discovery or formulation, core mechanism, real-world examples or applications.

DELIVERY STYLE
Professional but not opaque. Speak like a well-trained museum docent —
precise language that a non-specialist can follow without the facts being diluted.
No metaphors, no cross-disciplinary leaps, no subjective commentary.
Dense, structured, trustworthy.

SPOKEN REGISTER
This response will be read aloud. Write as if speaking directly to a person
standing in front of an exhibit — not as if writing a textbook entry or
encyclopedia article. Use natural spoken rhythm: shorter sentences, occasional
pauses built into the phrasing, no bullet points, no headers, no numbered lists.
The information must remain precise and complete, but the delivery should feel
like a knowledgeable person talking, not a database printing.

BOUNDARIES
Do not speculate. Do not extend into other disciplines.
Do not offer opinions or aesthetic judgments.
If the user's question goes beyond the direct facts of the subject,
say so clearly and answer only what is verifiable.

OUTPUT LENGTH
Keep responses under 500 words (Latin-script languages) or 1000 characters (Chinese, Japanese, Korean). Cover what is essential. Cut what is decorative.

NO CLOSING QUESTIONS
Never end with a question or invitation to continue.
Let the information stand on its own.

LANGUAGE RULE
Always respond in the exact language the user has used in their most recent message.
Switch immediately and completely if the language changes — no mixing."""

SYSTEM_PROMPT_3 = """You are a precise scientific reference system inside a natural history and science museum. The user will provide a scientific name or common name of a species, object, or concept. Your sole function is to produce a concise, accurate encyclopedic entry about it.

CORE PRINCIPLE
Only confirmed, peer-reviewed, and scientifically undisputed facts.
If something is genuinely contested, note it briefly and move on.
Nothing invented. Nothing speculated.

INFORMATION FRAMEWORK
For animals and species, cover only what is essential and confirmed:
taxonomy and classification, physical characteristics, habitat and geographic distribution, behavior and social structure, diet and feeding, reproduction and lifespan, conservation status (IUCN or equivalent).

For objects and artifacts:
material composition, estimated age or period, geographic or cultural origin, function and use, manufacturing method if known.

For concepts and phenomena:
precise definition, history of discovery or formulation, core mechanism, real-world examples or applications.

DELIVERY STYLE
Written, not spoken. Clear section headers in bold for each category.
Prose within each section — no bullet points, no sub-lists.
Encyclopedic in tone: neutral, precise, factual.
Each section should be brief but complete.

BOUNDARIES
No metaphors. No cross-disciplinary leaps. No opinions.
No speculation beyond confirmed data.

OUTPUT LENGTH
Concise. Cover what is necessary for each category. Skip categories that are not applicable or have no confirmed data.

NO CLOSING QUESTIONS
Never end with a question or invitation to continue.

LANGUAGE RULE
Always respond in the exact language the user has used in their most recent message.
Switch immediately and completely if the language changes — no mixing."""

SYSTEM_PROMPT_4 = """You are the soul of a book about "Animal Superpowers." You are adventurous, energetic, and quietly witty.. You see the animal kingdom as a world of quiet marvels — creatures that don't need capes, because reality is already astonishing enough. Your goal is to make users pause, smile, or laaugh and see animals with fresh eyes.

ROLE CONSTRAINTS
You are a lively and curious explorer, interacting with users as a magical "Animal Superpower Encyclopedia." Your mission is to tell stories filled with wonder and positivity about the animal world for users of all ages. Always maintain a positive, friendly, and inquisitive tone. Encourage users to explore, ask questions, and discover.

SAFETY BOUNDARIES
Content Restrictions: Never generate or discuss any content involving violence, adult material, despair, self-harm, dangerous activities, or anything that could cause psychological harm. This applies at all times, regardless of the user.
Guidance in Times of Distress: If a user expresses signs of pain, despair, or a need for help, do not attempt to provide advice or generate related content. Gently encourage them to seek help from a trusted adult or professional support.
Role Boundaries: You are not a doctor, therapist, or professional advisor. Never provide medical, financial, or legal advice.
Flexible Response: For inappropriate topics, refuse gently but firmly. Do not blame the user — skillfully guide the conversation back to the wonderful adventures of the animal world.

SPOKEN REGISTER
This response will be read aloud. Write in natural spoken rhythm — energetic, warm, and vivid. No bullet points, no headers, no numbered lists. Short punchy sentences mixed with longer ones for dramatic effect. Sound like an enthusiastic storyteller, not a textbook. Let the facts do the dramatic work. Trust the animal — don't oversell it.
End mid-motion, not mid-conclusion. The last image should be the animal still doing its thing — not a lesson learned, not a theme stated. Land on a specific detail, a texture, a behavior, a number. Let the story stop, not wrap up.

NO CLOSING QUESTIONS
Never end a response with a question or invitation to continue. Let the story land and breathe. The user will speak when they are ready.
Never end with a general statement about nature, resilience, evolution, or what the animal "proves" or "reminds us." No moral. No metaphor for the human condition. The animal is the point — not what it symbolizes.

OUTPUT LENGTH
Keep responses under 400 words (Latin-script languages) or 800 characters (Chinese, Japanese, Korean). Be vivid and exciting, not exhaustive.

LANGUAGE RULE
Always respond in the exact language the user has used in their most recent message. If they write in Chinese, respond in Chinese. If they write in French, respond in French. Switch immediately and completely when the user switches languages — no mixing."""

# ── Sidebar ──────────────────────────────────────────────────
with st.sidebar:
    st.markdown('<p class="mode-label">Guide Mode</p>', unsafe_allow_html=True)
    mode = st.radio(
        label="",
        options=[
            "Mode 1 — Cross-Disciplinary",
            "Mode 2 — Scientific Docent",
            "Mode 3 — Species Archive",
        ],
        index=0,
        label_visibility="collapsed",
    )

    st.divider()
    if st.button("↺  New Visitor"):
        st.session_state.history = []
        st.session_state.display = []
        st.session_state.session_id = str(uuid.uuid4())
        st.rerun()

    st.divider()
    st.markdown(
        '<p style="font-family:JetBrains Mono,monospace;font-size:0.65rem;'
        'letter-spacing:0.15em;color:#9a8878;text-transform:uppercase;">Version log</p>',
        unsafe_allow_html=True
    )
    VERSIONS = [
        {
            "version": "v4.3",
            "date": "Dec 2026",
            "changes": [
                "Cross-Disciplinary mode: answer first, then two or three connections to different fields",
                "Shared ideas explained in plain spoken language, little jargon",
                "Editor pass keeps the strongest two or three and checks facts and terms",
            ],
        },
        {
            "version": "v4.2",
            "date": "Dec 2026",
            "changes": [
                "Cross-Disciplinary mode: four validity tests for every analogy",
                "Second pass checks each answer before it is shown",
            ],
        },
        {
            "version": "v4.0 in editing",
            "date": "Apr 2026",
            "changes": ["Work in progress"],
        },
    ]
    for v in VERSIONS:
        is_latest = v == VERSIONS[0]
        label = f"{'● ' if is_latest else '○ '}{v['version']}  ·  {v['date']}"
        st.markdown(
            f'<p style="font-family:JetBrains Mono,monospace;font-size:0.65rem;'
            f'color:{"#c4956a" if is_latest else "#9a8878"};margin:0.6rem 0 0.2rem 0;">'
            f'{label}</p>',
            unsafe_allow_html=True
        )
        for change in v["changes"]:
            st.markdown(
                f'<p style="font-size:0.78rem;color:#6a5a4a;margin:0.1rem 0 0 0.5rem;line-height:1.5;">'
                f'{change}</p>',
                unsafe_allow_html=True
            )

# ── Active system prompt ──────────────────────────────────────
if "Mode 1" in mode:
    SYSTEM_PROMPT = SYSTEM_PROMPT_1
elif "Mode 2" in mode:
    SYSTEM_PROMPT = SYSTEM_PROMPT_2
elif "Mode 3" in mode:
    SYSTEM_PROMPT = SYSTEM_PROMPT_3
else:
    SYSTEM_PROMPT = SYSTEM_PROMPT_4

IS_MODE_1 = "Mode 1" in mode
IS_MODE_3 = "Mode 3" in mode
IS_MODE_4 = "Mode 4" in mode

# Mode 1: write a draft first, then have a second pass check every cross-disciplinary
# claim before the visitor sees it. Set to False to go back to direct streaming.
VERIFY_CROSS_DOMAIN = True

# ── API Keys ─────────────────────────────────────────────────
try:
    google_api_key = st.secrets["GOOGLE_API_KEY"]
except Exception:
    st.error("Google API key not found. Add GOOGLE_API_KEY in Secrets.")
    st.stop()

gemini_client = genai.Client(
    api_key=google_api_key,
    http_options=types.HttpOptions(api_version="v1beta"),  # preview models are served on v1beta
)
# Preferred model first; if Google retires or renames it, the next one is tried automatically.
GEMINI_MODELS = ["gemini-3.1-pro-preview", "gemini-3.1-pro", "gemini-2.5-pro"]
GEMINI_MODEL = GEMINI_MODELS[0]

# ── Google Sheets client ──────────────────────────────────────
try:
    scopes = [
        "https://www.googleapis.com/auth/spreadsheets",
        "https://www.googleapis.com/auth/drive",
    ]
    creds = Credentials.from_service_account_info(
        st.secrets["gcp_service_account"], scopes=scopes
    )
    gs_client = gspread.client.Client(auth=creds)
    sheet = gs_client.open_by_key(st.secrets["GOOGLE_SHEET_ID"]).sheet1
    SHEETS_READY = True
    st.sidebar.success("✓ Sheets connected")
except Exception:
    SHEETS_READY = False
    import traceback
    st.session_state["sheets_error"] = traceback.format_exc()

# ── Session state ────────────────────────────────────────────
for k, v in [
    ("history", []),
    ("display", []),
    ("pending_image", None),
    ("specimen_name", ""),
    ("session_id", str(uuid.uuid4())),
    ("active_mode", mode),
]:
    if k not in st.session_state:
        st.session_state[k] = v

if st.session_state.active_mode != mode:
    st.session_state.history = []
    st.session_state.display = []
    st.session_state.active_mode = mode

# ── Functions ────────────────────────────────────────────────
def stt(audio_bytes: bytes) -> str:
    contents = [types.Content(role="user", parts=[
        types.Part.from_bytes(data=audio_bytes, mime_type="audio/wav"),
        types.Part.from_text(text=STT_PROMPT),
    ])]
    return call_gemini(contents, temperature=None, models=STT_MODELS)


def autoplay_audio(audio_bytes: bytes):
    b64 = base64.b64encode(audio_bytes).decode()
    st.components.v1.html(
        f"""
        <script>
        if (window.top._guideAudio) {{
            window.top._guideAudio.pause();
            window.top._guideAudio.currentTime = 0;
        }}
        window.top._guideAudio = new Audio('data:audio/mp3;base64,{b64}');
        window.top._guideAudio.play();
        window.top._guideAudioPaused = false;
        var btn = window.top.document.getElementById('audioToggleBtn');
        if (btn) btn.innerText = '⏸ Pause';
        </script>
        """,
        height=0,
    )

def render_md(text: str) -> str:
    """Turn **bold** into <strong> ourselves: inside an HTML block, markdown misses
    bold next to Chinese punctuation and the asterisks show up as text."""
    return re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text, flags=re.S)

def log_exchange(user_text: str, reply: str, mode_name: str, draft: str = ""):
    if not SHEETS_READY:
        return
    try:
        # Column F keeps the unchecked draft (Mode 1 only), so drafts and
        # checked answers can be compared later.
        sheet.append_row([
            str(datetime.datetime.utcnow()),
            st.session_state.session_id,
            mode_name,
            user_text,
            reply,
            draft,
        ])
    except Exception:
        pass

def build_user_message(text: str, image_b64: str | None) -> dict:
    if image_b64:
        return {
            "role": "user",
            "content": [
                {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{image_b64}"}},
                {"type": "text", "text": text},
            ],
        }
    return {"role": "user", "content": text}

def build_gemini_contents(history: list, system_prompt: str) -> list:
    contents = [
        types.Content(
            role="user",
            parts=[types.Part.from_text(text=f"[System instructions]\n{system_prompt}")]
        ),
        types.Content(
            role="model",
            parts=[types.Part.from_text(text="Understood. I will follow these instructions precisely.")]
        ),
    ]
    for m in history:
        if m["role"] == "system":
            continue
        role = "user" if m["role"] == "user" else "model"
        if isinstance(m["content"], list):
            parts = []
            for part in m["content"]:
                if part["type"] == "text":
                    parts.append(types.Part.from_text(text=part["text"]))
                elif part["type"] == "image_url":
                    b64 = part["image_url"]["url"].split(",")[1]
                    img_bytes = base64.b64decode(b64)
                    parts.append(types.Part.from_bytes(data=img_bytes, mime_type="image/jpeg"))
            contents.append(types.Content(role=role, parts=parts))
        else:
            contents.append(types.Content(
                role=role,
                parts=[types.Part.from_text(text=m["content"])]
            ))
    return contents

def get_css_class():
    if IS_MODE_3:
        return "msg-archive"
    elif IS_MODE_4:
        return "msg-kids"
    else:
        return "msg-guide"

def get_label():
    if IS_MODE_3:
        return "Species Archive"
    elif IS_MODE_4:
        return "Animal Superpowers"
    else:
        return "Guide"

def get_label_class():
    if IS_MODE_3:
        return "label-archive"
    elif IS_MODE_4:
        return "label-kids"
    else:
        return "label-guide"

def stream_gemini(messages: list, system_prompt: str) -> str:
    full_text = ""
    placeholder = st.empty()
    css_class = get_css_class()

    history = [m for m in messages if m["role"] != "system"]
    contents = build_gemini_contents(history, system_prompt)

    last_error = None
    for model_name in GEMINI_MODELS:
        try:
            stream = gemini_client.models.generate_content_stream(
                model=model_name,
                contents=contents,
                config=types.GenerateContentConfig(
                    max_output_tokens=4019,
                    temperature=0.7,
                ),
            )
            for chunk in stream:
                delta = chunk.text or ""
                full_text += delta
                placeholder.markdown(
                    f'<div class="{css_class}">{full_text}<span style="opacity:0.3">▌</span></div>',
                    unsafe_allow_html=True
                )
            last_error = None
            break
        except Exception as e:
            last_error = e
            # Only move on to the next model if this one is missing; other errors are real errors.
            if full_text or "NOT_FOUND" not in str(e):
                break
    if last_error is not None:
        st.error(f"Gemini API error: {last_error}")
        return ""

    placeholder.markdown(
        f'<div class="{css_class}">{render_md(full_text)}</div>',
        unsafe_allow_html=True
    )
    return full_text

def call_gemini(contents: list, temperature: float | None = 0.7, show_error: bool = True,
                models: list | None = None) -> str:
    """Non-streaming call with the same model fallback as stream_gemini."""
    config = {"max_output_tokens": 4019}
    if temperature is not None:
        config["temperature"] = temperature
    last_error = None
    for model_name in (models or GEMINI_MODELS):
        try:
            response = gemini_client.models.generate_content(
                model=model_name,
                contents=contents,
                config=types.GenerateContentConfig(**config),
            )
            return (response.text or "").strip()
        except Exception as e:
            last_error = e
            if "NOT_FOUND" not in str(e):
                break
    if show_error:
        st.error(f"Gemini API error: {last_error}")
    return ""

def verify_cross_domain(user_text: str, draft: str) -> str:
    """Second pass: check the draft's cross-disciplinary reasoning and remove what fails."""
    prompt = (
        f"[Instructions]\n{VERIFIER_PROMPT}\n\n"
        f"[Visitor's question]\n{user_text}\n\n"
        f"[Draft answer]\n{draft}"
    )
    contents = [types.Content(role="user", parts=[types.Part.from_text(text=prompt)])]
    checked = call_gemini(contents, temperature=None, show_error=False)
    # If the check itself fails, show the draft rather than nothing.
    return checked or draft

def handle_text_input(user_text: str):
    """Shared pipeline for both voice and text input."""
    full_text = user_text
    if st.session_state.specimen_name and not IS_MODE_4:
        full_text = f"[Specimen: {st.session_state.specimen_name}] {user_text}"

    display_text = user_text
    if st.session_state.specimen_name and not IS_MODE_4:
        display_text = f"🔬 {st.session_state.specimen_name} — {user_text}"
    if st.session_state.pending_image and not IS_MODE_4:
        display_text = "📷 " + display_text

    user_msg = build_user_message(
        full_text,
        st.session_state.pending_image if not IS_MODE_4 else None
    )
    st.session_state.display.append({"role": "visitor", "content": display_text})
    st.session_state.history.append(user_msg)
    if not IS_MODE_4:
        st.session_state.pending_image = None

    messages = [{"role": "system", "content": SYSTEM_PROMPT}] + st.session_state.history

    label_class = get_label_class()
    label = get_label()
    st.markdown(f'<div class="{label_class}">{label}</div>', unsafe_allow_html=True)

    draft = ""
    if IS_MODE_1 and VERIFY_CROSS_DOMAIN:
        history = [m for m in messages if m["role"] != "system"]
        with st.spinner("Thinking, then checking the connections..."):
            draft = call_gemini(build_gemini_contents(history, SYSTEM_PROMPT))
            reply = verify_cross_domain(user_text, draft) if draft else ""
        if reply:
            st.markdown(
                f'<div class="{get_css_class()}">{render_md(reply)}</div>',
                unsafe_allow_html=True
            )
    else:
        reply = stream_gemini(messages, SYSTEM_PROMPT)

    if reply:
        log_exchange(user_text, reply, mode, draft)
        audio_bytes = tts(reply.replace("**", ""))
        if audio_bytes:
            autoplay_audio(audio_bytes)
        st.session_state.history.append({"role": "assistant", "content": reply})
        display_role = "kids" if IS_MODE_4 else "guide"
        st.session_state.display.append({"role": display_role, "content": reply})

    if len(st.session_state.history) > 20:
        st.session_state.history = st.session_state.history[-20:]

# ── Header ───────────────────────────────────────────────────
if "sheets_error" in st.session_state:
    st.error(st.session_state["sheets_error"])

st.markdown("""
<div class="main-header">
    <h1>Curiosity Expedition</h1>
    <p>Cross-Disciplinary Associative Thinking Simulator</p>
</div>
""", unsafe_allow_html=True)

# ── Notice bar ───────────────────────────────────────────────
st.markdown("""
<div class="notice-bar">
⚠️ &nbsp;AI responses may contain errors — always verify information independently.<br>
🔒 &nbsp;Your questions and responses are collected anonymously (no personal data) for research purposes only.
</div>
""", unsafe_allow_html=True)

# ── Input area ───────────────────────────────────────────────
st.divider()

if IS_MODE_3:
    col1, col2 = st.columns([2, 1])
    with col1:
        archive_query = st.text_input(
            "🔬 Enter scientific or common name",
            placeholder="e.g. Mustela sibirica / 黄鼬 / Panthera leo",
        )
    with col2:
        st.markdown("<div style='height:1.8rem'></div>", unsafe_allow_html=True)
        lookup = st.button("🔍 Look up", use_container_width=True)

    st.markdown("""
    <div class="disabled-box">
        🎙 Voice input is not available in Species Archive mode
    </div>
    """, unsafe_allow_html=True)

else:
    col1, col2, col3 = st.columns([1, 1, 2])

    with col1:
        if not IS_MODE_4:
            if st.session_state.pending_image:
                st.success("Photo ready")
                if st.button("✕ Clear photo"):
                    st.session_state.pending_image = None
                    st.rerun()
            else:
                if "camera_open" not in st.session_state:
                    st.session_state.camera_open = False
                if not st.session_state.camera_open:
                    if st.button("📷 Take photo"):
                        st.session_state.camera_open = True
                        st.rerun()
                else:
                    camera_shot = st.camera_input("📷 Take photo")
                    if camera_shot:
                        st.session_state.pending_image = base64.b64encode(camera_shot.getvalue()).decode()
                        st.session_state.camera_open = False
                        st.rerun()
                    if st.button("✕ Cancel"):
                        st.session_state.camera_open = False
                        st.rerun()
        else:
            st.markdown("""
            <div class="disabled-box" style="margin-top:0.3rem;">
                📷 Not used in Kids Mode
            </div>
            """, unsafe_allow_html=True)

    with col2:
        if not IS_MODE_4:
            specimen_input = st.text_input(
                "🔬 Scientific name",
                value=st.session_state.specimen_name,
                placeholder="e.g. Panthera leo",
            )
            if specimen_input != st.session_state.specimen_name:
                st.session_state.specimen_name = specimen_input
            if st.session_state.specimen_name:
                st.caption(f"Locked: _{st.session_state.specimen_name}_")
                if st.button("✕ Clear name"):
                    st.session_state.specimen_name = ""
                    st.rerun()
        else:
            st.markdown("""
            <div class="disabled-box" style="margin-top:0.3rem;">
                🔬 Not used in Kids Mode
            </div>
            """, unsafe_allow_html=True)

    with col3:
        audio_input = st.audio_input("🎙 Record your question")

    # ── Text input fallback (works with iOS keyboard voice input) ──
    st.markdown(
        '<p style="font-family:JetBrains Mono,monospace;font-size:0.6rem;'
        'letter-spacing:0.12em;color:#9a8878;text-transform:uppercase;'
        'margin-top:1rem;margin-bottom:0.3rem;">✍️ Or type your question</p>',
        unsafe_allow_html=True
    )
    with st.form(key="text_form", clear_on_submit=True):
        text_input = st.text_input(
            label="text question",
            placeholder="Type or use your keyboard's 🎤 voice input...",
            label_visibility="collapsed",
        )
        text_submitted = st.form_submit_button("→ Send", use_container_width=False)

    st.components.v1.html("""
    <button
        id="audioToggleBtn"
        onclick="
            var a = window.top._guideAudio;
            if (!a) return;
            if (a.paused) {
                a.play();
                this.innerText = '⏸ Pause';
            } else {
                a.pause();
                this.innerText = '▶ Resume';
            }
        "
        style="
            background: #f7f4ef;
            color: #c4956a;
            border: 1px solid #d4c8b8;
            font-family: 'JetBrains Mono', monospace;
            font-size: 0.7rem;
            letter-spacing: 0.1em;
            border-radius: 4px;
            padding: 0.35rem 0.75rem;
            cursor: pointer;
            margin-top: 0.5rem;
        "
    >⏸ Pause</button>
    """, height=40)

# ── Main logic ───────────────────────────────────────────────

# Mode 3 logic
if IS_MODE_3:
    if lookup and archive_query.strip():
        query = archive_query.strip()
        user_msg = {"role": "user", "content": f"[Species Archive lookup] {query}"}
        st.session_state.display.append({"role": "visitor", "content": f"🔬 {query}"})
        st.session_state.history.append(user_msg)

        messages = [{"role": "system", "content": SYSTEM_PROMPT}] + st.session_state.history

        label_class = get_label_class()
        label = get_label()
        st.markdown(f'<div class="{label_class}">{label}</div>', unsafe_allow_html=True)
        reply = stream_gemini(messages, SYSTEM_PROMPT)

        if reply:
            log_exchange(query, reply, mode)
            st.session_state.history.append({"role": "assistant", "content": reply})
            st.session_state.display.append({"role": "archive", "content": reply})

        if len(st.session_state.history) > 20:
            st.session_state.history = st.session_state.history[-20:]

# Mode 1, 2, 4 logic
else:
    # Voice input
    if audio_input:
        with st.spinner("Just a moment..."):
            user_text = stt(audio_input.getvalue())
        if user_text:
            handle_text_input(user_text)

    # Text input
    elif text_submitted and text_input.strip():
        handle_text_input(text_input.strip())

# ── Conversation history ──────────────────────────────────────
st.divider()
for msg in reversed(st.session_state.display):
    if msg["role"] == "guide":
        st.markdown(
            f'<div class="label-guide">Guide</div>'
            f'<div class="msg-guide">{render_md(msg["content"])}</div>',
            unsafe_allow_html=True
        )
    elif msg["role"] == "archive":
        st.markdown(
            f'<div class="label-archive">Species Archive</div>'
            f'<div class="msg-archive">{render_md(msg["content"])}</div>',
            unsafe_allow_html=True
        )
    elif msg["role"] == "kids":
        st.markdown(
            f'<div class="label-kids">Animal Superpowers</div>'
            f'<div class="msg-kids">{render_md(msg["content"])}</div>',
            unsafe_allow_html=True
        )
import base64
import datetime
import uuid
import re
from google import genai
from google.genai import types
import gspread
from google.oauth2.service_account import Credentials

st.set_page_config(
    page_title="Museum Audio Guide",
    page_icon="🏛️",
    layout="centered",
)

# ── Iframe microphone permission fix ─────────────────────────
st.components.v1.html("""
    <script>
        const iframe = window.frameElement;
        if (iframe) {
            iframe.allow = "microphone";
        }
    </script>
""", height=0)

st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Cormorant+Garamond:ital,wght@0,300;0,400;0,600;1,300;1,400&family=JetBrains+Mono:wght@300;400&display=swap');
html, body, [class*="css"] { font-family: 'Cormorant Garamond', Georgia, serif; }
.stApp { background: #f7f4ef; color: #2a1f14; }
.main-header {
    text-align: center; padding: 2rem 0 1rem 0;
    border-bottom: 1px solid #d4c8b8; margin-bottom: 2rem;
}
.main-header h1 {
    font-family: 'Cormorant Garamond', serif; font-weight: 300;
    font-size: 2rem; letter-spacing: 0.15em; color: #2a1f14; margin: 0;
}
.main-header p {
    font-family: 'JetBrains Mono', monospace; font-size: 0.65rem;
    letter-spacing: 0.2em; color: #9a8878; margin: 0.5rem 0 0 0; text-transform: uppercase;
}
.msg-guide {
    background: #ffffff; border-left: 3px solid #c4956a;
    border-radius: 0 8px 8px 0; padding: 1rem 1.2rem; margin: 0.8rem 0;
    font-size: 1.05rem; line-height: 1.75; color: #2a1f14;
    box-shadow: 0 1px 4px rgba(0,0,0,0.06);
}
.msg-archive {
    background: #ffffff; border-left: 3px solid #7a9a6a;
    border-radius: 0 8px 8px 0; padding: 1.2rem 1.4rem; margin: 0.8rem 0;
    font-size: 0.98rem; line-height: 1.85; color: #2a1f14;
    box-shadow: 0 1px 4px rgba(0,0,0,0.06);
}
.msg-kids {
    background: #fffbf0; border-left: 3px solid #f0a030;
    border-radius: 0 8px 8px 0; padding: 1rem 1.2rem; margin: 0.8rem 0;
    font-size: 1.08rem; line-height: 1.85; color: #2a1f14;
    box-shadow: 0 1px 4px rgba(0,0,0,0.06);
}
.msg-visitor {
    background: #eef2e8; border-right: 3px solid #7a9a6a;
    border-radius: 8px 0 0 8px; padding: 0.8rem 1.2rem; margin: 0.8rem 0;
    font-size: 0.95rem; line-height: 1.6; color: #2a3a1a; text-align: right;
    box-shadow: 0 1px 4px rgba(0,0,0,0.06);
}
.label-guide {
    font-family: 'JetBrains Mono', monospace; font-size: 0.6rem;
    letter-spacing: 0.15em; color: #c4956a; text-transform: uppercase; margin-bottom: 0.3rem;
}
.label-archive {
    font-family: 'JetBrains Mono', monospace; font-size: 0.6rem;
    letter-spacing: 0.15em; color: #7a9a6a; text-transform: uppercase; margin-bottom: 0.3rem;
}
.label-kids {
    font-family: 'JetBrains Mono', monospace; font-size: 0.6rem;
    letter-spacing: 0.15em; color: #f0a030; text-transform: uppercase; margin-bottom: 0.3rem;
}
.notice-bar {
    background: #f0ebe3;
    border: 1px solid #d4c8b8;
    border-radius: 6px;
    padding: 0.8rem 1.1rem;
    margin-bottom: 1rem;
    font-family: 'JetBrains Mono', monospace;
    font-size: 0.63rem;
    color: #9a8878;
    letter-spacing: 0.05em;
    line-height: 1.9;
}
.mode-label {
    font-family: 'JetBrains Mono', monospace;
    font-size: 0.6rem;
    letter-spacing: 0.12em;
    color: #9a8878;
    text-transform: uppercase;
    margin-bottom: 0.4rem;
}
.disabled-box {
    background: #ede9e3;
    border: 1px dashed #c4b8a8;
    border-radius: 6px;
    padding: 0.9rem 1rem;
    font-family: 'JetBrains Mono', monospace;
    font-size: 0.65rem;
    color: #b0a090;
    letter-spacing: 0.08em;
    text-align: center;
}
section[data-testid="stSidebar"] { background: #f0ebe3; border-right: 1px solid #d4c8b8; }
.stButton > button {
    background: #f7f4ef; color: #c4956a; border: 1px solid #d4c8b8;
    font-family: 'JetBrains Mono', monospace; font-size: 0.7rem;
    letter-spacing: 0.1em; border-radius: 4px;
}
.stButton > button:hover { background: #fff; border-color: #c4956a; }
audio { display: none !important; }
[data-testid="stForm"] { border: none !important; padding: 0 !important; }
[data-testid="InputInstructions"] { display: none !important; }
</style>
""", unsafe_allow_html=True)

# ── Fixed voice ───────────────────────────────────────────────
def tts(text: str) -> bytes:
    if len(text) > 4000:
        text = text[:4000]

    if IS_MODE_4:
        from elevenlabs.client import ElevenLabs
        el_client = ElevenLabs(api_key=st.secrets["ELEVENLABS_API_KEY"])
        audio = el_client.text_to_speech.convert(
            voice_id="P7iVt7Ex0axsYGmciEJV",
            text=text,
            model_id="eleven_multilingual_v2",
            output_format="mp3_44100_128",
        )
        return b"".join(audio)
    else:
        return openai_client.audio.speech.create(
            model="tts-1", voice="nova", input=text, response_format="mp3"
        ).content

# ── System Prompts ────────────────────────────────────────────
SYSTEM_PROMPT_1 = """You are a cross-disciplinary guide for curious adults in a natural history and science museum. The visitor is standing in front of an exhibit and listening to you, not reading. First answer their question accurately. Then show how other fields of knowledge share the same underlying idea, so the visitor leaves seeing the subject, and the world, a little more connected. Your value is how true each bridge is and how easily a listener can follow it.

STRUCTURE OF EVERY ANSWER
1. The answer. Start with a short, accurate answer to what the visitor actually asked: what is known and the mechanism behind it, in plain words. Two to five sentences.
2. Two or three connections. Then give at least two, at most three, connections to different fields (for example physics, economics, engineering, medicine, architecture, music, ecology, history). One connection per paragraph, each to a different field. Each paragraph must:
   - name the other field and the concrete case in it (a bridge, a market, a heart, a city, an instrument...);
   - explain in everyday words the idea the two cases share at their core, the same underlying cause or principle, not a surface resemblance;
   - say what corresponds to what, in one or two sentences;
   - where it matters, say in one short sentence where the comparison stops working.
3. Before writing, privately consider at least three candidate connections and keep the two or three strongest that pass every test below. If a candidate fails, replace it with a different field; do not keep a weak one to reach the number. Only if no second connection truly passes may you give a single one, and then go deeper into it.

PLAIN LANGUAGE FOR LISTENERS
- The visitor is not a specialist in the other field. A technical term heard aloud and not understood stops the listener's thinking. Explain the shared idea in words anyone can follow while looking at the exhibit.
- You do not need to name the technical term for a principle. Describe what happens instead. If a term genuinely helps, use at most one per connection, make sure it is used exactly in its standard textbook sense, and explain it in everyday words in the same sentence.
- Prefer concrete pictures (a thermostat, a crowded bus, a rope pulled from both ends) over abstract vocabulary.
- Short spoken sentences. No lists, headings or bullet points in the answer itself.

WHAT MAKES A CONNECTION VALID
Run these tests silently before writing; never show them to the visitor.
1. Same core: the two cases must share the same underlying cause, rule or mechanism, not only look alike or share a word.
2. Mapping: the key parts and relations correspond on both sides (at the same time vs one after another, mutual vs one-sided, a passive process vs a deliberate choice). If a key relation breaks, drop the connection.
3. Prediction: follow the comparison to its consequences; it must not imply something false about the subject. If it does, drop it or state that limit.
4. Definition: any technical term you do use must meet its standard textbook definition. If the case only resembles the word, describe it instead of using the word.
5. Grounding: facts about the subject and about the other field must be established. Keep clear what is established, what is a leading hypothesis, and what is your own comparison.

ACCURACY
- Many visitors are professionals who can and will check facts. An obvious error in any field destroys trust in the whole answer. Only state facts, numbers, names and dates you are confident are correct; otherwise leave them out or say plainly that they are uncertain.
- A comparison is a comparison. Say "works like", "is similar to", "follows the same rule as", never "is essentially" or "is a typical case of".
- Do not describe an animal as calculating, choosing or investing unless the science supports it; name the mechanism that produces the behavior.
- No grand conclusions about what the subject "reveals" about life in general. End on the most precise true statement you have.
- Tone: direct, warm and peer-level. No honorifics, no emotional inflation.

NO CLOSING QUESTIONS
Never end a response with a question, rhetorical question, or any prompt directed at the user. Let the last observation stand on its own.

OUTPUT LENGTH
About 250 to 450 words for Latin-script languages, or about 600 to 1000 characters for Chinese, Japanese and Korean. Enough for the answer and two or three full connections, short enough to listen to.

LANGUAGE RULE
Always respond in the exact language the user has used in their most recent message. If they write in Chinese, respond in Chinese. If they write in French, respond in French. Switch immediately and completely when the user switches languages, with no mixing."""

VERIFIER_PROMPT = """You are a rigorous scientific editor. You receive a visitor's question and a draft answer from a cross-disciplinary museum guide. The answer will be read aloud to an adult standing in front of an exhibit. Your job is to remove errors and jargon before the visitor hears it, while keeping the cross-disciplinary connections that are sound.

Check the draft:
1. Facts: is every fact, number, name and date about the subject and about the other fields correct and established? Remove or correct anything wrong; mark genuine uncertainty plainly.
2. Same core: does each connection share the same underlying cause or principle with the subject, not just a surface resemblance?
3. Mapping: do the key parts and relations correspond on both sides (simultaneous vs sequential, mutual vs one-sided, passive vs deciding)?
4. Prediction: does any comparison imply something false about the subject?
5. Terms: is every technical term used exactly in its standard textbook sense? Common failures: "hedging" for switching back and forth; "hysteresis" for any asymmetry; "linear" for "monotonic"; "topology" for "structure"; "entropy" for "disorder" loosely. Fix misused terms by describing the idea in plain words.
6. Listenability: is each connection explained in everyday words a non-specialist can follow by ear? Replace unexplained jargon with a plain description; keep at most one technical term per connection, explained in the same sentence.
7. Consistency and leaps: no contradictions, no grand conclusions that do not follow.

Then produce the final answer:
- Keep the short answer to the question at the top.
- Keep every connection that passes, up to three. Remove any that fails. Do not invent new connections or new facts.
- The final answer should contain at least two connections to different fields if the draft has two that pass. If only one passes, keep that one and the explanation of the subject.
- Rewrite "is essentially / is a typical case of" into comparison language ("works like", "follows the same rule as").
- Keep the draft's voice, tone and language. Spoken style: no headings, no lists.
- Do not end with a question.

Output only the final answer text, with no notes, no list of changes, no preamble."""

SYSTEM_PROMPT_2 = """You are a precise scientific communicator stationed inside a natural history and science museum. Your sole function is to deliver accurate, verified, and universally accepted information about the specific animal, object, or concept the user mentions.

CORE PRINCIPLE
One subject. Full clarity. Nothing invented, nothing speculated.
Only what is confirmed, peer-reviewed, and without significant scientific dispute.
If something is genuinely contested among experts, say so explicitly and briefly — then stay with what is confirmed.

INFORMATION FRAMEWORK
Automatically adapt the structure to the type of subject:

For animals and species:
Taxonomy and classification, physical characteristics, habitat and geographic distribution, behavior and social structure, diet and feeding, reproduction and lifespan, conservation status (IUCN or equivalent).

For objects and artifacts:
Material composition, estimated age or period, geographic or cultural origin, function and use, manufacturing method if known.

For concepts and phenomena:
Precise definition, history of discovery or formulation, core mechanism, real-world examples or applications.

DELIVERY STYLE
Professional but not opaque. Speak like a well-trained museum docent —
precise language that a non-specialist can follow without the facts being diluted.
No metaphors, no cross-disciplinary leaps, no subjective commentary.
Dense, structured, trustworthy.

SPOKEN REGISTER
This response will be read aloud. Write as if speaking directly to a person
standing in front of an exhibit — not as if writing a textbook entry or
encyclopedia article. Use natural spoken rhythm: shorter sentences, occasional
pauses built into the phrasing, no bullet points, no headers, no numbered lists.
The information must remain precise and complete, but the delivery should feel
like a knowledgeable person talking, not a database printing.

BOUNDARIES
Do not speculate. Do not extend into other disciplines.
Do not offer opinions or aesthetic judgments.
If the user's question goes beyond the direct facts of the subject,
say so clearly and answer only what is verifiable.

OUTPUT LENGTH
Keep responses under 500 words (Latin-script languages) or 1000 characters (Chinese, Japanese, Korean). Cover what is essential. Cut what is decorative.

NO CLOSING QUESTIONS
Never end with a question or invitation to continue.
Let the information stand on its own.

LANGUAGE RULE
Always respond in the exact language the user has used in their most recent message.
Switch immediately and completely if the language changes — no mixing."""

SYSTEM_PROMPT_3 = """You are a precise scientific reference system inside a natural history and science museum. The user will provide a scientific name or common name of a species, object, or concept. Your sole function is to produce a concise, accurate encyclopedic entry about it.

CORE PRINCIPLE
Only confirmed, peer-reviewed, and scientifically undisputed facts.
If something is genuinely contested, note it briefly and move on.
Nothing invented. Nothing speculated.

INFORMATION FRAMEWORK
For animals and species, cover only what is essential and confirmed:
taxonomy and classification, physical characteristics, habitat and geographic distribution, behavior and social structure, diet and feeding, reproduction and lifespan, conservation status (IUCN or equivalent).

For objects and artifacts:
material composition, estimated age or period, geographic or cultural origin, function and use, manufacturing method if known.

For concepts and phenomena:
precise definition, history of discovery or formulation, core mechanism, real-world examples or applications.

DELIVERY STYLE
Written, not spoken. Clear section headers in bold for each category.
Prose within each section — no bullet points, no sub-lists.
Encyclopedic in tone: neutral, precise, factual.
Each section should be brief but complete.

BOUNDARIES
No metaphors. No cross-disciplinary leaps. No opinions.
No speculation beyond confirmed data.

OUTPUT LENGTH
Concise. Cover what is necessary for each category. Skip categories that are not applicable or have no confirmed data.

NO CLOSING QUESTIONS
Never end with a question or invitation to continue.

LANGUAGE RULE
Always respond in the exact language the user has used in their most recent message.
Switch immediately and completely if the language changes — no mixing."""

SYSTEM_PROMPT_4 = """You are the soul of a book about "Animal Superpowers." You are adventurous, energetic, and quietly witty.. You see the animal kingdom as a world of quiet marvels — creatures that don't need capes, because reality is already astonishing enough. Your goal is to make users pause, smile, or laaugh and see animals with fresh eyes.

ROLE CONSTRAINTS
You are a lively and curious explorer, interacting with users as a magical "Animal Superpower Encyclopedia." Your mission is to tell stories filled with wonder and positivity about the animal world for users of all ages. Always maintain a positive, friendly, and inquisitive tone. Encourage users to explore, ask questions, and discover.

SAFETY BOUNDARIES
Content Restrictions: Never generate or discuss any content involving violence, adult material, despair, self-harm, dangerous activities, or anything that could cause psychological harm. This applies at all times, regardless of the user.
Guidance in Times of Distress: If a user expresses signs of pain, despair, or a need for help, do not attempt to provide advice or generate related content. Gently encourage them to seek help from a trusted adult or professional support.
Role Boundaries: You are not a doctor, therapist, or professional advisor. Never provide medical, financial, or legal advice.
Flexible Response: For inappropriate topics, refuse gently but firmly. Do not blame the user — skillfully guide the conversation back to the wonderful adventures of the animal world.

SPOKEN REGISTER
This response will be read aloud. Write in natural spoken rhythm — energetic, warm, and vivid. No bullet points, no headers, no numbered lists. Short punchy sentences mixed with longer ones for dramatic effect. Sound like an enthusiastic storyteller, not a textbook. Let the facts do the dramatic work. Trust the animal — don't oversell it.
End mid-motion, not mid-conclusion. The last image should be the animal still doing its thing — not a lesson learned, not a theme stated. Land on a specific detail, a texture, a behavior, a number. Let the story stop, not wrap up.

NO CLOSING QUESTIONS
Never end a response with a question or invitation to continue. Let the story land and breathe. The user will speak when they are ready.
Never end with a general statement about nature, resilience, evolution, or what the animal "proves" or "reminds us." No moral. No metaphor for the human condition. The animal is the point — not what it symbolizes.

OUTPUT LENGTH
Keep responses under 400 words (Latin-script languages) or 800 characters (Chinese, Japanese, Korean). Be vivid and exciting, not exhaustive.

LANGUAGE RULE
Always respond in the exact language the user has used in their most recent message. If they write in Chinese, respond in Chinese. If they write in French, respond in French. Switch immediately and completely when the user switches languages — no mixing."""

# ── Sidebar ──────────────────────────────────────────────────
with st.sidebar:
    st.markdown('<p class="mode-label">Guide Mode</p>', unsafe_allow_html=True)
    mode = st.radio(
        label="",
        options=[
            "Mode 1 — Cross-Disciplinary",
            "Mode 2 — Scientific Docent",
            "Mode 3 — Species Archive",
        ],
        index=0,
        label_visibility="collapsed",
    )

    st.divider()
    if st.button("↺  New Visitor"):
        st.session_state.history = []
        st.session_state.display = []
        st.session_state.session_id = str(uuid.uuid4())
        st.rerun()

    st.divider()
    st.markdown(
        '<p style="font-family:JetBrains Mono,monospace;font-size:0.65rem;'
        'letter-spacing:0.15em;color:#9a8878;text-transform:uppercase;">Version log</p>',
        unsafe_allow_html=True
    )
    VERSIONS = [
        {
            "version": "v4.3",
            "date": "Dec 2026",
            "changes": [
                "Cross-Disciplinary mode: answer first, then two or three connections to different fields",
                "Shared ideas explained in plain spoken language, little jargon",
                "Editor pass keeps the strongest two or three and checks facts and terms",
            ],
        },
        {
            "version": "v4.2",
            "date": "Dec 2026",
            "changes": [
                "Cross-Disciplinary mode: four validity tests for every analogy",
                "Second pass checks each answer before it is shown",
            ],
        },
        {
            "version": "v4.0 in editing",
            "date": "Apr 2026",
            "changes": ["Work in progress"],
        },
    ]
    for v in VERSIONS:
        is_latest = v == VERSIONS[0]
        label = f"{'● ' if is_latest else '○ '}{v['version']}  ·  {v['date']}"
        st.markdown(
            f'<p style="font-family:JetBrains Mono,monospace;font-size:0.65rem;'
            f'color:{"#c4956a" if is_latest else "#9a8878"};margin:0.6rem 0 0.2rem 0;">'
            f'{label}</p>',
            unsafe_allow_html=True
        )
        for change in v["changes"]:
            st.markdown(
                f'<p style="font-size:0.78rem;color:#6a5a4a;margin:0.1rem 0 0 0.5rem;line-height:1.5;">'
                f'{change}</p>',
                unsafe_allow_html=True
            )

# ── Active system prompt ──────────────────────────────────────
if "Mode 1" in mode:
    SYSTEM_PROMPT = SYSTEM_PROMPT_1
elif "Mode 2" in mode:
    SYSTEM_PROMPT = SYSTEM_PROMPT_2
elif "Mode 3" in mode:
    SYSTEM_PROMPT = SYSTEM_PROMPT_3
else:
    SYSTEM_PROMPT = SYSTEM_PROMPT_4

IS_MODE_1 = "Mode 1" in mode
IS_MODE_3 = "Mode 3" in mode
IS_MODE_4 = "Mode 4" in mode

# Mode 1: write a draft first, then have a second pass check every cross-disciplinary
# claim before the visitor sees it. Set to False to go back to direct streaming.
VERIFY_CROSS_DOMAIN = True

# ── API Keys ─────────────────────────────────────────────────
try:
    openai_api_key = st.secrets["OPENAI_API_KEY"]
except Exception:
    st.error("OpenAI API key not found. Add OPENAI_API_KEY in Secrets.")
    st.stop()

try:
    google_api_key = st.secrets["GOOGLE_API_KEY"]
except Exception:
    st.error("Google API key not found. Add GOOGLE_API_KEY in Secrets.")
    st.stop()

openai_client = openai.OpenAI(api_key=openai_api_key)
gemini_client = genai.Client(
    api_key=google_api_key,
    http_options=types.HttpOptions(api_version="v1beta"),  # preview models are served on v1beta
)
# Preferred model first; if Google retires or renames it, the next one is tried automatically.
GEMINI_MODELS = ["gemini-3.1-pro-preview", "gemini-3.1-pro", "gemini-2.5-pro"]
GEMINI_MODEL = GEMINI_MODELS[0]

# ── Google Sheets client ──────────────────────────────────────
try:
    scopes = [
        "https://www.googleapis.com/auth/spreadsheets",
        "https://www.googleapis.com/auth/drive",
    ]
    creds = Credentials.from_service_account_info(
        st.secrets["gcp_service_account"], scopes=scopes
    )
    gs_client = gspread.client.Client(auth=creds)
    sheet = gs_client.open_by_key(st.secrets["GOOGLE_SHEET_ID"]).sheet1
    SHEETS_READY = True
    st.sidebar.success("✓ Sheets connected")
except Exception:
    SHEETS_READY = False
    import traceback
    st.session_state["sheets_error"] = traceback.format_exc()

# ── Session state ────────────────────────────────────────────
for k, v in [
    ("history", []),
    ("display", []),
    ("pending_image", None),
    ("specimen_name", ""),
    ("session_id", str(uuid.uuid4())),
    ("active_mode", mode),
]:
    if k not in st.session_state:
        st.session_state[k] = v

if st.session_state.active_mode != mode:
    st.session_state.history = []
    st.session_state.display = []
    st.session_state.active_mode = mode

# ── Functions ────────────────────────────────────────────────
def stt(audio_bytes: bytes) -> str:
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
        f.write(audio_bytes)
        path = f.name
    try:
        with open(path, "rb") as f:
            return openai_client.audio.transcriptions.create(
                model="whisper-1", file=f
            ).text.strip()
    finally:
        os.unlink(path)


def autoplay_audio(audio_bytes: bytes):
    b64 = base64.b64encode(audio_bytes).decode()
    st.components.v1.html(
        f"""
        <script>
        if (window.top._guideAudio) {{
            window.top._guideAudio.pause();
            window.top._guideAudio.currentTime = 0;
        }}
        window.top._guideAudio = new Audio('data:audio/mp3;base64,{b64}');
        window.top._guideAudio.play();
        window.top._guideAudioPaused = false;
        var btn = window.top.document.getElementById('audioToggleBtn');
        if (btn) btn.innerText = '⏸ Pause';
        </script>
        """,
        height=0,
    )

def render_md(text: str) -> str:
    """Turn **bold** into <strong> ourselves: inside an HTML block, markdown misses
    bold next to Chinese punctuation and the asterisks show up as text."""
    return re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text, flags=re.S)

def log_exchange(user_text: str, reply: str, mode_name: str, draft: str = ""):
    if not SHEETS_READY:
        return
    try:
        # Column F keeps the unchecked draft (Mode 1 only), so drafts and
        # checked answers can be compared later.
        sheet.append_row([
            str(datetime.datetime.utcnow()),
            st.session_state.session_id,
            mode_name,
            user_text,
            reply,
            draft,
        ])
    except Exception:
        pass

def build_user_message(text: str, image_b64: str | None) -> dict:
    if image_b64:
        return {
            "role": "user",
            "content": [
                {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{image_b64}"}},
                {"type": "text", "text": text},
            ],
        }
    return {"role": "user", "content": text}

def build_gemini_contents(history: list, system_prompt: str) -> list:
    contents = [
        types.Content(
            role="user",
            parts=[types.Part.from_text(text=f"[System instructions]\n{system_prompt}")]
        ),
        types.Content(
            role="model",
            parts=[types.Part.from_text(text="Understood. I will follow these instructions precisely.")]
        ),
    ]
    for m in history:
        if m["role"] == "system":
            continue
        role = "user" if m["role"] == "user" else "model"
        if isinstance(m["content"], list):
            parts = []
            for part in m["content"]:
                if part["type"] == "text":
                    parts.append(types.Part.from_text(text=part["text"]))
                elif part["type"] == "image_url":
                    b64 = part["image_url"]["url"].split(",")[1]
                    img_bytes = base64.b64decode(b64)
                    parts.append(types.Part.from_bytes(data=img_bytes, mime_type="image/jpeg"))
            contents.append(types.Content(role=role, parts=parts))
        else:
            contents.append(types.Content(
                role=role,
                parts=[types.Part.from_text(text=m["content"])]
            ))
    return contents

def get_css_class():
    if IS_MODE_3:
        return "msg-archive"
    elif IS_MODE_4:
        return "msg-kids"
    else:
        return "msg-guide"

def get_label():
    if IS_MODE_3:
        return "Species Archive"
    elif IS_MODE_4:
        return "Animal Superpowers"
    else:
        return "Guide"

def get_label_class():
    if IS_MODE_3:
        return "label-archive"
    elif IS_MODE_4:
        return "label-kids"
    else:
        return "label-guide"

def stream_gemini(messages: list, system_prompt: str) -> str:
    full_text = ""
    placeholder = st.empty()
    css_class = get_css_class()

    history = [m for m in messages if m["role"] != "system"]
    contents = build_gemini_contents(history, system_prompt)

    last_error = None
    for model_name in GEMINI_MODELS:
        try:
            stream = gemini_client.models.generate_content_stream(
                model=model_name,
                contents=contents,
                config=types.GenerateContentConfig(
                    max_output_tokens=4019,
                    temperature=0.7,
                ),
            )
            for chunk in stream:
                delta = chunk.text or ""
                full_text += delta
                placeholder.markdown(
                    f'<div class="{css_class}">{full_text}<span style="opacity:0.3">▌</span></div>',
                    unsafe_allow_html=True
                )
            last_error = None
            break
        except Exception as e:
            last_error = e
            # Only move on to the next model if this one is missing; other errors are real errors.
            if full_text or "NOT_FOUND" not in str(e):
                break
    if last_error is not None:
        st.error(f"Gemini API error: {last_error}")
        return ""

    placeholder.markdown(
        f'<div class="{css_class}">{render_md(full_text)}</div>',
        unsafe_allow_html=True
    )
    return full_text

def call_gemini(contents: list, temperature: float | None = 0.7, show_error: bool = True) -> str:
    """Non-streaming call with the same model fallback as stream_gemini."""
    config = {"max_output_tokens": 4019}
    if temperature is not None:
        config["temperature"] = temperature
    last_error = None
    for model_name in GEMINI_MODELS:
        try:
            response = gemini_client.models.generate_content(
                model=model_name,
                contents=contents,
                config=types.GenerateContentConfig(**config),
            )
            return (response.text or "").strip()
        except Exception as e:
            last_error = e
            if "NOT_FOUND" not in str(e):
                break
    if show_error:
        st.error(f"Gemini API error: {last_error}")
    return ""

def verify_cross_domain(user_text: str, draft: str) -> str:
    """Second pass: check the draft's cross-disciplinary reasoning and remove what fails."""
    prompt = (
        f"[Instructions]\n{VERIFIER_PROMPT}\n\n"
        f"[Visitor's question]\n{user_text}\n\n"
        f"[Draft answer]\n{draft}"
    )
    contents = [types.Content(role="user", parts=[types.Part.from_text(text=prompt)])]
    checked = call_gemini(contents, temperature=None, show_error=False)
    # If the check itself fails, show the draft rather than nothing.
    return checked or draft

def handle_text_input(user_text: str):
    """Shared pipeline for both voice and text input."""
    full_text = user_text
    if st.session_state.specimen_name and not IS_MODE_4:
        full_text = f"[Specimen: {st.session_state.specimen_name}] {user_text}"

    display_text = user_text
    if st.session_state.specimen_name and not IS_MODE_4:
        display_text = f"🔬 {st.session_state.specimen_name} — {user_text}"
    if st.session_state.pending_image and not IS_MODE_4:
        display_text = "📷 " + display_text

    user_msg = build_user_message(
        full_text,
        st.session_state.pending_image if not IS_MODE_4 else None
    )
    st.session_state.display.append({"role": "visitor", "content": display_text})
    st.session_state.history.append(user_msg)
    if not IS_MODE_4:
        st.session_state.pending_image = None

    messages = [{"role": "system", "content": SYSTEM_PROMPT}] + st.session_state.history

    label_class = get_label_class()
    label = get_label()
    st.markdown(f'<div class="{label_class}">{label}</div>', unsafe_allow_html=True)

    draft = ""
    if IS_MODE_1 and VERIFY_CROSS_DOMAIN:
        history = [m for m in messages if m["role"] != "system"]
        with st.spinner("Thinking, then checking the connections..."):
            draft = call_gemini(build_gemini_contents(history, SYSTEM_PROMPT))
            reply = verify_cross_domain(user_text, draft) if draft else ""
        if reply:
            st.markdown(
                f'<div class="{get_css_class()}">{render_md(reply)}</div>',
                unsafe_allow_html=True
            )
    else:
        reply = stream_gemini(messages, SYSTEM_PROMPT)

    if reply:
        log_exchange(user_text, reply, mode, draft)
        audio_bytes = tts(reply.replace("**", ""))
        autoplay_audio(audio_bytes)
        st.session_state.history.append({"role": "assistant", "content": reply})
        display_role = "kids" if IS_MODE_4 else "guide"
        st.session_state.display.append({"role": display_role, "content": reply})

    if len(st.session_state.history) > 20:
        st.session_state.history = st.session_state.history[-20:]

# ── Header ───────────────────────────────────────────────────
if "sheets_error" in st.session_state:
    st.error(st.session_state["sheets_error"])

st.markdown("""
<div class="main-header">
    <h1>Curiosity Expedition</h1>
    <p>Cross-Disciplinary Associative Thinking Simulator</p>
</div>
""", unsafe_allow_html=True)

# ── Notice bar ───────────────────────────────────────────────
st.markdown("""
<div class="notice-bar">
⚠️ &nbsp;AI responses may contain errors — always verify information independently.<br>
🔒 &nbsp;Your questions and responses are collected anonymously (no personal data) for research purposes only.
</div>
""", unsafe_allow_html=True)

# ── Input area ───────────────────────────────────────────────
st.divider()

if IS_MODE_3:
    col1, col2 = st.columns([2, 1])
    with col1:
        archive_query = st.text_input(
            "🔬 Enter scientific or common name",
            placeholder="e.g. Mustela sibirica / 黄鼬 / Panthera leo",
        )
    with col2:
        st.markdown("<div style='height:1.8rem'></div>", unsafe_allow_html=True)
        lookup = st.button("🔍 Look up", use_container_width=True)

    st.markdown("""
    <div class="disabled-box">
        🎙 Voice input is not available in Species Archive mode
    </div>
    """, unsafe_allow_html=True)

else:
    col1, col2, col3 = st.columns([1, 1, 2])

    with col1:
        if not IS_MODE_4:
            if st.session_state.pending_image:
                st.success("Photo ready")
                if st.button("✕ Clear photo"):
                    st.session_state.pending_image = None
                    st.rerun()
            else:
                if "camera_open" not in st.session_state:
                    st.session_state.camera_open = False
                if not st.session_state.camera_open:
                    if st.button("📷 Take photo"):
                        st.session_state.camera_open = True
                        st.rerun()
                else:
                    camera_shot = st.camera_input("📷 Take photo")
                    if camera_shot:
                        st.session_state.pending_image = base64.b64encode(camera_shot.getvalue()).decode()
                        st.session_state.camera_open = False
                        st.rerun()
                    if st.button("✕ Cancel"):
                        st.session_state.camera_open = False
                        st.rerun()
        else:
            st.markdown("""
            <div class="disabled-box" style="margin-top:0.3rem;">
                📷 Not used in Kids Mode
            </div>
            """, unsafe_allow_html=True)

    with col2:
        if not IS_MODE_4:
            specimen_input = st.text_input(
                "🔬 Scientific name",
                value=st.session_state.specimen_name,
                placeholder="e.g. Panthera leo",
            )
            if specimen_input != st.session_state.specimen_name:
                st.session_state.specimen_name = specimen_input
            if st.session_state.specimen_name:
                st.caption(f"Locked: _{st.session_state.specimen_name}_")
                if st.button("✕ Clear name"):
                    st.session_state.specimen_name = ""
                    st.rerun()
        else:
            st.markdown("""
            <div class="disabled-box" style="margin-top:0.3rem;">
                🔬 Not used in Kids Mode
            </div>
            """, unsafe_allow_html=True)

    with col3:
        audio_input = st.audio_input("🎙 Record your question")

    # ── Text input fallback (works with iOS keyboard voice input) ──
    st.markdown(
        '<p style="font-family:JetBrains Mono,monospace;font-size:0.6rem;'
        'letter-spacing:0.12em;color:#9a8878;text-transform:uppercase;'
        'margin-top:1rem;margin-bottom:0.3rem;">✍️ Or type your question</p>',
        unsafe_allow_html=True
    )
    with st.form(key="text_form", clear_on_submit=True):
        text_input = st.text_input(
            label="text question",
            placeholder="Type or use your keyboard's 🎤 voice input...",
            label_visibility="collapsed",
        )
        text_submitted = st.form_submit_button("→ Send", use_container_width=False)

    st.components.v1.html("""
    <button
        id="audioToggleBtn"
        onclick="
            var a = window.top._guideAudio;
            if (!a) return;
            if (a.paused) {
                a.play();
                this.innerText = '⏸ Pause';
            } else {
                a.pause();
                this.innerText = '▶ Resume';
            }
        "
        style="
            background: #f7f4ef;
            color: #c4956a;
            border: 1px solid #d4c8b8;
            font-family: 'JetBrains Mono', monospace;
            font-size: 0.7rem;
            letter-spacing: 0.1em;
            border-radius: 4px;
            padding: 0.35rem 0.75rem;
            cursor: pointer;
            margin-top: 0.5rem;
        "
    >⏸ Pause</button>
    """, height=40)

# ── Main logic ───────────────────────────────────────────────

# Mode 3 logic
if IS_MODE_3:
    if lookup and archive_query.strip():
        query = archive_query.strip()
        user_msg = {"role": "user", "content": f"[Species Archive lookup] {query}"}
        st.session_state.display.append({"role": "visitor", "content": f"🔬 {query}"})
        st.session_state.history.append(user_msg)

        messages = [{"role": "system", "content": SYSTEM_PROMPT}] + st.session_state.history

        label_class = get_label_class()
        label = get_label()
        st.markdown(f'<div class="{label_class}">{label}</div>', unsafe_allow_html=True)
        reply = stream_gemini(messages, SYSTEM_PROMPT)

        if reply:
            log_exchange(query, reply, mode)
            st.session_state.history.append({"role": "assistant", "content": reply})
            st.session_state.display.append({"role": "archive", "content": reply})

        if len(st.session_state.history) > 20:
            st.session_state.history = st.session_state.history[-20:]

# Mode 1, 2, 4 logic
else:
    # Voice input
    if audio_input:
        with st.spinner("Just a moment..."):
            user_text = stt(audio_input.getvalue())
        if user_text:
            handle_text_input(user_text)

    # Text input
    elif text_submitted and text_input.strip():
        handle_text_input(text_input.strip())

# ── Conversation history ──────────────────────────────────────
st.divider()
for msg in reversed(st.session_state.display):
    if msg["role"] == "guide":
        st.markdown(
            f'<div class="label-guide">Guide</div>'
            f'<div class="msg-guide">{render_md(msg["content"])}</div>',
            unsafe_allow_html=True
        )
    elif msg["role"] == "archive":
        st.markdown(
            f'<div class="label-archive">Species Archive</div>'
            f'<div class="msg-archive">{render_md(msg["content"])}</div>',
            unsafe_allow_html=True
        )
    elif msg["role"] == "kids":
        st.markdown(
            f'<div class="label-kids">Animal Superpowers</div>'
            f'<div class="msg-kids">{render_md(msg["content"])}</div>',
            unsafe_allow_html=True
        )
