import asyncio
import json
import os
import subprocess
import tempfile
import textwrap
from pathlib import Path

import imageio_ffmpeg
import streamlit as st
from PIL import Image, ImageDraw, ImageFont
import edge_tts

try:
    import arabic_reshaper
    from bidi.algorithm import get_display
except Exception:
    arabic_reshaper = None
    get_display = None

st.set_page_config(page_title="کارمند هوشمند ویدیو", page_icon="🎬", layout="wide")
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Vazirmatn:wght@400;600;800&display=swap');
html, body, [class*="css"] {direction:rtl; text-align:right; font-family:'Vazirmatn',sans-serif;}
.block-container {max-width:1100px; padding-top:2rem;}
h1,h2,h3,p,label {text-align:right;}
div[data-testid="stTextInput"] input, div[data-testid="stTextArea"] textarea {direction:rtl;text-align:right;}
.stButton button {width:100%;border-radius:12px;font-weight:700;min-height:44px;}
</style>
""", unsafe_allow_html=True)

def rtl(value):
    value = str(value)
    if arabic_reshaper and get_display:
        try:
            return get_display(arabic_reshaper.reshape(value))
        except Exception:
            return value
    return value

def ask_free_ai(topic, style, audience, duration, api_key):
    if not api_key:
        return None
    import requests
    prompt = f"""برای یک ویدیوی فارسی {duration} ثانیه‌ای درباره «{topic}» سناریو بساز.
سبک: {style}. مخاطب: {audience}.
خروجی فقط JSON معتبر با این ساختار باشد:
{{"title":"عنوان کوتاه","hook":"جمله شروع جذاب","scenes":[{{"visual":"توصیف تصویر کوتاه","voice":"دیالوگ فارسی کوتاه"}}],"caption":"کپشن کوتاه","hashtags":["#..."]}}
تعداد صحنه‌ها متناسب با مدت باشد. دیالوگ‌ها ساده، طبیعی و کوتاه باشند. از ادعای ساختگی و اطلاعات نادرست پرهیز کن."""
    response = requests.post(
        "https://api.groq.com/openai/v1/chat/completions",
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        json={"model":"llama-3.3-70b-versatile","messages":[{"role":"user","content":prompt}],
              "temperature":0.8,"response_format":{"type":"json_object"}},
        timeout=90
    )
    response.raise_for_status()
    return json.loads(response.json()["choices"][0]["message"]["content"])

def make_plan(topic, style, audience, duration):
    count = 3 if duration <= 30 else 6
    hook = f"تا حالا به این فکر کردی که {topic} چه چیزی را تغییر می‌دهد؟"
    beats = [
        ("شروع کنجکاوکننده", f"یک سوال مهم درباره {topic} مطرح می‌شود.", f"شاید فکر کنی {topic} موضوع ساده‌ای است؛ اما یک نکته مهم دارد."),
        ("معرفی مسئله", f"نمای نزدیک از موضوع {topic}.", f"اول باید بدانیم چرا {topic} اهمیت دارد."),
        ("نکته اصلی", f"یک مثال روشن و قابل فهم درباره {topic}.", "نکته اصلی این است: با یک تغییر کوچک می‌توان نتیجه بهتری گرفت."),
        ("اوج داستان", f"نتیجه یا چرخش جالب مرتبط با {topic}.", "اما بخش جالب ماجرا اینجاست؛ چیزی که کمتر به آن توجه می‌کنیم."),
        ("نتیجه", f"نمایی امیدوارکننده از نتیجه موضوع.", f"پس اگر این نکته را به خاطر بسپاری، نگاهت به {topic} عوض می‌شود."),
        ("دعوت به تعامل", f"پایان تصویری ساده و ماندگار.", "تو چه تجربه‌ای داری؟ نظرت را برایم بنویس.")
    ]
    scenes = []
    for i in range(count):
        name, visual, voice = beats[i]
        if i == 0:
            voice = hook
        scenes.append({"visual":visual, "voice":voice, "label":name})
    return {"title":f"{topic} | یک داستان کوتاه", "hook":hook, "scenes":scenes,
            "caption":f"در این ویدیو یک نکته مهم درباره {topic} را مرور می‌کنیم. نظرت را بنویس.",
            "hashtags":["#تولید_محتوا","#ویدیو","#آموزشی"]}

def font_path():
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/noto/NotoSansArabic-Regular.ttf",
        "C:/Windows/Fonts/arial.ttf",
        "C:/Windows/Fonts/tahoma.ttf"
    ]
    for item in candidates:
        if os.path.exists(item):
            return item
    return None

def wrap_rtl(text, max_chars=27):
    lines = textwrap.wrap(str(text), width=max_chars, break_long_words=False) or [str(text)]
    return "\n".join(rtl(line) for line in lines)

def render_video(plan, uploaded_images, voice_name, seconds_per_scene):
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    work = Path(tempfile.mkdtemp(prefix="bahar_video_"))
    width, height = 720, 1280
    fontfile = font_path()
    title_font = ImageFont.truetype(fontfile, 42) if fontfile else ImageFont.load_default()
    body_font = ImageFont.truetype(fontfile, 34) if fontfile else ImageFont.load_default()
    scene_files = []
    for index, scene in enumerate(plan["scenes"]):
        if uploaded_images:
            source = Image.open(uploaded_images[index % len(uploaded_images)]).convert("RGB")
            source.thumbnail((width, height))
            canvas = Image.new("RGB", (width, height), (14, 24, 39))
            canvas.paste(source, ((width-source.width)//2, (height-source.height)//2))
            overlay = Image.new("RGBA", (width, height), (0,0,0,0))
            od = ImageDraw.Draw(overlay)
            od.rectangle((0, 0, width, 245), fill=(7, 18, 31, 170))
            od.rectangle((0, 870, width, height), fill=(7, 18, 31, 205))
            canvas = Image.alpha_composite(canvas.convert("RGBA"), overlay)
        else:
            canvas = Image.new("RGB", (width, height), (13, 30, 48))
            d0 = ImageDraw.Draw(canvas)
            for y in range(height):
                t = y / height
                col = (int(12+20*t), int(35+28*t), int(55+55*t))
                d0.line((0,y,width,y), fill=col)
            d0.ellipse((430, 180, 850, 600), fill=(30, 90, 110))
            d0.ellipse((-160, 650, 310, 1120), fill=(40, 65, 110))
        canvas = canvas.convert("RGBA")
        draw = ImageDraw.Draw(canvas)
        draw.text((width//2, 170), rtl(plan["title"]), font=title_font, fill="white", anchor="mm", stroke_width=1, stroke_fill="#142536")
        draw.rounded_rectangle((45, 870, width-45, 1195), radius=28, fill=(5, 16, 29, 225))
        draw.text((width//2, 925), rtl(scene.get("label", f"صحنه {index+1}")), font=title_font, fill="#7DE3D1", anchor="mm")
        caption = wrap_rtl(scene["voice"], 27)
        draw.multiline_text((width//2, 1050), caption, font=body_font, fill="white", anchor="mm", align="center", spacing=18, stroke_width=0)
        path = work / f"scene_{index:02d}.png"
        canvas.convert("RGB").save(path, quality=95)
        scene_files.append(path)

    concat_file = work / "list.txt"
    with concat_file.open("w", encoding="utf-8") as handle:
        for path in scene_files:
            handle.write(f"file '{path.as_posix()}'\n")
            handle.write(f"duration {seconds_per_scene}\n")
        handle.write(f"file '{scene_files[-1].as_posix()}'\n")

    audio_path = work / "voice.mp3"
    full_text = " ".join(scene["voice"] for scene in plan["scenes"])
    async def create_voice():
        communicate = edge_tts.Communicate(full_text, voice_name, rate="+0%")
        await communicate.save(str(audio_path))
    asyncio.run(create_voice())

    output_path = work / "video.mp4"
    cmd = [ffmpeg, "-y", "-f", "concat", "-safe", "0", "-i", str(concat_file),
           "-i", str(audio_path), "-vf", "fps=25,scale=720:1280,format=yuv420p",
           "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac",
           "-b:a", "128k", "-shortest", "-movflags", "+faststart", str(output_path)]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(result.stderr[-1800:])
    return output_path

st.title("🎬 کارمند هوشمند تولید محتوای ویدیویی")
st.caption("از ایده تا سناریو، استوری‌بورد، گویندگی فارسی و فایل MP4؛ با ابزارهای رایگان و قابل اجرا.")
with st.sidebar:
    st.header("تنظیمات کارمند")
    ai_key = st.text_input("کلید رایگان Groq (اختیاری)", type="password", help="بدون کلید هم می‌توانی سناریوی پایه بسازی. کلید فقط در همین نشست استفاده می‌شود.")
    st.caption("دریافت کلید: console.groq.com")
    st.divider()
    st.write("مراحل کار")
    st.write("۱. ایده و سناریو")
    st.write("۲. تقسیم به صحنه")
    st.write("۳. گویندگی فارسی")
    st.write("۴. ساخت ویدیو عمودی MP4")

left, right = st.columns([1.2, 0.8])
with left:
    topic = st.text_input("موضوع ویدیو", placeholder="مثلا: رازهای موفقیت، داستان اخلاقی، معرفی محصول")
    style = st.selectbox("سبک محتوا", ["داستانی و احساسی", "آموزشی و ساده", "تبلیغاتی و معرفی محصول", "مذهبی و الهام‌بخش", "دانستنی و سرگرمی"])
    audience = st.text_input("مخاطب هدف", value="عموم مخاطبان فارسی زبان")
    duration = st.radio("مدت ویدیو", [30, 60], horizontal=True, format_func=lambda x: f"{x} ثانیه")
with right:
    voice = st.selectbox("صدای گوینده فارسی", ["fa-IR-DilaraNeural", "fa-IR-FaridNeural"], format_func=lambda x: "گوینده خانم" if "Dilara" in x else "گوینده آقا")
    seconds = st.slider("زمان نمایش هر صحنه (ثانیه)", 4, 10, 6)
    images = st.file_uploader("تصاویر صحنه (اختیاری)", type=["png","jpg","jpeg"], accept_multiple_files=True)
    st.caption("اگر تصویر ندهی، کارت‌های تصویری ساده ساخته می‌شود.")

if "plan" not in st.session_state:
    st.session_state.plan = None
if st.button("✨ ساخت سناریو و برنامه صحنه‌ها", type="primary"):
    if not topic.strip():
        st.error("اول موضوع ویدیو را وارد کن.")
    else:
        with st.spinner("کارمند در حال نوشتن سناریو است..."):
            try:
                plan = ask_free_ai(topic, style, audience, duration, ai_key.strip()) or make_plan(topic, style, audience, duration)
                if "scenes" not in plan or not plan["scenes"]:
                    raise ValueError("خروجی سناریو معتبر نیست.")
                st.session_state.plan = plan
            except Exception as exc:
                st.error(f"ساخت سناریو با هوش مصنوعی انجام نشد: {exc}")
                st.info("می‌توانی بدون کلید هوش مصنوعی دوباره تلاش کنی.")
plan = st.session_state.plan
if plan:
    st.divider()
    st.subheader(plan.get("title", "سناریوی ویدیو"))
    st.info(plan.get("hook", ""))
    for i, scene in enumerate(plan["scenes"], 1):
        with st.expander(f"صحنه {i}: {scene.get('label','')}", expanded=True):
            st.write("**تصویر:**", scene.get("visual", ""))
            st.write("**گویندگی:**", scene.get("voice", ""))
    st.write("**کپشن:**", plan.get("caption", ""))
    st.write(" ".join(plan.get("hashtags", [])))
    st.download_button("دانلود سناریو (JSON)", json.dumps(plan, ensure_ascii=False, indent=2), file_name="video_script.json", mime="application/json")
    if st.button("🎥 ساخت ویدیوی MP4 با گویندگی فارسی", type="primary"):
        with st.spinner("در حال ساخت گویندگی و رندر ویدیو؛ ممکن است چند دقیقه طول بکشد..."):
            try:
                video_path = render_video(plan, images or [], voice, seconds)
                st.session_state.video_path = str(video_path)
            except Exception as exc:
                st.error(f"ساخت ویدیو ناموفق بود: {exc}")
    if st.session_state.get("video_path") and Path(st.session_state.video_path).exists():
        st.video(st.session_state.video_path)
        with open(st.session_state.video_path, "rb") as f:
            st.download_button("⬇️ دانلود ویدیوی نهایی", f.read(), file_name="persian_video.mp4", mime="video/mp4")

st.divider()
st.caption("نسخه اولیه: تولید سناریو و ویدیوی ساده با تصاویر ثابت و گویندگی. ساخت ویدیوی سینمایی مولد، آپلود خودکار شبکه‌های اجتماعی و زمان‌بندی انتشار در این نسخه فعال نیست.")
