"""Mengenali maksud pertanyaan radio tanpa AI, dalam bahasa Indonesia dan Inggris, juga campurannya.

Prinsipnya: lebih baik mengaku tidak tahu daripada salah menjawab. Pertanyaan yang memuat kata pokok di luar
yang dikenal, atau yang menanyakan sebab, cara, dan pendapat, ditolak walaupun menyebut ban atau gap.
Diuji dengan kumpulan kalimat di kru/uji.
"""
from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from difflib import SequenceMatcher


@dataclass(slots=True, frozen=True)
class Maksud:
    kunci: str
    arg: str = ""

    def __str__(self) -> str:
        return f"{self.kunci}:{self.arg}" if self.arg else self.kunci


# salah dengar yang wajar, dan ejaan yang berbeda-beda
BETULKAN = [(re.compile(rf"\b(?:{a})\b"), b) for a, b in (
    (r"di ?er ?es|de ?er ?es|d r s", "drs"), (r"ai ?er ?es|i ?er ?es|e ?er ?es|e r s", "ers"), (r"sefti ?kar|safety ?kar|septi ?kar|savety car|safe tea car", "safety car"), (r"vi ?es ?si|fi ?es ?si|v s c|virtual safety car", "vsc"),
    (r"gep|geb|gab|gaap", "gap"), (r"a head", "ahead"), (r"be hind", "behind"), (r"masi", "masih"), (r"ujan", "hujan"), (r"depen", "depan"), (r"lep|leb", "lap"), (r"brapa\w?|brp", "berapa"), (r"kedepan", "ke depan"), (r"kebelakang", "ke belakang"), (r"banga[kp]?", "ban tidak"), (r"team made|tim mad", "teammate"),
    # yang berulang kali ditulis Whisper untuk ucapan Indonesia berderau
    (r"compon|kompo", "kompon"), (r"condisi|pondisi", "kondisi"), (r"mobile ?ku|mobile", "mobil"), (r"dibelakan\w?", "di belakang"), (r"didepan", "di depan"), (r"dimana", "di mana"), (r"seberapa ?dekat", "seberapa dekat"), (r"jara[tp]?", "jarak"),
    (r"lap beberapa|leg ke berapa|lap kebe\w+", "lap ke berapa"), (r"urutan kebe\w+", "urutan ke berapa"), (r"band|bang(?= apa)", "ban"), (r"letban|lep ban", "lap ban"), (r"lek ?ter ?baik|lep ?ter ?baik", "lap terbaik"), (r"benda ra ?k\w*ning", "bendera kuning"), (r"blue (?:fly|flak|flack)", "blue flag"),
    (r"peberapan?|pe berapa", "p berapa"), (r"pesa (?=\d)", "p"), (r"apatadi", "apa tadi"), (r"kopi", "copy"), (r"belom", "belum"), (r"masis", "masih"), (r"dibanding base", "dibanding best"), (r"track hijau", "trek hijau"), (r"gag|enggag", "tidak"), (r"rakan", "rekan"), (r"rekan tim", "teammate"),
    (r"boks|bok|books", "box"), (r"timet|tim ?meit|tim ?met|temate|tim ?mate|team ?mates?|rekan se ?tim|rekan tim|teman setim|the other car in our team|other car in our team", "teammate"),
    (r"rekan setimku|teammateku|teman setimku", "teammate"), (r"pit ?windo|pit ?windau|fit window", "pit window"), (r"tires?|tyers?|tayer|taiya", "tyre"), (r"tyres", "tyre"), (r"penal?ty|penaltys|penalties|pinalti|penaltinya|penaltiku", "penalti"),
    (r"fiul|fyul|fuels", "fuel"), (r"bensinnya|bensinku|bahan bakarnya|bahan bakar|bbm", "bensin"), (r"batre|baterei|batrei|baterenya|baterai\w+|batterai|batere", "baterai"),
    (r"nggak|gak|ga|ngga|enggak|kagak|ndak|tidak", "tidak"), (r"udah|sdh|dah", "sudah"), (r"gimana|gmn|bagaimana", "gimana"), (r"deket", "dekat"), (r"brp", "berapa"), (r"pake", "pakai"), (r"dapet", "dapat"), (r"who am i behind", "who is ahead"), (r"sum it up", "summary"),
    (r"bannya|banku|ban nya|ban ku", "ban"), (r"sayapku|sayapnya", "sayap"), (r"depannya", "depan"), (r"belakangku|belakangnya", "belakang"), (r"depanku", "depan"), (r"flags", "flag"), (r"gaps", "gap"), (r"limits", "limit"),
)]
ANGKA = {"satu": "1", "dua": "2", "tiga": "3", "empat": "4", "lima": "5", "enam": "6", "tujuh": "7", "delapan": "8", "sembilan": "9", "sepuluh": "10",
         "one": "1", "two": "2", "three": "3", "four": "4", "five": "5", "six": "6", "seven": "7", "eight": "8", "nine": "9", "ten": "10"}
SINGKAT = [(re.compile(a), b) for a, b in ((r"\b(who|what|where|when|how|it|he|she|that|there)'?s\b", r"\1 is"), (r"\b(we|you|they|what)'re\b", r"\1 are"), (r"\bi'm\b", "i am"), (r"\bi've\b", "i have"), (r"n't\b", " not"), (r"\bcant\b", "can not"), (r"'s\b", ""))]

# Sebab, cara, pendapat, masa lain, dan hal di luar data balapan. Data hanya tahu keadaan sekarang.
TOLAK = re.compile(r"\b(?:kualifikasi|qualifying|kenapa|mengapa|why|gara gara|besok|kemarin|tomorrow|yesterday|tahun lalu|last year|minggu depan|next (?:race|week|year)|juara|champion\w*|gaji|earn\w*|harga|cost\w*|price|menurut\w*|menang|win|won|plan [b-z]|rencana [b-z]|awet|the tyres last|how (?:do|can) i make|"
                   r"cara\w*|how (?:do|does|did|can|should|would) (?:i|you|we|he|they|it) \w*(?:brake|drive|overtake|win|setup|set|do|get|make|turn|go|save|warm|cool|defend|fix)|ideal\w*|bagus (?:buat|untuk|di|dipakai|berapa)|good (?:wing|setup|line)|setup|setelan|setting|tekanan|pressure|kecepatan maksimum|top speed|speed|kecepatan|"
                   r"nyalip|menyalip|overtak\w*|overtake|pass him|mikir\w*|thinking|think|joke|lucu|cerita|pesan makanan|order me|makan\w*|dinner|pizza|jam berapa|what time|game|panjang\w*|how long is this|circuit|sirkuit|team orders?|favou?rite|nama\w*|called|best team|paling bagus|is the best|"
                   r"percaya|suka|like most|marah|angry|rekor|record|start(?:ed)?|grid|sector two|kasih jalan|let (?:him|them) (?:by|through|past)|give the position|position back|how long is (?:a|the) (?:pit )?stop|(?:berapa )?lama(?:nya)? pit|pit stop tercepat|fastest (?:pit )?stop|stop tercepat|siapa yang salah|whose fault|vibration|getar\w*|bunyi|noise|poin|points?|harus gimana|what should i do|line)\b")

DEPAN = r"(?:depan|ahead|in front|front|infront)"
BELAKANG = r"(?:belakang|behind|far back|back)"
ORANG = r"(?:mobil|yang|orang|si|pembalap|lawan|musuh|rival|car|guy|one|driver|he|him|his|dia|cars)"
LAWAN_ARAH = re.compile(rf"\b{ORANG}\b(?: (?:di|yang|is|on|in|the|car|mobil|directly|right|just|that|ban|tyre))* {DEPAN}\b|\b{ORANG}\b(?: (?:di|yang|is|on|in|the|car|mobil|directly|right|just|that|ban|tyre))* {BELAKANG}\b|\b(?:di|yang|ban|tyre) (?:mobil )?(?:depan|belakang) (?:pakai|ban|tyre|sudah|kompon)\b|\bhe on\b|^(?:depan|belakang) (?:pakai|ban|kompon|sudah pit)")
JARAK = re.compile(r"\b(?:gap|jarak\w*|selisih\w*|interval|distance|how (?:far|close)|seberapa (?:jauh|dekat)|sedekat apa|sejauh apa|ketinggalan|tertinggal|jauh|dekat|close|far|berapa detik|how many seconds|seconds? to)\b")
BAN = re.compile(r"\b(?:ban|tyre|kompon|compound|rubber|karet)\b")
APA = r"(?:apa|what|which|mana)"

KENAL = set("""
blue biru
if most an gaps front back rejoin away catch make feel use used short break broke broken alright utuh buka banyak barusan bentar cepat putting come out in bad lose time wise holding should he did sharp count currently nih ya si
age pulling save saving rangkuman kehilangan selanjutnya bagus tipis parahnya hottest who whose rejoin sum
place fronts rears set talk through strategy need going be read order quick doing finisnya finishnya dateng datang nyala blue state hards mediums softs masuk want harus
p ban behind terbaikku berikut ringkas ringkasan ringkasin rangkum rangkumin balapan balapanku situasi situasinya summary summarise summarize situation temanku lapnya posisinya cuacanya hujannya bensinnya baterainya remnya treknya lawannya musuhnya gapnya kompon komponnya
a aa ada aja aku am and any apa apakah are at atau aktif aktifin again ahead after before be been bro bos boss bisa bilang belum belakang berapa berapakah berikutnya beda best box boxing brake brakes broken buat bukan butuh by can car cars
charge check cek close closest coba come comes coming compound condition copy corner cuaca current currently damage damaged dan dapat dari data deh dekat degrees delta denger dengar derajat depan detik di dia did distance do does dong done down drs dulu
earlier else enabled end enough ers fast faster fastest far fighting finis finish finished five fit fitting flag floor for forecast from front fuel full gap get getting give go going gone good green guy had has hati have he health hear heat hei hey hijau him his hot how hujan
i in info info ini interval into is it itu jadi jarak jauh juga just kah kalau kalah kalo kami kamu kapan karet kasih kaya ke kebutuhan keluar kena kepanasan kerusakan ketinggalan kira kita klasemen kompon kondisi kuat kuning kurang
lagi lambat langit langitnya lap lapku laps last lawan lead leader leading left lebih let lift coast level lihat lama lantai like limit long lose losing lot me masih masuk mau me memimpin mendung menit minutes minute mobil more much musuh my
nanti nearest need new next nih no not now nempel ok okay oke old on one onto oof or order other our out paling panas parah patah peluang pemimpin penalti penuh percent perlu persen personal phase pit pitting pitted plan please posisi position prakiraan punya putaran pace
race radio rain raining rainy rear remaining rem report rencana rencananya ring right rival rubber rugi running rusak safety car sama sampai saya sayap seberapa second seconds sedekat segini sekarang sekali selesai selisih seconds sektor sector setelah si siapa sih sisa slow slower so soon sob standing standings status still stop stopped stopping strategi strategy strateginya sudah suhu
ta tadi tanda tell temp temps temperature temperatures terakhir terbaik tercepat terdekat that the them there these they this those tikungan till time times tinggal to tolong top track trek treknya turn tyre two umur until up update urutan us usage vsc waktu warning warnings was we weather wear were wet what when where which who will wing window with worst would worry ya yang yellow yet you your yuk
aman habis abis aus keausan ganti pakai penuh kosong empty energi energy battery baterai deploy harvest bensin cukup hemat how sebutin sebut besar tempat pertama aspal aspalnya asphalt lintasan surface udara air
box p1 p2 p3 pb aja lho loh kan kok deh dah the of off lead gain gained kejar ngejar chase chasing catching sure half halfway bit seem looking look looks doing going life laps fresh worn degradation deg undercut overcut inters inter slicks slick soft medium hard wets penalty track trackku lagi nya ku mu pun nya dong tuh gitu gini banget sangat very really quite too
ai er es sc bendera flag peringatan hukuman detiknya putaranku lapnya hold on hang keep pushing push still remain laptime sector split mana where am many mate teammate twice kali times once dua tiga satu 1 2 3 4 5 6 7 8 9 10 lima gas air hope hopefully sini sana posisiku aktifnya di ke dari pada untuk buat dengan oleh dalam atas bawah
tidak gimana bagaimana jadwal jadwalnya schedule scheduled planned stint berhenti menuju mulai start starting expected expect chance chances percentage kemungkinan mungkin maybe might gonna bakal akan turun rintik gerimis basah kering dry drying reda badai storm storms clouds cloud cloudy berawan cerah clear dalam within sebelum
stay stays keluarnya masuknya dipakai available usable allowed range kosongnya terpakai sisanya ngambil under over between above below against versus vs compared compare dibanding banding bandingkan daripada than rata rekor record terus trus lalu kemudian also with without tanpa kedua both either serta side sebelah kiri kanan
report laporan kabar kabarnya semua all everything whole overall garis putih melewati melebihi limitnya jumlah count number total nomor berada being currently saat moment lepas nyaman comfortable healthy bersih rate how's kah
""".split())
# kata pokok yang nyaris benar dibetulkan; hanya untuk kata yang tidak dikenal, jadi kalimat yang sudah benar tidak tersentuh
POKOK = ("jarak", "kerusakan", "rusak", "depan", "belakang", "posisi", "baterai", "bensin", "keausan", "klasemen", "tikungan", "penalti", "strategi", "ringkasan", "terdekat", "terbaik", "tercepat", "peringatan", "cuaca", "warning", "weather", "forecast", "battery", "damage", "strategy",
         "position", "nearest", "closest", "standings", "summary", "behind", "ahead", "fastest", "temperature")
SAMBUNG = re.compile(r"\b(?:ke|sama|dengan|to|from|than|dibanding|dari|vs|in|di|at) ([a-z]{3,})\b")


def rapikan(teks: str) -> str:
    t = teks.lower().replace("’", "'").replace("-", " ")
    for a, b in SINGKAT:
        t = a.sub(b, t)
    t = " ".join(re.sub(r"[^a-z0-9à-ÿ ]+", " ", t).split())
    for a, b in BETULKAN:
        t = a.sub(b, t)
    t = " ".join(k[:-len(e)] if (e := next((e for e in ("nya", "ku", "mu") if k.endswith(e)), "")) and len(k) - len(e) >= 3 and k[:-len(e)] in KENAL else k for k in t.split())
    t = re.sub(r"\bp ?(\w+)\b", lambda m: f"p{ANGKA.get(m[1], m[1])}" if (ANGKA.get(m[1], m[1])).isdigit() else m[0], t)
    return " ".join(ANGKA.get(k, k) if re.search(rf"\b(?:top|lima|{k}) ?(?:besar|teratas)?\b", t) and k in ("lima", "sepuluh", "five", "ten") else k for k in t.split())


def cari_nama(t: str, nama: Sequence[str], ejaan: dict[str, str] | None = None) -> list[str]:
    """Nama yang paling mirip dengan salah satu kata, atau dua kata yang terdengar terpisah. Lebih dari satu berarti ragu."""
    kata = t.split()
    calon = [k for k in kata if len(k) >= 4 and k not in KENAL] + [a + b for a, b in zip(kata, kata[1:]) if len(a + b) >= 5 and not (a in KENAL and b in KENAL)]
    nilai: dict[str, float] = {}
    for n in nama:
        akhir = n.lower().split()[-1] if n.split() else ""
        bentuk = {akhir, *(x.lower() for x in (ejaan or {}).get(akhir.upper(), "").split("/") if x)}
        if len(akhir) < 3:
            continue
        s = max((SequenceMatcher(None, k, b).ratio() for k in calon for b in bentuk), default=0)
        if s >= .82:
            nilai[n] = s
    if not nilai:
        return []
    atas = max(nilai.values())
    return [n for n, s in nilai.items() if s >= atas - .04]


def kenali(teks: str, nama: Sequence[str] = (), ejaan: dict[str, str] | None = None) -> Maksud | None:
    """Maksud pertanyaan, atau None bila tidak yakin."""
    t = rapikan(teks)
    if not t:
        return None

    def ada(p: str) -> bool:
        return re.search(rf"\b(?:{p})\b", t) is not None

    # ---- perintah singkat ----
    if ada(r"ulang|ulangi|ulangin|repeat|say (?:that |it )?again|come again|pardon|^(?:hah |eh |sorry |maaf )?apa tadi|tadi (?:kamu )?(?:bilang|ngomong|katanya) apa|bilang apa|what did you (?:just )?say|what was that|(?:did not|do not|can not) (?:hear|catch)|tidak (?:denger|dengar|kedengeran|kedengaran)|missed that"):
        return Maksud("ulangi")
    if not ada(r"do not|jangan|stop") and ada(r"(?:bicara|ngomong|ngobrol|talk|speak) (?:lagi|again|to me)|(?:aktifin|nyalain|nyalakan|hidupin|resume|unmute|turn on|start) (?:the |lagi )?(?:radio\w*|suara\w*|talking)|boleh (?:ngomong|bicara)|radio (?:back )?on|aku (?:sudah )?siap dengar"):
        return Maksud("bicara")
    if ada(r"diam|diem|quiet|shut up|silence|silent|mute|hening|(?:jangan|stop|berhenti|do not) (?:dulu )?(?:ngomong|bicara|berisik|ganggu|talk|talking|ngobrol)|leave me alone|tenang dulu|jangan ganggu\w*|let me (?:drive|focus|concentrate)"):
        return Maksud("diam")
    if re.fullmatch(r"(?:(?:oke?|okay|sip|siap|copy|roger|that|thanks|thank|you|makasih|terima|kasih|understood|mengerti|paham|noted|got|it|mantap|nice|great|good|job|ya|yes|bagus|cheers|mate|bos|will|do|we|all) ?)+", t) and not ada("what|how"):
        return Maksud("copy")
    if m := _lintas(t, ada):
        return m
    if TOLAK.search(t):
        return None

    orang = cari_nama(t, nama, ejaan)
    if not orang:
        t = " ".join(next((p for p in POKOK if len(k) >= 4 and k not in KENAL and SequenceMatcher(None, k, p).ratio() >= .84), k) for k in t.split())
    if len(orang) > 1:
        return Maksud("nama_ragu")
    siapa = orang[0] if orang else ""
    asing = [m[1] for m in SAMBUNG.finditer(t) if m[1] not in KENAL and not siapa]
    sisa = [k for k in t.split() if k not in KENAL and not re.fullmatch(r"p?\d+", k)]
    if siapa:   # kata yang ternyata nama tidak dihitung asing
        a = siapa.lower().split()[-1]
        bentuk = [a, *(x.lower() for x in (ejaan or {}).get(a.upper(), "").split("/") if x)]
        sisa = [k for k in sisa if not any(SequenceMatcher(None, k, b).ratio() >= .6 or k in b for b in bentuk)]
    if asing or sisa:   # satu kata pokok yang tidak dikenal pun bisa berarti salah dengar
        return Maksud("nama_asing") if asing and JARAK.search(t) and len(sisa) <= 1 else None

    m = _topik(t, ada, siapa)
    # "siapa yang ..." menanyakan orang; hanya sebagian jawabannya memang berupa orang
    if m and ada("siapa|who|whose") and m.kunci not in ("siapa", "lawan", "lap_terbaik", "klasemen", "gap_depan", "gap_belakang", "gap_nama", "pit_lawan", "ban_lawan"):
        return None
    return m


# kata yang boleh muncul di pertanyaan soal mobil yang di-lap, overtake, dan pit stop tercepat; kata lain berarti maksudnya bukan itu
_ISI_LINTAS = frozenset("""
aku saya kita ku i we me my am are is the a an of to on in at for from be been have has had do does did will gonna going want wants about need who what how which there that this it one ones any some all
mobil yang mau akan bakal ada apa berapa siapa jarak gap jauh dekat seberapa sejauh sudah tadi ini itu di ke dari dengan sama dong sih ya nih kah lagi sekarang tolong bro bos bisa harus hari sejauh balapan total semua si orang pembalap kena jumlah banyak
depan belakang ahead behind front back infront next nearest closest terdekat far close distance seconds second detik many much car cars guy guys driver so now currently today race yet please up coming come through past by another
lap laps lapped lapping backmarker backmarkers traffic tertinggal ketinggalan lewat lewati dilewati melewati lewatin salip nyalip menyalip kusalip disalip susul nyusul menyusul overtake overtakes overtaken overtaking pass passed passing satu 1 down putaran posisi position
pit stop stops was were tidak nge kali tercepat paling cepat fastest quickest punya whose time waktu mana hit made
""".split())


def _lintas(t: str, ada) -> Maksud | None:   # noqa: ANN001
    """Lalu lintas di sekitar pemain: yang akan dan sudah di-lap, yang akan melewati, overtake, dan pit stop tercepat."""
    if any(k not in _ISI_LINTAS for k in t.split()):
        return None
    if ada(r"pit stop|stop") and ada("tercepat|fastest|quickest|paling cepat"):
        return Maksud("pit_tercepat")
    if ada("di mana|where|how do i|how can i") or ada("teammate"):
        return None
    ku = ada(r"aku|saya|kita|i|we|kusalip|have i|did i")
    berapa_mobil = ada(r"berapa (?:mobil|orang|pembalap|banyak)|(?:sudah )?berapa yang|how many (?:cars|guys|drivers|overtakes|backmarkers|passes)?|jumlah|berapa kali")
    lewat = r"lewat|lewati|lewatin|melewati|salip|nyalip|menyalip|kusalip|susul|menyusul|nyusul|overtake|overtakes|overtaken|pass|passed"
    di_lap = r"(?:mobil |orang |yang |sudah |mau |akan |bakal |aku |saya |kita |i |we |i am |we are |have i |about to |going to |to |have |been |car |cars |been )(?:nge )?lap(?:ped|ping)?\b(?! (?:terakhir|terbaik|tercepat|lagi|berapa|ke|tadi|ini|to go|left|down))"
    if berapa_mobil and ku and ada("nge lap|lapped|lap") and (ada("lapped|backmarkers?") or re.search(rf"\b{di_lap}", t)) and not ada("lap berapa|berapa lap|how many laps"):
        return Maksud("jumlah_lap")
    if berapa_mobil and ada(r"tertinggal|ketinggalan|a lap down|1 lap down") and ada("lap|laps") and not ada("berapa lap|how many laps"):
        return Maksud("jumlah_lap")
    if berapa_mobil and ku and ada(lewat):
        return Maksud("jumlah_salip")
    if ada(r"(?:mau|akan|bakal) (?:aku|saya|kita) (?:nge )?lap"):
        return Maksud("lap_depan")
    # yang akan melewati pemain: arahnya dari belakang, atau pemain yang di-lap
    if ada("siapa|who|ada") and (ada(BELAKANG) and ada(r"lewat|melewati|lapping|lap|coming through|come through|come by|coming by|mau lewat") or ada(r"(?:nge lap|lapping|lap) (?:aku|saya|me|us)|coming through|(?:mau|akan) (?:nyalip|salip|melewati|lewat) (?:aku|saya)|about to (?:lap|pass) me")):
        return Maksud("melap") if not ada("berapa detik") or ada(BELAKANG) else None
    if ada("backmarkers?|traffic") or ku and re.search(rf"\b{di_lap}", t) and ada(r"mau|akan|bakal|about|going|to lap|lapping|depan|ahead|jarak|jauh|dekat|far|close") or ada(DEPAN) and ada("lapped|tertinggal|ketinggalan") and ada("lap|lapped"):
        return Maksud("lap_depan") if ada(rf"{DEPAN}|jarak|gap|jauh|dekat|berapa|siapa|who|how|ada|any|there|mau|next|terdekat|nearest|closest") else None
    return None


def _topik(t: str, ada, siapa: str) -> Maksud | None:   # noqa: ANN001
    ban, jarak = BAN.search(t), JARAK.search(t)
    depan, belakang = ada(DEPAN), ada(BELAKANG)
    arah = "depan" if depan and not belakang else "belakang" if belakang and not depan else ""
    lawan = siapa or (arah if LAWAN_ARAH.search(t) else "") or ("teammate" if ada("teammate") else "")
    nomor = m[1] if (m := re.search(r"\bp(\d{1,2})\b", t)) else ""

    if ada(r"ringkas\w*|rangkum\w*|summary|summari[sz]e|sum up|situasi\w*|situation|kabar terakhir") or re.fullmatch(r"(?:give me |kasih |minta )?(?:an |any |a )?(?:quick )?(?:update|kabar|status)(?: dong| please)?|how are we doing(?: out here)?", t):
        return Maksud("ringkasan")
    if ada(r"rusak\w*|kerusakan|damaged?|broken|patah|sayap|wing|floor|lantai|sidepod|diffuser") or ada(r"kondisi mobil\w*|how is (?:the|my|our) car|mobil(?:ku)? (?:gimana|aman|oke)|car (?:ok|okay|alright)"):
        return None if siapa or ada(r"teammate|harus|should|angle|pakai|which|sudut") or LAWAN_ARAH.search(t) and not ada(r"sayap|wing") else Maksud("rusak")
    if ada(r"safety car|vsc|sc") and not ada(r"pit|box|stop|ban|tyre"):
        if ada("drs|ers|bensin|fuel"):
            return None
        return Maksud("sc", "kapan" if ada("kapan|when|how long") else "")
    if ada(r"blue flag|bendera biru|bendera blue"):
        return Maksud("bendera", "biru")
    if ada(r"flag|bendera|yellow|kuning|(?:are we |is it |trek |lintasan |track (?:is )?)(?:green|hijau)"):
        return Maksud("bendera")
    if ada(r"penalti|warnings?|peringatan|track limit|hukuman"):
        return None if lawan else Maksud("penalti")
    if ada(r"hujan\w*|rain\w*|cuaca\w*|weather|forecast|prakiraan|langit\w*|mendung|gerimis|basah|wet|kering|dry|storms?|badai"):
        if ban or ada("inters?|wets|slicks?") or ada("wet") and ada("tyre"):
            return None if ada("suhu|temps?") else Maksud("ban_ganti")
        return Maksud("hujan")
    if ada(r"bensin|fuel|lift (?:and|n) coast"):
        return None if lawan else Maksud("bbm")
    if ada("drs"):
        return None if lawan and not jarak and not ada("range|jarak|dapat|have") else Maksud("drs")
    if ada(r"ers|baterai|battery|charge|energ[iy]|deploy"):
        return None if lawan else Maksud("ers")
    if ada(r"rem|brakes?") and not ada("later|earlier|lebih awal|bias"):
        return None if lawan else Maksud("rem")
    if ada(r"suhu|temps?|temperatures?|panas\w*|hot|derajat|degrees") and ada(r"trek\w*|track|aspal\w*|lintasan|asphalt|surface"):
        return Maksud("suhu_trek")

    henti = (bool(siapa) and ada("(?:been|come|gone) in")) or ada(r"pit|pitted|pitting|stopp?ed|stopping|box|boxing|berhenti")
    if not lawan and henti and ada(r"keluar (?:di|posisi|p)|(?:come|coming|be) out|rejoin|jadi (?:posisi|p) berapa"):
        return Maksud("pit_keluar")
    if lawan and henti:
        return Maksud("pit_lawan", lawan)
    if not lawan and (ada(r"going onto|go onto|fitting|putting on") or not lawan and ada("inters?|slicks?|hards|mediums|softs") and ada(r"perlu|butuh|need|going|go|to|or|atau|ganti|pakai|box|stop") or (ban or ada("inters?|slicks?|soft|medium|hard")) and ada(APA) and ada(r"nanti|habis ini|abis ini|setelah ini|berikut\w*|selanjut\w*|ganti|next|onto|fit|after|at the stop|box|pit|stop")):
        return Maksud("ban_ganti")
    if ada(r"(?:is|has|does|did|will) (?!(?:it|my|our|the|this|there|we|i|pit|box|a|still|now)\b)\w+ (?:\w+ )?(?:pit|pitting|pitted|box|boxing|stop|stopping)"):   # menanyakan orang lain yang namanya tidak tertangkap
        return None
    if henti or ada(r"(?:my|the|next|our|when is|kapan|need to|have to|to|should we|do we) stop|want me in|come in (?:now|this lap)|(?:harus|perlu|kapan|suruh) masuk|masuk sekarang|strateg\w*|plan|rencana\w*|undercut|overcut|jadwal\w*") or ban and ada("ganti"):
        return None if lawan else Maksud("pit")
    if ban and (ada(r"fastest|tercepat|paling cepat|sets?|cadangan|terbaik|best") or lawan and ada(r"suhu\w*|temps?|temperature|hot\w*|panas|derajat|aus|wear|worn")):
        return None if not ada("this set|set ini") else Maksud("ban")
    if ban or ada("he on|(?:my|the) (?:fronts|rears)|this set"):
        return None if lawan == "teammate" and jarak else Maksud("ban_lawan", lawan or arah) if lawan else Maksud("ban")
    if ada(r"wear|keausan|aus"):
        return None if lawan or ada(r"slow\w*|losing|lambat") else Maksud("ban")

    if ada("teammate"):
        return Maksud("teman")
    if ada(r"tikungan|corner|turn|sektor|sector") or ada(r"where|di mana|mana") and ada(r"kehilangan|losing|lose|rugi|kalah|lambat|slow\w*"):
        return Maksud("tikungan") if ada(r"kehilangan|kalah|rugi|lambat|slow\w*|losing|lose|worst|terburuk|paling") and not lawan else None
    if ada(r"lap terbaik\w*|best lap|best time|paling cepat lap|terbaik\w*|tercepat|fastest|personal best|pb"):
        return None if lawan or ada(r"sektor|sector|tikungan|corner") else Maksud("lap_terbaik")
    if ada(r"klasemen|standings?|running order|(?:read|give) \w* the order|(?:top|besar) \d+|\d+ besar|urutan (?:balapan|semua)|top (?:five|ten|lima|sepuluh)"):
        return Maksud("klasemen", "10" if ada("10|ten|sepuluh") else "")
    if ada(r"is (?:this|it) (?:the )?(?:last|final) lap|(?:ini|sudah|sekarang) (?:sudah )?lap terakhir|lap terakhir (?:bukan|ya|belum|kan)"):
        return Maksud("lap")
    if ada(r"lap (?:tadi|barusan|kemarin|terakhir)|last lap|that lap|lap ?times?|laptime|waktu lap\w*|pace|laju\w*|delta") or not lawan and ada(r"faster|slower|lebih (?:cepat|lambat)"):
        return None if lawan else Maksud("laju")
    if ada(r"laps?|putaran") and ada(r"berapa|how many|sisa|tinggal|masih|what|which|remaining|left|to go|ke") or ada(r"how far to the (?:end|flag|finish)|lama \w* ?finis\w*|finisnya|finishnya|how (?:long|much) (?:is )?left|how long (?:to|until) the (?:end|flag|finish)|kapan (?:finis|selesai)"):
        return None if lawan or ada("stop") else Maksud("lap")

    tanya_siapa = ada("siapa|who")
    if not jarak and (ada("pulling away") or ada("catching me")):
        return Maksud("gap_depan" if ada("pulling away") and depan else "gap_belakang" if ada("catching me") else "gap_dua")
    if jarak or ada(r"how many seconds"):
        if tanya_siapa and ada(r"paling dekat|terdekat|closest|nearest"):
            return Maksud("lawan")
        if siapa:
            return None if ada(r"naik|turun|up|down") else Maksud("gap_nama", siapa)
        if ada(r"pemimpin|leader|lead|leading|p1|pimpinan"):
            return Maksud("gap_pemimpin")
        if nomor:
            return Maksud("gap_nama", f"P{nomor}")
        if arah:
            return Maksud(f"gap_{arah}")
        if ada(r"(?:gap|jarak|selisih|interval|distance) (?:is )?(?:to|ke|sama|dengan)"):   # ada tujuannya, tetapi tidak tertangkap
            return None
        return Maksud("gap_dua") if ada("gap|jarak\\w*|interval|selisih") else Maksud("lawan") if ada("paling dekat") else None
    if ada(r"terdekat|closest|nearest|(?:am i|kita) (?:fighting|racing)|fighting"):
        return Maksud("lawan")
    if siapa:
        return Maksud("posisi_nama", siapa) if ada(r"posisi|position|di mana|where|p berapa|di p|what p|urutan|mana") else None
    if tanya_siapa or ada("nempel"):
        if ada(r"memimpin|pemimpin|leading|leader|p1|in the lead"):
            return Maksud("siapa", "pemimpin")
        if nomor or arah:
            return Maksud("siapa", nomor or arah)
        return None
    if ada(r"posisi\w*|position|p berapa|what p|urutan\w*|where am i|where are we|aku di mana|kita di mana|what place|which place"):
        return Maksud("siapa", arah) if lawan and arah else None if ada("percent|persen") else Maksud("posisi")
    return None
