"""Wellness activities: what they are, when they fit, why they work, and where the evidence comes from.

Every reference below was checked against PubMed / the publisher (December 2026). "why" is written in plain
language and stays within what the cited work supports; where evidence for the exact exercise is limited,
the note says so.
"""


def _doi(d: str) -> str:
    return f"https://doi.org/{d}"


def paper(citation: str, doi: str) -> dict:
    return {"type": "paper", "citation": citation, "url": _doi(doi)}


def book(citation: str) -> dict:
    return {"type": "book", "citation": citation, "url": None}


def report(citation: str, url: str) -> dict:
    return {"type": "report", "citation": citation, "url": url}


ZACCARO = paper("Zaccaro A. et al. (2018). How breath-control can change your life: a systematic review on "
                "psycho-physiological correlates of slow breathing. Frontiers in Human Neuroscience, 12, 353.",
                "10.3389/fnhum.2018.00353")
BALBAN = paper("Balban M.Y. et al. (2023). Brief structured respiration practices enhance mood and reduce "
               "physiological arousal. Cell Reports Medicine, 4(1), 100895.", "10.1016/j.xcrm.2022.100895")
NESTOR = book("Nestor J. (2020). Breath: The New Science of a Lost Art. Riverhead Books.")
HOFMANN = paper("Hofmann S.G., Sawyer A.T., Witt A.A., Oh D. (2010). The effect of mindfulness-based therapy on anxiety "
                "and depression: a meta-analytic review. Journal of Consulting and Clinical Psychology, 78(2), 169-183.",
                "10.1037/a0018555")
KHOURY = paper("Khoury B., Sharma M., Rush S.E., Fournier C. (2015). Mindfulness-based stress reduction for healthy "
               "individuals: a meta-analysis. Journal of Psychosomatic Research, 78(6), 519-528.",
               "10.1016/j.jpsychores.2015.03.009")
KABAT_ZINN = book("Kabat-Zinn J. (2013). Full Catastrophe Living (revised edition). Bantam Books.")
LINEHAN = book("Linehan M.M. (2014). DBT Skills Training Manual (2nd ed.). Guilford Press.")
MANZONI = paper("Manzoni G.M., Pagnini F., Castelnuovo G., Molinari E. (2008). Relaxation training for anxiety: a "
                "ten-years systematic review with meta-analysis. BMC Psychiatry, 8, 41.", "10.1186/1471-244X-8-41")
JACOBSON = book("Jacobson E. (1938). Progressive Relaxation (2nd ed.). University of Chicago Press.")
ALBULESCU = paper("Albulescu P. et al. (2022). \"Give me a break!\" A systematic review and meta-analysis on the efficacy "
                  "of micro-breaks for increasing well-being and performance. PLOS ONE, 17(8), e0272460.",
                  "10.1371/journal.pone.0272460")
SINGH = paper("Singh B. et al. (2023). Effectiveness of physical activity interventions for improving depression, "
              "anxiety and distress: an overview of systematic reviews. British Journal of Sports Medicine, 57(18), "
              "1203-1209.", "10.1136/bjsports-2022-106195")
MCGONIGAL = book("McGonigal K. (2019). The Joy of Movement. Avery.")
PENNEBAKER = paper("Pennebaker J.W., Beall S.K. (1986). Confronting a traumatic event: toward an understanding of "
                   "inhibition and disease. Journal of Abnormal Psychology, 95(3), 274-281.", "10.1037/0021-843X.95.3.274")
FRATTAROLI = paper("Frattaroli J. (2006). Experimental disclosure and its moderators: a meta-analysis. Psychological "
                   "Bulletin, 132(6), 823-865.", "10.1037/0033-2909.132.6.823")
OPENING_UP = book("Pennebaker J.W., Smyth J.M. (2016). Opening Up by Writing It Down (3rd ed.). Guilford Press.")
LIEBERMAN = paper("Lieberman M.D. et al. (2007). Putting feelings into words: affect labeling disrupts amygdala activity "
                  "in response to affective stimuli. Psychological Science, 18(5), 421-428.",
                  "10.1111/j.1467-9280.2007.01916.x")
SELIGMAN = paper("Seligman M.E.P., Steen T.A., Park N., Peterson C. (2005). Positive psychology progress: empirical "
                 "validation of interventions. American Psychologist, 60(5), 410-421.", "10.1037/0003-066X.60.5.410")
EMMONS = paper("Emmons R.A., McCullough M.E. (2003). Counting blessings versus burdens: an experimental investigation "
               "of gratitude and subjective well-being in daily life. Journal of Personality and Social Psychology, "
               "84(2), 377-389.", "10.1037/0022-3514.84.2.377")
FLOURISH = book("Seligman M.E.P. (2011). Flourish. Free Press.")
MACBETH = paper("MacBeth A., Gumley A. (2012). Exploring compassion: a meta-analysis of the association between "
                "self-compassion and psychopathology. Clinical Psychology Review, 32(6), 545-552.",
                "10.1016/j.cpr.2012.06.003")
NEFF_BOOK = book("Neff K. (2011). Self-Compassion: The Proven Power of Being Kind to Yourself. William Morrow.")
HOLT_LUNSTAD = paper("Holt-Lunstad J., Smith T.B., Layton J.B. (2010). Social relationships and mortality risk: a "
                     "meta-analytic review. PLoS Medicine, 7(7), e1000316.", "10.1371/journal.pmed.1000316")
MURTHY = book("Murthy V.H. (2020). Together: The Healing Power of Human Connection in a Sometimes Lonely World. "
              "Harper Wave.")
ARMSTRONG = paper("Armstrong L.E. et al. (2012). Mild dehydration affects mood in healthy young women. Journal of "
                  "Nutrition, 142(2), 382-388.", "10.3945/jn.111.142000")
WHO_2022 = report("World Health Organization (2022). World mental health report: transforming mental health for all.",
                  "https://www.who.int/publications/i/item/9789240049338")

ACTIVITIES: dict[str, dict] = {
    "box_breathing": {
        "title": "Box breathing", "category": "breathing", "minutes": 2,
        "description": "Breathe in for 4, hold for 4, out for 4, hold for 4. Slows things down when your mind is racing.",
        "triggers": {"anxious", "stressed", "overwhelmed", "nervous", "afraid", "fear", "angry", "worried", "frustrated"},
        "why": "Breathing slowly, at well under 10 breaths a minute, shifts the nervous system towards its calming "
               "(parasympathetic) side: heart rate settles and heart-rate variability rises. Reviews link slow "
               "breathing with feeling more relaxed and less anxious or angry.",
        "references": [ZACCARO, BALBAN, NESTOR],
    },
    "cyclic_sighing": {
        "title": "Cyclic sighing", "category": "breathing", "minutes": 5,
        "description": "Breathe in through the nose, take a second short sip of air on top, then let it all out slowly "
                       "through the mouth. Repeat for a few minutes, keeping the out-breath long.",
        "triggers": {"anxious", "stressed", "overwhelmed", "nervous", "afraid", "fear", "sad"},
        "why": "In a one-month randomised study, five minutes a day of this exhale-focused breathing improved mood and "
               "lowered breathing rate more than the same time spent in mindfulness meditation. Long out-breaths are "
               "what slow the body down.",
        "references": [BALBAN, ZACCARO],
    },
    "grounding_54321": {
        "title": "5-4-3-2-1 grounding", "category": "grounding", "minutes": 3,
        "description": "Notice 5 things you see, 4 you can touch, 3 you hear, 2 you smell and 1 you taste.",
        "triggers": {"anxious", "overwhelmed", "afraid", "fear", "numb", "confused", "nervous"},
        "why": "Moving attention to what your senses are picking up right now interrupts spiralling thoughts and brings "
               "you back to the present. It is a distress-tolerance and mindfulness skill used in therapy; research on "
               "this exact exercise is limited, so the references cover the approach it comes from.",
        "references": [LINEHAN, HOFMANN],
    },
    "mindful_minute": {
        "title": "One mindful minute", "category": "mindfulness", "minutes": 1,
        "description": "Sit still for a minute and gently notice your breath and body without judging anything.",
        "triggers": {"stressed", "irritated", "frustrated", "worried", "restless", "anxious"},
        "why": "Mindfulness practice trains you to notice thoughts and feelings without getting carried away by them. "
               "Meta-analyses find moderate reductions in stress, anxiety and low mood, in both healthy people and "
               "clinical groups. Even a minute is practice of the same skill.",
        "references": [KHOURY, HOFMANN, KABAT_ZINN],
    },
    "progressive_muscle_relaxation": {
        "title": "Progressive muscle relaxation", "category": "relaxation", "minutes": 8,
        "description": "Tense one muscle group for about 5 seconds, then release for 10 and notice the difference. Work "
                       "from your feet up to your face.",
        "triggers": {"anxious", "stressed", "tense", "restless", "worried", "overwhelmed"},
        "why": "Tensing and then releasing muscles teaches the body what letting go feels like and lowers physical "
               "arousal. Relaxation training, including this method, shows a medium-sized reduction in anxiety across "
               "studies.",
        "references": [MANZONI, JACOBSON],
    },
    "stretch_break": {
        "title": "Gentle stretch", "category": "stretching", "minutes": 3,
        "description": "Neck rolls, shoulder shrugs and a slow forward fold to release tension you may be holding.",
        "triggers": {"tired", "stressed", "bored", "irritated", "tense"},
        "why": "Short breaks of up to 10 minutes reliably boost energy and reduce fatigue. Gentle movement also releases "
               "muscle tension that builds up when you are stressed or sitting for long.",
        "references": [ALBULESCU],
    },
    "brisk_walk": {
        "title": "A 10-minute brisk walk", "category": "movement", "minutes": 10,
        "description": "Walk at a pace where you can talk but not sing, outside if you can.",
        "triggers": {"sad", "low", "tired", "stressed", "frustrated", "angry", "restless", "bored"},
        "why": "Across more than a thousand trials, physical activity had medium-sized effects on symptoms of "
               "depression, anxiety and distress, and programmes of 12 weeks or less worked best. Moving also gives "
               "restless or angry energy somewhere to go.",
        "references": [SINGH, MCGONIGAL],
    },
    "journaling_prompt": {
        "title": "Write it out", "category": "journaling", "minutes": 5,
        "description": "Open your journal and write freely for five minutes. Try: 'What is weighing on me right now?'",
        "triggers": {"sad", "confused", "disappointed", "hurt", "lonely", "overwhelmed", "guilty", "ashamed", "grieving"},
        "why": "Writing about your thoughts and feelings helps you make sense of them and stop holding them in. Across 146 "
               "randomised studies, this kind of expressive writing has a small but real benefit for wellbeing.",
        "references": [PENNEBAKER, FRATTAROLI, OPENING_UP],
        "link": "/journal",
    },
    "name_the_feeling": {
        "title": "Name the feeling", "category": "awareness", "minutes": 2,
        "description": "Pause and find the most precise word for what you feel: not just 'bad' but 'disappointed', "
                       "'embarrassed' or 'drained'. Say or write it.",
        "triggers": {"angry", "frustrated", "irritated", "overwhelmed", "confused", "upset", "anxious"},
        "why": "Putting a feeling into words calms the brain's alarm system: in brain-imaging studies, labelling emotions "
               "reduced amygdala activity and engaged regions that regulate emotion.",
        "references": [LIEBERMAN],
    },
    "positive_reflection": {
        "title": "Three good things", "category": "positive_reflection", "minutes": 3,
        "description": "Write down three things that went okay today, however small, and why they mattered.",
        "triggers": {"sad", "disappointed", "ashamed", "guilty", "grateful", "content", "hopeful", "low"},
        "why": "In a randomised trial, writing down three good things each night for a week increased happiness and "
               "reduced depressive symptoms for up to six months. Noticing what went well balances the mind's natural "
               "focus on problems.",
        "references": [SELIGMAN, EMMONS, FLOURISH],
        "link": "/journal",
    },
    "self_compassion_break": {
        "title": "Self-compassion break", "category": "self_compassion", "minutes": 3,
        "description": "Say to yourself: 'This is a hard moment. Others feel this too. May I be kind to myself.' Put a "
                       "hand on your chest if that feels okay.",
        "triggers": {"ashamed", "guilty", "disappointed", "embarrassed", "hurt", "sad", "lonely"},
        "why": "Treating yourself as you would a good friend reduces harsh self-criticism. People with more "
               "self-compassion have substantially lower levels of depression, anxiety and stress.",
        "references": [MACBETH, NEFF_BOOK],
    },
    "short_break": {
        "title": "Take a short break", "category": "break", "minutes": 10,
        "description": "Step away from the screen for ten minutes. Walk, look outside, or just rest your eyes.",
        "triggers": {"tired", "overwhelmed", "stressed", "frustrated", "bored"},
        "why": "Micro-breaks of 10 minutes or less increase energy and reduce fatigue; longer breaks help more after "
               "demanding work.",
        "references": [ALBULESCU],
    },
    "drink_water": {
        "title": "Have a glass of water", "category": "simple_care", "minutes": 1,
        "description": "A small physical reset: drink some water and take a couple of slow breaths.",
        "triggers": {"tired"},
        "why": "Even mild dehydration, around 1.5% of body water, has been linked with lower mood, more fatigue and "
               "poorer concentration. It is a small effect, but an easy reset.",
        "references": [ARMSTRONG],
    },
    "talk_to_emora": {
        "title": "Talk it through with EMORA", "category": "conversation", "minutes": 5,
        "description": "Sometimes putting feelings into words helps. EMORA can just listen if you prefer.",
        "triggers": {"lonely", "sad", "confused", "hurt", "worried"},
        "why": "Saying what you feel out loud, to anyone or anything, is a form of affect labelling that can take the "
               "edge off strong emotions. EMORA is not a substitute for people or professional care.",
        "references": [LIEBERMAN],
        "link": "/session",
    },
    "contact_trusted_person": {
        "title": "Reach out to someone you trust", "category": "connection", "minutes": 5,
        "description": "Send a message or call a friend or family member. You do not have to explain everything.",
        "triggers": {"lonely", "grieving", "hurt", "sad"},
        "why": "Close relationships are one of the strongest protective factors for health: across 148 studies, people "
               "with stronger social ties had a 50% higher likelihood of survival. A short message is a start.",
        "references": [HOLT_LUNSTAD, MURTHY],
    },
    "professional_support": {
        "title": "Consider talking to a professional", "category": "professional", "minutes": 0,
        "description": "If difficult feelings keep coming back, a counsellor can help. Tele-MANAS (14416) is free and 24x7.",
        "triggers": set(),
        "why": "Effective help for persistent low mood and anxiety exists, yet the WHO reports that only about one in "
               "three people with depression receive formal care. Talking to a trained professional is the most "
               "reliable next step when difficult feelings keep coming back.",
        "references": [WHO_2022],
        "link": "/consultation",
    },
}
DEFAULT_SET = ["box_breathing", "mindful_minute", "journaling_prompt", "stretch_break"]
