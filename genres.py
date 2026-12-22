"""genres.py - the 56-genre production catalog (Billboard categories + common sub-genres).

Each Genre carries what the composer needs (tempo range, mode, drum pattern, swing,
GM programs for pads/bass/lead, preferred form), what the Killer heart needs (a
Killer preset to classify and render), and the production text from the genre
books: instrumentation, mix notes, five-senses fields (sight/taste/smell/touch;
hearing is the instrumentation) and reference artists.

    genres.find("trap") / find(17) / find("Boom Bap")
    genres.settings(g, seed) -> dict used by automusic / styles / heart_bridge
"""
import random
import re
from dataclasses import dataclass

CATEGORIES = {"A": "Pop", "B": "Rock / Alternative", "C": "R&B / Hip-Hop", "D": "Country",
              "E": "Latin", "F": "Dance / Electronic", "G": "Christian / Gospel",
              "H": "Jazz / Classical / Other"}


@dataclass(frozen=True)
class Genre:
    n: int
    name: str
    cat: str
    bpm: tuple
    mode: str
    drums: str
    swing: float
    lead: float
    progs: tuple      # GM programs (pad, bass, lead)
    preset: str       # Killer preset
    form: str
    instr: str
    mix: str
    sight: str
    taste: str
    smell: str
    touch: str
    refs: tuple

    @property
    def category(self):
        return CATEGORIES[self.cat]

    @property
    def slug(self):
        return re.sub(r"[^a-z0-9]+", "-", self.name.lower()).strip("-")


# n, name, cat, bpm, mode, drums, swing, lead_scale, (pad,bass,lead), preset, form
# instr | mix | sight | taste | smell | touch | refs
_T = [
 (1, "Synth-Pop / New Wave", "A", (110, 130), "minor", "four", 0.0, 1.0, (89, 38, 81), "Novelty Lead", "song",
  "analog polysynth, LinnDrum, gated-reverb snare, synth bass, chorus pads",
  "wide stereo, controlled low-mids, bright highs, vocal centre",
  "geometric minimalism, early-MTV abstraction", "bittersweet, cool warmth", "new plastic and ozone", "tight precise strikes, light sidechain breathing",
  ("Eurythmics", "Depeche Mode", "Human League")),
 (2, "Dance-Pop", "A", (118, 128), "minor", "fourfloor", 0.0, 1.0, (90, 39, 81), "Novelty Lead", "song",
  "bright saw lead, punchy kick, off-beat open hat, layered claps, vocal stacks",
  "kick/bass sidechain, high-pass everything else, vocal upfront, loud master",
  "glossy maximalist confetti", "sugary, carbonated, euphoric", "hairspray and stage smoke", "chest-lifting kick, pumping sidechain",
  ("Madonna", "Lady Gaga", "Dua Lipa")),
 (3, "Electropop", "A", (100, 120), "minor", "four", 0.0, 1.0, (88, 38, 98), "Glitch", "song",
  "FM bells, square-wave bass, dry drum machine, vocoder texture",
  "bright crisp highs, controlled low end, metallic sheen",
  "neon chrome, cold and shiny", "artificial fruit, knowingly synthetic", "cold metal and electricity", "static-prickly highs, mechanical movement",
  ("Kraftwerk", "Goldfrapp", "Robyn")),
 (4, "Teen Pop", "A", (100, 115), "major", "four", 0.0, 1.0, (89, 33, 24), "Drift Pad", "song",
  "acoustic guitar strum, warm synth pad, clean kit, stacked thirds and fifths harmonies",
  "vocal king, bright, wide harmonies, soft round kick",
  "sunlit magazine-cover clean", "vanilla and strawberry", "bubblegum and clean laundry", "soft and bouncy, a hug not a slap",
  ("Britney Spears", "NSYNC", "Katy Perry")),
 (5, "Adult Contemporary", "A", (70, 95), "major", "ballad", 0.0, 0.8, (48, 33, 4), "Drift Pad", "song",
  "piano or electric piano, strings, soft brushes, warm plate reverb",
  "warm, enveloping, wide bed, dynamic master",
  "warm soft-focus", "hot tea with honey", "candle wax and old books", "blanket-warm low end, relaxed",
  ("Celine Dion", "Norah Jones", "Adele")),
 (6, "Pop Rock", "A", (110, 130), "major", "rock", 0.0, 1.0, (89, 34, 29), "Novelty Lead", "song",
  "double-tracked crunch guitar, live drums with room mics, DI plus amp bass",
  "open, energetic, guitars L/R, vocal slightly forward",
  "daylight, open", "sparkling water, clean finish", "cut grass and gasoline", "firm and driving, kick pushes, snare cracks",
  ("Foo Fighters", "Goo Goo Dolls", "Paramore")),
 (7, "Classic Rock", "B", (100, 130), "mixolydian", "rock", 0.15, 1.0, (18, 33, 29), "Resonant Drone", "song",
  "tube-amp guitar, live drums, bass amp, optional Hammond, analog console colour",
  "warm, weighty, roomy drums, natural dynamics",
  "leather, denim, stage amps", "whiskey and smoke", "tube heat and dust", "heavy, chest-hitting guitar, air moving",
  ("Led Zeppelin", "The Who", "AC/DC")),
 (8, "Hard Rock", "B", (120, 140), "minor", "rock", 0.0, 1.0, (18, 34, 30), "Resonant Drone", "song",
  "high-gain double-tracked guitars, double kick, cracking snare, distorted bass",
  "loud, aggressive, dense guitars, mid-focused bass",
  "high contrast, aggressive", "chili and iron", "sweat and amp dust", "punch and pressure, the body tenses",
  ("Guns N' Roses", "Van Halen", "Motley Crue")),
 (9, "Punk Rock", "B", (160, 200), "major", "rock", 0.0, 1.0, (18, 34, 30), "Glitch", "short",
  "downstroked guitar, fast dry drums, picked bass, shouted vocal, no polish",
  "raw, immediate, dry, midrange-focused",
  "DIY flyers and basements", "cheap beer and adrenaline", "damp basement and marker fumes", "fast sharp snap, pogoing",
  ("Ramones", "Sex Pistols", "The Clash")),
 (10, "Grunge", "B", (90, 120), "minor", "rock", 0.1, 1.0, (91, 34, 30), "Resonant Drone", "song",
  "detuned fuzz guitar, loose room-heavy drums, fuzz bass, quiet verse loud chorus",
  "dynamic, roomy, dry doubled vocal, uneven human feel",
  "flannel, dirt, decay", "mold and honey, beautiful mess", "rain and old carpet", "loose and heavy, damaged guitar",
  ("Nirvana", "Pearl Jam", "Soundgarden")),
 (11, "Alternative Rock", "B", (100, 130), "minor", "rock", 0.0, 1.0, (89, 33, 27), "Drift Pad", "song",
  "clean/dirty guitar switching, roomy drums, chorus-delay-filter effects, buried vocal",
  "textured, dynamic, mid-focused, atmospheric",
  "muted colours, ambiguous", "green tea and static", "rain on concrete and old books", "textured and shifting, sways and pauses",
  ("Radiohead", "R.E.M.", "The Cure")),
 (12, "Indie Rock", "B", (90, 140), "major", "rock", 0.0, 1.0, (89, 33, 27), "Drift Pad", "short",
  "jangle single-coil guitar, simple kit in a small room, round bass, natural vocal",
  "intimate, close, quiet-loud dynamics, lo-fi texture",
  "handmade, limited palette", "homemade bread, honest", "wood and dust", "close and gentle, leaning in",
  ("The Strokes", "Arcade Fire", "Death Cab for Cutie")),
 (13, "Progressive Rock", "B", (90, 140), "dorian", "rock", 0.0, 1.2, (50, 33, 73), "Drift Pad", "adaptive",
  "vintage keys, Mellotron, flute, complex drums, through-composed long structure",
  "wide, dynamic, architectural, each instrument distinct",
  "intricate surreal gatefold", "spiced wine, acquired", "old paper and incense", "shifting and demanding, for listening",
  ("Yes", "Genesis", "King Crimson")),
 (14, "Metal / Heavy Metal", "B", (140, 200), "minor", "metal", 0.0, 1.0, (48, 34, 30), "Glitch", "song",
  "high-gain scooped guitars, double kick, triggered snare, distorted mid bass",
  "loud, dense, crushing, wall of guitar",
  "dark leather and spikes", "blood and iron", "sulfur and hot metal", "crushing and fast, headbanging",
  ("Metallica", "Slayer", "Iron Maiden")),
 (15, "Contemporary R&B", "C", (70, 100), "minor", "rnb", 0.1, 1.0, (89, 39, 4), "Killer Bass", "song",
  "tuned glided 808, finger snaps, Rhodes with chorus, layered vocal runs, subtle auto-tune",
  "warm, low-end focused, crisp snaps",
  "soft-focus warm lighting", "honey and silk", "shea butter and candle smoke", "warm and close, slow movement",
  ("Beyonce", "Usher", "SZA")),
 (16, "Hip-Hop / Rap", "C", (85, 100), "minor", "boombap", 0.2, 0.6, (89, 39, 4), "Killer Bass", "song",
  "sub-heavy sidechained 808, punchy kick, snappy snare, rolling hats, chopped samples, dry vocal",
  "hard, clear, bass-heavy, vocal dry and forward",
  "street, bold, graphic", "black coffee and concrete", "asphalt and money", "punch and space, the head nods",
  ("Jay-Z", "Kendrick Lamar", "Nas")),
 (17, "Trap", "C", (130, 150), "minor", "trap", 0.0, 0.5, (95, 39, 80), "Killer Bass", "song",
  "long glided 808 sub, rolling triplet hats, dark minor synth, auto-tuned vocal, sparse",
  "sub-heavy, sparse, 808 felt more than heard",
  "dark neon minimalism", "lean and smoke, hypnotic", "purple haze and cold air", "sub and space, the body sinks",
  ("Migos", "Travis Scott", "Future")),
 (18, "Boom Bap", "C", (85, 95), "minor", "boombap", 0.35, 0.6, (89, 32, 4), "Noise Perc", "song",
  "sampled chopped drums, vinyl noise, filtered sample loop, upright or sub bass",
  "warm, mid-focused, punchy, vinyl layer",
  "dusty, grainy, old-school", "old whiskey and dust", "vinyl and basement", "punch and grit, the head bobs",
  ("A Tribe Called Quest", "Wu-Tang Clan", "DJ Premier")),
 (19, "Neo-Soul", "C", (70, 95), "dorian", "rnb", 0.3, 1.0, (89, 33, 4), "Drift Pad", "song",
  "warm chorused Rhodes, jazz chords, live drums behind the beat, round melodic bass, rich harmonies",
  "warm, dynamic, loose and human",
  "earth tones, natural light", "herbal tea and dark chocolate", "incense and wood", "loose and warm, swaying",
  ("Erykah Badu", "D'Angelo", "Jill Scott")),
 (20, "Funk", "C", (100, 120), "dorian", "funk", 0.1, 1.0, (16, 36, 28), "Novelty Lead", "song",
  "slap bass, clean wah rhythm guitar, tight dry drums, bright horn stabs",
  "dynamic, rhythmic, snap and groove",
  "colourful, flamboyant, retro", "citrus and spice", "sweat and perfume", "snap and groove, involuntary movement",
  ("James Brown", "Parliament-Funkadelic", "Prince")),
 (21, "Soul", "C", (70, 100), "major", "rock", 0.25, 1.0, (16, 33, 61), "Drift Pad", "song",
  "Leslie Hammond organ, brass section, live roomy drums, raw emotional vocal",
  "warm, heavy, dynamic, vocal aching",
  "warm analog vintage", "red wine and honey", "church incense and old wood", "warm and heavy, the vocal aches",
  ("Aretha Franklin", "Otis Redding", "Marvin Gaye")),
 (22, "Gospel", "C", (70, 120), "major", "rock", 0.3, 1.0, (52, 33, 16), "Drift Pad", "song",
  "layered choir, full Leslie organ, bright rhythmic piano, driving live drums, call-and-response",
  "dynamic, wide, large room reverb, choir surrounds",
  "bright communal joy", "bread and wine, praise", "incense and Sunday clothes", "lifted and full, hands raised",
  ("Mahalia Jackson", "Kirk Franklin", "Fred Hammond")),
 (23, "Contemporary Country", "D", (90, 120), "major", "rock", 0.0, 1.0, (89, 33, 25), "Drift Pad", "song",
  "bright strummed acoustic, crying pedal steel with reverb, tight live drums, warm upfront vocal",
  "clear, warm, vocal upfront, dynamic master",
  "clean modern Nashville", "sweet tea and barbecue", "leather and hay", "warm and steady, the body taps",
  ("Keith Urban", "Carrie Underwood", "Miranda Lambert")),
 (24, "Country Pop", "D", (100, 120), "major", "four", 0.0, 1.0, (89, 33, 25), "Novelty Lead", "song",
  "rhythmic acoustic, clean electric with slight crunch, warm subtle pad, bright live drums",
  "bright, friendly, loud, vocal layered",
  "sunny and accessible", "lemonade, sweet and tart", "cut grass and sunscreen", "bouncy and light",
  ("Taylor Swift", "Shania Twain", "Florida Georgia Line")),
 (25, "Bluegrass", "D", (120, 160), "major", "none", 0.0, 1.0, (110, 32, 105), "Drift Pad", "short",
  "banjo, mandolin, fiddle, acoustic bass, all acoustic, no drums, breakneck",
  "natural, roomy, dynamic, close-mic",
  "rural, earthy, traditional", "moonshine and cornbread", "pine and woodsmoke", "fast and intricate, claps along",
  ("Bill Monroe", "Alison Krauss", "Earl Scruggs")),
 (26, "Country Rock", "D", (110, 130), "mixolydian", "rock", 0.1, 1.0, (18, 33, 29), "Resonant Drone", "song",
  "overdriven southern guitar, roomy punchy drums, warm amp bass, gritty vocal",
  "warm, dynamic, driving, roadhouse grit",
  "Southern roadhouse", "bourbon and steak", "gasoline and leather", "drive and grit, stomping",
  ("Lynyrd Skynyrd", "Allman Brothers", "ZZ Top")),
 (27, "Country Ballad", "D", (60, 80), "major", "ballad", 0.0, 0.8, (48, 32, 25), "Drift Pad", "song",
  "soft piano, crying steel guitar, brushes or soft kit, intimate close vocal",
  "soft, aching, dynamic, quiet",
  "soft intimate storytelling", "whiskey and tears, bittersweet", "rain and old photographs", "soft and aching, the body stills",
  ("George Strait", "Alan Jackson", "Vince Gill")),
 (28, "Outlaw Country", "D", (90, 120), "mixolydian", "rock", 0.3, 1.0, (16, 32, 27), "Resonant Drone", "song",
  "Telecaster clean to slight crunch, walking bass, loose live drums, raw no-effects vocal",
  "loose, driving, live and raw",
  "rough independent rebel", "cheap whiskey and smoke", "tobacco and sweat", "loose and driving, swaying",
  ("Johnny Cash", "Waylon Jennings", "Willie Nelson")),
 (29, "Reggaeton", "E", (90, 100), "minor", "dembow", 0.0, 0.7, (89, 38, 80), "Killer Bass", "song",
  "dembow kick-snare, sidechained sub 808, bright synth pluck, upfront auto-tuned vocal",
  "loud, bass-heavy, rhythmic, vocal upfront",
  "urban, colourful, tropical", "rum and lime", "tropical heat and perfume", "bounce and grind, the hips lock",
  ("Daddy Yankee", "Bad Bunny", "J Balvin")),
 (30, "Latin Pop", "E", (100, 120), "major", "four", 0.0, 1.0, (89, 33, 24), "Drift Pad", "song",
  "strummed acoustic guitar, bright pad, live congas and shakers, warm layered vocal",
  "bright, dynamic, warm, swaying",
  "bright romantic sunset", "mango and chili", "sea salt and flowers", "warm and swaying",
  ("Shakira", "Enrique Iglesias", "Ricky Martin")),
 (31, "Regional Mexican", "E", (100, 140), "major", "ska", 0.0, 1.0, (21, 58, 21), "Drift Pad", "song",
  "bright accordion, pulsing tuba or bajo sexto, marching live drums, raw emotional vocal",
  "dynamic, clear, authentic, raw",
  "traditional, rural, proud", "corn and chili, hearty", "dust and leather", "stomp and sway",
  ("Los Tigres del Norte", "Vicente Fernandez", "Banda El Recodo")),
 (32, "Tropical / Salsa", "E", (180, 220), "minor", "clave", 0.0, 1.0, (61, 33, 0), "Novelty Lead", "song",
  "driving piano montuno, punchy brass, tight timbales and congas, call-and-response",
  "loud, dynamic, tight, explosive",
  "colourful communal heat", "rum and spice", "sweat and tropical flowers", "fast and locked, the body spins",
  ("Celia Cruz", "Tito Puente", "Marc Anthony")),
 (33, "Bachata", "E", (120, 140), "minor", "ska", 0.0, 1.0, (89, 33, 24), "Drift Pad", "song",
  "melodic weeping requinto guitar, tight bongo, round simple bass, romantic reverb vocal",
  "warm, dynamic, close, romantic",
  "romantic, intimate, warm", "sweet wine and chocolate", "flowers and candle smoke", "close and swaying, holding close",
  ("Romeo Santos", "Aventura", "Prince Royce")),
 (34, "Latin Trap", "E", (130, 150), "minor", "trap", 0.0, 0.5, (95, 39, 80), "Killer Bass", "song",
  "glided sub 808, triplet hi-hats, dark hovering synth, auto-tuned Spanish vocal and ad-libs",
  "sub-heavy, sparse, heavy, trance-like",
  "dark urban neon", "dark rum and smoke", "asphalt and rain", "sub and space, the body sinks",
  ("Bad Bunny", "Anuel AA", "Farruko")),
 (35, "House", "F", (120, 128), "minor", "fourfloor", 0.0, 0.8, (90, 38, 0), "Killer Bass", "song",
  "tight four-on-the-floor kick, deep sidechained bass, off-beat open hats, piano or synth stabs",
  "loud, bass-focused, kick dominates, continuous movement",
  "lights and sweat", "water and salt, release", "sweat and fog machine", "pulse and release, constant motion",
  ("Frankie Knuckles", "Larry Heard", "Disclosure")),
 (36, "Techno", "F", (130, 150), "minor", "fourfloor", 0.0, 0.6, (95, 38, 81), "Glitch", "adaptive",
  "hard distorted kick, resonant 303-style acid bass, grinding noise texture, minimal evolving arrangement",
  "loud, industrial, relentless, mechanical",
  "minimal industrial dark", "metal and electricity", "concrete and ozone", "relentless and mechanical, loses time",
  ("Jeff Mills", "Richie Hawtin", "Adam Beyer")),
 (37, "Trance", "F", (130, 145), "minor", "fourfloor", 0.0, 1.2, (90, 38, 81), "Novelty Lead", "adaptive",
  "wide emotional supersaw lead, rolling sidechained bass, filter risers, snare rolls, explosive drop",
  "loud, wide, bright, euphoric",
  "euphoric expansive sky", "energy drink and sunrise", "cold air and light", "lift and release, arms raised",
  ("Armin van Buuren", "Above & Beyond", "Ferry Corsten")),
 (38, "Dubstep", "F", (140, 140), "minor", "halftime", 0.0, 0.8, (95, 39, 81), "Killer Bass", "adaptive",
  "wobble growl bass, heavy sub, sparse snappy snare, tension build into heavy drop",
  "loud, sub-heavy, heavy impact",
  "dark aggressive chaos", "metal and bass", "smoke and electricity", "sub and snap, headbang",
  ("Skrillex", "Excision", "Zomboy")),
 (39, "Drum & Bass", "F", (170, 180), "minor", "breakbeat", 0.0, 0.8, (89, 39, 80), "Killer Bass", "adaptive",
  "chopped rolling breakbeat, deep sustained sub, fast varied hats, atmospheric pads",
  "loud, bass-heavy, fast",
  "fast kinetic urban", "coffee and adrenaline", "rain and asphalt", "fast and deep, a rush",
  ("Goldie", "Andy C", "Noisia")),
 (40, "Electro / Electro-House", "F", (125, 130), "minor", "fourfloor", 0.0, 1.0, (90, 39, 81), "Glitch", "song",
  "dirty distorted bass, pounding kick, cutting rhythmic stabs, robotic vocoder",
  "loud, bright, pulsing, glitchy",
  "neon robotic glitch", "soda and metal", "plastic and electricity, an arcade", "pulse and glitch, jerking",
  ("Justice", "Boys Noize", "Benny Benassi")),
 (41, "Ambient", "F", (60, 80), "dorian", "none", 0.0, 0.3, (94, 38, 99), "Resonant Drone", "adaptive",
  "long evolving pads, field-recording and noise textures, long hall reverb, no drums",
  "quiet, dynamic, spacious, weightless",
  "vast soft landscape", "water and air, timeless", "rain and stone", "float and dissolve, the body stills",
  ("Brian Eno", "Stars of the Lid", "Harold Budd")),
 (42, "Downtempo / Trip-Hop", "F", (80, 100), "minor", "boombap", 0.25, 0.7, (91, 38, 4), "Resonant Drone", "song",
  "limping broken lo-fi beat, brooding sub bass, dusty filtered sample, ethereal reverb vocal",
  "warm, dynamic, dark, slow nod",
  "moody cinematic shadow", "dark coffee and smoke", "rain and old film", "slow and heavy, a slow nod",
  ("Portishead", "Massive Attack", "Tricky")),
 (43, "Contemporary Christian", "G", (70, 120), "major", "rock", 0.0, 1.0, (89, 33, 24), "Drift Pad", "song",
  "rhythmic acoustic guitar, wide warm pad, dynamic live drums, clear emotional vocal",
  "bright, dynamic, uplifting, warm",
  "bright hopeful light", "bread and honey", "clean air and candle", "warm and lifting",
  ("Chris Tomlin", "Hillsong", "MercyMe")),
 (44, "Worship", "G", (70, 90), "major", "ballad", 0.0, 0.8, (89, 33, 0), "Drift Pad", "song",
  "soft building piano, swelling pad, drums entering late, intimate reverb vocal, large room",
  "dynamic, wide, building, intimate",
  "intimate communal candles", "water and bread, presence", "incense and wood", "build and release, kneel then rise",
  ("Hillsong Worship", "Bethel Music", "Elevation Worship")),
 (45, "Gospel (Traditional)", "G", (70, 110), "major", "rock", 0.3, 1.0, (52, 33, 16), "Drift Pad", "song",
  "humming Leslie Hammond, surrounding choir, driving live drums, call-and-response",
  "loud, wide, full, moving, joyful",
  "joyful vibrant celebration", "a feast, praise", "Sunday dinner and perfume", "full and moving, clapping and swaying",
  ("Mahalia Jackson", "James Cleveland", "Shirley Caesar")),
 (46, "Christian Rock", "G", (110, 140), "major", "rock", 0.0, 1.0, (89, 34, 29), "Novelty Lead", "song",
  "overdriven rhythmic guitar, punchy live drums, driving bass, soaring anthemic chorus",
  "loud, bright, driving, anthemic",
  "energetic stage lights", "energy and hope", "stage smoke and sweat", "drive and lift, jumping",
  ("Switchfoot", "Skillet", "Newsboys")),
 (47, "Smooth Jazz", "H", (80, 100), "dorian", "ballad", 0.2, 1.0, (89, 33, 65), "Drift Pad", "short",
  "warm singing sax, chorus electric piano, smooth round bass, soft brushes",
  "warm, dynamic, polished, relaxed",
  "soft elegant evening", "red wine and chocolate", "cigar and perfume", "smooth and warm, relaxed",
  ("Kenny G", "George Benson", "Dave Koz")),
 (48, "Traditional Jazz", "H", (100, 160), "dorian", "jazz", 0.6, 1.0, (0, 32, 56), "Drift Pad", "short",
  "piano comping, walking upright bass, brushes, horns, live room",
  "dynamic, warm, natural, spontaneous",
  "vintage smoky film noir", "whiskey and smoke, improvisation", "tobacco and old wood", "swing and interplay, finger snaps",
  ("Miles Davis", "John Coltrane", "Bill Evans")),
 (49, "Big Band", "H", (120, 180), "mixolydian", "jazz", 0.55, 1.0, (61, 32, 56), "Drift Pad", "short",
  "bright brass section, swinging drums, walking upright bass, call-and-response shout chorus",
  "dynamic, wide, powerful, celebratory",
  "grand theatrical vintage", "champagne and brass", "stage dust and perfume", "power and swing, dancing",
  ("Count Basie", "Duke Ellington", "Glenn Miller")),
 (50, "Classical / Orchestral", "H", (60, 120), "minor", "none", 0.0, 0.8, (48, 42, 40), "Drift Pad", "adaptive",
  "strings, woodwinds, brass, timpani, natural concert-hall reverb, through-composed",
  "dynamic, wide, natural, vast",
  "grand formal timeless", "water and stone, depth", "old paper and wood", "vast and dynamic, the body stills",
  ("Beethoven", "Mozart", "John Williams")),
 (51, "New Age", "H", (60, 90), "major", "none", 0.0, 0.4, (88, 38, 0), "Resonant Drone", "adaptive",
  "soft rippling piano, wide surrounding pad, long hall reverb, no drums, meditative",
  "quiet, dynamic, spacious, peaceful",
  "soft ethereal mist", "spring water, calm", "rain and flowers", "float and dissolve, breathing",
  ("Enya", "Kitaro", "Vangelis")),
 (52, "Reggae", "H", (70, 90), "minor", "onedrop", 0.0, 0.8, (16, 33, 27), "Drift Pad", "song",
  "dominant melodic bass, one-drop drums, off-beat skank guitar, spring dub reverb",
  "warm, bass-heavy, deep, swaying",
  "warm natural green and gold", "rum and fruit", "tropical flowers and smoke", "deep and swaying",
  ("Bob Marley", "Peter Tosh", "Burning Spear")),
 (53, "Ska", "H", (140, 180), "major", "ska", 0.0, 1.0, (61, 33, 56), "Novelty Lead", "short",
  "bright upstroke guitar, punchy horn section, fast tight drums, walking bass",
  "bright, dynamic, fast, energetic",
  "playful retro checkerboard", "lemonade and spice", "sweat and brass", "fast and skanking",
  ("The Skatalites", "Madness", "The Specials")),
 (54, "Afrobeat / Afrobeats", "H", (100, 115), "dorian", "afro", 0.1, 1.0, (89, 33, 108), "Drift Pad", "song",
  "interlocking polyrhythmic percussion, melodic warm bass, bright synth pluck, layered melodic vocal",
  "warm, dynamic, polyrhythmic, communal",
  "colourful patterns, communal", "palm wine and pepper", "tropical heat and dust", "poly and groove, many rhythms at once",
  ("Fela Kuti", "Wizkid", "Burna Boy")),
 (55, "K-Pop", "H", (100, 130), "minor", "four", 0.0, 1.0, (90, 39, 81), "Novelty Lead", "song",
  "maximalist hybrid production, tight programmed drums, varied bright synths, layered processed vocal, drop structure",
  "loud, bright, dense, precise",
  "polished colourful maximalism", "candy and spice, spectacle", "perfume and stage smoke", "precise and explosive",
  ("BTS", "BLACKPINK", "TWICE")),
 (56, "Soundtrack / Cinematic", "H", (70, 110), "minor", "none", 0.0, 0.9, (48, 43, 60), "Resonant Drone", "adaptive",
  "soaring strings, proclaiming brass, hitting percussion, hybrid synth, narrative dynamic arrangement",
  "dynamic, wide, deep, sweeping contrast",
  "vast emotional visual story", "salt and honey, sweeping", "popcorn and rain, a theatre", "sweep and impact, feeling the story",
  ("Hans Zimmer", "Ennio Morricone", "Ludwig Goransson")),
]
GENRES = tuple(Genre(*row[:11], *row[11:]) for row in _T)

EXTRA_ALIASES = {
    1: ["synth-pop", "synthpop", "new wave", "80s synth pop"], 2: ["dance pop"], 3: ["electro pop"],
    6: ["pop-rock"], 14: ["metal", "heavy metal"], 15: ["r&b", "rnb", "r and b"],
    16: ["hip hop", "hip-hop", "hiphop", "rap"], 18: ["boom-bap"], 19: ["neo soul"],
    25: ["blue grass"], 29: ["reguetón"], 32: ["salsa", "tropical"], 36: ["tekno"],
    38: ["dub step"], 39: ["dnb", "drum and bass", "drum n bass"], 40: ["electro house", "electro"],
    42: ["trip hop", "trip-hop", "downtempo"], 43: ["ccm", "christian"], 45: ["traditional gospel"],
    46: ["christian rock"], 48: ["jazz"], 50: ["classical", "orchestral"], 54: ["afrobeat", "afrobeats"],
    55: ["kpop", "k pop"], 56: ["soundtrack", "cinematic", "film score"],
}


def _aliases(g):
    out = {g.name.lower(), g.slug.replace("-", " ")}
    out.update(p.strip() for p in re.split(r"\s*/\s*", g.name.lower()))
    out.update(re.sub(r"\s*\(.*?\)", "", p).strip() for p in list(out))
    out.update(EXTRA_ALIASES.get(g.n, []))
    return {a for a in out if a}


ALIASES = {g.n: _aliases(g) for g in GENRES}


def by_number(n):
    return GENRES[n - 1]


def find(query):
    """Genre by number, exact name/alias, or unique substring. None if unknown."""
    if isinstance(query, Genre):
        return query
    if isinstance(query, int) or str(query).strip().isdigit():
        n = int(query)
        return GENRES[n - 1] if 1 <= n <= len(GENRES) else None
    q = re.sub(r"\s+", " ", str(query).strip().lower())
    for g in GENRES:
        if q in ALIASES[g.n]:
            return g
    hits = [g for g in GENRES if any(q in a for a in ALIASES[g.n])]
    return hits[0] if len(hits) == 1 else None


def search(query):
    q = str(query).strip().lower()
    return [g for g in GENRES if any(q in a for a in ALIASES[g.n])]


def by_category(cat):
    return [g for g in GENRES if g.cat == cat]


def settings(g, seed=0):
    """Composer settings for a genre; bpm is drawn deterministically from its range."""
    g = find(g)
    r = random.Random(f"{g.n}:{seed}")
    lo, hi = g.bpm
    return {"bpm": r.randint(lo, hi), "scale": g.mode, "swing": g.swing, "drums": g.drums,
            "lead_scale": g.lead, "programs": g.progs, "form": g.form, "killer_preset": g.preset}


def senses(g):
    g = find(g)
    return {"sight": g.sight, "hearing": g.instr, "taste": g.taste, "smell": g.smell, "touch": g.touch}


def tags(g):
    """Style tags for a Suno/Udio-style prompt (no artist names)."""
    g = find(g)
    t = [g.name.lower().replace(" / ", ", ").replace("-", " ") if g.n not in (1, 16, 42) else g.name.lower()]
    t += [x.strip() for x in g.instr.split(",")][:4]
    t += [x.strip() for x in g.mix.split(",")][:3]
    return t


def prompt_body(g, bpm, key, scale):
    g = find(g)
    return (f"Produce a {g.name.lower()} track at {bpm} BPM in {key} {scale}. {g.instr[0].upper()}{g.instr[1:]}. "
            f"Mix: {g.mix}. Feel: {g.touch}; flavour of {g.taste}; atmosphere of {g.smell}.")
