import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from 'react';
import { usersApi } from '../api';
import { useAuth } from './AuthContext';

/** EMORA speaks English, Telugu and Hindi. Strings without a translation fall back to English. */
export type Lang = 'en' | 'te' | 'hi';
export const LANGS: { id: Lang; label: string; short: string; speech: string }[] = [
  { id: 'en', label: 'English', short: 'EN', speech: 'en-IN' },
  { id: 'te', label: '\u0c24\u0c46\u0c32\u0c41\u0c17\u0c41', short: '\u0c24\u0c46', speech: 'te-IN' },
  { id: 'hi', label: '\u0939\u093f\u0902\u0926\u0940', short: '\u0939\u093f', speech: 'hi-IN' },
];

type Dict = Record<string, string>;

const en: Dict = {
  'nav.groupMe': 'Me', 'nav.groupWellbeing': 'Wellbeing', 'nav.groupPeople': 'People',
  'nav.dashboard': 'Dashboard', 'nav.journal': 'Journal', 'nav.session': 'Live session', 'nav.habits': 'Habits',
  'nav.wellness': 'Wellness', 'nav.insights': 'Insights', 'nav.reachOut': 'Reach out', 'nav.community': 'Community',
  'nav.messages': 'Messages', 'nav.support': 'Support', 'nav.circles': 'Circles', 'nav.listeners': 'Peer listeners', 'nav.meetups': 'Meetups', 'nav.checkups': 'Check-ups', 'nav.contacts': 'Trusted contacts', 'nav.settings': 'Settings',
  logout: 'Logout', language: 'Language',
  'greet.morning': 'Good morning', 'greet.afternoon': 'Good afternoon', 'greet.evening': 'Good evening',
  'dash.subtitle': 'Check in, start a live session, and keep your safety net ready.',
  'dash.howFeeling': 'How are you feeling?', 'dash.checkAgain': 'Check in again', 'dash.liveSession': 'Live session',
  'dash.liveIntro': 'Talk for a few minutes with the camera on. EMORA reads your face, voice and words and estimates your emotional strain.',
  'dash.startSession': 'Start a live session', 'dash.lastSession': 'Last session', 'dash.safetyNet': 'Safety net',
  'dash.manageContacts': 'Manage trusted contacts', 'dash.reached': 'Reached out this week',
  'dash.reachedTimes': 'times you reached out to someone', 'dash.reachedTime': 'time you reached out to someone',
  'dash.helpSay': 'Help me say it',
  'session.title': 'Live session', 'session.start': 'Start session', 'session.talk': 'Talk to EMORA',
  'session.strain': 'Emotional strain', 'session.face': 'Face',
  'chat.placeholder': 'Type your message...',
  'sos.subtitle': 'Alert your confirmed trusted contacts by email. EMORA is not an emergency service.',
  'login.login': 'Login', 'login.signup': 'Sign Up', 'login.welcome': 'Welcome back', 'login.create': 'Create your account',
  'reach.title': 'Reach out', 'reach.subtitle': 'Small steps towards the people around you. EMORA helps with the words; you send them.',
  'reach.helpSay': 'Help me say it', 'reach.who': 'Who is it for?', 'reach.whoPh': 'A name, e.g. Priya', 'reach.lang': 'Language',
  'reach.what': 'What do you want to say? (optional)',
  'reach.whatPh': "e.g. I've been feeling low with exams and haven't talked to anyone",
  'tone.gentle': 'Gentle', 'tone.direct': 'Honest', 'tone.light': 'Light',
  'reach.write': 'Write it for me', 'reach.writing': 'Writing\u2026', 'reach.copy': 'Copy', 'reach.copied': 'Copied',
  'reach.whatsapp': 'Open in WhatsApp', 'reach.sent': 'I sent it', 'reach.thisWeek': 'This week',
  'reach.success': 'This is what EMORA counts as success: time with people, not time with the AI.',
  'reach.reconnect': 'Reconnect', 'reach.done': 'Done', 'reach.ladder': 'Courage ladder',
  'reach.ladderIntro': 'Five small steps. Each one makes the next easier. Mark a step when you have done it.',
  'reach.step': 'Step', 'reach.didThis': 'I did this',
  'reach.nudge': "You haven't reached out to {name} in a while. Say hi?",
  'reach.templateNote': 'The AI is busy, so these are ready-made messages. Edit them to sound like you.',
};

const te: Dict = {
  'nav.groupMe': '\u0c28\u0c47\u0c28\u0c41', 'nav.groupWellbeing': '\u0c36\u0c4d\u0c30\u0c47\u0c2f\u0c38\u0c4d\u0c38\u0c41', 'nav.groupPeople': '\u0c35\u0c4d\u0c2f\u0c15\u0c4d\u0c24\u0c41\u0c32\u0c41',
  'nav.dashboard': 'డాష్‌బోర్డ్', 'nav.journal': 'డైరీ', 'nav.session': 'లైవ్ సెషన్', 'nav.habits': 'అలవాట్లు',
  'nav.wellness': 'వెల్‌నెస్', 'nav.insights': 'విశ్లేషణ', 'nav.reachOut': 'సంప్రదించండి', 'nav.community': 'కమ్యూనిటీ',
  'nav.messages': 'మెసేజ్‌లు', 'nav.support': 'సహాయం', 'nav.circles': 'సర్కిల్స్', 'nav.listeners': 'వినే స్నేహితులు', 'nav.meetups': 'కలయికలు', 'nav.checkups': 'చెకప్‌లు', 'nav.contacts': 'నమ్మకమైన వ్యక్తులు', 'nav.settings': 'సెట్టింగ్స్',
  logout: 'లాగ్ అవుట్', language: 'భాష',
  'greet.morning': 'శుభోదయం', 'greet.afternoon': 'నమస్కారం', 'greet.evening': 'శుభ సాయంత్రం',
  'dash.subtitle': 'మీ మూడ్ చెప్పండి, లైవ్ సెషన్ మొదలుపెట్టండి, మీ సేఫ్టీ నెట్ సిద్ధంగా ఉంచుకోండి.',
  'dash.howFeeling': 'మీకు ఇప్పుడు ఎలా అనిపిస్తోంది?', 'dash.checkAgain': 'మళ్ళీ చెప్పండి', 'dash.liveSession': 'లైవ్ సెషన్',
  'dash.liveIntro': 'కెమెరా ఆన్ చేసి కొన్ని నిమిషాలు మాట్లాడండి. EMORA మీ ముఖం, గొంతు, మాటలను చూసి మీ మానసిక ఒత్తిడిని అంచనా వేస్తుంది.',
  'dash.startSession': 'లైవ్ సెషన్ మొదలుపెట్టండి', 'dash.lastSession': 'చివరి సెషన్', 'dash.safetyNet': 'సేఫ్టీ నెట్',
  'dash.manageContacts': 'నమ్మకమైన వ్యక్తులను చూడండి', 'dash.reached': 'ఈ వారం మీరు సంప్రదించినది',
  'dash.reachedTimes': 'సార్లు మీరు ఎవరినైనా సంప్రదించారు', 'dash.reachedTime': 'సారి మీరు ఎవరినైనా సంప్రదించారు',
  'dash.helpSay': 'చెప్పడంలో సహాయం చేయి',
  'session.title': 'లైవ్ సెషన్', 'session.start': 'సెషన్ మొదలుపెట్టండి', 'session.talk': 'EMORA తో మాట్లాడండి',
  'session.strain': 'మానసిక ఒత్తిడి', 'session.face': 'ముఖం',
  'chat.placeholder': 'మీ మెసేజ్ టైప్ చేయండి...',
  'sos.subtitle': 'మీ నమ్మకమైన వ్యక్తులకు ఈమెయిల్ ద్వారా తెలియజేయండి. EMORA అత్యవసర సేవ కాదు; ప్రమాదంలో 112 కి కాల్ చేయండి.',
  'login.login': 'లాగిన్', 'login.signup': 'సైన్ అప్', 'login.welcome': 'మళ్ళీ స్వాగతం', 'login.create': 'మీ అకౌంట్ సృష్టించండి',
  'reach.title': 'సంప్రదించండి', 'reach.subtitle': 'మీ చుట్టూ ఉన్నవారి వైపు చిన్న అడుగులు. EMORA మాటల్లో సహాయం చేస్తుంది; పంపేది మీరే.',
  'reach.helpSay': 'చెప్పడంలో సహాయం చేయి', 'reach.who': 'ఎవరికి?', 'reach.whoPh': 'ఒక పేరు, ఉదా. ప్రియ', 'reach.lang': 'భాష',
  'reach.what': 'మీరు ఏం చెప్పాలనుకుంటున్నారు? (ఐచ్ఛికం)',
  'reach.whatPh': 'ఉదా. పరీక్షల వల్ల మనసు బాగోలేదు, ఎవరితోనూ మాట్లాడలేదు',
  'tone.gentle': 'మృదువుగా', 'tone.direct': 'నిజాయితీగా', 'tone.light': 'సరదాగా',
  'reach.write': 'నా కోసం రాయి', 'reach.writing': 'రాస్తోంది\u2026', 'reach.copy': 'కాపీ', 'reach.copied': 'కాపీ అయింది',
  'reach.whatsapp': 'WhatsApp లో తెరవండి', 'reach.sent': 'పంపాను', 'reach.thisWeek': 'ఈ వారం',
  'reach.success': 'EMORA దృష్టిలో విజయం అంటే మనుషులతో గడిపే సమయం, AI తో కాదు.',
  'reach.reconnect': 'మళ్ళీ కలవండి', 'reach.done': 'అయింది', 'reach.ladder': 'ధైర్యం మెట్లు',
  'reach.ladderIntro': 'ఐదు చిన్న అడుగులు. ఒక్కోటి తర్వాతిదాన్ని సులభం చేస్తుంది. చేసిన తర్వాత గుర్తు పెట్టండి.',
  'reach.step': 'అడుగు', 'reach.didThis': 'ఇది చేశాను',
  'reach.nudge': 'చాలా రోజులుగా మీరు {name} ని సంప్రదించలేదు. ఒక హాయ్ చెప్పండి?',
  'reach.templateNote': 'AI బిజీగా ఉంది, కాబట్టి ఇవి సిద్ధంగా ఉన్న మెసేజ్‌లు. మీలా అనిపించేలా మార్చుకోండి.',
  'ladder.1.title': 'ఎవరికైనా జవాబివ్వండి', 'ladder.1.detail': 'ఒక మెసేజ్‌కి జవాబివ్వండి లేదా స్నేహితులు పంపినదానికి స్పందించండి.',
  'ladder.2.title': 'యోగక్షేమాలు అడగండి', 'ladder.2.detail': 'ఎవరికైనా "నిన్ను గుర్తు చేసుకున్నా, ఎలా ఉన్నావు?" అని మెసేజ్ చేయండి.',
  'ladder.3.title': 'మనసులో మాట చెప్పండి', 'ladder.3.detail': 'మీరు ఎలా ఉన్నారో ఒక్కరికైనా నిజాయితీగా చెప్పండి.',
  'ladder.4.title': 'గొంతు వినండి', 'ladder.4.detail': 'వాయిస్ నోట్ పంపండి లేదా చిన్న కాల్ చేయండి.',
  'ladder.5.title': 'నేరుగా కలవండి', 'ladder.5.detail': 'టీ తాగండి, నడకకు వెళ్ళండి లేదా కలిసి చదవండి.',
};

const hi: Dict = {
  'nav.groupMe': 'मैं', 'nav.groupWellbeing': 'सेहत', 'nav.groupPeople': 'लोग',
  'nav.dashboard': 'डैशबोर्ड', 'nav.journal': 'डायरी', 'nav.session': 'लाइव सेशन', 'nav.habits': 'आदतें',
  'nav.wellness': 'वेलनेस', 'nav.insights': 'विश्लेषण', 'nav.reachOut': 'संपर्क करें', 'nav.community': 'कम्युनिटी',
  'nav.messages': 'मैसेज', 'nav.support': 'सहायता', 'nav.circles': 'सर्कल', 'nav.listeners': 'सुनने वाले साथी', 'nav.meetups': 'मुलाक़ातें', 'nav.checkups': 'चेकअप', 'nav.contacts': 'भरोसेमंद लोग', 'nav.settings': 'सेटिंग्स',
  logout: 'लॉग आउट', language: 'भाषा',
  'greet.morning': 'सुप्रभात', 'greet.afternoon': 'नमस्ते', 'greet.evening': 'शुभ संध्या',
  'dash.subtitle': 'अपना मूड बताइए, लाइव सेशन शुरू कीजिए और अपना सेफ़्टी नेट तैयार रखिए।',
  'dash.howFeeling': 'आप कैसा महसूस कर रहे हैं?', 'dash.checkAgain': 'फिर से बताइए', 'dash.liveSession': 'लाइव सेशन',
  'dash.liveIntro': 'कैमरा चालू करके कुछ मिनट बात कीजिए। EMORA आपका चेहरा, आवाज़ और शब्द देखकर आपके भावनात्मक तनाव का अनुमान लगाता है।',
  'dash.startSession': 'लाइव सेशन शुरू करें', 'dash.lastSession': 'पिछला सेशन', 'dash.safetyNet': 'सेफ़्टी नेट',
  'dash.manageContacts': 'भरोसेमंद लोग देखें', 'dash.reached': 'इस हफ़्ते आपने संपर्क किया',
  'dash.reachedTimes': 'बार आपने किसी से संपर्क किया', 'dash.reachedTime': 'बार आपने किसी से संपर्क किया',
  'dash.helpSay': 'कहने में मदद करो',
  'session.title': 'लाइव सेशन', 'session.start': 'सेशन शुरू करें', 'session.talk': 'EMORA से बात करें',
  'session.strain': 'भावनात्मक तनाव', 'session.face': 'चेहरा',
  'chat.placeholder': 'अपना मैसेज लिखें...',
  'sos.subtitle': 'अपने भरोसेमंद लोगों को ईमेल से सूचना दें। EMORA आपातकालीन सेवा नहीं है; ख़तरे में 112 पर कॉल करें।',
  'login.login': 'लॉगिन', 'login.signup': 'साइन अप', 'login.welcome': 'फिर से स्वागत है', 'login.create': 'अपना अकाउंट बनाइए',
  'reach.title': 'संपर्क करें', 'reach.subtitle': 'अपने आसपास के लोगों की ओर छोटे कदम। EMORA शब्दों में मदद करता है; भेजते आप हैं।',
  'reach.helpSay': 'कहने में मदद करो', 'reach.who': 'किसके लिए?', 'reach.whoPh': 'कोई नाम, जैसे प्रिया', 'reach.lang': 'भाषा',
  'reach.what': 'आप क्या कहना चाहते हैं? (वैकल्पिक)',
  'reach.whatPh': 'जैसे, परीक्षाओं की वजह से मन उदास है और किसी से बात नहीं की',
  'tone.gentle': 'नरमी से', 'tone.direct': 'सीधे-सच्चे', 'tone.light': 'हल्के-फुल्के',
  'reach.write': 'मेरे लिए लिखो', 'reach.writing': 'लिख रहा है\u2026', 'reach.copy': 'कॉपी', 'reach.copied': 'कॉपी हो गया',
  'reach.whatsapp': 'WhatsApp में खोलें', 'reach.sent': 'भेज दिया', 'reach.thisWeek': 'इस हफ़्ते',
  'reach.success': 'EMORA के लिए सफलता का मतलब है लोगों के साथ समय, AI के साथ नहीं।',
  'reach.reconnect': 'फिर से जुड़ें', 'reach.done': 'हो गया', 'reach.ladder': 'हिम्मत की सीढ़ी',
  'reach.ladderIntro': 'पाँच छोटे कदम। हर कदम अगले को आसान बनाता है। करने के बाद निशान लगाइए।',
  'reach.step': 'कदम', 'reach.didThis': 'यह कर लिया',
  'reach.nudge': 'आपने काफ़ी समय से {name} से संपर्क नहीं किया। एक बार हाय कहें?',
  'reach.templateNote': 'AI व्यस्त है, इसलिए ये पहले से तैयार मैसेज हैं। इन्हें अपने अंदाज़ में बदल लीजिए।',
  'ladder.1.title': 'किसी को जवाब दें', 'ladder.1.detail': 'किसी मैसेज का जवाब दें या दोस्त की शेयर की हुई चीज़ पर प्रतिक्रिया दें।',
  'ladder.2.title': 'हालचाल पूछें', 'ladder.2.detail': 'किसी को "तुम्हारी याद आई, कैसे हो?" मैसेज करें।',
  'ladder.3.title': 'दिल की बात कहें', 'ladder.3.detail': 'किसी एक इंसान को ईमानदारी से बताएँ कि आप कैसे हैं।',
  'ladder.4.title': 'आवाज़ सुनें', 'ladder.4.detail': 'वॉइस नोट भेजें या छोटी सी कॉल करें।',
  'ladder.5.title': 'मिलिए', 'ladder.5.detail': 'चाय पीजिए, साथ टहलिए या साथ पढ़िए।',
};

const DICTS: Record<Lang, Dict> = { en, te, hi };
const KEY = 'emora-lang';

const readStored = (): Lang => {
  try {
    const v = localStorage.getItem(KEY);
    return v === 'te' || v === 'hi' ? v : 'en';
  } catch {
    return 'en';
  }
};

type Ctx = { lang: Lang; setLang: (l: Lang) => void; t: (key: string, fallback?: string) => string; speech: string };
const LanguageContext = createContext<Ctx | null>(null);

export const LanguageProvider = ({ children }: { children: ReactNode }) => {
  const { user, setUser } = useAuth();
  const [lang, setLangState] = useState<Lang>(readStored);

  // the saved account language wins after login
  useEffect(() => {
    const saved = user?.language as Lang | undefined;
    if (saved && saved !== lang && DICTS[saved]) setLangState(saved);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [user?.id]);

  useEffect(() => {
    try {
      localStorage.setItem(KEY, lang);
    } catch {
      /* storage unavailable */
    }
    document.documentElement.lang = lang;
  }, [lang]);

  const setLang = useCallback((l: Lang) => {
    setLangState(l);
    if (user) usersApi.update({ language: l }).then(setUser).catch(() => undefined);
  }, [user, setUser]);

  const t = useCallback((key: string, fallback?: string) => DICTS[lang][key] ?? en[key] ?? fallback ?? key, [lang]);

  const speech = LANGS.find((x) => x.id === lang)?.speech ?? 'en-IN';
  return <LanguageContext.Provider value={{ lang, setLang, t, speech }}>{children}</LanguageContext.Provider>;
};

export const useLang = (): Ctx => {
  const c = useContext(LanguageContext);
  if (!c) return { lang: 'en', setLang: () => undefined, t: (k, f) => en[k] ?? f ?? k, speech: 'en-IN' };
  return c;
};

export const LanguageSwitch = () => {
  const { lang, setLang, t } = useLang();
  return (
    <div role="radiogroup" aria-label={t('language')} className="grid grid-cols-3 gap-1 rounded-xl bg-slate-800/70 p-1">
      {LANGS.map((l) => (
        <button key={l.id} role="radio" aria-checked={lang === l.id} title={l.label} onClick={() => setLang(l.id)}
          className={`rounded-lg py-1.5 text-xs font-medium transition-colors ${lang === l.id ? 'bg-slate-900 text-gray-100 shadow-soft' : 'text-gray-400 hover:text-gray-200'}`}>
          {l.label}
        </button>
      ))}
    </div>
  );
};
