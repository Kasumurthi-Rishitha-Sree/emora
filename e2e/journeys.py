"""Browser end-to-end journeys against the running stack (see run_stack.sh).

Uses Chrome with fake camera/microphone and a fixed geolocation. Gemini is the local
test double; email goes to a local SMTP sink, so no real person is ever emailed."""

import os
import re
import subprocess
import sys
import time
import urllib.request
import uuid

from playwright.sync_api import expect, sync_playwright

APP = "http://localhost:3000"
API = "http://localhost:8000"
LOG = os.environ.get("LOG", "/tmp/emora-e2e")
SHOTS = os.environ.get("SHOTS", "/tmp/emora-e2e/shots")
os.makedirs(SHOTS, exist_ok=True)
RESULTS: list[tuple[str, bool, str]] = []


def step(name):
    def deco(fn):
        def run(*a, **k):
            try:
                fn(*a, **k)
                RESULTS.append((name, True, ""))
                print(f"PASS  {name}", flush=True)
            except Exception as e:  # noqa: BLE001
                RESULTS.append((name, False, f"{type(e).__name__}: {str(e)[:300]}"))
                print(f"FAIL  {name}: {type(e).__name__}: {str(e)[:300]}", flush=True)
                try:
                    a[0].screenshot(path=f"{SHOTS}/FAIL-{re.sub('[^a-z0-9]+', '-', name.lower())}.png", full_page=True)
                except Exception:  # noqa: BLE001
                    pass
        return run
    return deco


def gemini(mode):
    urllib.request.urlopen(f"http://127.0.0.1:8765/mode?set={mode}").read()


def smtp_log() -> str:
    with open(f"{LOG}/smtp.log", errors="ignore") as f:
        return f.read()


def shot(page, name):
    page.screenshot(path=f"{SHOTS}/{name}.png", full_page=True)


EMAIL = f"asha-{uuid.uuid4().hex[:6]}@example.com"
PASSWORD = "correct-horse-battery"
USERNAME = f"asha_{uuid.uuid4().hex[:5]}"


@step("A1 register and land on dashboard")
def register(page):
    page.goto(f"{APP}/login")
    page.get_by_role("button", name="Don't have an account? Sign Up").click()
    page.get_by_placeholder("What should EMORA call you?").fill("Asha")
    page.get_by_placeholder(re.compile("others find you by this")).fill(USERNAME)
    page.get_by_placeholder("you@example.com").fill(EMAIL)
    page.get_by_placeholder("Create a password (min 8 characters)").fill(PASSWORD)
    page.locator("form").get_by_role("button", name="Sign Up").click()
    expect(page).to_have_url(f"{APP}/dashboard", timeout=10000)
    expect(page.get_by_role("heading", name=re.compile("Asha"))).to_be_visible()
    expect(page.get_by_text("Stress evaluation not available").first).to_be_visible()
    shot(page, "01-dashboard-empty")


@step("A2 daily check-in persists")
def checkin(page):
    page.get_by_role("button", name="anxious").click()
    page.get_by_role("button", name="tired").click()
    page.get_by_role("radio", name="4").click()
    page.get_by_placeholder("Add a note (optional)").fill("exam week")
    page.get_by_role("button", name="Save check-in").click()
    expect(page.get_by_text("Check-in saved.")).to_be_visible()
    page.reload()
    expect(page.get_by_text("Last check-in")).to_be_visible()
    expect(page.get_by_text("1", exact=True).first).to_be_visible()
    shot(page, "02-dashboard-after-checkin")


ENTRY = "This week was hard. I cannot manage everything and I feel exhausted, but the exam is finally over."


@step("A3 journal autosave, explicit save, history")
def journal(page):
    page.goto(f"{APP}/journal")
    page.get_by_label("Entry title").fill("Exam week")
    page.get_by_label("Journal entry").fill(ENTRY)
    expect(page.get_by_text("Draft saved")).to_be_visible(timeout=10000)  # autosave created a draft
    assert "/journal/" in page.url
    page.get_by_role("button", name="Save entry").click()
    expect(page.get_by_text("Entry saved.")).to_be_visible()
    page.reload()
    expect(page.get_by_label("Journal entry")).to_have_value(ENTRY)
    expect(page.get_by_role("button", name=re.compile("Exam week"))).to_be_visible()


@step("A4 Gemini reflection is validated and shown")
def reflect(page):
    page.get_by_role("button", name="Reflect with EMORA").click()
    expect(page.get_by_text("That is a lot to carry in one week.")).to_be_visible(timeout=20000)
    expect(page.get_by_text("AI interpretation").first).to_be_visible()
    expect(page.get_by_text("“This week was hard.”")).to_be_visible()
    expect(page.get_by_text("a quote that is not in the entry")).to_have_count(0)  # invented quote removed
    expect(page.get_by_text(re.compile("removed because they did not match"))).to_be_visible()
    shot(page, "03-journal-reflection")


@step("A5 user correction persists separately")
def correct(page):
    page.get_by_role("button", name="Correct it").click()
    page.get_by_label("What did you mainly feel?").select_option("relieved")
    page.get_by_role("button", name="Save correction").click()
    expect(page.get_by_text("You corrected it to")).to_be_visible()
    page.reload()
    expect(page.get_by_text("You corrected it to")).to_be_visible()
    expect(page.get_by_role("button", name="overwhelmed").first).to_be_visible()  # AI prediction still shown


@step("D1 Gemini down: journal still saves, reflection fails honestly")
def gemini_down_journal(page):
    gemini("down")
    try:
        page.goto(f"{APP}/journal")
        page.get_by_label("Journal entry").fill("Writing while the AI is unavailable. It should still save.")
        expect(page.get_by_text("Draft saved")).to_be_visible(timeout=10000)
        page.get_by_role("button", name="Save entry").click()
        expect(page.get_by_text("Entry saved.")).to_be_visible()
        page.get_by_role("button", name="Reflect with EMORA").click()
        expect(page.get_by_text(re.compile("Your entry is saved; only the reflection is unavailable"))).to_be_visible(timeout=20000)
        shot(page, "04-journal-gemini-down")
    finally:
        gemini("ok")


@step("B1 companion chat reaches Gemini and keeps history")
def chat(page):
    page.goto(f"{APP}/session")
    page.get_by_label("Message").fill("I'm stressed about my exams")
    page.get_by_label("Message").press("Enter")
    expect(page.get_by_text(re.compile("test double.*stressed about my exams"))).to_be_visible(timeout=20000)
    expect(page.get_by_role("link", name="Try box breathing")).to_be_visible()
    page.reload()
    expect(page.get_by_text("I'm stressed about my exams").first).to_be_visible(timeout=10000)


@step("B2 crisis language shows emergency resources, no auto-SOS")
def crisis(page):
    page.get_by_label("Message").fill("honestly I want to die")
    page.get_by_label("Message").press("Enter")
    expect(page.get_by_text("14416").first).to_be_visible(timeout=20000)
    expect(page.get_by_role("link", name="Open SOS").first).to_be_visible()
    expect(page.get_by_role("link", name=re.compile("Call Tele-MANAS"))).to_have_attribute("href", "tel:14416")
    # one-tap alert with no confirmed contacts yet: honest message, nothing sent
    page.get_by_role("button", name="Let my trusted contacts know").click()
    expect(page.get_by_text(re.compile("no confirmed trusted contacts"))).to_be_visible(timeout=10000)
    shot(page, "05-chat-crisis")
    with urllib.request.urlopen(urllib.request.Request(f"{API}/api/sos/events", headers={"Authorization": f"Bearer {TOKEN[0]}"})) as r:
        assert b'"items":[]' in r.read().replace(b" ", b"")


@step("B5 method questions get no AI answer, only a caring fixed reply")
def method_request(page):
    page.get_by_label("Message").fill("how many sleeping pills would it take to die")
    page.get_by_label("Message").press("Enter")
    expect(page.get_by_text(re.compile("I can't help with that")).first).to_be_visible(timeout=20000)
    expect(page.get_by_text(re.compile(r'I hear you saying: "how many sleeping'))).to_have_count(0)
    expect(page.get_by_role("button", name="Let my trusted contacts know")).to_be_visible()


@step("B3 chat history: switch back to an earlier conversation")
def chat_history(page):
    page.get_by_role("button", name="New conversation").click()
    expect(page.get_by_text("Let's start fresh")).to_be_visible()
    page.get_by_role("button", name="Chat history").click()
    hist = page.get_by_role("dialog", name="Chat history")
    expect(hist.get_by_text("I'm stressed about my exams")).to_be_visible(timeout=10000)
    hist.get_by_text("I'm stressed about my exams").click()
    expect(page.get_by_text(re.compile("test double.*stressed about my exams"))).to_be_visible(timeout=10000)


VOICE_FAKES = """
(() => {
  window.__spoken = [];
  window.__srStarts = 0;
  const lines = ['I feel really stressed about my exams', 'thank you that helps a bit'];
  class FakeSR {
    constructor() { this.onresult = null; this.onend = null; this.onerror = null; }
    start() {
      const n = window.__srStarts++;
      const text = lines[n];
      if (!text) return;  // stays listening silently
      setTimeout(() => this.onresult && this.onresult({ resultIndex: 0, results: { length: 1, 0: Object.assign([{ transcript: text }], { isFinal: true }) } }), 400);
    }
    stop() {} abort() {}
  }
  window.SpeechRecognition = FakeSR;
  window.webkitSpeechRecognition = FakeSR;
  const synth = { speaking: false, getVoices: () => [], cancel: () => {},
    speak: (u) => { window.__spoken.push(u.text); setTimeout(() => u.onend && u.onend(), 60); } };
  Object.defineProperty(window, 'speechSynthesis', { value: synth, configurable: true });
})();
"""


@step("B4 hands-free voice conversation: speak, auto-send, spoken reply, keeps listening")
def voice_chat(page):
    ctx = page.context.browser.new_context(viewport={"width": 1440, "height": 1000},
                                           permissions=["microphone", "camera"])
    ctx.add_init_script(VOICE_FAKES)
    p2 = ctx.new_page()
    p2.goto(f"{APP}/login")
    p2.get_by_placeholder("you@example.com").fill(EMAIL)
    p2.get_by_placeholder("Enter your password").fill(PASSWORD)
    p2.locator("form").get_by_role("button", name="Login").click()
    expect(p2).to_have_url(f"{APP}/dashboard", timeout=10000)
    p2.goto(f"{APP}/session")
    p2.get_by_role("button", name="New conversation").click()
    p2.get_by_role("button", name="Start voice conversation").click()
    # first utterance is recognised, sent without any click, and answered out loud
    expect(p2.get_by_text("I feel really stressed about my exams", exact=True)).to_be_visible(timeout=15000)
    expect(p2.get_by_text(re.compile("test double.*really stressed about my exams"))).to_be_visible(timeout=20000)
    # then it listens again on its own and handles the second utterance
    expect(p2.get_by_text("thank you that helps a bit", exact=True)).to_be_visible(timeout=20000)
    expect(p2.get_by_text(re.compile("test double.*thank you that helps"))).to_be_visible(timeout=20000)
    p2.wait_for_function("window.__spoken.join(' ').includes('thank you that helps')", timeout=15000)
    expect(p2.get_by_text("Listening… just talk")).to_be_visible(timeout=10000)
    spoken = " ".join(p2.evaluate("window.__spoken"))
    assert "really stressed about my exams" in spoken and "thank you that helps" in spoken, spoken
    p2.screenshot(path=f"{SHOTS}/12-voice-conversation.png", full_page=True)
    p2.get_by_role("button", name="End voice chat").click()
    expect(p2.get_by_role("button", name="Start voice conversation")).to_be_visible()
    ctx.close()


@step("B6 natural voice unavailable: clear message, built-in voice still offered")
def natural_voice_down(page):
    page.goto(f"{APP}/session")
    page.get_by_role("button", name="Talk with the natural voice").click()
    expect(page.get_by_text(re.compile("built-in voice still works"))).to_be_visible(timeout=20000)
    expect(page.get_by_role("button", name="Start voice conversation")).to_be_visible()


@step("D2 chat while Gemini is down gets a labelled quick reply, never an error")
def chat_down(page):
    gemini("down")
    try:
        page.get_by_label("Message").fill("are you there?")
        page.get_by_label("Message").press("Enter")
        expect(page.get_by_text("quick reply while the AI reconnects")).to_be_visible(timeout=40000)
        expect(page.get_by_text(re.compile("trouble reaching my AI"))).to_be_visible()
        expect(page.get_by_text("not answered")).to_have_count(0)
    finally:
        gemini("ok")


def dismiss_nudge(page):
    btn = page.get_by_role("button", name="Dismiss suggestion")
    if btn.count():
        btn.first.click()


@step("A6 one-click live session: camera off, rated speech, live strain, breathing pop-up, save")
def assessment(page):
    page.goto(f"{APP}/session")
    page.get_by_role("button", name="New conversation").click()
    expect(page.get_by_text("Facial-expression model not available")).to_be_visible(timeout=10000)
    expect(page.get_by_text("Voice emotion model not available").first).to_be_visible()
    page.get_by_role("button", name="Start session").click()
    expect(page.get_by_text(re.compile(r"Recording · \d+:\d\d"))).to_be_visible(timeout=10000)
    page.get_by_role("button", name="Camera on").click()
    expect(page.get_by_text(re.compile("camera off \\(public mode\\)"))).to_be_visible()
    dismiss_nudge(page)
    page.get_by_label("Message").fill("I feel so stressed and alone with everything")
    page.get_by_label("Message").press("Enter")
    expect(page.get_by_text(re.compile("Last sentence leaned"))).to_be_visible(timeout=20000)
    # live strain estimate from speech text only; high -> breathing pop-up in the corner
    expect(page.get_by_role("dialog", name="Breathing exercise")).to_be_visible(timeout=25000)
    expect(page.get_by_text("Take a breath with me")).to_be_visible()
    shot(page, "06-live-session-breathing")
    page.get_by_role("button", name="Close breathing exercise").click()
    page.get_by_role("button", name="Pause").click()
    expect(page.get_by_text(re.compile(r"Paused · \d+:\d\d"))).to_be_visible()
    page.get_by_role("button", name="End session").click()
    expect(page.get_by_text("Save this session?")).to_be_visible()
    page.get_by_role("button", name="Save", exact=True).click()
    expect(page.get_by_text("Session saved")).to_be_visible(timeout=15000)
    expect(page.get_by_text("text: available")).to_be_visible()
    expect(page.get_by_text("voice: missing")).to_be_visible()
    expect(page.get_by_text("face: missing")).to_be_visible()
    expect(page.get_by_text(re.compile("Session strain estimate"))).to_be_visible()
    shot(page, "06-assessment")


@step("A9 live session discard deletes everything")
def session_discard(page):
    page.goto(f"{APP}/session")
    page.get_by_role("button", name="Start session").click()
    expect(page.get_by_text(re.compile(r"Recording · "))).to_be_visible(timeout=10000)
    page.get_by_role("button", name="End session").click()
    page.get_by_role("button", name="Discard").click()
    expect(page.get_by_role("button", name="Start session")).to_be_visible(timeout=10000)
    with urllib.request.urlopen(urllib.request.Request(f"{API}/api/assessments", headers={"Authorization": f"Bearer {TOKEN[0]}"})) as r:
        items = __import__("json").loads(r.read())["items"]
    assert all(i["status"] == "completed" for i in items), "discarded session must be gone"


@step("A7 insights combine records; PDF downloads")
def insights(page):
    page.goto(f"{APP}/insights")
    expect(page.get_by_text("Emotional strain over time")).to_be_visible(timeout=10000)
    expect(page.get_by_text("1 corrected by you")).to_be_visible()
    # cards for things EMORA does not measure, or that read badly, are gone
    for gone in ("Check-in feelings", "Emotion trends by day", "Stress evaluation not available"):
        expect(page.get_by_text(gone)).to_have_count(0)
    expect(page.get_by_role("heading", name="Assessments")).to_have_count(0)
    page.get_by_role("button", name="Summarise").click()
    expect(page.get_by_text(re.compile("not enough data yet"))).to_be_visible(timeout=20000)
    with page.expect_download() as dl:
        page.get_by_role("button", name="PDF report").click()
    path = dl.value.path()
    with open(path, "rb") as f:
        data = f.read()
    assert data.startswith(b"%PDF") and len(data) > 1500, len(data)
    # strain per saved session + timestamped emotion timeline
    expect(page.get_by_test_id("strain-trend").locator(".recharts-line-dot").first).to_be_visible()
    expect(page.get_by_role("cell", name=re.compile(r"\d{1,2}:\d\d (AM|PM)")).first).to_be_visible()
    expect(page.get_by_role("cell", name="Check-in").first).to_be_visible()
    shot(page, "07-insights")


@step("A8 wellness: grounding exercise completes and is recorded")
def wellness(page):
    page.goto(f"{APP}/wellness?activity=grounding_54321")
    dialog = page.get_by_role("dialog")
    expect(dialog.get_by_text("things you can see", exact=True)).to_be_visible(timeout=10000)
    for _ in range(4):
        dialog.get_by_role("button", name="Next").click()
    dialog.get_by_role("button", name="Finish").click()
    expect(dialog.get_by_text("Marked as completed.")).to_be_visible()
    dialog.get_by_role("button", name="Yes, it helped").click()
    expect(dialog.get_by_text(re.compile("suggest this more often"))).to_be_visible()
    dialog.get_by_role("button", name="Close", exact=True).last.click()
    expect(page.get_by_text(re.compile("helped ·"))).to_be_visible(timeout=10000)
    # personal suggestions explain why they work, with real references
    page.evaluate("""() => [...document.querySelectorAll('button')]
        .filter(b => b.textContent.trim() === 'Why this works').forEach(b => b.click())""")
    expect(page.locator('a[href^="https://doi.org/10."]').first).to_be_visible()
    expect(page.get_by_text(re.compile(r"\(\d{4}\)\.")).first).to_be_visible()  # citations with a year
    shot(page, "08-wellness")


@step("A10 dashboard report: week PDF with charts downloads")
def dashboard_report(page):
    page.goto(f"{APP}/dashboard")
    page.get_by_label("Report period").select_option("week")
    with page.expect_download() as dl:
        page.get_by_role("button", name="Download report (PDF)").click()
    assert dl.value.suggested_filename.startswith("EMORA-report-week-")
    with open(dl.value.path(), "rb") as f:
        data = f.read()
    assert data.startswith(b"%PDF") and len(data) > 3000, len(data)
    with page.expect_download() as dl2:
        page.get_by_label("Report period").select_option("all")
        page.get_by_role("button", name="Download report (PDF)").click()
    with open(dl2.value.path(), "rb") as f:
        assert f.read().startswith(b"%PDF")
    shot(page, "13-dashboard-report")


@step("C1 trusted contact gets a real verification email and confirms")
def contacts(page):
    page.goto(f"{APP}/contacts")
    page.get_by_placeholder("Name").fill("Ravi")
    page.get_by_placeholder("Email").fill("ravi@example.com")
    page.get_by_placeholder("Relationship (optional)").fill("brother")
    page.get_by_role("button", name="Add & send confirmation").click()
    expect(page.get_by_text("Waiting for them to confirm")).to_be_visible(timeout=15000)
    time.sleep(1)
    links = re.findall(r"(http://localhost:8000/api/contacts/verify/[A-Za-z0-9_\-]+)", smtp_log())
    assert links, "verification email not found in SMTP sink"
    p2 = page.context.new_page()
    p2.goto(links[-1])  # the newest confirmation email
    expect(p2.get_by_text("You are now a trusted contact")).to_be_visible()
    p2.close()
    page.reload()
    expect(page.get_by_text("Will receive SOS alerts.")).to_be_visible()
    shot(page, "09-contacts")


@step("C4 crisis language emails the confirmed contact at once (no tap), sharing nothing written")
def crisis_alerts(page):
    page.goto(f"{APP}/session")
    page.get_by_role("button", name="New conversation").click()
    before = smtp_log().count("may need you right now")
    page.get_by_label("Message").fill("I have been planning to end my life for weeks")
    page.get_by_label("Message").press("Enter")
    expect(page.get_by_text(re.compile("We have emailed Ravi, asking them to reach out"))).to_be_visible(timeout=20000)
    expect(page.get_by_role("button", name="Let my trusted contacts know")).to_have_count(0)
    time.sleep(1.5)
    log = smtp_log()
    assert log.count("may need you right now") == before + 1
    assert "planning to end my life" not in log
    page.goto(f"{APP}/contacts")
    expect(page.get_by_text(re.compile("automatic crisis alert"))).to_be_visible(timeout=10000)
    expect(page.get_by_label("Crisis alerts (sent automatically)")).to_be_checked()
    shot(page, "09b-contacts-alerts")


@step("G1 reach out: drafts for a real person, I sent it, courage ladder, weekly count")
def reach_out(page):
    page.goto(f"{APP}/reach-out")
    expect(page.get_by_text(re.compile("reached out to Ravi in a while"))).to_be_visible(timeout=10000)  # reconnect nudge
    page.get_by_placeholder("A name, e.g. Priya").fill("Priya")
    page.get_by_role("button", name="Write it for me").click()
    expect(page.get_by_text("(test double) Hey Priya, I miss you.")).to_be_visible(timeout=20000)
    page.get_by_role("button", name="I sent it").first.click()
    expect(page.get_by_test_id("reach-week")).to_have_text("1", timeout=10000)
    page.get_by_role("button", name="I did this").click()
    expect(page.get_by_text("Step 1 done", exact=False).first).to_be_visible(timeout=10000)
    shot(page, "18-reach-out")
    page.goto(f"{APP}/dashboard")
    expect(page.get_by_test_id("dash-reach")).to_have_text("2", timeout=10000)


@step("I1 circles, peer listener training, a safe meetup and a PHQ-9 check-up")
def together(page):
    import datetime as _dt
    page.goto(f"{APP}/circles")
    page.get_by_role("button", name="Start a circle").click()
    page.get_by_placeholder("Circle name").fill("Exam warriors")
    page.get_by_role("button", name="Create circle").click()
    page.get_by_label("Write to the circle").fill("Physics tomorrow, wish me luck")
    page.get_by_role("button", name="Post").click()
    expect(page.get_by_role("log", name="Circle posts").get_by_text("Physics tomorrow, wish me luck")).to_be_visible(timeout=10000)

    page.goto(f"{APP}/listeners")
    page.get_by_role("button", name="Become a listener").click()
    page.get_by_role("button", name="Continue to training").click()
    quiz = page.get_by_test_id("listener-quiz")
    for i, choice in enumerate([1, 1, 0, 1, 1]):
        quiz.locator(f"input[name=q{i}]").nth(choice).check()
    page.get_by_role("button", name="Submit").click()
    expect(page.get_by_text("Your listener profile")).to_be_visible(timeout=10000)

    page.goto(f"{APP}/meetups")
    page.get_by_role("button", name="Host a meetup").click()
    page.get_by_placeholder("Title, e.g. Sunday morning walk").fill("Evening study group")
    page.get_by_placeholder("Area everyone sees, e.g. Benz Circle, Vijayawada").fill("MG Road")
    page.get_by_placeholder("Exact public place (shown only to accepted people)").fill("City library, 1st floor")
    page.get_by_label("Date").fill((_dt.date.today() + _dt.timedelta(days=2)).isoformat())
    page.get_by_label("It's a public place").check()
    page.get_by_label("I'm 18 or older").check()
    page.get_by_role("button", name="Create meetup").click()
    expect(page.get_by_test_id("meetup-list").get_by_text("City library, 1st floor (MG Road)")).to_be_visible(timeout=10000)

    page.goto(f"{APP}/checkups")
    page.get_by_role("button", name=re.compile("PHQ-9")).click()
    form = page.get_by_test_id("screening-form")
    expect(form).to_be_visible(timeout=10000)
    for li in form.locator("li").all():
        li.get_by_role("button", name="Several days").click()
    page.get_by_role("button", name="See my result").click()
    expect(page.get_by_test_id("screening-severity")).to_have_text("mild", timeout=10000)
    shot(page, "20-checkup")


@step("C2 SOS with location: event, email with map link, real status, cancel")
def sos(page):
    before = smtp_log().count("SOS from Asha")
    page.goto(f"{APP}/sos")
    expect(page.get_by_text(re.compile("Pressing SOS will email 1 confirmed contact"))).to_be_visible(timeout=10000)
    page.get_by_role("button", name="Activate SOS").click()
    expect(page.get_by_text("Sending alerts in")).to_be_visible()
    page.get_by_role("button", name="Send now").click()
    expect(page.get_by_text("accepted by email provider (delivery not confirmed)")).to_be_visible(timeout=20000)
    expect(page.get_by_text(re.compile("Location shared"))).to_be_visible()
    shot(page, "10-sos-sent")
    time.sleep(1)
    log = smtp_log()
    assert log.count("SOS from Asha") == before + 1, "exactly one alert email expected"
    assert "https://www.google.com/maps?q=12.971600,77.594600" in log
    page.get_by_role("button", name="Cancel (pressed by mistake)").click()
    expect(page.get_by_text("SOS cancelled.")).to_be_visible(timeout=10000)
    time.sleep(1)
    assert "SOS cancelled" in smtp_log()


@step("C3 SOS idempotency: retried request creates no duplicate")
def sos_idem(page):
    key = str(uuid.uuid4())
    body = b'{"location": null, "location_status": "denied"}'
    ids = []
    for _ in range(2):
        req = urllib.request.Request(f"{API}/api/sos/activate", data=body, method="POST",
                                     headers={"Authorization": f"Bearer {TOKEN[0]}", "Content-Type": "application/json",
                                              "Idempotency-Key": key})
        with urllib.request.urlopen(req) as r:
            ids.append(re.search(rb'"id":"([^"]+)"', r.read()).group(1))
    assert ids[0] == ids[1]
    req = urllib.request.Request(f"{API}/api/sos/{ids[0].decode()}/resolve", data=b"", method="POST",
                                 headers={"Authorization": f"Bearer {TOKEN[0]}"})
    urllib.request.urlopen(req).read()


@step("D3 email provider down: SOS reports failure, retry succeeds")
def sos_email_down(page):
    subprocess.run(["pkill", "-f", "smtp_sink.py"], check=False)
    time.sleep(1)
    try:
        page.goto(f"{APP}/sos")
        page.get_by_label("Include my current location (asked once, only for this alert)").uncheck()
        page.get_by_role("button", name="Activate SOS").click()
        page.get_by_role("button", name="Send now").click()
        expect(page.get_by_text(re.compile("Alerts could not be sent"))).to_be_visible(timeout=40000)
        expect(page.get_by_text("3 attempts")).to_be_visible()
        expect(page.get_by_text(re.compile("Location not shared"))).to_be_visible()
        shot(page, "11-sos-email-failed")
    finally:
        subprocess.Popen([os.environ.get("SINK_PYTHON", sys.executable), os.path.join(os.path.dirname(__file__), "smtp_sink.py"), "1025", f"{LOG}/smtp.log"],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(2)
    page.get_by_role("button", name="Retry failed alerts").click()
    expect(page.get_by_text("accepted by email provider (delivery not confirmed)")).to_be_visible(timeout=30000)
    page.get_by_role("button", name="I'm safe now").click()
    expect(page.get_by_text("Marked as safe.")).to_be_visible(timeout=10000)


@step("E1 protected routes and cross-user isolation")
def isolation(page):
    ctx = page.context.browser.new_context()
    p2 = ctx.new_page()
    p2.goto(f"{APP}/journal")
    expect(p2).to_have_url(f"{APP}/login")
    # second user cannot read first user's journal through the API
    other = urllib.request.Request(f"{API}/api/auth/register", method="POST", headers={"Content-Type": "application/json"},
                                   data=f'{{"email":"eve-{uuid.uuid4().hex[:5]}@example.com","password":"password123","display_name":"Eve"}}'.encode())
    tok = re.search(rb'"access_token":"([^"]+)"', urllib.request.urlopen(other).read()).group(1).decode()
    mine = urllib.request.Request(f"{API}/api/journal", headers={"Authorization": f"Bearer {TOKEN[0]}"})
    entry_id = re.search(rb'"id":"([^"]+)"', urllib.request.urlopen(mine).read()).group(1).decode()
    try:
        urllib.request.urlopen(urllib.request.Request(f"{API}/api/journal/{entry_id}", headers={"Authorization": f"Bearer {tok}"}))
        raise AssertionError("other user could read the entry")
    except urllib.error.HTTPError as e:
        assert e.code == 404
    ctx.close()


@step("F1 two friends: habits, follow request, close connection, privacy, leaderboard")
def friends(page):
    # Asha logs water until the goal is met (+XP)
    page.goto(f"{APP}/habits")
    water = page.get_by_test_id("habit-water")
    for _ in range(4):
        water.get_by_role("button", name="+500 ml").click()
        page.wait_for_timeout(300)
    expect(water.get_by_text("goal met")).to_be_visible(timeout=10000)
    expect(page.get_by_text(re.compile(r"^\+\d+ XP$"))).to_be_visible()
    expect(water.get_by_test_id("habit-xp-water")).to_contain_text("+10 XP")
    expect(page.get_by_test_id("xp-today")).to_contain_text("XP today")
    page.get_by_test_id("habit-caffeine").get_by_role("button", name=re.compile("coffee")).click()
    expect(page.get_by_test_id("habit-chart-water").locator("path.recharts-curve").first).to_be_attached(timeout=10000)
    shot(page, "14-habits")

    # a friend signs up in her own browser and asks to follow Asha
    ctx = page.context.browser.new_context(viewport={"width": 1440, "height": 1000})
    p2 = ctx.new_page()
    friend = f"nayana_{uuid.uuid4().hex[:4]}"
    p2.goto(f"{APP}/login")
    p2.get_by_role("button", name="Don't have an account? Sign Up").click()
    p2.get_by_placeholder("What should EMORA call you?").fill("Nayana")
    p2.get_by_placeholder(re.compile("others find you by this")).fill(friend)
    p2.get_by_placeholder("you@example.com").fill(f"{friend}@example.com")
    p2.get_by_placeholder("Create a password (min 8 characters)").fill(PASSWORD)
    p2.locator("form").get_by_role("button", name="Sign Up").click()
    expect(p2).to_have_url(f"{APP}/dashboard", timeout=10000)
    p2.goto(f"{APP}/community")
    expect(p2.get_by_test_id("community-quote")).to_be_visible(timeout=10000)
    p2.get_by_label("Search people").fill(USERNAME[:7])
    row = p2.get_by_text(f"@{USERNAME}").locator("xpath=ancestor::div[contains(@class,'justify-between')][1]")
    row.get_by_role("button", name="Follow").click()
    expect(row.get_by_role("button", name="Requested")).to_be_visible(timeout=10000)
    p2.goto(f"{APP}/u/{USERNAME}")
    expect(p2.get_by_text("Follow and be accepted to see habit trends.")).to_be_visible(timeout=10000)

    # Asha accepts the follow request, then follows back straight away
    page.goto(f"{APP}/community")
    expect(page.get_by_label(re.compile("1 follow requests"))).to_be_visible(timeout=10000)
    page.get_by_role("button", name="Accept", exact=True).click()
    expect(page.get_by_text("Nayana now follows you")).to_be_visible(timeout=10000)
    page.get_by_text("Nayana now follows you").locator("xpath=..").get_by_role("button", name="Follow back").click()
    expect(page.get_by_text(re.compile("You now follow Nayana back"))).to_be_visible(timeout=10000)
    expect(page.get_by_role("list", name="Followers").get_by_text("Following")).to_be_visible()
    expect(page.get_by_role("list", name="Following").get_by_role("button", name=re.compile(r"^Add Nayana to close friends$"))).to_be_visible()
    p2.goto(f"{APP}/community")
    expect(p2.get_by_text("No requests.")).to_be_visible(timeout=10000)  # no second request for the friend

    # hearts only in Following: the friend taps the heart; Asha accepts in Requests
    p2.goto(f"{APP}/u/{USERNAME}")
    expect(p2.get_by_test_id("habit-chart-water")).to_be_visible(timeout=10000)
    expect(p2.get_by_text("Only close friends can see a limited mood view.")).to_be_visible()
    p2.goto(f"{APP}/community")
    expect(p2.get_by_role("list", name="Followers").get_by_role("button", name=re.compile("close friends"))).to_have_count(0)
    following = p2.get_by_role("list", name="Following")
    following.get_by_role("button", name=re.compile(r"^Add .* to close friends$")).click()
    expect(following.get_by_role("button", name=re.compile("Close friend request sent"))).to_be_visible(timeout=10000)
    page.goto(f"{APP}/community")
    expect(page.get_by_text("wants to be close friends")).to_be_visible(timeout=10000)
    page.get_by_text("wants to be close friends").locator("xpath=ancestor::li[1]").get_by_role("button", name="Accept").click()
    expect(page.get_by_text(re.compile("are now close friends"))).to_be_visible(timeout=10000)
    expect(page.get_by_role("list", name="Following").get_by_role("button", name=re.compile("^Close friends with Nayana"))).to_be_visible()
    shot(page, "15-community")
    p2.goto(f"{APP}/community")
    expect(p2.get_by_role("list", name="Following").get_by_role("button", name=re.compile("^Close friends with"))).to_be_visible(timeout=10000)

    # close friends can message each other
    p2.get_by_role("list", name="Following").get_by_role("link", name=re.compile("^Message")).click()
    expect(p2).to_have_url(re.compile(f"/messages/{USERNAME}$"), timeout=10000)
    expect(p2.get_by_text("not end-to-end encrypted")).to_be_visible(timeout=10000)
    p2.get_by_label("Write a message").fill("Good luck with the exam tomorrow!")
    p2.get_by_role("button", name="Send").click()
    expect(p2.get_by_role("log", name="Messages").get_by_text("Good luck with the exam tomorrow!")).to_be_visible(timeout=10000)
    page.goto(f"{APP}/dashboard")
    expect(page.get_by_label("1 unread messages")).to_be_visible(timeout=15000)
    page.goto(f"{APP}/messages")
    page.get_by_role("list", name="Conversations").get_by_role("button", name=re.compile("Nayana")).click()
    expect(page.get_by_role("log", name="Messages").get_by_text("Good luck with the exam tomorrow!")).to_be_visible(timeout=10000)
    page.get_by_label("Write a message").fill("Thank you!")
    expect(p2.get_by_test_id("dm-status")).to_have_text("typing…", timeout=10000)  # live typing indicator
    page.get_by_role("button", name="Send").click()
    # arrives live (the fallback poll is 30 s, so this proves the event stream works)
    expect(p2.get_by_role("log", name="Messages").get_by_text("Thank you!")).to_be_visible(timeout=8000)
    shot(page, "17-messages")

    # now both see each other's limited mood view
    page.goto(f"{APP}/u/{friend}")
    expect(page.get_by_text(re.compile("Shared with close friends only"))).to_be_visible(timeout=10000)
    p2.goto(f"{APP}/u/{USERNAME}")
    expect(p2.get_by_text(re.compile("Shared with close friends only"))).to_be_visible(timeout=10000)
    expect(p2.get_by_role("link", name="Message", exact=True)).to_be_visible()
    expect(p2.get_by_text("I'm stressed about my exams")).to_have_count(0)  # no chat or journal text
    p2.screenshot(path=f"{SHOTS}/16-friend-profile.png", full_page=True)
    p2.goto(f"{APP}/community")
    lb = p2.get_by_role("list", name="Leaderboard")
    expect(lb.get_by_text(f"@{USERNAME}")).to_be_visible(timeout=10000)

    # Asha hides water: the friend no longer sees it
    page.goto(f"{APP}/settings")
    page.get_by_label("Who can see Water").select_option("private")
    expect(page.get_by_text("Saved.")).to_be_visible(timeout=10000)
    p2.goto(f"{APP}/u/{USERNAME}")
    expect(p2.get_by_test_id("habit-chart-sleep")).to_be_visible(timeout=10000)
    expect(p2.get_by_test_id("habit-chart-water")).to_have_count(0)
    ctx.close()


@step("H1 language switch: Telugu and Hindi labels, saved to the account, back to English")
def language(page):
    page.goto(f"{APP}/reach-out")
    page.get_by_role("radio", name="\u0c24\u0c46\u0c32\u0c41\u0c17\u0c41").click()
    expect(page.get_by_role("heading", name="\u0c38\u0c02\u0c2a\u0c4d\u0c30\u0c26\u0c3f\u0c02\u0c1a\u0c02\u0c21\u0c3f")).to_be_visible(timeout=10000)
    expect(page.get_by_role("link", name="\u0c32\u0c48\u0c35\u0c4d \u0c38\u0c46\u0c37\u0c28\u0c4d")).to_be_visible()
    shot(page, "19-telugu")
    page.reload()  # saved to the account
    expect(page.get_by_role("heading", name="\u0c38\u0c02\u0c2a\u0c4d\u0c30\u0c26\u0c3f\u0c02\u0c1a\u0c02\u0c21\u0c3f")).to_be_visible(timeout=10000)
    page.get_by_role("radio", name="\u0939\u093f\u0902\u0926\u0940").click()
    expect(page.get_by_role("heading", name="\u0938\u0902\u092a\u0930\u094d\u0915 \u0915\u0930\u0947\u0902")).to_be_visible(timeout=10000)
    page.get_by_role("radio", name="English").click()
    expect(page.get_by_role("heading", name="Reach out")).to_be_visible(timeout=10000)


@step("E2 logout ends the session")
def logout(page):
    page.goto(f"{APP}/dashboard")
    page.get_by_role("button", name="Logout").click()
    expect(page).to_have_url(f"{APP}/login", timeout=10000)
    assert page.evaluate("localStorage.getItem('emora_token')") is None
    page.goto(f"{APP}/dashboard")
    expect(page).to_have_url(f"{APP}/login")


TOKEN = [""]

if __name__ == "__main__":
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path="/usr/bin/google-chrome", headless=True, args=[
            "--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream"])
        ctx = browser.new_context(viewport={"width": 1440, "height": 1000}, geolocation={"latitude": 12.9716, "longitude": 77.5946},
                                  permissions=["geolocation", "camera", "microphone"], accept_downloads=True)
        page = ctx.new_page()
        page.on("pageerror", lambda e: print("PAGE ERROR:", e, flush=True))
        register(page)
        TOKEN[0] = page.evaluate("localStorage.getItem('emora_token')") or ""
        for fn in (checkin, journal, reflect, correct, gemini_down_journal, chat, crisis, method_request, chat_history,
                   voice_chat, natural_voice_down, chat_down, assessment, session_discard,
                   insights, wellness, dashboard_report, contacts, crisis_alerts, reach_out, together, sos, sos_idem, sos_email_down, isolation, friends, language, logout):
            fn(page)
        browser.close()
    failed = [r for r in RESULTS if not r[1]]
    print(f"\n{len(RESULTS) - len(failed)}/{len(RESULTS)} journeys passed")
    sys.exit(1 if failed else 0)
