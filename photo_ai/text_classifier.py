import re
import numpy as np

from sentence_transformers import SentenceTransformer


MODEL_NAME = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
LEGACY_MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
AMBIGUITY_MARGIN = 0.05
WEAK_SCORE_THRESHOLD = 0.30

# Script checks isolate Chinese and Tamil prompts so EN/MS/Manglish scores
# are never affected when the complaint is written in Latin script.
ZH_TA_SCRIPT_RE = re.compile(r"[\u4e00-\u9fff\u0b80-\u0bff]")
TAMIL_SCRIPT_RE = re.compile(r"[\u0b80-\u0bff]")
CLAUSE_SPLIT_RE = re.compile(
    r"[.,!?\n;。！？；]|\b(?:but|however|although|and\s+also|tetapi|tapi|namun)\b|但是",
    re.I,
)

# Location words that commonly precede a standalone letter "X" (e.g. "Block X")
LOCATION_PREFIXES = {
    "block", "blok", "lot", "unit", "zon", "zone", "gate", "fasa", "wing",
    "jalan", "jln", "lorong", "lrg", "phase", "level", "floor", "tingkat",
    "pintu", "bay", "park", "sek", "seksyen", "no", "bldg", "building", "apt",
}

STRONG_NEGATION_RE = re.compile(
    r"(?:\b(?:no|not|without|never|doesn['\u2019]?t|don['\u2019]?t|isn['\u2019]?t|aren['\u2019]?t|"
    r"tiada|tanpa|tak|takde|takda|tada|tidak|bukan|xde|xda|xdak)\b"
    r"|没有|不臭|没味|无异味|不亮了?\s*$|\bஇல்லை\b|இல்லை)",
    re.I,
)
X_NEGATED_VERB_RE = re.compile(
    r"\bx\s+(?:ada|de|da|boleh|pernah|bau|busuk|hanyir|rosak|menyala|jalan|banjir|sumbat|teruk|ok|okay)\b",
    re.I,
)
RESOLVED_RE = re.compile(
    r"(?:\b(?:gone|resolved|fixed|repaired|cleared|clean|cleaned|normal|normally|fine|working|"
    r"hilang|wangi|fragrant|pleasant|nice|selesai|siap|baiki|bersih|elok|berfungsi)\b"
    r"|消失|好多了|修好了|已清理|正常|நீங்கிவிட்டது|சரியாகிவிட்டது|சுத்தமாக)",
    re.I,
)

ODOUR_RE = re.compile(
    r"(?:\b(?:smells?|smelly|stinks?|stinking|stunk|stench|reeks?|reeking|odou?rs?|fumes?|pungent|hancing|tengik|hamis|bau|berbau|busuk|busuknya|hanyir|bangkai)\b"
    r"|臭|恶臭|异味|臭味|腐臭|நாற்றம்|துர்நாற்றம்|வாடை)",
    re.I,
)

# Common English, Malay, and Manglish abbreviations/typos normalized ONLY for
# embedding similarity (stored resident text is never modified).
WORD_NORMALIZATIONS = {
    # Abbreviations
    "dlm": "dalam",
    "dgn": "dengan",
    "sbb": "sebab",
    "sb": "sebab",
    "kt": "kat",
    "jln": "jalan",
    "lrg": "lorong",
    "tmn": "taman",
    "sg": "sungai",
    "bdr": "bandar",
    "kg": "kampung",
    "pls": "please",
    "plz": "please",
    "tlg": "tolong",
    "mcm": "macam",
    "utk": "untuk",
    "yg": "yang",
    "blkg": "belakang",
    "dpn": "depan",
    "sblh": "sebelah",
    "org": "orang",
    "tgh": "tengah",
    "dpt": "dapat",
    "bkn": "bukan",
    "dh": "dah",
    "lg": "lagi",
    "brg": "barang",
    "smua": "semua",
    "sgt": "sangat",
    "kwsn": "kawasan",
    "pdg": "padang",
    "kmbahan": "kumbahan",
    "prblm": "problem",
    "prob": "problem",
    "pwr": "power",
    "xde": "tidak ada",
    "xda": "tidak ada",
    "xdak": "tidak ada",
    "takde": "tidak ada",
    "takda": "tidak ada",
    "tada": "tidak ada",
    # Frequent typos
    "streetlite": "streetlight",
    "streetlites": "streetlight",
    "streetlght": "streetlight",
    "stretlight": "streetlight",
    "streatlight": "streetlight",
    "streeetlight": "streetlight",
    "stlamp": "street lamp",
    "pothol": "pothole",
    "pothols": "pothole",
    "potthole": "pothole",
    "potholse": "pothole",
    "pottholes": "pothole",
    "longkng": "longkang",
    "lngkang": "longkang",
    "longkn": "longkang",
    "lonkang": "longkang",
    "longkan": "longkang",
    "tersumbt": "tersumbat",
    "trsumbat": "tersumbat",
    "sumbt": "tersumbat",
    "bnjir": "banjir",
    "banjr": "banjir",
    "flod": "flood",
    "floding": "flooding",
    "flud": "flood",
    "floodd": "flood",
    "rubish": "rubbish",
    "rubbsh": "rubbish",
    "rubbishh": "rubbish",
    "garbge": "garbage",
    "garbag": "garbage",
    "trsh": "trash",
    "smph": "sampah",
    "sampa": "sampah",
    "sampahh": "sampah",
    "tyr": "tyre",
    "tyer": "tyre",
    "tayer": "tayar",
    "dren": "drain",
    "dran": "drain",
    "stagnent": "stagnant",
    "stagnt": "stagnant",
    "odur": "odour",
    "odorr": "odour",
    "odor": "odour",
    "smely": "smelly",
    "smellly": "smelly",
    "busk": "busuk",
    "bussuk": "busuk",
    "bsuk": "busuk",
    "fliker": "flicker",
    "flikker": "flicker",
    "flickrin": "flickering",
    "dumpng": "dumping",
    "dumpedd": "dumped",
    "sewge": "sewage",
    "brkn": "broken",
    "brokn": "broken",
    "unwrkng": "not working",
    "rsak": "rosak",
    "rosk": "rosak",
    "traffik": "traffic",
    "trafik": "traffic",
    "malamni": "malam ni",
}

PHRASE_NORMALIZATIONS = [
    (re.compile(r"\bpot\s+holes?\b", re.I), "pothole"),
    (re.compile(r"\bwi-fi\b", re.I), "wifi"),
    (re.compile(r"\blampu\s+jln\b", re.I), "lampu jalan"),
    (re.compile(r"\btrafficlite\b", re.I), "traffic light"),
    (re.compile(r"\bw/o\b", re.I), "without"),
    (re.compile(r"\bb/c\b", re.I), "because"),
]

# Balanced core prompts: EXACTLY 12 per category (4 EN + 4 MS + 4 Manglish).
# Blocked drain prompts stay anchored to drain/longkang/parit terms so bare
# "sampah/rubbish" reports do not get pulled away from illegal_dumping.
CORE_CATEGORY_DESCRIPTIONS = {
    "blocked_drain": [
        # English (4)
        "The roadside drain is clogged with leaves and debris.",
        "Mud and silt are blocking the drainage channel.",
        "Stagnant water cannot flow through the blocked culvert.",
        "Plastic bottles are jamming the storm drain grate.",
        # Malay (4)
        "Longkang tersumbat dengan daun, lumpur dan botol plastik.",
        "Air kotor bertakung dalam longkang dan tidak dapat mengalir.",
        "Parit tepi jalan tersumbat dan air tersekat.",
        "Saliran air di depan kedai tersekat akibat mendapan.",
        # Manglish (4)
        "Longkang tersumbat teruk, air tak jalan langsung.",
        "Drain penuh daun dan plastik, water stuck inside.",
        "Parit depan gerai blocked, air bertakung tak keluar.",
        "Storm drain clogged with mud, water cannot flow.",
    ],
    "flooding": [
        # English (4)
        "The road is flooded after heavy rain.",
        "Floodwater is covering the street and entering shops.",
        "Flash flood submerged the parking lot and driveway after a heavy downpour.",
        "Cars are stuck in deep floodwater across the lane.",
        # Malay (4)
        "Jalan ditenggelami air banjir selepas hujan lebat.",
        "Air banjir melimpah masuk ke dalam rumah dan kedai.",
        "Banjir kilat melanda jalan utama sehingga paras lutut.",
        "Hujan lebat menyebabkan air melimpah dan menenggelamkan kawasan lapang serta tempat letak kereta.",
        # Manglish (4)
        "Jalan dah banjir teruk lepas hujan, air masuk rumah.",
        "Area ni kena flash flood, air naik sampai lutut.",
        "Road depan kedai flooded, kereta tak boleh lalu.",
        "Banjir paras lutut kat lane ni after heavy rain.",
    ],
    "pothole": [
        # English (4)
        "There is a deep pothole on the road surface.",
        "Broken asphalt formed a large crater that damaged my tyre.",
        "A dangerous hole in the lane nearly threw off a motorcycle.",
        "Rainwater filled a deep cavity in the damaged tarmac.",
        # Malay (4)
        "Terdapat lubang besar di permukaan jalan tar.",
        "Jalan berlubang dan membahayakan penunggang motosikal.",
        "Tayar kereta pecah selepas termasuk lubang di jalan raya.",
        "Permukaan jalan raya rosak teruk dan berlubang dalam.",
        # Manglish (4)
        "Lubang besar tengah jalan, motor susah lalu.",
        "Road tar pecah ada pothole dalam, sangat bahaya.",
        "Tayar pecah sebab terlanggar pothole kat simpang.",
        "Ada big hole kat lane kiri, bike hampir jatuh.",
    ],
    "illegal_dumping": [
        # English (4)
        "Someone illegally dumped rubbish and old tyres beside the lane.",
        "There is an abandoned pile of household garbage and old mattresses.",
        "Construction debris has been dumped illegally on empty land.",
        "A lorry unloaded waste and discarded sofas in an open field.",
        # Malay (4)
        "Sampah dan tayar lama dibuang secara haram di tepi lorong.",
        "Lori membuang sampah dan sisa binaan di kawasan padang kosong.",
        "Perabot lama, tilam dan sofa dibuang di belakang rumah.",
        "Longgokan sampah haram ditinggalkan di tanah lapang awam.",
        # Manglish (4)
        "Orang buang sampah dan tayar merata-rata tepi lorong.",
        "Lori dump rubbish dan sisa renovation kat padang kosong.",
        "Old sofa dengan garbage bags kena dump tepi jalan.",
        "Tayar lama dan sampah kena buang haram belakang flat.",
    ],
    "streetlight_out": [
        # English (4)
        "The streetlight is not working at night.",
        "The roadside street lamp is broken and the crossing is dark.",
        "Several street lamps flicker or stay completely off after sunset.",
        "The pedestrian walkway is unsafe because the lamp post failed.",
        # Malay (4)
        "Lampu jalan tidak menyala pada waktu malam.",
        "Lampu jalan rosak dan lorong pejalan kaki menjadi sangat gelap.",
        "Mentol lampu jalan padam dan berkelip-kelip sejak semalam.",
        "Tiang lampu di lintasan jalan tidak berfungsi malam ini.",
        # Manglish (4)
        "Lampu jalan tak hidup, area crossing sangat gelap.",
        "Streetlight kat tepi lorong dah mati malam ni.",
        "Road lamp rosak, tak on langsung waktu malam.",
        "Lamp post tepi bus stop padam, jalan gelap teruk.",
    ],
    "bad_odour": [
        # English (4)
        "There is a strong unpleasant smell in this area.",
        "A terrible sewage stench is drifting across the neighbourhood.",
        "Residents are complaining about a foul odour from the factory.",
        "There is a strong smell of rotting waste every evening.",
        # Malay (4)
        "Bau busuk yang sangat kuat datang dari kawasan ini.",
        "Bau kumbahan busuk mengganggu penduduk sekitar pangsapuri.",
        "Udara berbau busuk seperti sampah reput setiap malam.",
        "Terdapat bau bangkai dan bau busuk meloyakan dari arah kilang.",
        # Manglish (4)
        "Bau busuk sangat kat sini, smells like sewage.",
        "Area ni smelly tiap malam, bau macam telur busuk.",
        "Strong foul odour dekat tong sampah, bau teruk.",
        "Bau busuk meloyakan dari rumah sampah flat setiap malam.",
    ],
}

# Optional script-gated pool: loaded and scored ONLY when text contains
# Chinese (Han) or Tamil characters. Zero impact on EN/MS/Manglish.
OPTIONAL_ZH_TA_CATEGORY_DESCRIPTIONS = {
    "blocked_drain": [
        "路边沟渠被垃圾和树叶堵塞，污水无法排出。",
        "排水沟积水发堵，雨水流不动。",
        "சாலையோர கால்வாய் குப்பைகளால் அடைக்கப்பட்டுள்ளது, தண்ணீர் ஓடவில்லை.",
        "வடிகாலில் மண் மற்றும் இலைகள் அடைத்து தண்ணீர் தேங்கியுள்ளது.",
    ],
    "flooding": [
        "大雨后道路严重积水淹没，车辆无法通行。",
        "发生突发水灾，雨水涌入路边商店。",
        "கனமழையால் சாலை முழுவதும் வெள்ளநீர் தேங்கியுள்ளது.",
        "வெள்ளப்பெருக்கால் வீடுகள் மற்றும் கடைகளுக்குள் தண்ணீர் புகுந்தது.",
    ],
    "pothole": [
        "路面出现很深的坑洞，摩托车和汽车行驶危险。",
        "柏油路破损有大洞，轮胎压到容易损坏。",
        "சாலையில் பெரிய பள்ளம் உள்ளது, வாகனங்களுக்கு ஆபத்தானது.",
        "தார் சாலை சேதமடைந்து ஆழமான குழி ஏற்பட்டுள்ளது.",
    ],
    "illegal_dumping": [
        "有人在路边和空地非法倾倒垃圾、废旧轮胎和家具。",
        "卡车把建筑废料和废弃沙发丢弃在草场旁。",
        "வெற்று நிலம் மற்றும் சாலையோரத்தில் குப்பைகளும் பழைய டயர்களும் சட்டவிரோதமாக கொட்டப்பட்டுள்ளன.",
        "லாரி மூலம் கட்டுமான கழிவுகள் மைதானத்தில் கொட்டப்பட்டன.",
    ],
    "streetlight_out": [
        "路灯坏了，晚上整条街道一片漆黑。",
        "人行横道旁的街灯不亮，夜间视线很差。",
        "தெருவிளக்கு எரியவில்லை, இரவில் சாலை இருட்டாக உள்ளது.",
        "சாலையோர மின் விளக்கு பழுதடைந்து அணைந்துள்ளது.",
    ],
    "bad_odour": [
        "附近每晚都有刺鼻恶臭，像下水道和腐烂垃圾的味道。",
        "这片区域空气中弥漫着难闻的臭味。",
        "இந்தப் பகுதியில் கடுமையான துர்நாற்றம் வீசுகிறது.",
        "கழிவுநீர் மற்றும் அழுகிய குப்பை போன்ற கெட்ட வாடை வருகிறது.",
    ],
}

CORE_NEGATIVE_DESCRIPTIONS = [
    # Everyday / personal / documents (EN + MS + Manglish)
    "I bought a new laptop yesterday.",
    "The food at this restaurant is delicious.",
    "I am going shopping today.",
    "This is a photograph of my pet.",
    "I lost my university student card.",
    "Please help me renew my passport.",
    "My cat is missing near the park.",
    "My phone battery is dead.",
    "Saya membeli makanan di kedai.",
    "Saya sedang bercuti bersama keluarga.",
    "Kucing saya hilang di kawasan taman.",
    "Kad pelajar universiti saya hilang.",
    "Saya mahu perbaharui pasport dan MyKad.",
    "Bateri telefon saya dah habis.",
    # Normal / resolved / clean
    "Everything is working normally.",
    "The road is clean and undamaged.",
    "The drain is clean and functioning normally.",
    "The streetlights are working correctly.",
    "There is no infrastructure problem here.",
    "Longkang bersih dan air mengalir dengan baik.",
    "Lampu jalan berfungsi seperti biasa.",
    "Tiada kerosakan pada jalan ini.",
    "Tiada bau busuk di kawasan ini.",
    "Tak ada masalah di sini, sudah siap dibaiki.",
    "No bad smell here, everything is fine.",
    # Unsupported public utility & municipal topics
    "There is no water supply to my house since morning.",
    "Water cut and dry taps across the housing area.",
    "Tiada bekalan air paip sejak pagi tadi.",
    "Catuan air dan gangguan bekalan air di rumah.",
    "Air paip tak ada keluar langsung hari ini.",
    "My home internet and WiFi connection are down.",
    "Unifi broadband outage with no mobile signal.",
    "Internet Unifi dan talian WiFi terputus sejak semalam.",
    "The traffic light at the main junction is broken.",
    "Traffic signal stuck on red at the intersection.",
    "Lampu isyarat di simpang jalan utama tidak berfungsi.",
    "Lampu trafik rosak menyebabkan kesesakan.",
    "Electricity blackout and power outage across the street.",
    "Tiada bekalan elektrik TNB di seluruh taman.",
    "Loud music and noisy neighbours late at night.",
    "Jiran sangat bising bermain muzik kuat malam ini.",
    "A fallen tree is blocking the footpath after wind.",
    "Overgrown tall grass needs cutting in the playground.",
    "Stray dogs are chasing pedestrians near the market.",
    "A car is illegally double parked outside my house.",
    "The apartment elevator is out of service today.",
    "Please fog the area for mosquitoes and dengue.",
]

OPTIONAL_ZH_TA_NEGATIVE_DESCRIPTIONS = [
    # Chinese
    "这里一切正常，没有道路或路灯问题。",
    "我的手机没电了，需要借充电器。",
    "我想申请新的护照或身份证。",
    "家里从早上开始停水，没有自来水供应。",
    "宽带和WiFi断网，没有网络信号。",
    "十字路口的红绿灯坏了。",
    "住宅区突然停电了。",
    # Tamil
    "இங்கு எந்தப் பிரச்சினையும் இல்லை, எல்லாம் நன்றாக உள்ளது.",
    "எனது மாணவர் அடையாள அட்டை தொலைந்துவிட்டது.",
    "இன்று காலை முதல் வீட்டில் குடிநீர் வரவில்லை.",
    "இணையம் மற்றும் வைஃபை இணைப்பு வேலை செய்யவில்லை.",
    "சந்திப்பில் உள்ள போக்குவரத்து விளக்கு பழுதாகியுள்ளது.",
    "இப்பகுதியில் மின்சாரம் இல்லை, மின்வெட்டு ஏற்பட்டுள்ளது.",
]

# Backward-compatible aliases referencing the core EN/MS/Manglish pool
CATEGORY_DESCRIPTIONS = {k: list(v) for k, v in CORE_CATEGORY_DESCRIPTIONS.items()}
NEGATIVE_DESCRIPTIONS = list(CORE_NEGATIVE_DESCRIPTIONS)

# Targeted rules for clearly unsupported topics requested for CivicPulse
UNSUPPORTED_TOPIC_PATTERNS = {
    "water_supply_disruption": re.compile(
        r"(?:\b(?:no\s+water\s+supply|water\s+(?:supply\s+)?(?:cut|disruption|outage|shortage|bill|stopped|off|down)|"
        r"dry\s+taps?|taps?\s+(?:are\s+|is\s+)?(?:completely\s+)?dry|tap\s+water\s+(?:not|stopped|cut|off)|no\s+tap\s+water|"
        r"bekalan\s+air|gangguan\s+air|catuan\s+air|bil\s+air|air\s+paip\s+(?:tak|tidak|tiada|putus|kurang)|"
        r"(?:tiada|takde|takda|tak\s+ada)\s+(?:bekalan\s+)?air(?:\s+paip|\s+di\s+rumah|\s+sejak|\s+hari|\s+dekat|\s+kat|$)|"
        r"pba\s+(?:cut|no\s+water|disruption)|syabas|air\s+selangor\s+(?:cut|disruption))\b"
        r"|停水|断水|没有自来水|没水供应|குடிநீர்\s*வரவில்லை|தண்ணீர்\s*வரவில்லை|குடிநீர்\s*துண்டிப்பு)",
        re.I,
    ),
    "internet_or_telco": re.compile(
        r"(?:\b(?:unifi|wi-?fi|internet|broadband|fibre|fiber\s+optic|tmnet|time\s+internet|"
        r"celcom|maxis|digi|u\s?mobile|yes\s*5g|mobile\s+data|network\s+(?:down|outage|slow|problem)|"
        r"no\s+(?:internet|wifi|network|signal|line)|line\s+(?:down|slow|teruk)|signal\s+lemah|"
        r"talian\s+(?:internet|telefon)\s+(?:terputus|rosak|lemah))\b"
        r"|断网|没网|宽带|没有网络|没信号|இணையம்|வைஃபை|நெட்வொர்க்)",
        re.I,
    ),
    "traffic_light": re.compile(
        r"(?:\b(?:traffic\s+lights?|traffic\s+signals?|trafficlite|junction\s+signals?|"
        r"lampu\s+isyarat|lampu\s+trafik|signal\s+simpang)\b"
        r"|红绿灯|交通灯|信号灯|போக்குவரத்து\s*விளக்கு)",
        re.I,
    ),
    "electricity_blackout": re.compile(
        r"(?:\b(?:blackout|power\s+(?:cut|outage)|no\s+electricity|electricity\s+outage|tnb\s+(?:cut|outage|blackout)|"
        r"putus\s+bekalan\s+elektrik|tiada\s+(?:bekalan\s+)?elektrik|tiada\s+karan|"
        r"(?:takde|takda|tak\s+ada)\s+(?:elektrik|karan)|elektrik\s+(?:putus|terputus|tiada|tak\s+ada))\b"
        r"|停电|没电|断电|மின்சாரம்\s*இல்லை|மின்வெட்டு)",
        re.I,
    ),
    "parking_or_summons": re.compile(
        r"(?:\b(?:illegal\s+parking|double\s+park(?:ed|ing)?|parkir\s+haram|parking\s+saman|"
        r"traffic\s+summons|saman\s+trafik|blocked\s+my\s+driveway)\b)",
        re.I,
    ),
    "documents_or_personal": re.compile(
        r"(?:\b(?:passport|pasport|student\s+card|kad\s+pelajar|mykad|identity\s+card|library\s+card|"
        r"driving\s+licen[cs]e|renew\s+my\s+\w+|bought\s+a\s+(?:new\s+)?laptop|restaurant\s+is\s+delicious|"
        r"going\s+shopping|enjoying\s+my\s+holiday|bercuti|cat\s+is\s+missing|kucing\s+(?:saya\s+)?hilang|"
        r"dog\s+is\s+missing|anjing\s+(?:saya\s+)?hilang|phone\s+battery|bateri\s+telefon)\b"
        r"|护照|身份证|学生证|手机没电|கல்லூரி\s*அட்டை|பாஸ்போர்ட்|அடையாள\s*அட்டை)",
        re.I,
    ),
    "noise_complaint": re.compile(
        r"(?:\b(?:noisy\s+neighbou?rs?|loud\s+music|karaoke|jiran\s+bising|bunyi\s+bising|bising\s+malam)\b)",
        re.I,
    ),
    "other_municipal_out_of_scope": re.compile(
        r"(?:\b(?:fallen\s+tree|pokok\s+tumbang|overgrown\s+grass|rumput\s+panjang|cut\s+the\s+grass|"
        r"stray\s+dogs?|stray\s+cats?|anjing\s+liar|kucing\s+liar|dengue\s+fogging|mosquito\s+fogging|"
        r"bus\s+(?:is\s+)?late|bas\s+lewat|lift\s+(?:broken|rosak|stuck|not\s+working)|"
        r"lif\s+(?:rosak|tersangkut)|elevator\s+(?:broken|out\s+of\s+service|stuck)|"
        r"playground\s+swing|bangku\s+rosak|broken\s+bench)\b)",
        re.I,
    ),
}

# Affirmative cues for the 6 supported CivicPulse categories used to prevent
# rejecting compound complaints (e.g. "Traffic light down and deep pothole").
SUPPORTED_CUE_PATTERNS = {
    "blocked_drain": re.compile(
        r"(?:\b(?:drain|drains|drainage|longkang|parit|culvert|gutter|saliran)\b.{0,60}"
        r"\b(?:blocked|clogged|jammed|obstructed|full|packed|stuck|stagnant|tersumbat|sekat|menyekat|penuh|bertakung|tak\s+jalan|tak\s+mengalir|cannot\s+flow|tidak\s+mengalir|tidak\s+boleh\s+lalu)\b"
        r"|\b(?:blocked|clogged|tersumbat|penuh)\b.{0,25}\b(?:drain|drains|drainage|longkang|parit|culvert|gutter|saliran)\b"
        r"|(?:沟渠|排水沟|水沟).{0,10}(?:堵|塞|积水|排不出)|(?:வடிகால்|கால்வாய்).{0,16}(?:அடை|தேங்கி))",
        re.I,
    ),
    "flooding": re.compile(
        r"(?:\b(?:flood|floods|flooded|flooding|floodwater|flash\s+flood|submerged|banjir|tenggelam|melimpah)\b"
        r"|水灾|淹没|积水|வெள்ளம்|வெள்ளநீர்)",
        re.I,
    ),
    "pothole": re.compile(
        r"(?:\b(?:pothole|potholes|crater|lubang\s+(?:jalan|besar|dalam|atas\s+jalan|tengah\s+jalan)|"
        r"jalan\s+berlubang|berlubang|broken\s+(?:road|asphalt|pavement)|tar\s+pecah|hole\s+in\s+(?:the\s+)?(?:road|lane|asphalt))\b"
        r"|坑洞|窟窿|பள்ளம்|குழி)",
        re.I,
    ),
    "illegal_dumping": re.compile(
        r"(?:\b(?:illegal(?:ly)?\s+dump(?:ed|ing)?|pembuangan\s+haram|sampah\s+haram|dumped|kena\s+dump|"
        r"dump(?:ing)?\s+(?:rubbish|garbage|waste|trash|sisa)|buang\s+sampah|unloaded\s+(?:garbage|waste|tiles|mattresses)|"
        r"sisa\s+(?:binaan|renovation|kayu)|discarded\s+(?:sofa|furniture|tyres?|mattress)|"
        r"old\s+(?:sofa|mattress(?:es)?|furniture|tyres?)|tilam\s+lama|tayar\s+lama|tayar\s+dan\s+sampah|longgokan\s+sampah)\b"
        r"|非法倾倒|乱倒垃圾|堆放.{0,10}废料|சட்டவிரோதமாக\s*கொட்ட|கொட்டி\s*வைக்க)",
        re.I,
    ),
    "streetlight_out": re.compile(
        r"(?:\b(?:street\s*lights?|street\s*lamps?|road\s+lamps?|lamp\s+posts?|tiang\s+lampu|"
        r"lampu\s+jalan|lampu\s+lintasan|lampu\s+tepi\s+\w+|road\s+lights?|streetlites?)\b.{0,70}"
        r"\b(?:out|off|dead|broken|dark|flicker(?:s|ing)?|failed|not\s+working|stopped\s+working|"
        r"rosak|padam|mati|tidak\s+menyala|tak\s+menyala|tak\s+hidup|tak\s+on|tidak\s+berfungsi|terbakar|berkelip)\b"
        r"|\b(?:padam|rosak|tidak\s+menyala|tak\s+menyala|tak\s+hidup|terbakar)\b.{0,25}"
        r"\b(?:lampu\s+jalan|tiang\s+lampu|street\s*lights?|street\s*lamps?|road\s+lamps?)\b"
        r"|路灯.{0,10}(?:坏|不亮|漆黑|灭)|街灯.{0,10}(?:坏|不亮)|தெருவிளக்கு.{0,15}(?:எரியவில்லை|பழுது|இருட்))",
        re.I,
    ),
}

NO_FLOW_BLOCKED_RE = re.compile(
    r"\b(?:(?:air|water)\s+(?:tak|tidak|cannot|can't)\s+(?:jalan|mengalir|flow|keluar|lalu)|"
    r"no\s+water\s+(?:flow(?:ing)?|draining|moving|going\s+out))\b",
    re.I,
)


def has_zh_ta_script(text):
    return bool(ZH_TA_SCRIPT_RE.search(text or ""))


def has_tamil_script(text):
    """Tamil remains experimental; flag script presence for diagnostics."""
    return bool(TAMIL_SCRIPT_RE.search(text or ""))


def normalize_malaysian_text(text):
    """Normalize common EN/MS/Manglish typos and abbreviations for matching only."""
    cleaned = (text or "").strip()
    if not cleaned:
        return ""
    for pattern, replacement in PHRASE_NORMALIZATIONS:
        cleaned = pattern.sub(replacement, cleaned)

    # Collapse elongated word endings like "terukkkk" -> "teruk", "plssss" -> "pls"
    cleaned = re.sub(r"([a-zA-Z])\1{2,}\b", r"\1", cleaned)

    # Replace ONLY standalone ASCII words so Tamil combining marks and CJK stay intact.
    def _replace_ascii_word(match):
        word = match.group(0)
        low = word.casefold()
        if low in WORD_NORMALIZATIONS:
            return WORD_NORMALIZATIONS[low]
        if low == "x":
            before = cleaned[: match.start()].rstrip()
            after = cleaned[match.end() :].lstrip()
            prev_m = re.findall(r"[A-Za-z]+", before)
            next_m = re.match(r"[A-Za-z]+", after)
            prev_word = prev_m[-1].casefold() if prev_m else ""
            next_word = next_m.group(0).casefold() if next_m else ""
            if (
                prev_word not in LOCATION_PREFIXES
                and next_word in {"ada", "de", "da", "boleh", "pernah", "bau", "busuk", "hanyir", "rosak", "menyala", "jalan", "banjir", "sumbat", "teruk", "ok", "okay"}
            ):
                return "tidak"
        return word

    result = re.sub(r"(?<![A-Za-z])[A-Za-z]+(?![A-Za-z])", _replace_ascii_word, cleaned)
    result = re.sub(r"\s+([.,!?;:。！？；])", r"\1", result)
    return result.strip()


def split_clauses(text):
    return [c.strip() for c in CLAUSE_SPLIT_RE.split(text or "") if c.strip()]


def is_negated_clause(clause):
    """Detect negation safely without treating 'Block X bau busuk' as negated."""
    if STRONG_NEGATION_RE.search(clause):
        return True
    for m in X_NEGATED_VERB_RE.finditer(clause):
        before = clause[: m.start()].rstrip()
        prev_words = re.findall(r"[^\W\d_]+", before.casefold())
        prev = prev_words[-1] if prev_words else ""
        if prev not in LOCATION_PREFIXES:
            return True
    return False


def reports_odour(description):
    for part in split_clauses(normalize_malaysian_text(description)):
        if ODOUR_RE.search(part) and not is_negated_clause(part) and not RESOLVED_RE.search(part):
            return True
    return False


def detect_unsupported_topics(text):
    normalized = normalize_malaysian_text(text)
    if not normalized:
        return []
    matched = []
    for topic, pattern in UNSUPPORTED_TOPIC_PATTERNS.items():
        if pattern.search(normalized):
            # Ignore generic "water supply" phrase if it's purely "no water flowing in drain"
            if topic == "water_supply_disruption" and "drain" in normalized.casefold() and not re.search(
                r"\b(?:supply|cut|disruption|outage|tap|paip|bekalan|catuan|pba|syabas|bill|bil)\b",
                normalized,
                re.I,
            ):
                continue
            matched.append(topic)
    return matched


ACTIVE_DEFECT_RE = re.compile(
    r"(?:\b(?:not\s+working|never\s+working|stopped\s+working|isn['\u2019]?t\s+working|"
    r"broken|rosak|flicker\w*|unworking|dead|mati|padam|stuck|jammed|damaged|cracked|"
    r"tidak\s+berfungsi|tak\s+berfungsi|tidak\s+menyala|tak\s+menyala|tak\s+hidup)\b"
    r"|坏了|不亮|பழுது|எரியவில்லை|வேலை\s*செய்யவில்லை)",
    re.I,
)


def detect_normal_or_resolved_statement(text):
    """Detect claims explicitly stating everything is clean, working, or fixed."""
    normalized = normalize_malaysian_text(text)
    clauses = split_clauses(normalized)
    if not clauses:
        return False
    if has_supported_cue(text) or ACTIVE_DEFECT_RE.search(normalized):
        return False
    def _is_normal_phrase(c):
        return bool(
            re.search(r"\b(?:no\s+problem|no\s+issue|tiada\s+masalah|tak\s+ada\s+masalah|tidak\s+ada\s+masalah)\b", c, re.I)
            or (RESOLVED_RE.search(c) and not re.search(r"\b(?:not|never|stopped|tidak|tak|bukan)\s+\w*(?:working|clean|fixed|repaired|berfungsi|bersih|elok)\b", c, re.I))
        )
    all_normal = all(_is_normal_phrase(c) or is_negated_clause(c) for c in clauses)
    has_normal_marker = any(_is_normal_phrase(c) for c in clauses)
    return all_normal and has_normal_marker


def has_supported_cue(text):
    """Check whether text contains an affirmative cue for any of the 6 categories."""
    if reports_odour(text):
        return True
    for part in split_clauses(normalize_malaysian_text(text)):
        # Do not let "working"/"berfungsi" inside "not working"/"tidak berfungsi" skip an active defect cue.
        negated_normal = bool(
            re.search(r"\b(?:not|never|stopped|tidak|tak|bukan)\s+\w*(?:working|clean|fixed|repaired|berfungsi|bersih|elok)\b", part, re.I)
        )
        if RESOLVED_RE.search(part) and not negated_normal and not ACTIVE_DEFECT_RE.search(part):
            continue
        low = part.casefold()
        # Traffic light clauses must not count as streetlight cues.
        is_traffic_signal = bool(UNSUPPORTED_TOPIC_PATTERNS["traffic_light"].search(part))
        # Special case: "air tak jalan" / "cannot flow" inside a drain clause IS a positive defect
        drain_no_flow = bool(NO_FLOW_BLOCKED_RE.search(part)) and bool(
            re.search(r"\b(?:drain|longkang|parit|culvert|gutter|saliran)\b", low)
        )
        if drain_no_flow:
            return True
        for cat, pattern in SUPPORTED_CUE_PATTERNS.items():
            if cat == "streetlight_out" and is_traffic_signal and not re.search(
                r"\b(?:street\s*lights?|lampu\s+jalan|lamp\s+post)\b", low
            ):
                continue
            if pattern.search(part):
                if cat == "blocked_drain" and re.search(r"\b(?:tak|tidak|cannot|can't)\s+(?:jalan|mengalir|flow|keluar|lalu)\b", low):
                    return True
                if cat == "streetlight_out" and re.search(
                    r"\b(?:tak|tidak|not|never|stopped)\s+(?:menyala|hidup|on|berfungsi|working)\b", low
                ):
                    return True
                if cat == "streetlight_out" and re.search(
                    r"\b(?:flicker(?:s|ing)?|berkelip|broken|rosak|padam|mati|dead|terbakar|dark)\b", low
                ) and not re.search(
                    r"\b(?:tak|tidak|tiada|not|never|bukan)\s+(?:rosak|padam|mati|berkelip|gelap|dark|broken)\b", low
                ):
                    return True
                if not is_negated_clause(part):
                    return True
    return False


class TextClassifier:
    def __init__(self, score_mode="top2_mean", include_zh_ta=True):
        if score_mode not in ("max", "top2_mean"):
            raise ValueError(f"Unsupported score_mode: {score_mode}")
        self.score_mode = score_mode
        self.include_zh_ta = bool(include_zh_ta)

        print("Loading Sentence Transformer model...")

        self.model = SentenceTransformer(
            MODEL_NAME,
            device="cpu",
        )

        self.core_category_embeddings = {
            category: self.model.encode(
                descriptions,
                normalize_embeddings=True,
                convert_to_numpy=True,
            )
            for category, descriptions in CORE_CATEGORY_DESCRIPTIONS.items()
        }
        self.core_negative_embeddings = self.model.encode(
            CORE_NEGATIVE_DESCRIPTIONS,
            normalize_embeddings=True,
            convert_to_numpy=True,
        )

        # Keep backward-compatible attribute names pointing to core pool
        self.category_embeddings = self.core_category_embeddings
        self.negative_embeddings = self.core_negative_embeddings

        self.zh_ta_category_embeddings = {}
        self.zh_ta_negative_embeddings = None
        if self.include_zh_ta:
            self.zh_ta_category_embeddings = {
                category: self.model.encode(
                    descriptions,
                    normalize_embeddings=True,
                    convert_to_numpy=True,
                )
                for category, descriptions in OPTIONAL_ZH_TA_CATEGORY_DESCRIPTIONS.items()
            }
            self.zh_ta_negative_embeddings = self.model.encode(
                OPTIONAL_ZH_TA_NEGATIVE_DESCRIPTIONS,
                normalize_embeddings=True,
                convert_to_numpy=True,
            )

    def _aggregate_score(self, similarities):
        arr = np.asarray(similarities, dtype=float)
        if arr.size == 0:
            return 0.0
        if self.score_mode == "top2_mean" and arr.size >= 2:
            top2 = np.partition(arr, -2)[-2:]
            return float(np.mean(top2))
        return float(np.max(arr))

    def _classification_embedding(self, description):
        if not description or not description.strip():
            raise ValueError("Complaint description cannot be empty.")

        normalized = normalize_malaysian_text(description) or description.strip()
        embedding = self.model.encode(
            normalized,
            normalize_embeddings=True,
            convert_to_numpy=True,
        )
        return embedding.tolist()

    def embed_text(self, description):
        if not description or not description.strip():
            raise ValueError("Complaint description cannot be empty.")
        if not hasattr(self, "_legacy_model"):
            self._legacy_model = SentenceTransformer(LEGACY_MODEL_NAME, device="cpu")
        return self._legacy_model.encode(
            description,
            normalize_embeddings=True,
            convert_to_numpy=True,
        ).tolist()

    def classify(self, description, *, include_embedding=True):
        raw_text = (description or "").strip()
        normalized = normalize_malaysian_text(raw_text)
        embedding = np.asarray(self._classification_embedding(raw_text))

        use_zh_ta = self.include_zh_ta and has_zh_ta_script(raw_text) and bool(self.zh_ta_category_embeddings)

        scores = {}
        for category, core_refs in self.core_category_embeddings.items():
            sims = core_refs @ embedding
            if use_zh_ta:
                extra_sims = self.zh_ta_category_embeddings[category] @ embedding
                sims = np.concatenate([sims, extra_sims])
            scores[category] = self._aggregate_score(sims)

        ranked = sorted(scores.items(), key=lambda item: item[1], reverse=True)
        best_category, best_score = ranked[0]
        second_category, second_score = ranked[1] if len(ranked) >= 2 else (None, 0.0)
        top_margin = best_score - second_score

        neg_sims = self.core_negative_embeddings @ embedding
        if use_zh_ta and self.zh_ta_negative_embeddings is not None:
            neg_sims = np.concatenate([neg_sims, self.zh_ta_negative_embeddings @ embedding])
        best_negative_score = float(np.max(neg_sims))

        unsupported_topics = detect_unsupported_topics(raw_text)
        if detect_normal_or_resolved_statement(raw_text) and "status_normal_or_resolved" not in unsupported_topics:
            unsupported_topics.append("status_normal_or_resolved")

        has_cue = has_supported_cue(raw_text)
        compound_supported = bool(unsupported_topics and has_cue)
        negative_override_blocked = False

        if unsupported_topics and not compound_supported:
            out_of_scope = True
            scope_status = "unsupported"
        elif best_negative_score > best_score and best_negative_score >= WEAK_SCORE_THRESHOLD:
            if has_cue:
                # Prevent polarity-blind negative cosine similarity from dropping explicit defects
                # (e.g. Malay streetlight/pothole complaints matching "berfungsi seperti biasa").
                out_of_scope = False
                scope_status = "supported" if best_score >= WEAK_SCORE_THRESHOLD else "insufficient_information"
                negative_override_blocked = True
            else:
                out_of_scope = True
                scope_status = "unsupported"
        elif best_score < WEAK_SCORE_THRESHOLD:
            out_of_scope = False
            scope_status = "insufficient_information"
        else:
            out_of_scope = False
            scope_status = "supported"

        ambiguous = (not out_of_scope) and (best_score >= WEAK_SCORE_THRESHOLD) and (top_margin < AMBIGUITY_MARGIN)
        if ambiguous:
            scope_status = "insufficient_information"

        return {
            "category": best_category,
            "matching_score": round(best_score, 5),
            "score_type": "cosine_similarity",
            "score_mode": self.score_mode,
            "category_scores": {
                category: round(score, 5) for category, score in ranked
            },
            "second_category": second_category,
            "second_score": round(second_score, 5),
            "top_margin": round(top_margin, 5),
            "ambiguous": ambiguous,
            "embedding": self.embed_text(raw_text) if include_embedding else None,
            "embedding_dimension": len(embedding),
            "out_of_scope": out_of_scope,
            "scope_status": scope_status,
            "unsupported_topics": unsupported_topics,
            "compound_supported": compound_supported,
            "has_supported_cue": has_cue,
            "negative_override_blocked": negative_override_blocked,
            "used_zh_ta_pool": use_zh_ta,
            "tamil_experimental": has_tamil_script(raw_text),
            "normalized_text": normalized,
            "negative_matching_score": round(best_negative_score, 5),
        }
