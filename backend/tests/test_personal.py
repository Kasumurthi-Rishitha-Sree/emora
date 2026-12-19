from types import SimpleNamespace

from app.services import personal
from app.services.fusion import fuse


def _mods(face=None, text=None, voice=None):
    def m(p):
        return {"status": "ok", "probabilities": p, "confidence": 0.9, "quality": 1.0} if p else None
    return {"face": m(face), "text": m(text), "voice": m(voice)}


NEUTRAL = {"angry": 0, "fear": 0, "happy": 0, "neutral": 1.0, "sad": 0}
SAD = {"angry": 0, "fear": 0.1, "happy": 0, "neutral": 0, "sad": 0.9}
HAPPY = {"angry": 0, "fear": 0, "happy": 1.0, "neutral": 0, "sad": 0}


def _session(score, face=None, text=None):
    return SimpleNamespace(id="x", consolidated={"strain": {"score": score}, "modalities": _mods(face, text)})


def test_masking_detected_and_words_win():
    mods = _mods(face=NEUTRAL, text=SAD)
    factors, dis = personal.factors_for(mods, {})
    assert dis["kind"] == "masking" and factors["face"] == 0.3
    plain = fuse(mods)["probabilities"]["sad"]
    personalised = fuse(mods, factors)["probabilities"]["sad"]
    assert personalised > plain + 0.2  # the words now decide


def test_happy_tears_trust_the_words():
    _, dis = personal.factors_for(_mods(face=SAD, text=HAPPY), {})
    assert dis["kind"] == "happy_words"


def test_agreeing_signals_are_left_alone():
    factors, dis = personal.factors_for(_mods(face=SAD, text=SAD), {})
    assert dis is None and factors == {}


def test_always_neutral_face_gets_less_weight():
    past = [_session(20, face=NEUTRAL) for _ in range(5)]
    sig = personal.signal_factors(past)
    assert sig["face"]["factor"] == personal.FACTOR_FLOOR and "changes little" in sig["face"]["message"]


def test_baseline_needs_three_sessions_and_compares():
    assert personal.baseline([_session(30), _session(40)]) is None
    base = personal.baseline([_session(30), _session(40), _session(35)])
    assert base["usual"] == 35 and base["spread"] == 8
    assert personal.compare(62, base)["position"] == "above"
    assert personal.compare(38, base)["position"] == "within"
    assert personal.compare(10, base)["position"] == "below"
