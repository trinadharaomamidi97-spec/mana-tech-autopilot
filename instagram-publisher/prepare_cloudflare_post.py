#!/usr/bin/env python3
"""Generate a four-image photo-only carousel and an independent Story image.

Cloudflare Workers AI creates the artwork; this script only crops and saves it.
Captions stay in the Instagram manifest and are never drawn onto images.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import tempfile
from datetime import date
from pathlib import Path

from PIL import Image, ImageOps
from commons_poster import RAW_PREFIX, TOPICS
from cloudflare_image import cloudflare_generate, save_variants

ROOT = Path(__file__).resolve().parents[1]
BASE_DATE = date(2026, 11, 17)
REPO = "trinadharaomamidi97-spec/mana-tech-autopilot"
FEED_SLIDES = 4


def _legacy_topic(slug: str) -> dict:
    return next(item for item in TOPICS if item["slug"] == slug)


# Existing non-devotional rotation, preserved for dates outside the test.
TOPIC_ROTATION = [
    _legacy_topic("octopus-three-hearts"),
    _legacy_topic("deep-sea-bioluminescence"),
    _legacy_topic("venus-long-day"),
    _legacy_topic("black-holes"),
    {
        "slug": "axolotl-regeneration", "category": "ANIMAL BIOLOGY",
        "title": "తన శరీర భాగాలను తిరిగి పెంచుకునే జీవి!",
        "description": "ఆక్సొలాటిల్ అనే సాలమాండర్ తన కాళ్లు, తోకతో పాటు కొన్ని ఇతర శరీర భాగాలను కూడా తిరిగి పెంచుకోగలదు. ఈ ప్రత్యేక సామర్థ్యాన్ని శాస్త్రవేత్తలు కణజాల పునరుత్పత్తిని అర్థం చేసుకోవడానికి అధ్యయనం చేస్తున్నారు.",
        "cta": "ఈ జీవి గురించి మీకు ఆశ్చర్యంగా అనిపించిన విషయం ఏది?",
        "source_title": "Axolotl — Smithsonian's National Zoo",
        "source_url": "https://nationalzoo.si.edu/animals/axolotl",
        "hashtags": ["#ManaTechTelugu", "#Axolotl", "#AnimalFacts", "#Wildlife", "#Science"],
    },
    {
        "slug": "aurora-lights", "category": "SPACE & NATURE",
        "title": "ఆకాశంలో రంగుల కాంతుల నాట్యం!",
        "description": "అరోరా కాంతులు సూర్యుడి నుంచి వచ్చిన విద్యుత్ ఆవేశిత కణాలు భూమి వాతావరణంలోని వాయువులతో పరస్పరం చర్య చేసినప్పుడు ఏర్పడతాయి. ఈ ప్రక్రియ వల్ల ధ్రువ ప్రాంతాల ఆకాశంలో ఆకుపచ్చ, గులాబీ, ఊదా వంటి రంగులు కనిపించవచ్చు.",
        "cta": "ఈ రంగుల ఆకాశాన్ని ప్రత్యక్షంగా చూడాలనుకుంటున్నారా?",
        "source_title": "Auroras — NASA Science",
        "source_url": "https://science.nasa.gov/sun/auroras/",
        "hashtags": ["#ManaTechTelugu", "#Aurora", "#NorthernLights", "#SpaceScience", "#Nature"],
    },
    {
        "slug": "honeybee-waggle-dance", "category": "ANIMAL BEHAVIOUR",
        "title": "తేనెటీగలు నాట్యంతో దారి చెబుతాయి!",
        "description": "ఆహారం ఉన్న ప్రదేశం దిశ, దూరం గురించి తేనెటీగలు తమ గూడు సహచరాలకు వాగుల్ డాన్స్ ద్వారా సంకేతాలు ఇస్తాయి. నాట్యంలో శరీరాన్ని కదిలించే తీరు ఆహార వనరుల స్థానాన్ని తెలియజేయడంలో సహాయపడుతుంది.",
        "cta": "ఇలాంటి సమాచార వ్యవస్థను ఊహించగలరా?",
        "source_title": "Bee Communication — USDA Agricultural Research Service",
        "source_url": "https://www.ars.usda.gov/",
        "hashtags": ["#ManaTechTelugu", "#HoneyBees", "#AnimalBehaviour", "#NatureFacts", "#Science"],
    },
    {
        "slug": "coral-reef-life", "category": "OCEAN LIFE",
        "title": "సముద్రంలో రంగుల నగరాలు!",
        "description": "పగడపు దిబ్బలు అనేక సముద్ర జీవులకు ఆహారం, ఆశ్రయం అందించే సంక్లిష్ట పర్యావరణ వ్యవస్థలు. పగడాలు చిన్న జంతువులు; వాటిలో నివసించే సూక్ష్మ శైవలాలతో ఉన్న సంబంధం వాటి జీవనానికి ముఖ్యమైనది.",
        "cta": "పగడపు దిబ్బల్లో మీకు కనిపించాలనుకునే జీవి ఏది?",
        "source_title": "Corals and Coral Reefs — NOAA",
        "source_url": "https://oceanservice.noaa.gov/education/tutorial_corals/",
        "hashtags": ["#ManaTechTelugu", "#CoralReefs", "#OceanLife", "#MarineScience", "#Nature"],
    },
    {
        "slug": "monarch-butterfly-migration", "category": "WILDLIFE",
        "title": "వేల కిలోమీటర్లు ప్రయాణించే సీతాకోకచిలుక!",
        "description": "మోనార్క్ సీతాకోకచిలుకలు ఉత్తర అమెరికాలోని ప్రాంతాల నుంచి మెక్సికోలోని శీతాకాల నివాస ప్రాంతాలకు దీర్ఘదూర వలస ప్రయాణం చేస్తాయి. ఈ ప్రయాణంలో అనేక తరాల సీతాకోకచిలుకలు భాగమవుతాయి.",
        "cta": "ఇంత చిన్న జీవి చేసే ప్రయాణం ఆశ్చర్యంగా ఉందా?",
        "source_title": "Monarch Butterfly — U.S. Fish & Wildlife Service",
        "source_url": "https://www.fws.gov/species/monarch-butterfly-danaus-plexippus",
        "hashtags": ["#ManaTechTelugu", "#MonarchButterfly", "#Migration", "#Wildlife", "#NatureFacts"],
    },
    {
        "slug": "saturn-rings", "category": "PLANETARY SCIENCE",
        "title": "మంచు ముక్కలతో ఏర్పడిన గ్రహపు వలయాలు!",
        "description": "శని గ్రహపు వలయాలు అనేక చిన్న మంచు, రాతి ముక్కలతో ఏర్పడ్డాయి. అవి గ్రహం చుట్టూ వేర్వేరు కక్ష్యల్లో తిరుగుతూ విస్తారమైన వలయాల్లా కనిపిస్తాయి.",
        "cta": "శని వలయాలను దగ్గరగా చూడగలిగితే ఎలా ఉంటుంది?",
        "source_title": "Saturn — NASA Science",
        "source_url": "https://science.nasa.gov/saturn/",
        "hashtags": ["#ManaTechTelugu", "#Saturn", "#PlanetScience", "#NASA", "#SpaceFacts"],
    },
    {
        "slug": "tardigrade", "category": "MICRO WORLD",
        "title": "అతి చిన్నదైనా అద్భుతమైన జీవి!",
        "description": "టార్డిగ్రేడ్‌లు సూక్ష్మ పరిమాణం గల ఎనిమిది కాళ్ల జీవులు. కొన్ని జాతులు అననుకూల పరిస్థితుల్లో తమ జీవక్రియను తీవ్రంగా తగ్గించి తాత్కాలికంగా తట్టుకునే స్థితిలోకి వెళ్లగలవు.",
        "cta": "ఇంత చిన్న జీవి గురించి ముందెప్పుడైనా విన్నారా?",
        "source_title": "Tardigrades — NASA Astrobiology",
        "source_url": "https://astrobiology.nasa.gov/",
        "hashtags": ["#ManaTechTelugu", "#Tardigrade", "#MicroWorld", "#Biology", "#ScienceFacts"],
    },
]


# Seven-day devotional creative test: 21–27 December 2026.
# After this window, the existing science/nature rotation resumes unchanged.
DEVOTIONAL_TEST_START = date(2026, 12, 21)
DEVOTIONAL_TEST_END = date(2026, 12, 27)
DEVOTIONAL_TEST_TOPICS = [
    {
        "slug": "shiva-parvati-divine-love", "category": "DEVOTIONAL",
        "title": "శివపార్వతుల దివ్యమైన అనుబంధం",
        "description": "శివపార్వతుల రూపం ప్రేమ, పరస్పర గౌరవం, శక్తి మరియు ప్రశాంతతకు ప్రతీకగా భక్తి సంప్రదాయాల్లో ఆరాధించబడుతుంది. ఈ దివ్య జంటను సున్నితమైన, ప్రశాంతమైన కళాత్మక రూపంలో చూపించే భక్తి చిత్రం.",
        "cta": "ఓం నమః శివాయ అని కామెంట్ చేయండి.",
        "source_title": "Hindu devotional tradition",
        "source_url": "https://www.britannica.com/topic/Hinduism",
        "hashtags": ["#ManaTechTelugu", "#ShivaParvati", "#LordShiva", "#DevotionalArt", "#SanatanaDharma"],
    },
    {
        "slug": "lord-venkateswara", "category": "DEVOTIONAL",
        "title": "శ్రీ వేంకటేశ్వర స్వామి దివ్య దర్శనం",
        "description": "తిరుమల శ్రీ వేంకటేశ్వర స్వామి భక్తుల ఆరాధనలో కరుణ, ఆశీర్వాదం మరియు ఆశకు ప్రతీక. బంగారు ఆభరణాలు, పచ్చని పట్టువస్త్రాలు, వైభవమైన ఆలయ నేపథ్యంతో గౌరవప్రదమైన దివ్య రూపం.",
        "cta": "గోవిందా గోవిందా అని కామెంట్ చేయండి.",
        "source_title": "Tirumala Tirupati Devasthanams",
        "source_url": "https://www.tirumala.org/",
        "hashtags": ["#ManaTechTelugu", "#Govinda", "#Venkateswara", "#Tirumala", "#Devotional"],
    },
    {
        "slug": "lord-krishna", "category": "DEVOTIONAL",
        "title": "మురళీ మోహనుడి మనోహర రూపం",
        "description": "శ్రీకృష్ణుడి వేణుగానం, మయూర పింఛం మరియు ప్రశాంతమైన చిరునవ్వు భక్తి కళలో ఆనందం, ప్రేమ మరియు దైవిక సౌందర్యాన్ని ప్రతిబింబిస్తాయి. వృందావన ప్రకృతి మధ్య మనోహరమైన దృశ్యం.",
        "cta": "జై శ్రీకృష్ణ అని కామెంట్ చేయండి.",
        "source_title": "Hindu devotional tradition",
        "source_url": "https://www.britannica.com/topic/Krishna-Hindu-deity",
        "hashtags": ["#ManaTechTelugu", "#LordKrishna", "#RadheKrishna", "#Vrindavan", "#DevotionalArt"],
    },
    {
        "slug": "rama-sita", "category": "DEVOTIONAL",
        "title": "శ్రీరామ సీతమ్మల కల్యాణ వైభవం",
        "description": "శ్రీరాముడు మరియు సీతాదేవి రూపాలు ధర్మం, నిబద్ధత, సహనం మరియు పరస్పర గౌరవానికి ప్రతీకలుగా భక్తి సంప్రదాయాల్లో నిలిచాయి. పుష్పాలతో అలంకరించిన దివ్యమైన ఆలయ వాతావరణం.",
        "cta": "జై శ్రీరామ్ అని కామెంట్ చేయండి.",
        "source_title": "Hindu devotional tradition",
        "source_url": "https://www.britannica.com/topic/Rama-Hindu-deity",
        "hashtags": ["#ManaTechTelugu", "#JaiShriRam", "#SitaRam", "#Ramayana", "#Devotional"],
    },
    {
        "slug": "lord-ganesha", "category": "DEVOTIONAL",
        "title": "విఘ్నేశ్వరుడి ఆశీర్వాదం",
        "description": "గణపతి స్వామి జ్ఞానం, శుభారంభం మరియు విఘ్నాలను తొలగించే దైవంగా పూజించబడతారు. సాంప్రదాయ ఆభరణాలు, పుష్పాలు మరియు దీపాల వెలుగులతో అందమైన భక్తి దృశ్యం.",
        "cta": "గణపతి బప్పా మోరియా అని కామెంట్ చేయండి.",
        "source_title": "Hindu devotional tradition",
        "source_url": "https://www.britannica.com/topic/Ganesha",
        "hashtags": ["#ManaTechTelugu", "#LordGanesha", "#Ganesh", "#Ganapathi", "#DevotionalArt"],
    },
    {
        "slug": "goddess-durga", "category": "DEVOTIONAL",
        "title": "జగన్మాత దుర్గాదేవి దివ్య తేజస్సు",
        "description": "దుర్గాదేవి శక్తి, ధైర్యం మరియు ధర్మ విజయానికి ప్రతీకగా ఆరాధించబడతారు. సింహవాహనంపై తేజోవంతంగా, సంప్రదాయ అలంకరణలతో గౌరవప్రదమైన దివ్య రూపం.",
        "cta": "జై మాతా దీ అని కామెంట్ చేయండి.",
        "source_title": "Hindu devotional tradition",
        "source_url": "https://www.britannica.com/topic/Durga",
        "hashtags": ["#ManaTechTelugu", "#DurgaMata", "#JaiMataDi", "#DivineShakti", "#Devotional"],
    },
    {
        "slug": "lord-hanuman", "category": "DEVOTIONAL",
        "title": "ఆంజనేయ స్వామి భక్తి బలం",
        "description": "హనుమంతుడు అపారమైన భక్తి, ధైర్యం, సేవాభావం మరియు బలానికి ప్రతీకగా కొలవబడతారు. ఉదయపు దివ్య కాంతిలో ఆలయ ప్రాంగణంతో కూడిన శక్తివంతమైన, భక్తిపూర్వక చిత్రం.",
        "cta": "జై హనుమాన్ అని కామెంట్ చేయండి.",
        "source_title": "Hindu devotional tradition",
        "source_url": "https://www.britannica.com/topic/Hanuman",
        "hashtags": ["#ManaTechTelugu", "#JaiHanuman", "#AnjaneyaSwamy", "#Hanuman", "#DevotionalArt"],
    },
]


def select_topic(post_date: date) -> dict:
    """Use devotional topics for the approved seven-day test, then resume the old rotation."""
    if DEVOTIONAL_TEST_START <= post_date <= DEVOTIONAL_TEST_END:
        day_index = (post_date - DEVOTIONAL_TEST_START).days
        return DEVOTIONAL_TEST_TOPICS[day_index]
    day_index = (post_date - BASE_DATE).days
    return TOPIC_ROTATION[day_index % len(TOPIC_ROTATION)]


def slide_copy(topic: dict) -> list[tuple[str, str]]:
    parts = [part.strip() for part in topic["description"].replace("।", ".").split(".") if part.strip()]
    facts = (parts + [topic["cta"], topic["description"]])[:3]
    return [
        (topic["title"], facts[0]),
        ("ఇంకో ఆసక్తికర విషయం", facts[1]),
        ("ఇది ఎందుకు ప్రత్యేకం?", facts[2]),
        ("మీ అభిప్రాయం?", topic["cta"]),
    ]


def make_prompt(topic: dict, slide_number: int, heading: str = "", body: str = "") -> str:
    """Build image instructions that match the selected topic category."""
    subject = topic["slug"].replace("-", " ")
    category = topic.get("category", "").casefold()
    if category == "devotional":
        directions = (
            "a breathtaking full devotional portrait with a clear, reverent focal subject",
            "a grand sacred setting with ornate gold details, lamps and rich atmosphere",
            "a close portrait emphasizing serene expression, traditional ornaments and fine details",
            "a distinctive cinematic devotional scene with flowers, glowing lamps and depth",
        )
        style = (
            "Create premium, ultra-detailed 4K-style Hindu devotional artwork. Depict the "
            "specific deity named in the topic respectfully, with recognizable traditional "
            "iconography, accurate attributes, serene expression, graceful anatomy, intricate "
            "ornaments and traditional clothing. Use vibrant jewel tones, emerald greens, warm "
            "gold, cinematic radiant lighting, realistic textures and exceptional fine detail. "
            "Avoid inaccurate iconography, distorted hands, extra fingers or malformed features. "
        )
        focal = "the deity"
    else:
        directions = (
            "a striking realistic wildlife or scientific subject in its natural environment",
            "a cinematic wide environmental view that explains the subject visually",
            "a detailed close-up showing the subject's most distinctive real-world features",
            "a visually compelling documentary-style scene with natural depth and lighting",
        )
        style = (
            "Create premium, photorealistic 4K-style science and nature documentary artwork "
            "about the exact topic provided. Show scientifically plausible details, realistic "
            "textures, natural lighting, accurate proportions and a clear visual focal subject. "
            "Do not add religious, devotional, deity, temple or unrelated subject matter. "
        )
        focal = "the scientific or natural subject"
    return (
        style
        + f"Image {slide_number} of a four-image Instagram carousel about {subject}. "
        + f"Visual direction: {directions[slide_number - 1]}. "
        + f"Topic context for visual accuracy: {topic['description']} "
        + f"Create a polished, visually striking, high-resolution composition with {focal} "
        + "large, clear and beautifully lit. Feed crop-safe portrait 4:5 composition, 1080x1350. "
        + "ABSOLUTELY NO text, letters, captions, typography, logos, watermarks, borders, frames, "
        + "panels, boxes, banners, infographic elements or poster layout. Create a clean standalone "
        + "image containing artwork only; do not leave space for text or add graphic overlays."
    )


def render_clean_image(base_bytes: bytes, output_path: Path) -> None:
    """Save AI artwork only; never draw text, panels or graphic overlays."""
    from io import BytesIO

    with Image.open(BytesIO(base_bytes)) as source:
        image = ImageOps.fit(
            source.convert("RGB"), (1080, 1350),
            method=Image.Resampling.LANCZOS, centering=(0.5, 0.5),
        )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    image.save(output_path, "JPEG", quality=94, optimize=True, progressive=True)
    if output_path.stat().st_size > 8 * 1024 * 1024:
        raise RuntimeError(f"Instagram carousel image exceeds 8 MB: {output_path.name}")
    with Image.open(output_path) as check:
        if check.size != (1080, 1350):
            raise RuntimeError(f"Unexpected carousel image dimensions: {check.size}")
        check.verify()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--date", required=True, help="Publishing date YYYY-MM-DD")
    args = parser.parse_args()
    post_date = date.fromisoformat(args.date)
    date_text = post_date.isoformat()

    feed_manifest = ROOT / "posts" / f"{date_text}.json"
    feed_dir = ROOT / "posts" / "images" / date_text
    story_manifest = ROOT / "stories" / f"{date_text}.json"
    story_image = ROOT / "stories" / "images" / date_text / "story-01.jpg"
    if any(p.exists() for p in (feed_manifest, feed_dir, story_manifest, story_image)):
        raise RuntimeError(f"Assets already exist for {date_text}; refusing to overwrite or risk duplicate publishing.")

    topic = select_topic(post_date)
    print(f"Selected topic: {topic['slug']} — {topic['title']}")
    account_id = os.getenv("CLOUDFLARE_ACCOUNT_ID", "").strip()
    token = os.getenv("CLOUDFLARE_API_TOKEN", "").strip()
    if not account_id or not token:
        raise RuntimeError("Cloudflare account/token GitHub Actions secrets are missing.")
    slide_text = slide_copy(topic)

    with tempfile.TemporaryDirectory(prefix="mana-tech-ai-") as tmp:
        temp_dir = Path(tmp)
        image_urls: list[str] = []
        for number, (heading, body) in enumerate(slide_text, start=1):
            print(f"Generating clean photo-only image {number}/{FEED_SLIDES}...")
            generated = cloudflare_generate(
                make_prompt(topic, number, heading, body), account_id, token
            )
            output = feed_dir / f"post-{number:02d}.jpg"
            render_clean_image(generated, output)
            image_urls.append(
                RAW_PREFIX + f"posts/images/{date_text}/post-{number:02d}.jpg"
            )

        # Keep the existing Story workflow independent: one dedicated AI Story image.
        print("Generating the separate Story image...")
        story_bytes = cloudflare_generate(
            "Create premium ultra-detailed 4K-style Hindu devotional digital artwork in "
            "vertical 9:16 Story composition about "
            + topic["slug"].replace("-", " ")
            + ". Show the deity respectfully with recognizable traditional iconography, "
              "serene expression, graceful anatomy, intricate gold ornaments, rich traditional "
              "clothing, beautiful temple details, flowers, glowing lamps and a luminous sacred "
              "atmosphere. Use vibrant emerald green, warm gold and jewel tones, cinematic light, "
              "crisp fine detail and a strong central focal subject. Keep the deity fully inside "
              "the vertical frame. No text, letters, captions, logos, watermarks, panels, boxes, "
              "borders, poster design, infographic or graphic overlays. Clean artwork only.",
            account_id, token,
        )
        story_dir = temp_dir / "story"
        save_variants(story_bytes, story_dir)
        story_image.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(story_dir / "story-9x16.jpg", story_image)

    ai_note = "చిత్రాలు AI ద్వారా రూపొందించిన కళాత్మక దృశ్యాలు; సమాచార వివరాలకు మూలాన్ని చూడండి."
    feed_post = {
        "id": f"{date_text}-01",
        "status": "staged",
        "topic": topic["slug"],
        "language": "te",
        "title": topic["title"],
        "description": topic["description"],
        "call_to_action": topic["cta"],
        "hashtags": topic["hashtags"],
        "image_url": image_urls[0],
        "image_urls": image_urls,
        "alt_text": f"Four-image photo-only carousel about {topic['slug'].replace('-', ' ')}.",
        "is_factual": True,
        "sources": [{
            "title": topic["source_title"],
            "url": topic["source_url"],
            "checked_at": date_text,
        }],
        "image_origin": "Four clean Cloudflare Workers AI generated images with no text or graphic overlays",
        "image_disclaimer": ai_note,
        "carousel_slide_count": FEED_SLIDES,
    }
    feed_manifest.parent.mkdir(parents=True, exist_ok=True)
    feed_manifest.write_text(
        json.dumps({"date": date_text, "posts": [feed_post]}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    story = {
        "id": f"{date_text}-story-01",
        "status": "queued",
        "topic": topic["slug"],
        "title": topic["title"],
        "image_url": f"https://raw.githubusercontent.com/{REPO}/main/stories/images/{date_text}/story-01.jpg",
        "alt_text": f"AI-generated artistic Story image about {topic['slug'].replace('-', ' ')} in India.",
        "image_origin": "Cloudflare Workers AI generated photo-only Story image",
        "image_disclaimer": ai_note,
    }
    story_manifest.parent.mkdir(parents=True, exist_ok=True)
    story_manifest.write_text(
        json.dumps({"date": date_text, "stories": [story]}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    for path in [*(feed_dir / f"post-{i:02d}.jpg" for i in range(1, FEED_SLIDES + 1)), story_image]:
        if not path.is_file() or path.stat().st_size < 10_000:
            raise RuntimeError(f"Generated image is missing or too small: {path}")
        with path.open("rb") as handle:
            if handle.read(3) != b"\xff\xd8\xff":
                raise RuntimeError(f"Generated asset is not a JPEG: {path}")

    print(f"Prepared {FEED_SLIDES} Feed carousel slides under {feed_dir}")
    print(f"Prepared separate Story image: {story_image}")
    print(f"Prepared Feed manifest: {feed_manifest}")
    print(f"Prepared Story manifest: {story_manifest}")
    print("Assets are staged only; no Instagram or Facebook post was published.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"Cloudflare daily post preparation failed safely: {exc}", file=sys.stderr)
        raise SystemExit(1)
