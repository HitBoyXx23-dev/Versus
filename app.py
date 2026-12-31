from __future__ import annotations

import io
import http.client
import ipaddress
import ssl
from urllib.parse import urlencode
import json
import os
import re
import socket
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor, as_completed
from difflib import get_close_matches
from dataclasses import asdict, dataclass, field
from pathlib import Path
from urllib.parse import quote, urlparse, urljoin

import requests
from bs4 import BeautifulSoup
from flask import Flask, jsonify, render_template, request, send_from_directory
from PIL import Image, ImageOps, UnidentifiedImageError

BASE_DIR = Path(__file__).resolve().parent
PUBLIC_DIR = BASE_DIR / "public"
CACHE_DIR = Path(os.getenv("VERSUS_CACHE_DIR", "/tmp/versus-cache" if os.getenv("VERCEL") else str(BASE_DIR / "cache")))
CACHE_DIR.mkdir(parents=True, exist_ok=True)

app = Flask(__name__, static_folder=None)
app.config["JSON_SORT_KEYS"] = False
app.config["MAX_CONTENT_LENGTH"] = 10 * 1024 * 1024

USER_AGENT = os.getenv("SCRAPER_USER_AGENT", "VersusResearch/3.0 (local public-wiki comparison tool)")
TIMEOUT = int(os.getenv("HTTP_TIMEOUT", "12"))
PROFILE_CACHE_VERSION = "fullcanon-v22"
CACHE_TTL = int(os.getenv("CACHE_TTL_SECONDS", "21600"))
MAX_WORKERS = int(os.getenv("MAX_WORKERS", "10"))

session = requests.Session()
session.headers.update({
    "User-Agent": USER_AGENT,
    "Accept-Language": "en-US,en;q=0.9",
    "Accept": "text/html,application/json;q=0.9,*/*;q=0.7",
})

                                                                                  
WIKI_SOURCES = [
    ("VS Battles Wiki", "vsbattles.fandom.com", "/api.php", 100, "scaling"),
    ("Character Stats and Profiles", "character-stats-and-profiles.fandom.com", "/api.php", 96, "scaling"),
    ("Dragon Ball Wiki", "dragonball.fandom.com", "/api.php", 82, "lore"),
    ("DC Database", "dc.fandom.com", "/api.php", 82, "lore"),
    ("Marvel Database", "marvel.fandom.com", "/api.php", 82, "lore"),
    ("Tensei Slime Wiki", "tensura.fandom.com", "/api.php", 82, "lore"),
    ("The Eminence in Shadow Wiki", "the-eminence-in-shadow.fandom.com", "/api.php", 81, "lore"),
    ("Solo Leveling Wiki", "solo-leveling.fandom.com", "/api.php", 81, "lore"),
    ("Maou Gakuin Wiki", "maou-gakuin.fandom.com", "/api.php", 78, "lore"),
    ("Instant Death Wiki", "instant-death.fandom.com", "/api.php", 77, "lore"),
    ("Narutopedia", "naruto.fandom.com", "/api.php", 80, "lore"),
    ("One Piece Wiki", "onepiece.fandom.com", "/api.php", 80, "lore"),
    ("Bleach Wiki", "bleach.fandom.com", "/api.php", 80, "lore"),
    ("Jujutsu Kaisen Wiki", "jujutsu-kaisen.fandom.com", "/api.php", 80, "lore"),
    ("Rent-A-Girlfriend Wiki", "kanojo-okarishimasu.fandom.com", "/api.php", 76, "lore"),
    ("One-Punch Man Wiki", "onepunchman.fandom.com", "/api.php", 80, "lore"),
    ("Soul Eater Wiki", "souleater.fandom.com", "/api.php", 80, "lore"),
    ("Sonic Wiki Zone", "sonic.fandom.com", "/api.php", 80, "lore"),
    ("Pokémon Wiki", "pokemon.fandom.com", "/api.php", 76, "lore"),
    ("Kingdom Hearts Wiki", "kingdomhearts.fandom.com", "/api.php", 76, "lore"),
    ("Final Fantasy Wiki", "finalfantasy.fandom.com", "/api.php", 76, "lore"),
    ("Persona Wiki", "megamitensei.fandom.com", "/api.php", 75, "lore"),
    ("Genshin Impact Wiki", "genshin-impact.fandom.com", "/api.php", 75, "lore"),
    ("Honkai Impact 3 Wiki", "honkaiimpact3.fandom.com", "/api.php", 74, "lore"),
    ("Honkai: Star Rail Wiki", "honkai-star-rail.fandom.com", "/api.php", 74, "lore"),
    ("Devil May Cry Wiki", "devilmaycry.fandom.com", "/api.php", 74, "lore"),
    ("God of War Wiki", "godofwar.fandom.com", "/api.php", 74, "lore"),
    ("Halo Alpha", "halo.fandom.com", "/api.php", 74, "lore"),
    ("Resident Evil Wiki", "residentevil.fandom.com", "/api.php", 74, "lore"),
    ("Mortal Kombat Wiki", "mortalkombat.fandom.com", "/api.php", 73, "lore"),
    ("Street Fighter Wiki", "streetfighter.fandom.com", "/api.php", 72, "lore"),
    ("Fire Emblem Wiki", "fireemblem.fandom.com", "/api.php", 72, "lore"),
    ("Metroid Wiki", "metroid.fandom.com", "/api.php", 72, "lore"),
    ("Tekken Wiki", "tekken.fandom.com", "/api.php", 72, "lore"),
    ("Undertale Wiki", "undertale.fandom.com", "/api.php", 71, "lore"),
    ("League of Legends Wiki", "leagueoflegends.fandom.com", "/api.php", 72, "lore"),
    ("Overwatch Wiki", "overwatch.fandom.com", "/api.php", 71, "lore"),
    ("The Elder Scrolls Wiki", "elderscrolls.fandom.com", "/api.php", 72, "lore"),
    ("Fallout Wiki", "fallout.fandom.com", "/api.php", 71, "lore"),
    ("Mass Effect Wiki", "masseffect.fandom.com", "/api.php", 71, "lore"),
    ("DOOM Wiki", "doom.fandom.com", "/api.php", 72, "lore"),
    ("Bayonetta Wiki", "bayonetta.fandom.com", "/api.php", 71, "lore"),
    ("Metal Gear Wiki", "metalgear.fandom.com", "/api.php", 71, "lore"),
    ("Warhammer 40k Wiki", "warhammer40k.fandom.com", "/api.php", 70, "lore"),
    ("Transformers Wiki", "transformers.fandom.com", "/api.php", 71, "lore"),
    ("Godzilla Wiki", "godzilla.fandom.com", "/api.php", 71, "lore"),
    ("Harry Potter Wiki", "harrypotter.fandom.com", "/api.php", 72, "lore"),
    ("The Lord of the Rings Wiki", "lotr.fandom.com", "/api.php", 72, "lore"),
    ("Memory Alpha", "memory-alpha.fandom.com", "/api.php", 72, "lore"),
    ("Marvel Cinematic Universe Wiki", "marvelcinematicuniverse.fandom.com", "/api.php", 74, "lore"),
    ("DC Extended Universe Wiki", "dcextendeduniverse.fandom.com", "/api.php", 70, "lore"),
    ("Invincible Wiki", "amazon-invincible.fandom.com", "/api.php", 72, "lore"),
    ("The Boys Wiki", "the-boys.fandom.com", "/api.php", 72, "lore"),
    ("Game of Thrones Wiki", "gameofthrones.fandom.com", "/api.php", 71, "lore"),
    ("The Walking Dead Wiki", "walkingdead.fandom.com", "/api.php", 71, "lore"),
    ("Supernatural Wiki", "supernatural.fandom.com", "/api.php", 70, "lore"),
    ("Stranger Things Wiki", "strangerthings.fandom.com", "/api.php", 70, "lore"),
    ("JoJo Wiki (Fandom)", "jojo.fandom.com", "/api.php", 76, "lore"),
    ("Kimetsu no Yaiba Wiki", "kimetsu-no-yaiba.fandom.com", "/api.php", 76, "lore"),
    ("My Hero Academia Wiki", "myheroacademia.fandom.com", "/api.php", 76, "lore"),
    ("Hunterpedia", "hunterxhunter.fandom.com", "/api.php", 76, "lore"),
    ("Chainsaw Man Wiki", "chainsaw-man.fandom.com", "/api.php", 76, "lore"),
    ("Re:Zero Wiki", "rezero.fandom.com", "/api.php", 76, "lore"),
    ("Overlord Wiki", "overlordmaruyama.fandom.com", "/api.php", 76, "lore"),
    ("Type-Moon Wiki", "typemoon.fandom.com", "/api.php", 76, "lore"),
    ("Demon King Daimao Wiki", "ichibanushiro.fandom.com", "/api.php", 75, "lore"),
    ("Fate/Grand Order Wiki", "fategrandorder.fandom.com", "/api.php", 74, "lore"),
    ("Star Wars Wiki", "starwars.fandom.com", "/api.php", 74, "lore"),
    ("Mario Wiki (Fandom)", "mario.fandom.com", "/api.php", 72, "lore"),
    ("Zelda Wiki (Fandom)", "zelda.fandom.com", "/api.php", 72, "lore"),
    ("Kirby Wiki (Fandom)", "kirby.fandom.com", "/api.php", 72, "lore"),
    ("Heroes Wiki", "hero.fandom.com", "/api.php", 58, "general"),
    ("Villains Wiki", "villains.fandom.com", "/api.php", 52, "general"),
    ("Wikipedia", "en.wikipedia.org", "/w/api.php", 45, "general"),
]

ACDB_SOURCE = ("Anime Characters Database", "www.animecharactersdatabase.com", "/api_series_characters.php", 74, "identity")
SOURCE_BY_HOST = {x[1]: x for x in WIKI_SOURCES}
SOURCE_BY_HOST[ACDB_SOURCE[1]] = ACDB_SOURCE
EXTERNAL_API_HOSTS = {
    "graphql.anilist.co", "api.jikan.moe", "www.wikidata.org", "pokeapi.co",
    "swapi.dev", "rickandmortyapi.com"
}

                                                                                          
CHARACTER_ALIASES = {
    "goku": "Son Goku",
    "son goku": "Son Goku",
    "xeno": "Xeno Goku",
    "xeno goku": "Xeno Goku",
    "son goku xeno": "Xeno Goku",
    "rimuru": "Rimuru Tempest",
    "rimuru tempest": "Rimuru Tempest",
    "saitama": "Saitama",
    "mumen rider": "Mumen Rider",
    "mumen": "Mumen Rider",
    "superman": "Superman",
    "batman": "Batman",
    "thanos": "Thanos",
    "the mad titan": "Thanos",
    "dr doom": "Doctor Doom",
    "dr. doom": "Doctor Doom",
    "doctor doom": "Doctor Doom",
    "doom": "Doctor Doom",
    "victor doom": "Doctor Doom",
    "victor von doom": "Doctor Doom",
    "gojo": "Satoru Gojo",
    "satoru gojo": "Satoru Gojo",
    "kazuya": "Kazuya Kinoshita",
    "kazuya kinoshita": "Kazuya Kinoshita",
    "kinoshita kazuya": "Kazuya Kinoshita",
    "makima": "Makima",
    "kratos": "Kratos",
    "master chief": "Master Chief",
    "cloud": "Cloud Strife",
    "sephiroth": "Sephiroth",
    "sora": "Sora",
    "joker persona": "Joker",
    "joker": "Joker",
    "dante": "Dante",
    "vergil": "Vergil",
    "samus": "Samus Aran",
    "cid": "Cid Kagenou",
    "cid kagenou": "Cid Kagenou",
    "cid kageno": "Cid Kagenou",
    "shadow": "Cid Kagenou",
    "shadow cid kagenou": "Cid Kagenou",
    "cid kagenou shadow": "Cid Kagenou",
    "shadow (cid kagenou)": "Cid Kagenou",
    "sung jin woo": "Sung Jin-Woo",
    "jin woo": "Sung Jin-Woo",
    "anos": "Anos Voldigoad",
    "asura": "Kishin Asura",
    "kishin asura": "Kishin Asura",
    "asura soul eater": "Kishin Asura",
    "asura from soul eater": "Kishin Asura",
    "soul eater asura": "Kishin Asura",
    "dazai": "Osamu Dazai",
    "osamu dazai": "Osamu Dazai",
    "dazai osamu": "Osamu Dazai",
    "yogiri": "Yogiri Takatou",
    "giri": "Yogiri Takatou",
    "akuto": "Akuto Sai",
    "akuto sai": "Akuto Sai",
    "akuta": "Akuto Sai",
    "akuta sai": "Akuto Sai",
    "shabai": "Shibai Ōtsutsuki",
    "shi bai": "Shibai Ōtsutsuki",
    "shibai": "Shibai Ōtsutsuki",
    "ibai": "Shibai Ōtsutsuki",
    "shibai otsutsuki": "Shibai Ōtsutsuki",
    "shibai otsutsuki": "Shibai Ōtsutsuki",
    "shibai ohtsutsuki": "Shibai Ōtsutsuki",
    "shibai Ōtsutsuki": "Shibai Ōtsutsuki",
    "kakarot": "Son Goku",
    "caped baldy": "Saitama",
    "gojo satoru": "Satoru Gojo",
    "sukuna ryomen": "Ryomen Sukuna",
    "shadow from the eminence in shadow": "Cid Kagenou",
    "monkey d luffy": "Monkey D. Luffy",
    "straw hat luffy": "Monkey D. Luffy",
    "roronoa zoro": "Roronoa Zoro",
    "pirate hunter zoro": "Roronoa Zoro",
    "uzumaki naruto": "Naruto Uzumaki",
    "uchiha sasuke": "Sasuke Uchiha",
    "uchiha madara": "Madara Uchiha",
    "hatake kakashi": "Kakashi Hatake",
    "kurosaki ichigo": "Ichigo Kurosaki",
    "aizen sosuke": "Sosuke Aizen",
    "sousuke aizen": "Sosuke Aizen",
    "midoriya izuku": "Izuku Midoriya",
    "deku": "Izuku Midoriya",
    "toshinori yagi": "All Might",
    "kamado tanjiro": "Tanjiro Kamado",
    "kamado nezuko": "Nezuko Kamado",
    "kibutsuji muzan": "Muzan Kibutsuji",
    "itadori yuji": "Yuji Itadori",
    "fushiguro megumi": "Megumi Fushiguro",
    "sung jinwoo": "Sung Jin-Woo",
    "jinwoo sung": "Sung Jin-Woo",
    "jin-woo sung": "Sung Jin-Woo",
    "anos voldigod": "Anos Voldigoad",
    "takatou yogiri": "Yogiri Takatou",
    "natsuki subaru": "Subaru Natsuki",
    "ainz ooal gown": "Ainz Ooal Gown",
    "momonga from overlord": "Ainz Ooal Gown",
    "kal-el": "Superman",
    "kal el": "Superman",
    "clark kent": "Superman",
    "bruce wayne": "Batman",
    "diana prince": "Wonder Woman",
    "tony stark": "Iron Man",
    "bruce banner": "Hulk",
    "stephen strange": "Doctor Strange",
    "wade wilson": "Deadpool",
    "matt murdock": "Daredevil",
    "john constantine": "John Constantine",
    "john-117": "Master Chief",
    "spartan 117": "Master Chief",
    "samus aran": "Samus Aran",
    "leon s kennedy": "Leon S. Kennedy",
    "cloud strife": "Cloud Strife",
    "solid snake": "Solid Snake",
    "shadow the hedgehog": "Shadow the Hedgehog",
    "sonic the hedgehog": "Sonic the Hedgehog",
}

ROUTE_HINTS = {
    "goku": ["dragonball.fandom.com"], "xeno": ["dragonball.fandom.com"], "xeno goku": ["dragonball.fandom.com"], "vegeta": ["dragonball.fandom.com"], "frieza": ["dragonball.fandom.com"],
    "superman": ["dc.fandom.com"], "batman": ["dc.fandom.com"], "flash": ["dc.fandom.com"], "wonder woman": ["dc.fandom.com"],
    "thanos": ["marvel.fandom.com"], "doctor doom": ["marvel.fandom.com"], "dr doom": ["marvel.fandom.com"], "victor von doom": ["marvel.fandom.com"],
    "rimuru": ["tensura.fandom.com"], "veldora": ["tensura.fandom.com"],
    "cid": ["the-eminence-in-shadow.fandom.com"], "cid kagenou": ["the-eminence-in-shadow.fandom.com"],
    "sung jin": ["solo-leveling.fandom.com"], "jin woo": ["solo-leveling.fandom.com"],
    "anos": ["maou-gakuin.fandom.com"], "yogiri": ["instant-death.fandom.com"], "giri": ["instant-death.fandom.com"], "akuto": ["vsbattles.fandom.com", "ichibanushiro.fandom.com"], "akuto sai": ["vsbattles.fandom.com", "ichibanushiro.fandom.com"], "akuta": ["vsbattles.fandom.com", "ichibanushiro.fandom.com"], "akuta sai": ["vsbattles.fandom.com", "ichibanushiro.fandom.com"],
    "naruto": ["naruto.fandom.com"], "sasuke": ["naruto.fandom.com"], "madara": ["naruto.fandom.com"], "shibai": ["naruto.fandom.com"], "ibai": ["naruto.fandom.com"], "shabai": ["naruto.fandom.com"], "shi bai": ["naruto.fandom.com"], "otsutsuki": ["naruto.fandom.com"],
    "luffy": ["onepiece.fandom.com"], "zoro": ["onepiece.fandom.com"], "kaido": ["onepiece.fandom.com"],
    "ichigo": ["bleach.fandom.com"], "aizen": ["bleach.fandom.com"],
    "gojo": ["jujutsu-kaisen.fandom.com"], "sukuna": ["jujutsu-kaisen.fandom.com"], "kazuya": ["kanojo-okarishimasu.fandom.com"], "kazuya kinoshita": ["kanojo-okarishimasu.fandom.com"],
    "dazai": ["vsbattles.fandom.com"], "osamu dazai": ["vsbattles.fandom.com"], "asura": ["souleater.fandom.com", "vsbattles.fandom.com"], "kishin asura": ["souleater.fandom.com", "vsbattles.fandom.com"], "asura soul eater": ["souleater.fandom.com", "vsbattles.fandom.com"],
    "saitama": ["onepunchman.fandom.com", "vsbattles.fandom.com"], "mumen rider": ["onepunchman.fandom.com", "vsbattles.fandom.com"], "mumen": ["onepunchman.fandom.com", "vsbattles.fandom.com"], "garou": ["onepunchman.fandom.com"],
    "sonic": ["sonic.fandom.com"], "shadow": ["sonic.fandom.com"],
    "cloud": ["finalfantasy.fandom.com"], "sephiroth": ["finalfantasy.fandom.com"], "sora": ["kingdomhearts.fandom.com"], "joker": ["megamitensei.fandom.com"],
    "aether": ["genshin-impact.fandom.com"], "lumine": ["genshin-impact.fandom.com"], "dante": ["devilmaycry.fandom.com"], "vergil": ["devilmaycry.fandom.com"],
    "kratos": ["godofwar.fandom.com"], "master chief": ["halo.fandom.com"], "leon": ["residentevil.fandom.com"], "jin kazama": ["tekken.fandom.com"],
    "scorpion": ["mortalkombat.fandom.com"], "sub-zero": ["mortalkombat.fandom.com"], "ryu": ["streetfighter.fandom.com"], "chun-li": ["streetfighter.fandom.com"],
    "marth": ["fireemblem.fandom.com"], "samus": ["metroid.fandom.com"], "frisk": ["undertale.fandom.com"],
    "spider-man": ["marvel.fandom.com"], "spiderman": ["marvel.fandom.com"], "thor": ["marvel.fandom.com"], "hulk": ["marvel.fandom.com"],
    "deku": ["myheroacademia.fandom.com"], "all might": ["myheroacademia.fandom.com"],
    "tanjiro": ["kimetsu-no-yaiba.fandom.com"], "muzan": ["kimetsu-no-yaiba.fandom.com"],
    "makima": ["chainsaw-man.fandom.com"], "denji": ["chainsaw-man.fandom.com"],
    "subaru": ["rezero.fandom.com"], "reinhard": ["rezero.fandom.com"],
    "ainz": ["overlordmaruyama.fandom.com"],
}


                                                                   
                                                                               
                                                                         
CANON_POLICIES = {
    "goku": {"version": "Strongest current canon Goku", "source": "Dragon Ball Super manga", "medium": "manga", "reason": "the TV anime does not cover all later DBS manga material"},
    "son goku": {"version": "Strongest current canon Goku", "source": "Dragon Ball Super manga", "medium": "manga", "reason": "the TV anime does not cover all later DBS manga material"},
    "superman": {"version": "Current mainline canon Superman", "source": "DC mainline comics", "medium": "comics", "reason": "use current mainline continuity, not non-canon composites"},
    "thanos": {"version": "Current mainline Thanos", "source": "Marvel Earth-616 comics", "medium": "comics", "reason": "use mainline Earth-616 Thanos unless a special artifact or alternate version is explicitly requested"},
    "doctor doom": {"version": "Current mainline Doctor Doom", "source": "Marvel Earth-616 comics", "medium": "comics", "reason": "use mainline Earth-616 Victor von Doom unless a special empowered form is explicitly requested"},
    "rimuru": {"version": "Latest canon Rimuru Tempest", "source": "That Time I Got Reincarnated as a Slime light novel", "medium": "light novel", "reason": "the anime has not adapted the complete light-novel progression"},
    "rimuru tempest": {"version": "Latest canon Rimuru Tempest", "source": "That Time I Got Reincarnated as a Slime light novel", "medium": "light novel", "reason": "the anime has not adapted the complete light-novel progression"},
    "cid kagenou": {"version": "Latest canon Cid Kagenou / Shadow", "source": "The Eminence in Shadow light novel", "medium": "light novel", "reason": "the anime has not adapted the complete light-novel progression"},
    "shadow cid kagenou": {"version": "Latest canon Cid Kagenou / Shadow", "source": "The Eminence in Shadow light novel", "medium": "light novel", "reason": "the anime has not adapted the complete light-novel progression"},
    "shadow": {"version": "Latest canon version", "source": "original published canon source", "medium": "source material", "reason": "prefer the original source when the adaptation is incomplete"},
    "gojo": {"version": "Peak canon Satoru Gojo", "source": "Jujutsu Kaisen manga", "medium": "manga", "reason": "the anime has not adapted the complete manga story"},
    "satoru gojo": {"version": "Peak canon Satoru Gojo", "source": "Jujutsu Kaisen manga", "medium": "manga", "reason": "the anime has not adapted the complete manga story"},
    "kazuya kinoshita": {"version": "Current canon Kazuya Kinoshita", "source": "Rent-A-Girlfriend manga", "medium": "manga", "reason": "use his demonstrated human capabilities; do not treat missing combat stats as unknown superhuman potential"},
    "osamu dazai": {"version": "Strongest demonstrated canon Osamu Dazai", "source": "Bungo Stray Dogs canon source material", "medium": "manga/light novel source material", "reason": "use Dazai's demonstrated canon profile and keep No Longer Human's contact-based nullification conditions explicit"},
    "dazai": {"version": "Strongest demonstrated canon Osamu Dazai", "source": "Bungo Stray Dogs canon source material", "medium": "manga/light novel source material", "reason": "use Dazai's demonstrated canon profile and keep No Longer Human's contact-based nullification conditions explicit"},
    "saitama": {"version": "Strongest currently demonstrated canon Saitama", "source": "One-Punch Man manga", "medium": "manga", "reason": "compare demonstrated current canon feats rather than hypothetical limitless growth"},
    "mumen rider": {"version": "Current canon Mumen Rider", "source": "One-Punch Man manga", "medium": "manga", "reason": "use the normal canon One-Punch Man character profile, not user/sandbox variants"},
    "xeno": {"version": "Peak Xeno Goku", "source": "Super Dragon Ball Heroes continuity", "medium": "Heroes game/manga", "reason": "Xeno Goku is a separate Heroes continuity and is not merged with mainline Goku"},
    "xeno goku": {"version": "Peak Xeno Goku", "source": "Super Dragon Ball Heroes continuity", "medium": "Heroes game/manga", "reason": "Xeno Goku is a separate Heroes continuity and is not merged with mainline Goku"},
    "sung jin woo": {"version": "Peak canon Sung Jin-Woo", "source": "Solo Leveling novel continuity", "medium": "novel", "reason": "the anime has not adapted his complete progression"},
    "sung jin-woo": {"version": "Peak canon Sung Jin-Woo", "source": "Solo Leveling novel continuity", "medium": "novel", "reason": "the anime has not adapted his complete progression"},
    "anos voldigoad": {"version": "Latest canon Anos Voldigoad", "source": "The Misfit of Demon King Academy light novel", "medium": "light novel", "reason": "the anime has not adapted the complete light-novel progression"},
    "anos": {"version": "Latest canon Anos Voldigoad", "source": "The Misfit of Demon King Academy light novel", "medium": "light novel", "reason": "the anime has not adapted the complete light-novel progression"},
    "kishin asura": {"version": "Peak canon Kishin Asura", "source": "Soul Eater manga/source material", "medium": "manga", "reason": "use Asura the Kishin from Soul Eater and keep him separate from unrelated characters named Asura"},
    "akuto sai": {"version": "Strongest demonstrated canon Akuto Sai", "source": "Demon King Daimao source material", "medium": "novel/anime source material", "reason": "use the strongest demonstrated canon version without mixing non-canon composites"},
    "akuto": {"version": "Strongest demonstrated canon Akuto Sai", "source": "Demon King Daimao source material", "medium": "novel/anime source material", "reason": "use the strongest demonstrated canon version without mixing non-canon composites"},
    "shibai otsutsuki": {"version": "Peak canon Shibai Ōtsutsuki", "source": "Boruto manga canon", "medium": "manga", "reason": "use Shibai after attaining godhood and the canon Shinjutsu attributed to that state"},
    "yogiri takatou": {"version": "Peak canon Yogiri Takatou", "source": "My Instant Death Ability light novel", "medium": "light novel", "reason": "the anime does not cover the complete source progression"},
    "yogiri": {"version": "Peak canon Yogiri Takatou", "source": "My Instant Death Ability light novel", "medium": "light novel", "reason": "the anime does not cover the complete source progression"},
    "giri": {"version": "Peak canon Yogiri Takatou", "source": "My Instant Death Ability light novel", "medium": "light novel", "reason": "the anime does not cover the complete source progression"},
}

COMPARISON_MODES = {
    "all_fully_adapted": {"label": "All fully adapted", "description": "Strongest demonstrated canon/source version. Anime when it covers the relevant progression; otherwise the furthest original canon source."},
    "current_canon": {"label": "Current canon", "description": "Latest currently published mainline canon version only."},
    "peak_canon": {"label": "Peak canon", "description": "Strongest demonstrated canon state the character has actually reached."},
    "strongest_form": {"label": "Strongest form", "description": "Use the strongest named canon form or state that has been demonstrated."},
    "base_form": {"label": "Base form", "description": "Normal/base state without temporary transformations unless they are intrinsic."},
    "anime_only": {"label": "Anime only", "description": "Only feats and forms demonstrated in the official anime adaptation."},
    "anime_peak": {"label": "Anime peak", "description": "Strongest state demonstrated in the anime only."},
    "manga_only": {"label": "Manga only", "description": "Only feats and forms demonstrated in the canon manga continuity."},
    "manga_peak": {"label": "Manga peak", "description": "Strongest state demonstrated in the manga continuity only."},
    "light_novel": {"label": "Light novel", "description": "Use the light-novel continuity/version when one exists."},
    "light_novel_peak": {"label": "Light novel peak", "description": "Strongest demonstrated light-novel state only."},
    "web_novel": {"label": "Web novel", "description": "Use the web-novel continuity/version when one exists and keep it separate from the light novel."},
    "web_novel_peak": {"label": "Web novel peak", "description": "Strongest demonstrated web-novel state only."},
    "game_canon": {"label": "Game canon", "description": "Use canon game continuity and demonstrated game feats only."},
    "movie_canon": {"label": "Movie canon", "description": "Use canon theatrical/movie continuity and demonstrated movie feats only."},
    "mainline_comics": {"label": "Mainline comics", "description": "Current mainline comic continuity without alternate-universe composites."},
    "pre_reincarnation": {"label": "Pre-reincarnation", "description": "Character before reincarnation or transmigration when that identity exists."},
    "early_post_reincarnation": {"label": "Early post-reincarnation", "description": "Earliest canon state immediately after reincarnation or transmigration."},
    "beginning_series": {"label": "Beginning of series", "description": "Use the earliest combat-capable canon version from the beginning of the story."},
    "latest_arc": {"label": "Latest arc", "description": "Use the character as shown in the latest currently published canon arc."},
    "end_series": {"label": "End of series", "description": "Use the final canon version for completed stories when available."},
    "pre_timeskip": {"label": "Pre-timeskip", "description": "Use the strongest demonstrated version before the franchise's major timeskip."},
    "post_timeskip": {"label": "Post-timeskip", "description": "Use the current or strongest demonstrated post-timeskip version."},
    "standard_equipment": {"label": "Standard equipment", "description": "Use normal canon equipment the character commonly carries."},
    "no_equipment": {"label": "No equipment", "description": "Ignore equipment and weapon advantages where the profile data allows it."},
    "no_transformations": {"label": "No transformations", "description": "Compare untransformed states and exclude temporary transformation scaling."},
    "equal_speed": {"label": "Equal speed", "description": "Treat speed as equal and decide the matchup from power, durability, abilities, and other advantages."},
    "equal_stats": {"label": "Equal stats", "description": "Treat raw physical stats as equal and decide primarily from abilities, resistances, skill, and matchup interactions."},
    "no_hax": {"label": "No hax", "description": "Ignore special ability/hax advantages and compare direct combat statistics."},
    "hax_only": {"label": "Hax only", "description": "Ignore raw tier/stat leads and compare special abilities, resistances, and counters."},
}


MODE_GROUPS = {
    "source": {"anime_only", "manga_only", "light_novel", "web_novel", "game_canon", "movie_canon", "mainline_comics"},
    "story": {"current_canon", "peak_canon", "strongest_form", "base_form", "pre_reincarnation", "early_post_reincarnation", "beginning_series", "latest_arc", "end_series", "pre_timeskip", "post_timeskip", "no_transformations"},
    "equipment": {"standard_equipment", "no_equipment"},
    "rules": {"equal_speed", "equal_stats", "no_hax", "hax_only"},
}

def normalize_mode_ids(raw):
    if isinstance(raw, str):
        raw = [x for x in raw.replace(",", "+").split("+") if x]
    if not isinstance(raw, list):
        raw = []
    out = []
    for item in raw:
        item = clean_text(item)
        if item in COMPARISON_MODES and item not in out:
            out.append(item)
    if not out:
        out = ["all_fully_adapted"]
    if len(out) > 1 and "all_fully_adapted" in out:
        out.remove("all_fully_adapted")
    return out

def mode_has(mode, key):
    return key in normalize_mode_ids(mode)

def mode_info_for(mode):
    ids = normalize_mode_ids(mode)
    return {
        "ids": ids,
        "label": " + ".join(COMPARISON_MODES[x]["label"] for x in ids),
        "description": " ".join(COMPARISON_MODES[x]["description"] for x in ids),
    }

def research_mode_for(mode):
    ids = normalize_mode_ids(mode)
    selected = set(ids)
    if "anime_only" in selected and ("strongest_form" in selected or "peak_canon" in selected):
        return "anime_peak"
    if "manga_only" in selected and ("strongest_form" in selected or "peak_canon" in selected):
        return "manga_peak"
    if "light_novel" in selected and ("strongest_form" in selected or "peak_canon" in selected):
        return "light_novel_peak"
    if "web_novel" in selected and ("strongest_form" in selected or "peak_canon" in selected):
        return "web_novel_peak"
    priority = [
        "anime_peak", "manga_peak", "light_novel_peak", "web_novel_peak",
        "anime_only", "manga_only", "light_novel", "web_novel", "game_canon", "movie_canon", "mainline_comics",
        "pre_reincarnation", "early_post_reincarnation", "beginning_series", "latest_arc", "end_series", "pre_timeskip", "post_timeskip",
        "strongest_form", "base_form", "no_transformations", "peak_canon", "current_canon", "all_fully_adapted"
    ]
    for key in priority:
        if key in selected:
            return key
    return "all_fully_adapted"

def validate_mode_combo(raw):
    ids = normalize_mode_ids(raw)
    selected = set(ids)
    conflicts = []
    if "no_hax" in selected and "hax_only" in selected:
        conflicts.append("No hax and Hax only cannot be active together.")
    if "strongest_form" in selected and ("base_form" in selected or "no_transformations" in selected):
        conflicts.append("Strongest form cannot be combined with Base form or No transformations.")
    if "equal_stats" in selected and "hax_only" in selected:
        selected.discard("equal_stats")
    source = [x for x in ids if x in MODE_GROUPS["source"]]
    if len(source) > 1:
        conflicts.append("Choose only one source continuity such as Anime only, Manga only, Light novel, or Web novel.")
    story_exclusive = [x for x in ids if x in {"base_form", "pre_reincarnation", "early_post_reincarnation", "beginning_series", "latest_arc", "end_series", "pre_timeskip", "post_timeskip", "no_transformations"}]
    if len(story_exclusive) > 1:
        conflicts.append("Choose only one story/form restriction from Base form, Pre-reincarnation, timeskip, beginning/end, or No transformations.")
    return ids, conflicts

MODE_SEARCH_TERMS = {
    "anime_only": ("anime",),
    "anime_peak": ("anime",),
    "manga_only": ("manga",),
    "manga_peak": ("manga",),
    "light_novel": ("light novel", "ln"),
    "light_novel_peak": ("light novel", "ln"),
    "web_novel": ("web novel", "wn"),
    "web_novel_peak": ("web novel", "wn"),
    "game_canon": ("game",),
    "movie_canon": ("movie", "film"),
    "mainline_comics": ("comics", "comic"),
    "pre_reincarnation": ("pre reincarnation", "human"),
    "early_post_reincarnation": ("reincarnation", "early"),
    "beginning_series": ("beginning", "early"),
    "latest_arc": ("latest", "current"),
    "end_series": ("end of series", "final"),
    "pre_timeskip": ("pre timeskip",),
    "post_timeskip": ("post timeskip",),
    "strongest_form": ("strongest form", "peak"),
    "base_form": ("base",),
    "no_transformations": ("base",),
}


MODE_QUERY_OVERRIDES = {
    ("rimuru tempest", "pre_reincarnation"): "Satoru Mikami",
    ("rimuru", "pre_reincarnation"): "Satoru Mikami",
    ("cid kagenou", "pre_reincarnation"): "Minoru Kageno",
    ("cid kageno", "pre_reincarnation"): "Minoru Kageno",
    ("cid", "pre_reincarnation"): "Minoru Kageno",
    ("shadow", "pre_reincarnation"): "Minoru Kageno",
    ("shadow cid kagenou", "pre_reincarnation"): "Minoru Kageno",
    ("cid kagenou shadow", "pre_reincarnation"): "Minoru Kageno",
}

PRE_REINCARNATION_SOURCES = {
    "Minoru Kageno": "The Eminence in Shadow pre-reincarnation canon material",
    "Satoru Mikami": "That Time I Got Reincarnated as a Slime pre-reincarnation canon material",
}

def canon_policy_for(query: str, mode: str = "all_fully_adapted") -> dict:
    mode = mode if mode in COMPARISON_MODES else "all_fully_adapted"
    q = norm(query)
    name = resolve_character_name(query)
    base = CANON_POLICIES.get(q)
    if not base:
        for key, value in CANON_POLICIES.items():
            if key in q or q in key:
                base = value
                break
    base = dict(base or {"version": "Strongest demonstrated canon version", "source": "latest applicable canon source material", "medium": "canon source", "reason": "prefer demonstrated canon feats and keep continuities separate"})
    overrides = {
        "anime_only": (f"Anime version of {name}", "official anime adaptation", "anime", "anime-only mode excludes later source-material feats"),
        "anime_peak": (f"Peak anime {name}", "official anime adaptation", "anime", "use the strongest state actually demonstrated in anime"),
        "manga_only": (f"Manga version of {name}", "canon manga continuity", "manga", "manga-only mode excludes novel and anime-original feats"),
        "manga_peak": (f"Peak manga {name}", "canon manga continuity", "manga", "use the strongest state actually demonstrated in manga"),
        "light_novel": (f"Light-novel version of {name}", "canon light novel", "light novel", "keep light-novel continuity separate from web-novel material"),
        "light_novel_peak": (f"Peak light-novel {name}", "canon light novel", "light novel", "use the strongest demonstrated light-novel state"),
        "web_novel": (f"Web-novel version of {name}", "canon/original web novel where applicable", "web novel", "keep web-novel continuity separate from the light novel"),
        "web_novel_peak": (f"Peak web-novel {name}", "canon/original web novel where applicable", "web novel", "use the strongest demonstrated web-novel state"),
        "game_canon": (f"Canon game version of {name}", "canon game continuity", "game", "only demonstrated canon game feats are considered"),
        "movie_canon": (f"Canon movie version of {name}", "canon theatrical continuity", "movie", "only demonstrated canon movie feats are considered"),
        "mainline_comics": (f"Mainline comics {name}", "current mainline comics", "comics", "alternate-universe composites are excluded"),
        "base_form": (f"Base form of {name}", base.get("source", "canon source material"), base.get("medium", "canon source"), "temporary transformations are excluded unless intrinsic"),
        "strongest_form": (f"Strongest demonstrated form of {name}", base.get("source", "canon source material"), base.get("medium", "canon source"), "use the strongest named canon form actually demonstrated"),
        "no_transformations": (f"Untransformed {name}", base.get("source", "canon source material"), base.get("medium", "canon source"), "temporary transformation scaling is excluded"),
        "beginning_series": (f"Beginning-of-series {name}", "earliest applicable canon material", "canon source", "later progression is excluded"),
        "latest_arc": (f"Latest-arc {name}", "latest currently published canon arc", "canon source", "use only the latest mainline story state"),
        "end_series": (f"End-of-series {name}", "final canon material where completed", "canon source", "use the final demonstrated canon state"),
        "pre_timeskip": (f"Pre-timeskip {name}", "canon material before the major timeskip", "canon source", "post-timeskip progression is excluded"),
        "post_timeskip": (f"Post-timeskip {name}", "canon material after the major timeskip", "canon source", "use post-timeskip progression only"),
        "early_post_reincarnation": (f"Early post-reincarnation {name}", "earliest post-reincarnation canon material", "canon source", "later reincarnated progression is excluded"),
        "current_canon": (f"Current canon {name}", base.get("source", "latest applicable canon source material"), base.get("medium", "canon source"), "latest published mainline canon state without composites"),
        "peak_canon": (f"Peak demonstrated canon {name}", base.get("source", "latest applicable canon source material"), base.get("medium", "canon source"), "strongest canon state actually demonstrated without hypothetical scaling"),
    }
    if mode == "pre_reincarnation":
        pre = MODE_QUERY_OVERRIDES.get((q, mode))
        if pre:
            base.update(version=pre, source=PRE_REINCARNATION_SOURCES.get(pre, "pre-reincarnation canon material"), medium="canon source", reason=f"only {pre}'s demonstrated state before reincarnation or transmigration is considered")
        else:
            base.update(version=f"Pre-reincarnation version of {name}", source="pre-reincarnation canon material", medium="canon source", reason="only the state before reincarnation or transmigration is considered")
    elif mode in overrides:
        version, source, medium, reason = overrides[mode]
        base.update(version=version, source=source, medium=medium, reason=reason)
    if mode in {"equal_speed", "equal_stats", "no_hax", "hax_only", "standard_equipment", "no_equipment"}:
        base["reason"] = COMPARISON_MODES[mode]["description"]
    base["mode"] = mode
    base["mode_label"] = COMPARISON_MODES[mode]["label"]
    base["mode_description"] = COMPARISON_MODES[mode]["description"]
    return base


STAT_ALIASES = {
    "tier": ["tier"], "name": ["name"], "origin": ["origin"], "gender": ["gender"], "age": ["age"],
    "classification": ["classification", "species"],
    "powers_and_abilities": ["powers and abilities", "powers & abilities", "abilities", "powers", "skills"],
    "attack_potency": ["attack potency", "attack power", "power"],
    "speed": ["speed"], "lifting_strength": ["lifting strength"], "striking_strength": ["striking strength"],
    "durability": ["durability"], "stamina": ["stamina"], "range": ["range"],
    "standard_equipment": ["standard equipment", "equipment", "weapons"],
    "intelligence": ["intelligence"], "weaknesses": ["weaknesses", "weakness"],
    "notable_attacks": ["notable attacks/techniques", "notable attacks", "techniques", "moves"],
}

POWER_TERMS = [
    "reality warping", "reality manipulation", "time manipulation", "time stop", "space-time manipulation", "causality", "acausality", "conceptual", "conceptual manipulation", "conceptual destruction", "existence erasure",
    "death manipulation", "instant death", "immortality negation", "regeneration negation", "resurrection negation", "information manipulation", "information existence", "higher-dimensional existence", "nonexistent physiology",
    "regeneration", "immortality", "mind manipulation", "soul manipulation", "spatial manipulation", "void manipulation", "fate manipulation", "narrative manipulation",
    "teleportation", "precognition", "adaptation", "analysis", "absorption", "nullification", "resistance", "power nullification",
    "flight", "invisibility", "intangibility", "energy manipulation", "matter manipulation", "sealing", "avatar", "true form",
    "probability", "law manipulation", "power mimicry", "copy", "barrier", "forcefield", "formless", "metaphysical",
    "reactive evolution", "statistics amplification", "statistics reduction", "power absorption", "skill copying", "memory manipulation", "dream manipulation", "illusion", "fear manipulation", "biological manipulation", "radiation manipulation", "gravity manipulation", "electricity manipulation", "ice manipulation", "fire manipulation", "weather manipulation", "size manipulation", "age manipulation", "transmutation", "duplication", "summoning", "creation", "destruction", "weapon mastery", "martial arts", "enhanced senses", "extrasensory perception", "clairvoyance", "time travel", "dimensional travel",
]

DISPUTED_SCALING_PROFILES = {
    "akuto sai": {
        "label": "High-end Demon King Daimao cosmology",
        "summary": "Akuto Sai has unusually interpretation-sensitive scaling. Higher-end readings of the Computer Gods, Formless Power, and the setting's metaphysics place his authority far above his conservative profile values, while conservative readings produce a much lower result.",
        "high_end_terms": "Metaphysical authority, reality and law influence, higher-order existence interaction, and cosmology-dependent scaling",
        "conservative_note": "If the higher-end cosmology interpretation is rejected, use Akuto's directly demonstrated and conservatively scaled profile instead; against top-end opponents this can reverse the result.",
        "weight": 3.0
    }
}

TIER_ORDER = [
    "11-c", "11-b", "11-a", "10-c", "10-b", "10-a", "9-c", "9-b", "9-a", "8-c", "high 8-c", "8-b", "8-a",
    "low 7-c", "7-c", "high 7-c", "low 7-b", "7-b", "7-a", "high 7-a", "6-c", "high 6-c", "low 6-b", "6-b",
    "high 6-b", "6-a", "high 6-a", "5-c", "low 5-b", "5-b", "5-a", "high 5-a", "4-c", "high 4-c", "4-b", "4-a",
    "3-c", "3-b", "3-a", "high 3-a", "low 2-c", "2-c", "2-b", "2-a", "low 1-c", "1-c", "high 1-c", "1-b",
    "high 1-b", "low 1-a", "1-a", "high 1-a", "0", "1-s"
]

@dataclass
class SourcePage:
    site_name: str
    host: str
    title: str
    url: str
    summary: str = ""
    stats: dict = field(default_factory=dict)
    image: str | None = None
    quality: float = 0.0
    kind: str = "lore"

@dataclass
class Character:
    query: str
    title: str
    summary: str
    image: str | None
    stats: dict
    sources: list[dict]
    scraped_at: int
    canon: dict = field(default_factory=dict)
    source_warnings: list[str] = field(default_factory=list)


def clean_text(value: str) -> str:
    value = re.sub(r"\[[^\]]*\]", "", value or "")
    value = re.sub(r"\s+", " ", value).strip(" \n\t:")
    return value


def norm(value: str) -> str:
    value = unicodedata.normalize("NFKD", value or "")
    value = "".join(ch for ch in value if not unicodedata.combining(ch))
    return re.sub(r"[^a-z0-9]+", " ", value.lower()).strip()



AMBIGUOUS_CHARACTER_MAP = {
    "asura": [
        {"name": "Asura", "query": "Kishin Asura", "franchise": "Soul Eater", "media": "Anime / Manga"},
        {"name": "Asura Otsutsuki", "query": "Asura Otsutsuki", "franchise": "Naruto", "media": "Anime / Manga"},
        {"name": "Asura", "query": "Asura Asura's Wrath", "franchise": "Asura's Wrath", "media": "Video game"}
    ],
    "shadow": [
        {"name": "Shadow", "query": "Cid Kagenou", "franchise": "The Eminence in Shadow", "media": "Anime / Light novel"},
        {"name": "Shadow the Hedgehog", "query": "Shadow the Hedgehog", "franchise": "Sonic the Hedgehog", "media": "Video game / Animation"}
    ],
    "joker": [
        {"name": "Joker", "query": "Joker Persona 5", "franchise": "Persona 5", "media": "Video game / Anime"},
        {"name": "The Joker", "query": "Joker DC Comics", "franchise": "DC", "media": "Comics / Movies / TV"}
    ],
    "saber": [
        {"name": "Saber / Artoria Pendragon", "query": "Artoria Pendragon", "franchise": "Fate", "media": "Visual novel / Anime / Game"},
        {"name": "Saber Alter", "query": "Saber Alter", "franchise": "Fate", "media": "Visual novel / Anime / Game"}
    ],
    "raven": [
        {"name": "Raven", "query": "Raven DC Comics", "franchise": "DC / Teen Titans", "media": "Comics / TV"},
        {"name": "Raven", "query": "Raven Tekken", "franchise": "Tekken", "media": "Video game"}
    ],
    "zero": [
        {"name": "Zero", "query": "Zero Mega Man X", "franchise": "Mega Man X", "media": "Video game"},
        {"name": "Zero / Lelouch", "query": "Lelouch vi Britannia", "franchise": "Code Geass", "media": "Anime"},
        {"name": "Zero", "query": "Zero Drakengard 3", "franchise": "Drakengard", "media": "Video game"}
    ],
    "dante": [
        {"name": "Dante", "query": "Dante Devil May Cry", "franchise": "Devil May Cry", "media": "Video game / Anime"},
        {"name": "Dante", "query": "Dante Dante's Inferno", "franchise": "Dante's Inferno", "media": "Video game"}
    ],
    "hercules": [
        {"name": "Hercules", "query": "Hercules Marvel Comics", "franchise": "Marvel", "media": "Comics"},
        {"name": "Hercules", "query": "Hercules Disney", "franchise": "Disney Hercules", "media": "Movie / TV"},
        {"name": "Heracles", "query": "Heracles Fate", "franchise": "Fate", "media": "Visual novel / Anime / Game"}
    ],
    "phoenix": [
        {"name": "Phoenix / Jean Grey", "query": "Jean Grey Phoenix", "franchise": "Marvel / X-Men", "media": "Comics / Movies / TV"},
        {"name": "Phoenix Ikki", "query": "Phoenix Ikki", "franchise": "Saint Seiya", "media": "Anime / Manga"}
    ],
    "sakura": [{"name":"Sakura Haruno","query":"Sakura Haruno Naruto","franchise":"Naruto","media":"Fiction"},{"name":"Sakura Kinomoto","query":"Sakura Kinomoto Cardcaptor Sakura","franchise":"Cardcaptor Sakura","media":"Fiction"},{"name":"Sakura Matou","query":"Sakura Matou Fate/stay night","franchise":"Fate/stay night","media":"Fiction"}],
    "kazuya": [{"name":"Kazuya Mishima","query":"Kazuya Mishima Tekken","franchise":"Tekken","media":"Fiction"},{"name":"Kazuya Kinoshita","query":"Kazuya Kinoshita Rent-A-Girlfriend","franchise":"Rent-A-Girlfriend","media":"Fiction"}],
    "broly": [{"name":"Broly","query":"Broly Dragon Ball Super","franchise":"Dragon Ball Super","media":"Fiction"},{"name":"Broly","query":"Broly Dragon Ball Z movies","franchise":"Dragon Ball Z movies","media":"Fiction"}],
    "link": [{"name":"Link","query":"Link The Legend of Zelda","franchise":"The Legend of Zelda","media":"Fiction"},{"name":"Link","query":"Link The Matrix","franchise":"The Matrix","media":"Fiction"}],
    "alice": [{"name":"Alice Zuberg","query":"Alice Zuberg Sword Art Online","franchise":"Sword Art Online","media":"Fiction"},{"name":"Alice","query":"Alice Alice in Wonderland","franchise":"Alice in Wonderland","media":"Fiction"},{"name":"Alice","query":"Alice Resident Evil films","franchise":"Resident Evil films","media":"Fiction"}],
    "merlin": [{"name":"Merlin","query":"Merlin The Seven Deadly Sins","franchise":"The Seven Deadly Sins","media":"Fiction"},{"name":"Merlin","query":"Merlin Fate","franchise":"Fate","media":"Fiction"},{"name":"Merlin","query":"Merlin Arthurian legend","franchise":"Arthurian legend","media":"Fiction"}],
}

def ambiguous_candidates(value: str) -> list[dict]:
    raw = norm(value)
    if not raw:
        return []
    known = [dict(x) for x in AMBIGUOUS_CHARACTER_MAP.get(raw, [])]
    if known:
        return known
    found = []
    seen = set()
    try:
        data = safe_get(api_url(ACDB_SOURCE[1], ACDB_SOURCE[2]), params={"character_q": value}).json()
        for item in data.get("search_results", []) if isinstance(data, dict) else []:
            name = clean_text(item.get("name", ""))
            franchise = clean_text(item.get("anime_name", ""))
            if not name or not franchise or title_score(value, name) < 88:
                continue
            key = (norm(name), norm(franchise))
            if key in seen:
                continue
            seen.add(key)
            found.append({"name": name, "query": f"{name} ({franchise})", "franchise": franchise, "media": "Anime / Manga"})
            if len(found) >= 5:
                break
    except Exception:
        pass
    try:
        data = safe_get("https://www.wikidata.org/w/api.php", params={"action": "wbsearchentities", "search": value, "language": "en", "uselang": "en", "type": "item", "limit": 10, "format": "json"}).json().get("search", [])
        for item in data:
            label = clean_text(item.get("label", ""))
            desc = clean_text(item.get("description", ""))
            low = desc.lower()
            if not label or title_score(value, label) < 88 or not any(x in low for x in ("fictional", "character", "protagonist", "antagonist", "superhero", "supervillain")):
                continue
            key = (norm(label), norm(desc))
            if key in seen:
                continue
            seen.add(key)
            media = "Fiction"
            if "video game" in low or "videogame" in low:
                media = "Video game"
            elif "anime" in low or "manga" in low:
                media = "Anime / Manga"
            elif "comic" in low:
                media = "Comics"
            elif "television" in low or "tv" in low:
                media = "TV series"
            elif "film" in low or "movie" in low:
                media = "Movie"
            found.append({"name": label, "query": f"{label} ({desc})" if desc else label, "franchise": desc or "Fictional character", "media": media})
            if len(found) >= 6:
                break
    except Exception:
        pass
    return found if len(found) > 1 else []

def resolve_character_name(value: str) -> str:
    raw = norm(value)
    if not raw:
        return value
    direct = CHARACTER_ALIASES.get(raw)
    if direct:
        return direct
    if re.search(r'\([^)]{2,200}\)$', value.strip()) or any(raw == norm(c["query"]) for group in AMBIGUOUS_CHARACTER_MAP.values() for c in group):
        return value
    choices = list(CHARACTER_ALIASES.keys())
    match = get_close_matches(raw, choices, n=1, cutoff=0.88)
    if match:
        return CHARACTER_ALIASES[match[0]]
    return value


def cache_key(text: str) -> str:
    return re.sub(r"[^a-zA-Z0-9_-]+", "_", text.lower()).strip("_")[:160]


def load_cache(key: str):
    path = CACHE_DIR / f"{cache_key(key)}.json"
    if not path.exists() or time.time() - path.stat().st_mtime > CACHE_TTL:
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None



def load_cache_stale(key: str):
    path = CACHE_DIR / f"{cache_key(key)}.json"
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None

def save_cache(key: str, value):
    (CACHE_DIR / f"{cache_key(key)}.json").write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def safe_get(url: str, *, params=None) -> requests.Response:
    host = (urlparse(url).hostname or "").lower()
    allowed = host in SOURCE_BY_HOST or host in EXTERNAL_API_HOSTS or host.endswith(".fandom.com") or host.endswith(".wikipedia.org")
    if not allowed:
        raise ValueError(f"Blocked host: {host}")
    r = session.get(url, params=params, timeout=TIMEOUT, allow_redirects=True)
    r.raise_for_status()
    return r


def api_url(host: str, api_path: str) -> str:
    return f"https://{host}{api_path}"


def search_wiki(host: str, api_path: str, query: str) -> list[dict]:
    params = {"action": "query", "list": "search", "srsearch": query, "srlimit": 8, "format": "json", "utf8": 1}
    data = safe_get(api_url(host, api_path), params=params).json()
    return data.get("query", {}).get("search", [])


KNOWN_PAGE_TITLES = {
    ("vsbattles.fandom.com", "saitama"): "Saitama",
    ("onepunchman.fandom.com", "saitama"): "Saitama",
    ("vsbattles.fandom.com", "mumen rider"): "Mumen Rider",
    ("onepunchman.fandom.com", "mumen rider"): "Mumen Rider",
    ("vsbattles.fandom.com", "cid kagenou"): "Cid Kagenou",
    ("the-eminence-in-shadow.fandom.com", "cid kagenou"): "Cid Kagenou",
    ("vsbattles.fandom.com", "shibai otsutsuki"): "Shibai Ōtsutsuki",
    ("naruto.fandom.com", "shibai otsutsuki"): "Shibai Ōtsutsuki",
    ("jujutsu-kaisen.fandom.com", "satoru gojo"): "Satoru Gojo",
    ("vsbattles.fandom.com", "xeno goku"): "Son Goku (Xeno)",
    ("dragonball.fandom.com", "xeno goku"): "Xeno Goku",
    ("vsbattles.fandom.com", "son goku"): "Son Goku (DBS Manga)",
    ("dragonball.fandom.com", "son goku"): "Goku",
    ("vsbattles.fandom.com", "doctor doom"): "Doctor Doom",
    ("vsbattles.fandom.com", "kishin asura"): "Kishin Asura",
    ("souleater.fandom.com", "kishin asura"): "Asura",
    ("marvel.fandom.com", "doctor doom"): "Victor von Doom (Earth-616)",
    ("vsbattles.fandom.com", "akuto sai"): "Akuto Sai",
    ("ichibanushiro.fandom.com", "akuto sai"): "Akuto Sai",
    ("vsbattles.fandom.com", "thanos"): "Thanos (Marvel Comics)",
    ("marvel.fandom.com", "thanos"): "Thanos (Earth-616)",
}

TITLE_QUALIFIER_HINTS = {
    "saitama": ("one punch man", "opm", "manga", "anime"),
    "mumen rider": ("one punch man", "opm", "manga", "anime"),
    "rimuru tempest": ("light novel", "web novel", "tensura", "tensei", "slime", "anime", "manga"),
    "cid kagenou": ("light novel", "web novel", "eminence", "shadow", "anime", "manga"),
    "shibai otsutsuki": ("naruto", "boruto", "otsutsuki"),
    "son goku": ("dragon ball", "dbs", "super", "manga", "anime", "xeno", "heroes"),
    "xeno goku": ("xeno", "dragon ball", "heroes"),
    "doctor doom": ("marvel", "earth 616", "victor von doom", "doctor doom"),
    "kishin asura": ("soul eater", "kishin", "madness", "vajra", "death"),
    "akuto sai": ("akuto", "demon king daimao", "ichiban ushio", "ichibanushiro"),
    "thanos": ("marvel", "earth 616", "marvel comics"),
}

def identity_title_ok(query: str, title: str) -> bool:
    qn = norm(query)
    tn = norm(title)
    equivalent = (qn == "doctor doom" and (tn == "victor von doom earth 616" or tn == "doctor doom" or tn.startswith("doctor doom "))) or (qn == "thanos" and (tn == "thanos earth 616" or tn == "thanos marvel comics" or tn == "thanos"))
    if not equivalent and not acceptable_title(query, title):
        return False
    if not re.search(r"\b(?:vs|versus)\b", qn) and re.search(r"\b(?:vs|versus)\b", tn):
        return False
    if any(x in tn for x in ("death battle", "fight history", "battle record", "matchup", "versus thread")):
        return False
    if "/" in title and re.search(r"/(?:user|sandbox|profile|zerotc|[a-z0-9_]{4,})", title, re.I):
        return False
    if re.search(r"\b(?:sandbox|user profile|fanon|oc)\b", tn):
        return False
    if qn == "son goku" and tn not in {"son goku", "goku"} and not tn.startswith("son goku "):
        return False
    if qn == "son goku" and tn.startswith("son goku ") and not tn.startswith("son goku ("):
        return False
    if qn == "xeno goku" and tn not in {"xeno goku", "son goku xeno"}:
        return False
    hints = TITLE_QUALIFIER_HINTS.get(qn)
    if not hints:
        return True
    m = re.search(r"\(([^)]{2,80})\)", title)
    if not m:
        return True
    qualifier = norm(m.group(1))
    return any(norm(h) in qualifier or qualifier in norm(h) for h in hints)

def title_score(query: str, title: str, snippet: str = "") -> float:
    qn, tn = norm(query), norm(title)
    if not tn:
        return -10000
    if qn == "doctor doom" and tn == "victor von doom earth 616":
        return 500
    if qn == "saitama" and tn == "saitama":
        return 600
    if qn == "mumen rider" and tn == "mumen rider":
        return 600
    if qn == "doctor doom" and (tn == "doctor doom" or tn.startswith("doctor doom ")):
        return 490
    if qn == "thanos" and tn in {"thanos earth 616", "thanos marvel comics", "thanos"}:
        return 500
    lower = title.lower()
    if any(lower.startswith(x) for x in ("user:", "user blog:", "forum:", "thread:", "category:", "template:", "file:")):
        return -900
    q_tokens = set(qn.split())
    t_tokens = set(tn.split())
    overlap_count = len(q_tokens & t_tokens)
    recall = overlap_count / max(1, len(q_tokens))
    precision = overlap_count / max(1, len(t_tokens))
    score = recall * 100 + precision * 45
    if tn == qn: score += 180
    if qn and (tn.startswith(qn + " ") or tn.startswith(qn + " (")): score += 95
    elif qn and qn in tn: score += 55
    if tn and tn in qn: score += 25
                                                                                       
    if len(q_tokens) >= 2 and recall < 0.5:
        score -= 160
    if "disambiguation" in (snippet or "").lower(): score -= 35
    if "/" in title: score -= 10
    if not re.search(r"\b(?:vs|versus)\b", qn) and re.search(r"\b(?:vs|versus)\b", tn): score -= 500
    if any(x in tn for x in ("death battle", "fight history", "battle record", "matchup", "versus thread")): score -= 350
    return score

def acceptable_title(query: str, title: str) -> bool:
    qn, tn = norm(query), norm(title)
    if not qn or not tn:
        return False
    if qn == tn or tn.startswith(qn + " ") or tn.startswith(qn + " ("):
        return True
    q = set(qn.split()); t = set(tn.split())
    overlap = len(q & t)
                                                                                                  
    if len(q) >= 2:
        return overlap >= max(2, len(q) - 1)
    return next(iter(q)) in t


def get_parsed_page(host: str, api_path: str, title: str) -> dict:
    params = {"action": "parse", "page": title, "prop": "text|displaytitle", "format": "json", "utf8": 1}
    data = safe_get(api_url(host, api_path), params=params).json()
    if "error" in data:
        raise LookupError(data["error"].get("info", "Page parse failed"))
    return data.get("parse", {})


def get_page_image(host: str, api_path: str, title: str) -> str | None:
    try:
        params = {"action": "query", "titles": title, "prop": "pageimages", "pithumbsize": 500, "format": "json"}
        data = safe_get(api_url(host, api_path), params=params).json()
        pages = data.get("query", {}).get("pages", {})
        page = next(iter(pages.values())) if pages else {}
        return page.get("thumbnail", {}).get("source")
    except Exception:
        return None


STAT_LABELS = {alias: key for key, aliases in STAT_ALIASES.items() for alias in aliases}
STAT_JUNK = {"", "unknown", "n/a", "na", "none", "not applicable", "not available",
             "not specified", "unrated", "tbd", "at least", "at most", "likely", "possibly",
             "varies", "higher", "lower", "up to"}
STAT_NAV = "#toc, .toc, .toclimit, .mw-table-of-contents, .navbox, .navigation-not-searchable, nav, [role=navigation]"
STAT_RATING = re.compile(
    r"\b(?:level|joules?|tons? of tnt|class [a-z0-9]+|boundless|(?:extra|outer|hyper|multi|uni)versal)\b",
    re.I,
)


def usable_stat(key: str, value: str) -> bool:
    value = clean_text(str(value or ""))
    if value.lower().strip(" .,:;!?–—-/|") in STAT_JUNK:
        return False
    # A stats label followed by a qualifier or an unknown isn't evidence.
    # Don't let later examples in a citation/rationale turn that into a known stat.
    head = re.split(r"\s*\(|\s*\|", value, maxsplit=1)[0].strip()
    if head.lower().strip(" .,:;!?–—-/|") in STAT_JUNK:
        # Some profiles use a first key of Unknown, with known later forms.
        parts = value.split("|")
        return len(parts) > 1 and any(usable_stat(key, part) for part in parts[1:])
    if key == "tier":
        return bool(re.search(r"(?<![\w-])(?:[0-9]{1,2}-[abc]|1-s|(?:tier\s+)?0)(?![\w.-])", head, re.I)
                    or re.search(r"\b(?:human|boundless|(?:extra|outer|hyper|multi|uni)versal)\b", head, re.I))
    if key in {"attack_potency", "durability", "striking_strength", "lifting_strength"}:
        return bool(STAT_RATING.search(head)
                    or re.match(r"^(?:(?:at (?:least|most)|possibly|likely)\s+)*(?:ordinary human|human striking power|superhuman|comparable to)\b", head, re.I)
                    or re.search(r"\b[0-9]{1,2}-[abc]\b", head, re.I))
    if key == "speed":
        return (speed_score(head) is not None
                or bool(re.search(r"\b(?:mach\s*[0-9]|[0-9][\d,.]*\s*(?:km/h|mph|m/s)|(?:human|light)[ -]+speed|human (?:movement|reactions))\b", head, re.I)))
    return True


def extract_stats(soup: BeautifulSoup) -> dict:
    stats: dict[str, str] = {}

    def record(key, value):
        value = clean_text(value)[:7000]
        if key and key not in stats and usable_stat(key, value):
            stats[key] = value

    def text_of(node):
        return node.get_text(" ", strip=True) if hasattr(node, "get_text") else str(node)

    def label_key(label):
        return STAT_LABELS.get(clean_text(label).lower())

    def excluded(tag):
        return id(tag) in navigation or any(id(p) in navigation for p in tag.parents)

    navigation = {id(tag) for tag in soup.select(STAT_NAV)}

    # Only extract values anchored to a field in the HTML, never adjacent
    # lines from the flattened document (which includes contents and nav lists).
    for item in soup.select(".portable-infobox .pi-data"):
        label = item.select_one(".pi-data-label")
        value = item.select_one(".pi-data-value")
        if label and value and not excluded(item):
            record(label_key(text_of(label)), text_of(value))
    for row in soup.find_all("tr"):
        cells = row.find_all(["th", "td"], recursive=False)
        if len(cells) == 2 and cells[0].name == "th" and not excluded(row):
            record(label_key(text_of(cells[0])), text_of(cells[1]))
    for label in soup.find_all("dt"):
        value = label.find_next_sibling()
        if value and value.name == "dd" and not excluded(label):
            record(label_key(text_of(label)), text_of(value))

    # Fandom often marks up the values in bold too. Stop at the next
    # actual field label, not the first bold value inside the current field.
    for bold in soup.find_all(["b", "strong"]):
        label = text_of(bold)
        key = label_key(label)
        block = bold.parent
        if not key or key in stats or excluded(bold):
            continue
        if block.name not in {"p", "li", "td", "div", "[document]"}:
            continue
        next_text = str(bold.next_sibling) if isinstance(bold.next_sibling, str) else ""
        # A bare emphasized word in a sentence is not a field label.
        if not label.rstrip().endswith(":") and not next_text.lstrip().startswith(":"):
            continue

        chunks = []
        for node in bold.next_siblings:
            name = getattr(node, "name", None)
            if name in {"p", "div", "ul", "ol", "dl", "table", "h1", "h2", "h3", "h4", "h5", "h6"}:
                break
            if name in {"b", "strong"} and label_key(text_of(node)):
                nxt = node.next_sibling
                if text_of(node).rstrip().endswith(":") or (isinstance(nxt, str) and nxt.lstrip().startswith(":")):
                    break
            chunks.append(text_of(node))
        value = clean_text(" ".join(chunks))
        if not value and block.name == "p":
            # Some profile sections use a standalone label followed by one
            # paragraph or a tabbed list of abilities. Stay in the same parent.
            sibling = block.find_next_sibling()
            if sibling and sibling.name in {"p", "div", "ul", "ol"} and not excluded(sibling):
                first = sibling.find(["b", "strong"])
                if not first or not label_key(text_of(first)):
                    value = text_of(sibling)
        record(key, value)

    # Plain labeled lines can be genuine fields. Require a separator and keep
    # each value in its own DOM block; a heading or link title alone is not data.
    for block in soup.find_all(["p", "li"]):
        if excluded(block) or block.find(["ul", "ol", "table", "div", "br"]):
            continue
        if any(label_key(text_of(tag)) for tag in block.find_all(["b", "strong"])):
            continue
        plain = text_of(block)
        m = re.fullmatch(r"\s*([^:]{1,48})\s*:\s*(.+)", plain, re.S)
        if m:
            record(label_key(m.group(1)), m.group(2))

    return stats

def parse_source_page(source, query: str, mode: str = "all_fully_adapted") -> SourcePage:
    site_name, host, path, priority, kind = source
    base_q = resolve_character_name(query)
    q = MODE_QUERY_OVERRIDES.get((norm(query), mode), base_q)
    search_variants = [q]
    for term in MODE_SEARCH_TERMS.get(mode, ()):
        search_variants.append(f"{q} {term}")
    if norm(q) != norm(query) and mode != "pre_reincarnation":
        search_variants.append(query)
    all_results = []
    seen = set()
    known_title = KNOWN_PAGE_TITLES.get((host, norm(q)))
    if known_title:
        all_results.append({"title": known_title, "snippet": ""})
        seen.add(known_title)
    for variant in search_variants:
        try:
            for item in search_wiki(host, path, variant):
                title = item.get("title", "")
                if title not in seen:
                    seen.add(title); all_results.append(item)
        except Exception:
            continue
    if not all_results:
        raise LookupError(f"No results on {host}")

    def ranked_score(item):
        value = title_score(q, item.get("title", ""), item.get("snippet", ""))
        blob = norm(item.get("title", "") + " " + BeautifulSoup(item.get("snippet", ""), "html.parser").get_text(" "))
        terms = MODE_SEARCH_TERMS.get(mode, ())
        if terms and any(norm(term) in blob for term in terms):
            value += 45
        return value
    ranked = sorted(all_results, key=ranked_score, reverse=True)
    best = ranked[0]
    best_score = title_score(q, best.get("title", ""), best.get("snippet", ""))
    if best_score < 70 or not identity_title_ok(q, best.get("title", "")):
        raise LookupError(f"No strong match on {host}")

    title = best["title"]
    parsed = get_parsed_page(host, path, title)
    html = parsed.get("text", {}).get("*", "")
    if not html:
        raise LookupError("Empty page")
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup.select("script,style,nav,noscript,.mw-editsection,.reference,.navbox"):
        tag.decompose()

    stats = extract_stats(soup)
    summary = ""
    for p in soup.find_all("p"):
        txt = clean_text(p.get_text(" ", strip=True))
        if len(txt) >= 70:
            summary = txt
            break
    if not summary:
        summary = clean_text(BeautifulSoup(best.get("snippet", ""), "html.parser").get_text(" "))

    image = None
    for img in soup.find_all("img"):
        src = img.get("data-src") or img.get("src")
        if src and not any(x in src.lower() for x in ("logo", "icon", "badge", "avatar")):
            image = "https:" + src if src.startswith("//") else src
            break
    image = image or get_page_image(host, path, title)

    url = f"https://{host}/wiki/{quote(title.replace(' ', '_'), safe='():,_-/') }"
    qscore = title_score(q, title, best.get("snippet", ""))
    stat_bonus = min(35, len(stats) * 3.5)
    quality = priority + min(40, qscore / 4) + stat_bonus
    return SourcePage(site_name, host, title, url, summary[:3000], stats, image, quality, kind)


def parse_acdb(query: str, mode: str = "all_fully_adapted") -> SourcePage:
    site_name, host, path, priority, kind = ACDB_SOURCE
    base_q = resolve_character_name(query)
    q = MODE_QUERY_OVERRIDES.get((norm(query), mode), base_q)
    variants = [q]
    if norm(q) != norm(query):
        variants.append(query)
    results = []
    seen = set()
    for variant in variants:
        try:
            data = safe_get(api_url(host, path), params={"character_q": variant}).json()
        except Exception:
            continue
        for item in data.get("search_results", []) if isinstance(data, dict) else []:
            cid = item.get("id")
            if cid in seen:
                continue
            seen.add(cid)
            results.append(item)
    if not results:
        raise LookupError("No ACDB results")
    def score(item):
        name = clean_text(item.get("name", ""))
        blob = clean_text(f"{item.get('anime_name','')} {item.get('desc','')}")
        value = title_score(q, name, blob)
        if identity_title_ok(q, name):
            value += 45
        return value
    ranked = sorted(results, key=score, reverse=True)
    best = ranked[0]
    name = clean_text(best.get("name", ""))
    if score(best) < 95 or not identity_title_ok(q, name):
        raise LookupError("No strong ACDB match")
    series = clean_text(best.get("anime_name", ""))
    desc = clean_text(best.get("desc", ""))
    if not desc and series:
        desc = f"{name} is a character from {series}."
    cid = best.get("id")
    url = f"https://{host}/characters.php?id={quote(str(cid))}"
    image = best.get("character_image") or None
    quality = priority + min(42, score(best) / 5)
    return SourcePage(site_name, host, name, url, desc[:3000], {}, image, quality, kind)


def api_post(url: str, payload: dict) -> requests.Response:
    host = (urlparse(url).hostname or "").lower()
    if host not in EXTERNAL_API_HOSTS:
        raise ValueError(f"Blocked host: {host}")
    r = session.post(url, json=payload, timeout=TIMEOUT)
    r.raise_for_status()
    return r


def parse_anilist(query: str, mode: str = "all_fully_adapted") -> SourcePage:
    q = MODE_QUERY_OVERRIDES.get((norm(query), mode), resolve_character_name(query))
    gql = "query($search:String){Character(search:$search){id name{full native alternative} description(asHtml:false) image{large} media(perPage:5){nodes{id title{romaji english} type format}}}}"
    data = api_post("https://graphql.anilist.co", {"query": gql, "variables": {"search": q}}).json().get("data", {}).get("Character")
    if not data:
        raise LookupError("No AniList character")
    names = [clean_text(data.get("name", {}).get("full", ""))] + [clean_text(x) for x in data.get("name", {}).get("alternative", []) if clean_text(x)]
    best_name = names[0] if names else ""
    if not best_name or max([title_score(q, n) for n in names] or [-999]) < 70:
        raise LookupError("Weak AniList identity")
    media = []
    for item in data.get("media", {}).get("nodes", []) or []:
        title = clean_text(item.get("title", {}).get("english") or item.get("title", {}).get("romaji") or "")
        if title:
            media.append(title)
    desc = clean_text(re.sub(r"<[^>]+>", " ", data.get("description") or ""))
    if media and len(desc) < 80:
        desc = f"{best_name} is a character associated with {', '.join(media[:3])}."
    cid = data.get("id")
    return SourcePage("AniList", "graphql.anilist.co", best_name, f"https://anilist.co/character/{cid}", desc[:3000], {"franchise": ", ".join(media[:5]), "media_type": "anime/manga"}, data.get("image", {}).get("large"), 86.0, "identity")


def parse_jikan(query: str, mode: str = "all_fully_adapted") -> SourcePage:
    q = MODE_QUERY_OVERRIDES.get((norm(query), mode), resolve_character_name(query))
    data = safe_get("https://api.jikan.moe/v4/characters", params={"q": q, "limit": 8, "order_by": "favorites", "sort": "desc"}).json().get("data", [])
    if not data:
        raise LookupError("No Jikan character")
    ranked = sorted(data, key=lambda x: title_score(q, clean_text(x.get("name", ""))), reverse=True)
    best = ranked[0]
    name = clean_text(best.get("name", ""))
    if title_score(q, name) < 70:
        raise LookupError("Weak Jikan identity")
    about = clean_text(best.get("about", ""))
    image = (((best.get("images") or {}).get("jpg") or {}).get("image_url"))
    return SourcePage("MyAnimeList via Jikan", "api.jikan.moe", name, clean_text(best.get("url", "")), about[:3000], {"media_type": "anime/manga"}, image, 82.0, "identity")


def parse_wikidata(query: str, mode: str = "all_fully_adapted") -> SourcePage:
    q = MODE_QUERY_OVERRIDES.get((norm(query), mode), resolve_character_name(query))
    data = safe_get("https://www.wikidata.org/w/api.php", params={"action": "wbsearchentities", "search": q, "language": "en", "uselang": "en", "type": "item", "limit": 10, "format": "json"}).json().get("search", [])
    if not data:
        raise LookupError("No Wikidata entity")
    def score(x):
        label = clean_text(x.get("label", ""))
        desc = clean_text(x.get("description", ""))
        s = title_score(q, label, desc)
        if any(k in desc.lower() for k in ("fictional", "character", "protagonist", "antagonist", "superhero", "supervillain")):
            s += 55
        return s
    best = max(data, key=score)
    label = clean_text(best.get("label", ""))
    if score(best) < 90:
        raise LookupError("Weak Wikidata identity")
    desc = clean_text(best.get("description", ""))
    qid = clean_text(best.get("id", ""))
    return SourcePage("Wikidata", "www.wikidata.org", label, f"https://www.wikidata.org/wiki/{qid}", desc, {"media_type": "fiction"}, None, 73.0, "identity")


def parse_pokeapi(query: str, mode: str = "all_fully_adapted") -> SourcePage:
    q = norm(resolve_character_name(query)).replace(" ", "-")
    data = safe_get(f"https://pokeapi.co/api/v2/pokemon/{quote(q)}").json()
    name = clean_text(data.get("name", "")).replace("-", " ").title()
    if not name:
        raise LookupError("No Pokemon")
    abilities = [clean_text(x.get("ability", {}).get("name", "")).replace("-", " ") for x in data.get("abilities", [])]
    types = [clean_text(x.get("type", {}).get("name", "")) for x in data.get("types", [])]
    stats = {"powers_abilities": ", ".join(x for x in abilities if x), "franchise": "Pokémon", "media_type": "game/anime"}
    if types:
        stats["type"] = ", ".join(types)
    image = (((data.get("sprites") or {}).get("other") or {}).get("official-artwork") or {}).get("front_default") or (data.get("sprites") or {}).get("front_default")
    return SourcePage("PokéAPI", "pokeapi.co", name, f"https://pokeapi.co/api/v2/pokemon/{q}", f"{name} is a Pokémon. Indexed types: {', '.join(types) if types else 'unknown'}.", stats, image, 84.0, "identity")


def parse_swapi(query: str, mode: str = "all_fully_adapted") -> SourcePage:
    q = resolve_character_name(query)
    data = safe_get("https://swapi.dev/api/people/", params={"search": q}).json().get("results", [])
    if not data:
        raise LookupError("No SWAPI character")
    best = max(data, key=lambda x: title_score(q, clean_text(x.get("name", ""))))
    name = clean_text(best.get("name", ""))
    if title_score(q, name) < 70:
        raise LookupError("Weak SWAPI identity")
    stats = {"franchise": "Star Wars", "media_type": "movie/TV/game", "height": clean_text(best.get("height", "")), "mass": clean_text(best.get("mass", ""))}
    return SourcePage("SWAPI", "swapi.dev", name, clean_text(best.get("url", "")), f"{name} is a Star Wars character indexed by SWAPI.", stats, None, 76.0, "identity")


def parse_rickmorty(query: str, mode: str = "all_fully_adapted") -> SourcePage:
    q = resolve_character_name(query)
    data = safe_get("https://rickandmortyapi.com/api/character/", params={"name": q}).json().get("results", [])
    if not data:
        raise LookupError("No Rick and Morty character")
    best = max(data, key=lambda x: title_score(q, clean_text(x.get("name", ""))))
    name = clean_text(best.get("name", ""))
    if title_score(q, name) < 70:
        raise LookupError("Weak Rick and Morty identity")
    stats = {"franchise": "Rick and Morty", "media_type": "TV series", "species": clean_text(best.get("species", "")), "status": clean_text(best.get("status", ""))}
    return SourcePage("Rick and Morty API", "rickandmortyapi.com", name, clean_text(best.get("url", "")), f"{name} is a {clean_text(best.get('species', 'character'))} from Rick and Morty.", stats, clean_text(best.get("image", "")), 78.0, "identity")


UNIVERSAL_DISCOVERY = [parse_wikidata, parse_anilist, parse_jikan, parse_pokeapi, parse_swapi, parse_rickmorty]


def discover_character_sources(query: str, mode: str) -> list[SourcePage]:
    pages = []
    with ThreadPoolExecutor(max_workers=min(6, len(UNIVERSAL_DISCOVERY))) as pool:
        futures = [pool.submit(fn, query, mode) for fn in UNIVERSAL_DISCOVERY]
        for fut in as_completed(futures):
            try:
                page = fut.result()
                if page and identity_title_ok(resolve_character_name(query), page.title):
                    pages.append(page)
            except Exception:
                pass
    return pages


def merge_identity_metadata(stats: dict, pages: list[SourcePage]) -> dict:
    out = dict(stats or {})
    values = {}
    for page in pages:
        if page.kind != "identity":
            continue
        for key in ("franchise", "media_type", "species", "type"):
            value = clean_text(str(page.stats.get(key, "")))
            if value:
                values.setdefault(key, []).append(value)
    for key, vals in values.items():
        unique = []
        seen = set()
        for value in vals:
            low = value.lower()
            if low not in seen:
                seen.add(low); unique.append(value)
        if unique and key not in out:
            out[key] = " / ".join(unique[:4])
    return out


def rank_secondary_sources(query: str, pages: list[SourcePage], sources: list) -> list:
    identity_blob = " ".join(clean_text(str(p.stats.get("franchise", ""))) + " " + clean_text(p.summary) for p in pages if p.kind == "identity")
    blob = norm(query + " " + identity_blob)
    tokens = {x for x in blob.split() if len(x) >= 4}
    def score(source):
        name, host, path, priority, kind = source
        source_blob = norm(name + " " + host)
        overlap = len(tokens & set(source_blob.split()))
        value = priority + overlap * 35
        if kind == "scaling":
            value += 85
        if host == "en.wikipedia.org":
            value += 55
        if kind == "general":
            value += 20
        return value
    ranked = sorted(sources, key=score, reverse=True)
    must = [x for x in ranked if x[4] == "scaling" or x[1] == "en.wikipedia.org"]
    selected = []
    seen = set()
    for source in must + ranked:
        if source[1] in seen:
            continue
        seen.add(source[1]); selected.append(source)
        if len(selected) >= 24:
            break
    return selected


def candidate_sources(query: str) -> tuple[list, list]:
    query = resolve_character_name(query)
    raw = norm(query)
    canonical = norm(resolve_character_name(query))
    qn = canonical + " " + raw
    first_hosts = {"vsbattles.fandom.com", "character-stats-and-profiles.fandom.com", "hero.fandom.com", "en.wikipedia.org"}
    if canonical == "cid kagenou":
        first_hosts.add("the-eminence-in-shadow.fandom.com")
    else:
        for key, hosts in ROUTE_HINTS.items():
            if key in qn:
                first_hosts.update(hosts)
    first = [s for s in WIKI_SOURCES if s[1] in first_hosts]
    second = [s for s in WIKI_SOURCES if s[1] not in first_hosts]
    return first, second


def infer_ordinary_human_baseline(query: str, summary: str, stats: dict) -> dict:
    out = dict(stats or {})
    combat_keys = ("tier", "attack_potency", "durability", "speed", "powers_abilities", "powers_and_abilities")
    present = sum(1 for key in combat_keys if clean_text(str(out.get(key, ""))).lower() not in {"", "unknown", "n/a", "none", "at least"})
    if present >= 2:
        return out
    blob = norm((summary or "") + " " + str(out.get("franchise", "")) + " " + str(out.get("media_type", "")))
    ordinary_context = any(x in blob for x in ("college student", "university student", "high school student", "ordinary student", "romantic comedy", "romance", "slice of life"))
    powered_context = any(x in blob for x in ("superhuman", "sorcerer", "magic", "demon", "god", "mutant", "superhero", "ability user", "psychic", "ninja", "shinobi", "vampire", "alien", "cyborg"))
    if ordinary_context and not powered_context:
        out.setdefault("tier", "10-B, ordinary human")
        out.setdefault("attack_potency", "Ordinary human level")
        out.setdefault("durability", "Ordinary human level")
        out.setdefault("speed", "Average human movement and reactions")
        out.setdefault("stamina", "Ordinary human stamina")
        out.setdefault("range", "Standard melee range")
        out.setdefault("powers_abilities", "No demonstrated supernatural combat abilities in the available canon identity/lore evidence")
        out.setdefault("weaknesses", "Normal human physiology")
    return out


# Browser-scoped custom sources. No global registry changes or shared cache writes.
MAX_CUSTOM_SOURCES = 6
def parse_custom_source_evidence(source, document, character):
    """Parse an already supplied document; never perform network requests.

    Custom claims remain separate from canonical stats until explicitly reviewed.
    """
    if not isinstance(source, dict) or not isinstance(document, dict):
        raise ValueError("Invalid custom evidence input.")
    if source.get("enabled", True) is not True:
        raise ValueError("Custom source is disabled.")
    original_url = validate_custom_source_url(source.get("url"))
    final_url = validate_custom_source_url(document.get("url", original_url))
    name = source.get("name")
    if not isinstance(name, str) or not 1 <= len(name.strip()) <= 80:
        raise ValueError("Invalid source name.")
    raw = document.get("text")
    if not isinstance(raw, str) or len(raw.encode("utf-8")) > 1024 * 1024:
        raise ValueError("Invalid or oversized evidence document.")
    if document.get("content_type") not in {"text/html", "application/xhtml+xml"}:
        raise ValueError("Only structured HTML character evidence is supported.")
    soup = BeautifulSoup(raw, "html.parser")
    for tag in soup.select("script,style,template,noscript,nav,footer,header,aside"):
        tag.decompose()
    headings = soup.select("h1")
    if len(headings) != 1:
        raise ValueError("Evidence requires one unambiguous character heading.")
    title = clean_text(headings[0].get_text(" ", strip=True))
    expected = norm(character.title)
    # Conservative exact canonical-title match; no substring or fuzzy matches.
    if not expected or norm(title) != expected:
        raise ValueError("Source heading does not match the canonical character.")
    stats = extract_stats(soup)
    if not stats:
        raise ValueError("No structured character statistics found.")
    return {
        "character": character.title,
        "source": {"name": name.strip(), "url": final_url, "requested_url": original_url,
                   "title": title, "kind": "custom", "host": urlparse(final_url).hostname},
        "claims": [{"stat": key, "value": value, "status": "unverified",
                    "source_url": final_url} for key, value in stats.items()],
        "identity_match": "exact_normalized_heading",
        "applied_to_canonical_stats": False,
    }


def collect_custom_source_evidence(character, documents):
    """Collect isolated evidence from preloaded documents, without touching caches."""
    if not isinstance(documents, list) or len(documents) > 10:
        raise ValueError("Provide up to ten preloaded custom documents.")
    evidence, rejected = [], []
    seen = set()
    for index, item in enumerate(documents):
        try:
            if not isinstance(item, dict):
                raise ValueError("Invalid evidence entry.")
            result = parse_custom_source_evidence(item.get("source"), item.get("document"), character)
            url = result["source"]["url"]
            if url in seen:
                raise ValueError("Duplicate evidence URL.")
            seen.add(url)
            evidence.append(result)
        except ValueError as exc:
            rejected.append({"index": index, "reason": str(exc)})
    return {"evidence": evidence, "rejected": rejected, "network_fetching_enabled": False}


def validate_custom_url(value):
    normalized = validate_custom_source_url(value)
    parsed = urlparse(normalized)
    return parsed, parsed.hostname

def custom_get(url, params=None):
    parsed, host = validate_custom_url(url)
    if params:
        query = "&".join(x for x in (parsed.query, urlencode(params)) if x)
        parsed = parsed._replace(query=query)
    return fetch_custom_source(parsed.geturl())["text"]

def sanitize_custom_sources(raw):
    result=[]
    for item in (raw[:50] if isinstance(raw,list) else []):
        if not isinstance(item,dict) or item.get("enabled") is False:
            continue
        try:
            url=validate_custom_source_url(item.get("url","")); u,host=validate_custom_url(url)
            kind=item.get("kind","lore"); source_type=item.get("type","page")
            target=str(item.get("character") or "").strip()[:120]
            mode=item.get("mode","all_fully_adapted")
            if kind not in ("scaling","lore") or source_type not in ("wiki","page") or (source_type=="page" and not target) or (source_type=="wiki" and u.query) or mode not in COMPARISON_MODES:
                continue
            result.append({"name":str(item.get("name") or host)[:80],"url":url,"type":source_type,"kind":kind,"character":target,"mode":mode,"priority":max(40,min(110,int(item.get("priority",85))))})
        except (ValueError,TypeError,UnicodeError,OverflowError):
            continue
    return result[:MAX_CUSTOM_SOURCES]

def relevant_custom_sources(custom,query,mode):
    return [s for s in custom if s["mode"]==mode and (not s["character"] or norm(resolve_character_name(s["character"]))==norm(resolve_character_name(query)))]

def parse_custom_source(source,query,mode):
    url=source["url"]; u,host=validate_custom_url(url)
    if source["type"]=="wiki":
        data=json.loads(custom_get(url,{"action":"query","list":"search","srsearch":query,"srlimit":8,"format":"json"}))
        candidates=[x for x in data.get("query",{}).get("search",[]) if identity_title_ok(query,x.get("title",""))]
        if not candidates:
            raise LookupError("No matching character page.")
        title=max(candidates,key=lambda x:title_score(query,x["title"],x.get("snippet","")))["title"]
        if norm(title) != norm(query):
            raise LookupError("No exact matching character page.")
        data=json.loads(custom_get(url,{"action":"parse","page":title,"prop":"text","format":"json"}))
        parsed_page=data.get("parse",{})
        if norm(parsed_page.get("title","")) != norm(title):
            raise LookupError("Wiki response title does not match the selected character.")
        html=parsed_page.get("text",{}).get("*","")
        page_url=url+"?"+urlencode({"action":"parse","page":title})
    else:
        html=custom_get(url); title=query; page_url=url
    soup=BeautifulSoup(html,"html.parser")
    for tag in soup.select("script,style,nav,noscript,.mw-editsection,.reference,.navbox"):
        tag.decompose()
    if source["type"]=="page":
        headings=soup.find_all("h1")
        heading=headings[0] if len(headings)==1 else soup.title if not headings else None
        if not heading or norm(clean_text(heading.get_text(" ",strip=True))) != norm(query):
            raise LookupError("Page heading does not match the selected character.")
    stats={key: value for key, value in extract_stats(soup).items() if isinstance(value, str) and len(value) <= 7000 and usable_stat(key, value)}
    summary=next((clean_text(p.get_text(" ",strip=True)) for p in soup.find_all("p") if len(clean_text(p.get_text(" ",strip=True)))>=70),"")
    if not stats and not summary:
        raise LookupError("No usable structured stats or description found.")
    return SourcePage(source["name"]+" (custom)",host,title,page_url,summary[:3000],stats,None,source["priority"]+min(35,len(stats)*3.5)+40,source["kind"])

def research_character(query: str, mode: str = "all_fully_adapted", custom_sources=None) -> Character:
    query = resolve_character_name(query)
    mode = mode if mode in COMPARISON_MODES else "all_fully_adapted"
    custom = relevant_custom_sources(custom_sources or [], query, mode)
    cache_id = f"{PROFILE_CACHE_VERSION}:{mode}:{query}"
    cached = None if custom else load_cache(cache_id)
    if cached:
        return Character(**cached)
    if mode == "pre_reincarnation" and not custom:
        pre = builtin_character(query, mode)
        if pre and norm(pre.title) in PRE_REINCARNATION_FALLBACKS:
            save_cache(f"{PROFILE_CACHE_VERSION}:{mode}:{query}", asdict(pre))
            return pre

    found: list[SourcePage] = []
    first, second = candidate_sources(query)

    def run_batch(sources):
        pages = []
        with ThreadPoolExecutor(max_workers=min(MAX_WORKERS, len(sources) or 1)) as pool:
            futures = {pool.submit(parse_source_page, s, query, mode): s for s in sources}
            for fut in as_completed(futures):
                try:
                    pages.append(fut.result())
                except Exception:
                    pass
        return pages

    custom_warnings=[]
    if custom:
        with ThreadPoolExecutor(max_workers=min(3,len(custom))) as pool:
            jobs={pool.submit(parse_custom_source,src,query,mode):src for src in custom}
            for future in as_completed(jobs):
                try:
                    found.append(future.result())
                except Exception as exc:
                    custom_warnings.append(f"{jobs[future]['name']}: {str(exc)[:160]}")
    found.extend(run_batch(first))
    try:
        found.append(parse_acdb(query, mode))
    except Exception:
        pass
    found.extend(discover_character_sources(query, mode))
                                                                                  
    has_scaling = any(p.kind == "scaling" and len(p.stats) >= 3 for p in found)
    has_lore = any(p.kind in ("lore", "general") and len(p.summary) > 80 for p in found)
    if not found or not (has_scaling and has_lore):
        found.extend(run_batch(rank_secondary_sources(query, found, second)))

                                                               
    unique = {}
    for p in found:
        if p.url not in unique or p.quality > unique[p.url].quality:
            unique[p.url] = p
    found = sorted(unique.values(), key=lambda p: p.quality, reverse=True)
    if not found:
        stale = None if custom else load_cache_stale(cache_id)
        if stale:
            return Character(**stale)
        canonical = resolve_character_name(query)
        if norm(canonical) != norm(query):
            stale = None if custom else load_cache_stale(f"{PROFILE_CACHE_VERSION}:{mode}:{canonical}")
            if stale:
                stale["query"] = query
                return Character(**stale)
        fallback = builtin_character(query, mode)
        if fallback:
            fallback.source_warnings=custom_warnings
            return fallback
        raise LookupError(f"I couldn't find a usable public wiki page for '{query}'. " + " ".join(custom_warnings))

                                                                                                  
    canonical_q = MODE_QUERY_OVERRIDES.get((norm(query), mode), resolve_character_name(query))
    identity_pages = [p for p in found if identity_title_ok(canonical_q, p.title)]
    routed_hosts = set(candidate_sources(query)[0][i][1] for i in range(len(candidate_sources(query)[0])))
    primary = max(identity_pages or found, key=lambda p: (p.host in routed_hosts and p.kind == "lore", title_score(canonical_q, p.title), p.quality))

    merged = {}
                                                                                      
    ordered = sorted([p for p in found if identity_title_ok(canonical_q, p.title)], key=lambda p: (p.kind == "scaling", p.quality), reverse=True)
    for p in ordered:
        for k, v in p.stats.items():
            if k not in merged and usable_stat(k, v):
                merged[k] = v

    fallback_profile = builtin_character(query, mode)
    if fallback_profile:
        for key, value in fallback_profile.stats.items():
            current = clean_text(merged.get(key, ""))
            low = current.lower().strip(" .,:;-/")
            weak = not current or low in {"unknown", "at least", "varies", "n/a", "none"} or len(current) < 5
            if weak and clean_text(value):
                merged[key] = value

    merged = merge_identity_metadata(merged, found)
    summary_page = next((p for p in found if p.kind == "lore" and len(p.summary) > 100), next((p for p in found if len(p.summary) > 80), primary))
    merged = infer_ordinary_human_baseline(query, summary_page.summary, merged)
    image_page = next((p for p in found if p.image), primary)
    sources = [
        {"name": p.site_name, "host": p.host, "title": p.title, "url": p.url, "kind": p.kind}
        for p in sorted(found,key=lambda p:p.site_name.endswith(" (custom)"),reverse=True)[:8]
    ]
    display_title = canonical_q if mode == "pre_reincarnation" and MODE_QUERY_OVERRIDES.get((norm(query), mode)) else primary.title
    canonical_norm = norm(CHARACTER_ALIASES.get(norm(query), query))
    if canonical_norm in {"satoru gojo", "kazuya kinoshita"}:
        fallback = KNOWN_CHARACTER_FALLBACKS.get(canonical_norm)
        if fallback:
            for k, v in fallback.get("stats", {}).items():
                current = clean_text(str(merged.get(k, "")))
                weak = not current or current.lower().strip(" .,:;-/") in {"unknown", "at least", "n/a", "none"} or len(current) < 5
                if weak or k in {"powers_abilities", "notable_attacks"}:
                    if v:
                        merged[k] = v if weak else clean_text(current + " / " + v)
            if canonical_norm == "kazuya kinoshita":
                display_title = "Kazuya Kinoshita"
    if mode in {"all_fully_adapted", "current_canon", "peak_canon", "strongest_form"} and canonical_norm in {"saitama", "mumen rider"}:
        fallback = KNOWN_CHARACTER_FALLBACKS.get(canonical_norm)
        if fallback:
            bad_title = canonical_norm == "mumen rider" and norm(primary.title) != "mumen rider"
            malformed = tier_score(merged.get("tier")) is None
            early_saitama = canonical_norm == "saitama" and (tier_score(merged.get("tier")) or -1) < (tier_score("4-A") or 0)
            if bad_title or malformed or early_saitama:
                for k, v in fallback.get("stats", {}).items():
                    if v:
                        merged[k] = v
                display_title = fallback["title"]
                existing = {(x.get("host"), x.get("title")) for x in sources}
                for src in fallback.get("sources", []):
                    if (src.get("host"), src.get("title")) not in existing:
                        sources.insert(0, src)
                if fallback.get("summary"):
                    summary_page.summary = fallback["summary"]
    char = Character(
        query=query,
        title=display_title,
        summary=summary_page.summary,
        image=image_page.image,
        stats=merged,
        sources=sources,
        scraped_at=int(time.time()),
        canon=canon_policy_for(query, mode),
        source_warnings=custom_warnings,
    )
    if not custom:
        save_cache(cache_id, asdict(char))
    return char



PRE_REINCARNATION_FALLBACKS = {
    "minoru kageno": {
        "title": "Minoru Kageno",
        "summary": "Minoru Kageno is Cid Kagenou's original human identity on Earth. Before reincarnation he spent years training his body and studying numerous martial arts and sword disciplines while hiding his real ability behind an ordinary-student facade.",
        "stats": {
            "tier": "Human level physically, but exceptionally trained for an ordinary human combatant",
            "attack_potency": "Human striking power enhanced by extensive martial-arts training and use of improvised weapons",
            "durability": "Human level with unusually high pain tolerance and conditioning",
            "speed": "Athletic human reactions and combat movement supported by years of martial-arts practice",
            "stamina": "Highly trained human stamina and conditioning",
            "range": "Standard melee range; extended melee range with improvised weapons",
            "intelligence": "Highly skilled combatant with years of training across karate, mixed martial arts, wrestling, grappling, fencing, kendo and other disciplines",
            "powers_abilities": "Martial arts, swordsmanship, grappling, wrestling, fencing, kendo, weapon improvisation, combat analysis and physical conditioning",
            "notable_attacks": "Demonstrated real-world combat skill while rescuing Akane Nishino from kidnappers",
            "equipment": "Improvised weapons such as crowbars when available",
            "weaknesses": "Still limited by normal human physiology and has no magic in this state"
        },
        "sources": [
            {"name": "The Eminence in Shadow Wiki", "host": "the-eminence-in-shadow.fandom.com", "title": "Cid Kagenou — Pre-Reincarnation", "url": "https://the-eminence-in-shadow.fandom.com/wiki/Cid_Kagenou", "kind": "lore"},
            {"name": "The Eminence in Shadow Wiki", "host": "the-eminence-in-shadow.fandom.com", "title": "Cid Kagenou — Chronology", "url": "https://the-eminence-in-shadow.fandom.com/wiki/Cid_Kagenou/Chronology", "kind": "lore"}
        ]
    },
    "satoru mikami": {
        "title": "Satoru Mikami",
        "summary": "Satoru Mikami is Rimuru Tempest's original human identity before reincarnation. He was an adult office worker with no consistently documented superhuman powers or comparable formal combat background before his death.",
        "stats": {
            "tier": "Ordinary human",
            "attack_potency": "Ordinary human",
            "durability": "Ordinary human",
            "speed": "Ordinary human reactions and movement",
            "stamina": "Ordinary adult human",
            "range": "Standard melee range",
            "intelligence": "Competent adult professional with normal practical reasoning",
            "powers_abilities": "No demonstrated supernatural abilities before reincarnation",
            "weaknesses": "Normal human physiology"
        },
        "sources": [
            {"name": "Tensei Shitara Slime Datta Ken Wiki", "host": "tensura.fandom.com", "title": "Satoru Mikami", "url": "https://tensura.fandom.com/wiki/Satoru_Mikami", "kind": "lore"}
        ]
    }
}

KNOWN_CHARACTER_FALLBACKS = {
    "kazuya kinoshita": {
        "title": "Kazuya Kinoshita",
        "summary": "Kazuya Kinoshita is the ordinary college-student protagonist of Rent-A-Girlfriend. He has no demonstrated supernatural combat system, superhuman transformation, or repeatable combat ability that would place him near powered battle-series characters.",
        "stats": {
            "tier": "10-B, ordinary human",
            "attack_potency": "Ordinary human level",
            "durability": "Ordinary human level",
            "speed": "Average human movement and reactions",
            "stamina": "Ordinary young adult human",
            "range": "Standard melee range",
            "intelligence": "Ordinary college-student intelligence with practical planning and social problem-solving",
            "powers_abilities": "No demonstrated supernatural combat abilities",
            "weaknesses": "Normal human physiology"
        },
        "sources": [
            {"name": "Rent-A-Girlfriend Wiki", "host": "kanojo-okarishimasu.fandom.com", "title": "Kazuya Kinoshita", "url": "https://kanojo-okarishimasu.fandom.com/wiki/Kazuya_Kinoshita", "kind": "lore"},
            {"name": "Wikipedia", "host": "en.wikipedia.org", "title": "Rent-A-Girlfriend", "url": "https://en.wikipedia.org/wiki/Rent-A-Girlfriend", "kind": "general"}
        ]
    },
    "saitama": {
        "title": "Saitama",
        "summary": "Saitama is the protagonist of One-Punch Man. For current-canon comparisons, Versus uses his strongest demonstrated manga feats rather than early-training or childhood keys.",
        "stats": {
            "tier": "At least 4-A at current demonstrated manga peak for community scaling purposes",
            "attack_potency": "Multi-Solar System level or higher at current demonstrated manga peak in community scaling profiles",
            "durability": "Comparable to his current demonstrated attack-power scaling",
            "speed": "Massively FTL+ reactions and combat speed at current demonstrated manga peak in community scaling profiles",
            "stamina": "Extremely high",
            "range": "Standard melee physically; vastly extended through shockwaves and high-end attacks",
            "intelligence": "Simple fighting style but exceptional combat instincts and adaptation",
            "powers_abilities": "Extreme physical statistics, accelerated growth during intense combat, shockwave generation and extraordinary resistance through raw durability",
            "weaknesses": "Often holds back and rarely begins fights at full effort"
        },
        "sources": [
            {"name": "One-Punch Man Wiki", "host": "onepunchman.fandom.com", "title": "Saitama", "url": "https://onepunchman.fandom.com/wiki/Saitama", "kind": "lore"},
            {"name": "VS Battles Wiki", "host": "vsbattles.fandom.com", "title": "Saitama", "url": "https://vsbattles.fandom.com/wiki/Saitama", "kind": "scaling"}
        ]
    },
    "mumen rider": {
        "title": "Mumen Rider",
        "summary": "Mumen Rider is the C-Class Rank 1 hero from One-Punch Man, known for courage and endurance rather than high-end destructive power.",
        "stats": {
            "tier": "9-B",
            "attack_potency": "Wall level at most in ordinary direct-combat scaling",
            "durability": "Wall level; exceptionally persistent but still a low-tier human hero by One-Punch Man standards",
            "speed": "Superhuman movement and reactions",
            "stamina": "Superhuman endurance and determination",
            "range": "Standard melee; several meters with bicycle-based attacks",
            "intelligence": "Average combat intelligence with strong hero instincts",
            "powers_abilities": "Skilled bicycle use, high pain tolerance, strong determination and basic hand-to-hand combat",
            "weaknesses": "Frequently challenges opponents far beyond his physical capabilities"
        },
        "sources": [
            {"name": "One-Punch Man Wiki", "host": "onepunchman.fandom.com", "title": "Mumen Rider", "url": "https://onepunchman.fandom.com/wiki/Mumen_Rider", "kind": "lore"},
            {"name": "VS Battles Wiki", "host": "vsbattles.fandom.com", "title": "Mumen Rider", "url": "https://vsbattles.fandom.com/wiki/Mumen_Rider", "kind": "scaling"}
        ]
    },
    "shibai otsutsuki": {
        "title": "Shibai Ōtsutsuki",
        "summary": "Shibai Ōtsutsuki is an Ōtsutsuki who repeatedly evolved through chakra fruits and eventually attained godhood, abandoning his physical body. His canon portrayal centers on Shinjutsu and the godhood-level Omnipotence attributed to an Ōtsutsuki of that state.",
        "stats": {
            "tier": "4-B; up to Low 2-C with Omnipotence depending on the sourced profile key",
            "attack_potency": "Solar System level physically by sourced scaling; potentially far higher through godhood-level Shinjutsu and Omnipotence depending on the profile key",
            "durability": "Solar System level by sourced physical scaling; physical-body durability is less central after godhood/transcendence",
            "stamina": "Superhuman to effectively irrelevant for godhood-level Shinjutsu depending on the state considered",
            "range": "Standard melee physically; potentially universal/reality-scale with Omnipotence depending on the sourced interpretation",
            "intelligence": "Extraordinary Genius with vast accumulated Ōtsutsuki knowledge and evolution",
            "powers_abilities": "Shinjutsu, Omnipotence, reality manipulation, creation, weather manipulation, divine techniques, resistance, higher-order existence interaction",
            "weaknesses": "Specific Shinjutsu may have activation or interaction conditions; do not automatically transfer every derivative cyborg ability to Shibai without source support"
        },
        "sources": [
            {"name": "Naruto Official", "host": "naruto-official.com", "title": "Boruto Database: Omnipotence", "url": "https://naruto-official.com/en/news/01_1691", "kind": "lore"},
            {"name": "Narutopedia", "host": "naruto.fandom.com", "title": "Shibai Ōtsutsuki", "url": "https://naruto.fandom.com/wiki/Shibai_%C5%8Ctsutsuki", "kind": "lore"},
            {"name": "VS Battles Wiki", "host": "vsbattles.fandom.com", "title": "Shibai Ōtsutsuki", "url": "https://vsbattles.fandom.com/wiki/Shibai_%C5%8Ctsutsuki", "kind": "scaling"}
        ]
    },
    "kishin asura": {
        "title": "Kishin Asura",
        "summary": "Asura is the Kishin and a major antagonist of Soul Eater. He is associated with madness, fear, soul-based abilities and overwhelming supernatural power within the Soul Eater setting.",
        "stats": {
            "tier": "Varies by sourced Soul Eater scaling and continuity interpretation",
            "attack_potency": "High-end supernatural scaling through the Soul Eater setting; use retrieved profile evidence when available",
            "durability": "High supernatural durability with soul-based and Kishin traits",
            "speed": "Superhuman to much higher combat/reaction speed depending on sourced profile",
            "stamina": "Extremely high supernatural stamina",
            "range": "Melee to large-scale supernatural range through madness and soul-based effects",
            "intelligence": "Experienced combatant and highly dangerous manipulator of fear and madness",
            "powers_abilities": "Madness manipulation, fear manipulation, soul manipulation, energy projection, flight, regeneration, supernatural perception, Kishin physiology and Vajra-related combat abilities depending on source",
            "weaknesses": "Profile details depend on manga/anime continuity and sourced interpretation"
        },
        "sources": [
            {"name": "Soul Eater Wiki", "host": "souleater.fandom.com", "title": "Asura", "url": "https://souleater.fandom.com/wiki/Asura", "kind": "lore"},
            {"name": "VS Battles Wiki", "host": "vsbattles.fandom.com", "title": "Kishin Asura", "url": "https://vsbattles.fandom.com/wiki/Kishin_Asura", "kind": "scaling"}
        ]
    },
    "akuto sai": {
        "title": "Akuto Sai",
        "summary": "Akuto Sai is the protagonist of Demon King Daimao. His strongest-version scaling is highly interpretation-sensitive because source discussions connect him to the Computer Gods, Formless Power, and higher metaphysical layers of the setting.",
        "stats": {
            "tier": "Interpretation-sensitive: conservative profile values vary; high-end cosmology arguments place Akuto far above conventional universal scaling",
            "attack_potency": "Interpretation-sensitive metaphysical and reality-affecting power at the high end; conservative direct-feat readings are substantially lower",
            "durability": "Extremely difficult to evaluate from a single tier line because immortality, regeneration, metaphysical existence and higher-order effects vary by interpretation",
            "speed": "Hypersonic and higher depending on state and source; speed is not treated as the core reason for a high-end Akuto verdict",
            "stamina": "Superhuman to potentially effectively inexhaustible depending on mana state and source interpretation",
            "range": "Melee to large-scale and metaphysical/reality-affecting ranges depending on the demonstrated ability and interpretation",
            "intelligence": "Gifted combatant and magic user with strong adaptive and strategic capability",
            "powers_abilities": "Magic, immortality, regeneration, reality warping, law manipulation, causality-related effects, metaphysical interaction, higher-order existence interaction and other supernatural abilities depending on the sourced interpretation",
            "weaknesses": "Scaling is highly interpretation-dependent; conservative and high-end readings can produce radically different matchup outcomes"
        },
        "sources": [
            {"name": "VS Battles Wiki", "host": "vsbattles.fandom.com", "title": "Akuto Sai", "url": "https://vsbattles.fandom.com/wiki/Akuto_Sai", "kind": "scaling"},
            {"name": "Demon King Daimao Wiki", "host": "ichibanushiro.fandom.com", "title": "Akuto Sai", "url": "https://ichibanushiro.fandom.com/wiki/Akuto_Sai", "kind": "lore"}
        ]
    },
    "cid kagenou": {
        "title": "Cid Kagenou",
        "summary": "Cid Kagenou, also known as Shadow, is the protagonist of The Eminence in Shadow. He reincarnates into a fantasy world and secretly builds Shadow Garden while pursuing his ideal of acting as an unseen power behind events.",
        "stats": {
            "tier": "9-B without magic; much higher with magic depending on the demonstrated form and source profile",
            "speed": "Superhuman combat ability without magic; substantially faster with magic depending on the demonstrated form and source profile",
            "stamina": "Superhuman",
            "range": "Melee to extended ranges with magic and sword techniques",
            "intelligence": "Highly skilled combatant with exceptional learning, analysis, and martial-arts ability",
            "powers_abilities": "Magic control, swordsmanship, martial arts, slime-body equipment manipulation, power mimicry/copying, healing and other techniques depending on the source profile",
            "weaknesses": "No major consistently documented weakness in the built-in fallback profile"
        },
        "sources": [
            {"name": "The Eminence in Shadow Wiki", "host": "the-eminence-in-shadow.fandom.com", "title": "Cid Kagenou", "url": "https://the-eminence-in-shadow.fandom.com/wiki/Cid_Kagenou", "kind": "lore"},
            {"name": "VS Battles Wiki", "host": "vsbattles.fandom.com", "title": "Cid Kagenou", "url": "https://vsbattles.fandom.com/wiki/Cid_Kagenou", "kind": "scaling"}
        ]
    },
    "rimuru tempest": {
        "title": "Rimuru Tempest",
        "summary": "Rimuru Tempest is the reincarnated protagonist of That Time I Got Reincarnated as a Slime, formerly the human Satoru Mikami. Rimuru develops from a slime into an increasingly powerful ruler and spiritual life-form across the story.",
        "stats": {
            "powers_abilities": "Absorption, analysis, regeneration, barriers, magic, resistances, spatial abilities and many additional skills depending on story progression",
            "intelligence": "Highly capable strategist supported by advanced analytical skills",
            "stamina": "Extremely high; slime physiology and later evolutions greatly reduce ordinary fatigue limitations"
        },
        "sources": [{"name": "Tensei Shitara Slime Datta Ken Wiki", "host": "tensura.fandom.com", "title": "Rimuru Tempest", "url": "https://tensura.fandom.com/wiki/Rimuru_Tempest", "kind": "lore"}]
    },
    "satoru gojo": {
        "title": "Satoru Gojo",
        "summary": "Satoru Gojo is a special-grade jujutsu sorcerer from Jujutsu Kaisen. His combat kit centers on Limitless and the Six Eyes, including the passive spatial defense Infinity, Cursed Technique Lapse: Blue, Cursed Technique Reversal: Red, Hollow Technique: Purple, Reverse Cursed Technique, and Domain Expansion: Unlimited Void.",
        "stats": {
            "tier": "At least High 7-C with Cursed Technique Reversal: Red; substantially higher with Hollow Technique: Purple depending on the sourced profile",
            "attack_potency": "Large Town level or higher with advanced Limitless techniques depending on the sourced profile",
            "durability": "Superhuman durability reinforced by cursed energy, Reverse Cursed Technique healing, and Infinity preventing ordinary contact-based attacks from reaching him",
            "speed": "Extremely high combat and reaction speed for the Jujutsu Kaisen setting; exact tier depends on the sourced profile",
            "stamina": "Superhuman, with exceptional cursed-energy efficiency due to the Six Eyes",
            "range": "Melee to hundreds of meters with Limitless and Domain Expansion depending on technique",
            "intelligence": "Genius sorcerer with exceptional combat analysis, technique mastery, improvisation, and domain expertise",
            "powers_abilities": "Limitless, Infinity, Six Eyes, Cursed Technique Lapse: Blue, Cursed Technique Reversal: Red, Hollow Technique: Purple, Reverse Cursed Technique, teleportation/spatial manipulation, barrier techniques, Domain Expansion: Unlimited Void",
            "notable_attacks": "Infinity, Blue, Red, Hollow Purple, Unlimited Void",
            "weaknesses": "Domain Expansion and extreme Reverse Cursed Technique use can create temporary technique burnout or resource pressure in specific circumstances"
        },
        "sources": [{"name": "Jujutsu Kaisen Wiki", "host": "jujutsu-kaisen.fandom.com", "title": "Satoru Gojo", "url": "https://jujutsu-kaisen.fandom.com/wiki/Satoru_Gojo", "kind": "lore"}]
    },
    "thanos": {
        "title": "Thanos",
        "summary": "Thanos is the Mad Titan of Marvel's mainline Earth-616 continuity, an Eternal mutant known for immense physical power, cosmic-energy manipulation, durability, intelligence and repeated quests for greater cosmic power.",
        "stats": {
            "tier": "Extremely high cosmic-level scaling in mainline Marvel profiles; special artifacts such as the Infinity Gauntlet are separate loadouts",
            "attack_potency": "Cosmic-class physical and energy attacks depending on the sourced era and profile",
            "durability": "Extremely high cosmic durability and resistance",
            "speed": "Superhuman to cosmic combat and reaction scaling depending on the source profile",
            "stamina": "Extremely high",
            "range": "Melee to long-range cosmic energy projection",
            "intelligence": "Genius strategist, scientist and experienced cosmic combatant",
            "powers_abilities": "Titanian Eternal physiology, cosmic energy manipulation, telepathy, force fields, matter/energy effects, resistances and advanced technology depending on source",
            "weaknesses": "Special artifacts and temporary empowered states are not part of standard equipment unless explicitly selected"
        },
        "sources": [
            {"name": "Marvel Database", "host": "marvel.fandom.com", "title": "Thanos (Earth-616)", "url": "https://marvel.fandom.com/wiki/Thanos_(Earth-616)", "kind": "lore"},
            {"name": "VS Battles Wiki", "host": "vsbattles.fandom.com", "title": "Thanos (Marvel Comics)", "url": "https://vsbattles.fandom.com/wiki/Thanos_(Marvel_Comics)", "kind": "scaling"}
        ]
    },
    "osamu dazai": {
        "title": "Osamu Dazai",
        "summary": "Osamu Dazai is a Bungo Stray Dogs character whose signature ability, No Longer Human, nullifies supernatural Abilities through physical contact. In cross-verse matchups Versus treats that nullification as conditional rather than automatically universal.",
        "stats": {
            "tier": "9-B / 7-C depending on sourced profile key or equipment",
            "speed": "Hypersonic combat/reaction scaling depending on sourced profile",
            "range": "Standard melee range normally; extended range with conventional weapons when equipped",
            "intelligence": "Genius strategist and manipulator",
            "powers_and_abilities": "No Longer Human, power nullification by physical contact, high intelligence and conventional combat skills",
            "weaknesses": "No Longer Human requires physical contact with the ability or ability user; cross-verse power-system equivalence is not assumed automatically"
        },
        "sources": [
            {"name": "VS Battles Wiki", "host": "vsbattles.fandom.com", "title": "Osamu Dazai", "url": "https://vsbattles.fandom.com/wiki/Osamu_Dazai", "kind": "scaling"}
        ]
    },
    "doctor doom": {
        "title": "Doctor Doom",
        "summary": "Doctor Doom, Victor von Doom, is Marvel's ruler of Latveria and one of its foremost scientific and mystical geniuses. His standard matchup profile combines powered armor, advanced technology, sorcery, strategy and numerous contingency tools.",
        "stats": {
            "tier": "Varies heavily with armor, magic, preparation and temporary power sources; standard Doom is kept separate from special godlike forms",
            "attack_potency": "High-end armor, technology and sorcery provide many offensive options depending on the sourced profile",
            "durability": "Powered armor, force fields and magic provide substantial protection",
            "speed": "Enhanced reactions and combat performance through armor, magic and technology",
            "stamina": "High with armor and mystical support",
            "range": "Melee to long-range through energy weapons, magic and technology",
            "intelligence": "Extraordinary scientific and magical genius, strategist and inventor",
            "powers_abilities": "Powered armor, force fields, energy manipulation, sorcery, teleportation, time technology, power absorption or mimicry in some situations, mind-affecting technology and extensive preparation options",
            "weaknesses": "Power varies strongly by equipment, preparation and temporary stolen or granted powers"
        },
        "sources": [
            {"name": "Marvel Database", "host": "marvel.fandom.com", "title": "Victor von Doom (Earth-616)", "url": "https://marvel.fandom.com/wiki/Victor_von_Doom_(Earth-616)", "kind": "lore"},
            {"name": "VS Battles Wiki", "host": "vsbattles.fandom.com", "title": "Doctor Doom", "url": "https://vsbattles.fandom.com/wiki/Doctor_Doom", "kind": "scaling"}
        ]
    },
    "anos voldigoad": {
        "title": "Anos Voldigoad",
        "summary": "Anos Voldigoad is the reincarnated Demon King of Tyranny and protagonist of The Misfit of Demon King Academy. His abilities center on exceptionally powerful magic, resurrection, destruction, source-related techniques and specialized magical eyes and weapons.",
        "stats": {"powers_abilities": "High-level magic, resurrection, destruction, source manipulation, magical eyes and Venuzdonoa depending on version/source"},
        "sources": [{"name": "The Misfit of Demon King Academy Wiki", "host": "maou-gakuin.fandom.com", "title": "Anos Voldigoad", "url": "https://maou-gakuin.fandom.com/wiki/Anos_Voldigoad", "kind": "lore"}]
    }
}

def builtin_character(query: str, mode: str = "all_fully_adapted"):
    query = resolve_character_name(query)
    raw = norm(query)
    canonical_name = resolve_character_name(query)
    if mode == "pre_reincarnation":
        pre_name = MODE_QUERY_OVERRIDES.get((norm(canonical_name), mode), MODE_QUERY_OVERRIDES.get((raw, mode), canonical_name))
        pre_data = PRE_REINCARNATION_FALLBACKS.get(norm(pre_name))
        if pre_data:
            return Character(query=query, title=pre_data["title"], summary=pre_data.get("summary", ""), image=None, stats=dict(pre_data.get("stats", {})), sources=list(pre_data.get("sources", [])), scraped_at=int(time.time()), canon=canon_policy_for(query, mode))
    canonical = norm(canonical_name)
    data = KNOWN_CHARACTER_FALLBACKS.get(canonical)
    if not data:
        return None
    return Character(query=query, title=data["title"], summary=data.get("summary", ""), image=None, stats=dict(data.get("stats", {})), sources=list(data.get("sources", [])), scraped_at=int(time.time()), canon=canon_policy_for(query, mode))


THEORY_EFFECT_LABELS = {
    "auto": "Auto-detected",
    "resources": "Unlimited resources / stamina",
    "reality": "Reality / world influence",
    "outcome": "Outcome / world-obedience control",
    "power": "Raw power",
    "speed": "Speed",
    "durability": "Durability / defense",
    "hax": "Special ability / hax",
    "immortality": "Immortality / survival",
    "fate": "Fate / probability / narrative influence",
    "broad": "Broad power amplification",
    "other": "Other matchup advantage",
}

THEORY_STRENGTHS = {
    "possible": ("Possible", 0.55),
    "likely": ("Likely", 0.9),
    "assume_true": ("Assume true", 1.45),
    "decisive": ("Decisive if relevant", 3.25),
}

THEORY_PATTERNS = [
    ("resources", ("unlimited mana", "infinite mana", "endless mana", "limitless mana", "unlimited energy", "infinite energy", "endless stamina", "unlimited stamina")),
    ("outcome", ("world bends to his will", "world bends to her will", "world bends to their will", "world bends to his favor", "world bends to her favor", "world bends to their favor", "reality bends to his will", "reality bends to her will", "reality bends to their will", "reality favors him", "reality favors her", "reality favors them", "whatever he wants happens", "whatever she wants happens", "whatever they want happens", "the world obeys him", "the world obeys her", "the world obeys them")),
    ("reality", ("reality bends", "world bends", "reality warp", "reality warping", "bend reality", "will becomes reality", "world obeys", "reality obeys")),
    ("speed", ("infinite speed", "immeasurable speed", "irrelevant speed", "unlimited speed")),
    ("power", ("infinite power", "unlimited power", "limitless power", "infinite attack", "boundless strength")),
    ("durability", ("invulnerable", "indestructible", "infinite durability", "cannot be harmed")),
    ("immortality", ("immortal", "immortality", "cannot die", "always revives", "resurrect")),
    ("fate", ("fate", "probability", "plot armor", "narrative", "destiny", "luck", "story bends")),
    ("hax", ("concept", "instant death", "existence erasure", "causality", "time stop", "law manipulation", "soul manipulation", "mind control")),
    ("broad", ("omnipotent", "boundless", "no limits", "limitless", "all powerful")),
]

def classify_theory_effects(claim: str, effect: str = "auto") -> list[str]:
    t = norm(claim)
    found = []
    if effect in THEORY_EFFECT_LABELS and effect != "auto":
        found.append(effect)
    for kind, words in THEORY_PATTERNS:
        if any(w in t for w in words) and kind not in found:
            found.append(kind)
    return found or ["other"]

def classify_theory(claim: str, effect: str = "auto") -> str:
    return classify_theory_effects(claim, effect)[0]

def sanitize_theories(items):
    out = []
    for item in items or []:
        if not isinstance(item, dict):
            continue
        claim = clean_text(item.get("claim", ""))[:500]
        if not claim:
            continue
        target = item.get("target", "a")
        target_name = clean_text(item.get("target_name", ""))[:160]
        if isinstance(target, str) and target.startswith("name:"):
            target_name = clean_text(target[5:])[:160]
            target = "name"
        if target not in {"a", "b", "both", "name"}:
            target = "name" if target_name else "a"
        strength = item.get("strength", "assume_true")
        if strength not in THEORY_STRENGTHS:
            strength = "assume_true"
        requested_effect = item.get("effect", "auto")
        effects = classify_theory_effects(claim, requested_effect)
        out.append({"target": target, "target_name": target_name, "claim": claim, "effect": effects[0], "effects": effects, "strength": strength})
    return out[:12]

def theory_name_matches(target_name: str, char: Character) -> bool:
    wanted = norm(target_name)
    if not wanted:
        return False
    candidates = [char.title, char.query, char.canon.get("version", "") if isinstance(char.canon, dict) else ""]
    for candidate in candidates:
        value = norm(candidate)
        if not value:
            continue
        if wanted == value or wanted in value or value in wanted:
            return True
        wanted_tokens = {x for x in wanted.split() if len(x) > 2}
        value_tokens = {x for x in value.split() if len(x) > 2}
        if wanted_tokens and len(wanted_tokens & value_tokens) >= min(2, len(wanted_tokens)):
            return True
    return False

def theory_target_sides(item: dict, a: Character, b: Character) -> set[str]:
    target = item.get("target", "a")
    if target == "both":
        return {"a", "b"}
    if target in {"a", "b"}:
        return {target}
    if target == "name":
        sides = set()
        name = item.get("target_name", "")
        if theory_name_matches(name, a):
            sides.add("a")
        if theory_name_matches(name, b):
            sides.add("b")
        return sides
    return set()

def theory_weight(effect: str, strength: str, mode: str) -> float:
    base = {"resources": .7, "reality": 1.8, "outcome": 4.5, "power": 1.2, "speed": 1.0, "durability": 1.0, "hax": 1.3, "immortality": 1.05, "fate": 1.2, "broad": 1.7, "other": .5}.get(effect, .5)
    mult = THEORY_STRENGTHS.get(strength, THEORY_STRENGTHS["assume_true"])[1]
    if mode_has(mode, "no_hax") and effect in {"reality", "outcome", "hax", "immortality", "fate", "broad"}:
        return 0.0
    if mode_has(mode, "equal_stats") and effect in {"power", "speed", "durability"}:
        return 0.0
    if mode_has(mode, "equal_speed") and effect == "speed":
        return 0.0
    if mode_has(mode, "hax_only") and effect in {"resources", "power", "speed", "durability"}:
        return 0.0
    return round(base * mult, 3)

def apply_theories(base_cmp: dict, a: Character, b: Character, theories, mode: str):
    theories = sanitize_theories(theories)
    result = dict(base_cmp)
    result["canon_winner"] = base_cmp["winner"]
    result["canon_score"] = dict(base_cmp["score"])
    result["theories"] = []
    result["theory_override"] = None
    if not theories:
        return result
    sa = float(base_cmp["score"]["a"])
    sb = float(base_cmp["score"]["b"])
    overrides = []
    for item in theories:
        effects = item.get("effects") or [item.get("effect", "other")]
        total = 0.0
        for effect in effects:
            total += theory_weight(effect, item["strength"], mode)
        sides = theory_target_sides(item, a, b)
        if "a" in sides:
            sa += total
        if "b" in sides:
            sb += total
        active_outcome = "outcome" in effects and theory_weight("outcome", item["strength"], mode) > 0
        if active_outcome and item["strength"] in {"assume_true", "decisive"} and len(sides) == 1:
            overrides.append(next(iter(sides)))
        labels = [THEORY_EFFECT_LABELS.get(e, e) for e in effects]
        result["theories"].append({**item, "weight": round(total, 3), "effect_label": " + ".join(labels), "strength_label": THEORY_STRENGTHS[item["strength"]][0]})
    unique_overrides = set(overrides)
    if len(unique_overrides) == 1:
        side = next(iter(unique_overrides))
        winner = a.title if side == "a" else b.title
        result["theory_override"] = {"side": side, "winner": winner, "reason": "An assumed-true outcome/world-obedience theory says the matchup itself bends to that character's will."}
    elif abs(sa - sb) < .75:
        winner = "Inconclusive"
    else:
        winner = a.title if sa > sb else b.title
    result["winner"] = winner
    result["score"] = {"a": round(sa, 2), "b": round(sb, 2)}
    result["theory_changed_verdict"] = winner != base_cmp["winner"]
    return result


def disputed_scaling_profile(char: Character):
    keys = [norm(char.title), norm(char.query)]
    for key in keys:
        canonical = norm(CHARACTER_ALIASES.get(key, key))
        if canonical in DISPUTED_SCALING_PROFILES:
            return DISPUTED_SCALING_PROFILES[canonical]
    return None

def tier_score(text: str | None):
    if not text:
        return None
    value = clean_text(text).lower().replace("possibly", "").replace("likely", "")
    if "1-s" in value or "extraversal" in value:
        return len(TIER_ORDER) + 2
    if "high outerversal" in value:
        return len(TIER_ORDER) + 1
    if "outerversal" in value:
        return len(TIER_ORDER)
    matches = []
    for index, tier in sorted(enumerate(TIER_ORDER), key=lambda item: len(item[1]), reverse=True):
        pattern = rf"(?<![\w-]){re.escape(tier)}(?![\w-])"
        for hit in re.finditer(pattern, value):
            prefix = value[max(0, hit.start() - 5):hit.start()]
            if not tier.startswith("low ") and prefix.endswith("low "):
                continue
            if not tier.startswith("high ") and prefix.endswith("high "):
                continue
            matches.append(index)
    return max(matches) if matches else None


def tier_compare(a_text: str | None, b_text: str | None):
    a_score = tier_score(a_text)
    b_score = tier_score(b_text)
    if a_score is None or b_score is None:
        return "tie", a_score, b_score
    if a_score > b_score:
        return "a", a_score, b_score
    if b_score > a_score:
        return "b", a_score, b_score
    return "tie", a_score, b_score


assert tier_score("3-A") > tier_score("6-A") > tier_score("7-B") > tier_score("7-C") > tier_score("9-B")
assert tier_compare("7-B / At least 6-A, 3-A", "9-B / 7-C")[0] == "a"


def speed_components(text: str | None):
    if not text:
        return {"movement": None, "reaction": None, "overall": None, "mixed": False}
    levels = ["immobile", "below average human", "average human", "athletic human", "peak human", "superhuman", "subsonic", "transonic", "supersonic", "hypersonic", "massively hypersonic", "relativistic", "lightspeed", "speed of light", "faster than light", "ftl", "massively ftl", "infinite", "immeasurable", "irrelevant"]
    s = clean_text(text).lower()
    hits = []
    for i, label in enumerate(levels):
        for m in re.finditer(rf"(?<![\w-]){re.escape(label)}(?![\w-])", s):
            hits.append((m.start(), i, label))
    hits.sort()
    if not hits:
        return {"movement": None, "reaction": None, "overall": None, "mixed": False}
    reaction_words = ("reaction", "reactions", "perception", "perceive", "thought", "processing", "attack speed")
    reaction_hits = []
    movement_hits = []
    for pos, score, label in hits:
        window = s[max(0, pos - 55):min(len(s), pos + len(label) + 55)]
        if any(word in window for word in reaction_words):
            reaction_hits.append(score)
        else:
            movement_hits.append(score)
    movement = movement_hits[0] if movement_hits else None
    reaction = max(reaction_hits) if reaction_hits else None
    overall = max(x for x in [movement, reaction] if x is not None)
    mixed = movement is not None and reaction is not None and movement != reaction
    return {"movement": movement, "reaction": reaction, "overall": overall, "mixed": mixed}


def speed_score(text: str | None):
    return speed_components(text).get("overall")


def compare_speed_text(a_text: str | None, b_text: str | None):
    a = speed_components(a_text)
    b = speed_components(b_text)
    votes = []
    for key in ("movement", "reaction"):
        av, bv = a.get(key), b.get(key)
        if av is None or bv is None or av == bv:
            continue
        votes.append("a" if av > bv else "b")
    if votes and all(v == votes[0] for v in votes):
        return votes[0], a, b
    if len(votes) == 1:
        key = "movement" if a.get("movement") is not None and b.get("movement") is not None else "reaction"
        av, bv = a.get(key), b.get(key)
        if av is not None and bv is not None and abs(av - bv) >= 2:
            return votes[0], a, b
    return "tie", a, b

def combat_skill_score(char: Character):
    text = " ".join(str(char.stats.get(k, "")) for k in ("intelligence", "powers_abilities", "powers_and_abilities", "notable_attacks", "equipment", "stamina")).lower()
    score = 0.0
    strong = ("multiple martial arts", "numerous martial arts", "years of training", "years of martial", "highly skilled combatant", "exceptional learning", "combat analysis")
    styles = ("karate", "mixed martial arts", "wrestling", "grappling", "fencing", "kendo", "boxing", "judo", "jujutsu", "swordsmanship")
    for phrase in strong:
        if phrase in text:
            score += 1.25
    style_hits = sum(1 for x in styles if x in text)
    score += min(4.0, style_hits * 0.65)
    if "ordinary adult" in text or "normal practical reasoning" in text:
        score += 0.1
    if "no demonstrated" in text and "combat" in text:
        score -= 0.5
    return round(max(0.0, score), 2)

def ordinal_text_score(value, groups):
    text = clean_text(str(value or "")).lower()
    if not text:
        return None
    best = None
    for score, phrases in groups:
        if any(p in text for p in phrases):
            best = score if best is None else max(best, score)
    return best


def stamina_score(char: Character):
    return ordinal_text_score(char.stats.get("stamina"), [
        (7, ("infinite", "limitless", "never tires", "doesn't get tired", "does not get tired")),
        (6, ("extremely high", "immense", "vast stamina")),
        (5, ("superhuman", "very high", "enhanced")),
        (3, ("athletic", "trained human", "high human")),
        (2, ("average", "normal human", "ordinary")),
        (1, ("below average", "poor stamina", "limited stamina")),
    ])


def intelligence_score(char: Character):
    return ordinal_text_score(char.stats.get("intelligence"), [
        (8, ("nigh-omniscient", "omniscient")),
        (7, ("extraordinary genius", "supergenius", "super genius")),
        (6, ("genius", "master strategist", "mastermind")),
        (5, ("gifted", "highly intelligent", "highly skilled")),
        (4, ("above average", "experienced strategist", "combat analysis")),
        (2, ("average", "normal intelligence", "ordinary")),
        (1, ("below average", "low intelligence")),
    ])


def range_score(char: Character):
    return ordinal_text_score(char.stats.get("range"), [
        (10, ("outerversal", "hyperversal", "complex multiversal", "multiversal", "interdimensional")),
        (9, ("universal", "galactic", "stellar")),
        (8, ("planetary", "planet level")),
        (7, ("thousands of kilometers", "thousands of kilometres")),
        (6, ("hundreds of kilometers", "hundreds of kilometres")),
        (5, ("tens of kilometers", "tens of kilometres", "kilometers", "kilometres")),
        (4, ("hundreds of meters", "hundreds of metres")),
        (3, ("meters", "metres", "several meters", "several metres")),
        (1, ("melee", "standard melee")),
    ])


def survivability_score(char: Character):
    text = clean_text(" ".join([char.stats.get("powers_abilities", ""), char.stats.get("powers_and_abilities", ""), char.stats.get("durability", ""), char.stats.get("stamina", ""), char.summary or ""])).lower()
    score = 0.0
    for phrase, value in (("nonexistent physiology", 3.0), ("information existence", 2.8), ("higher-dimensional existence", 2.5), ("immortality", 2.0), ("resurrection", 1.8), ("regeneration", 1.5), ("adaptation", 1.0), ("intangibility", 0.8), ("forcefield", 0.6), ("barrier", 0.6)):
        if phrase in text:
            score += value
    return round(score, 2)


def ability_terms(char: Character):
    text = clean_text(" ".join([
        char.stats.get("powers_and_abilities", ""),
        char.stats.get("powers_abilities", ""),
        char.stats.get("notable_attacks", ""),
        char.stats.get("standard_equipment", ""),
        char.stats.get("weaknesses", ""),
        char.summary or "",
    ])).lower()
    found = [p for p in POWER_TERMS if p in text]
    aliases = {
        "ciel": ("analysis", "adaptation", "resistance"),
        "azathoth": ("absorption", "spatial manipulation", "void manipulation"),
        "turn null": ("energy manipulation", "void manipulation", "destruction"),
        "imaginary space": ("spatial manipulation", "absorption", "sealing"),
        "information particle": ("information manipulation", "information existence"),
        "digital nature": ("information existence", "information manipulation"),
        "digital lifeform": ("information existence", "information manipulation"),
        "beelzebuth": ("absorption", "analysis"),
        "formless power": ("metaphysical", "reality warping", "law manipulation"),
        "computer gods": ("metaphysical", "law manipulation", "reality warping"),
        "formless": ("metaphysical",),
        "omnipotence": ("reality warping", "reality manipulation", "creation", "metaphysical"),
        "shinjutsu": ("reality manipulation", "metaphysical"),
        "infinity": ("barrier", "spatial manipulation", "defense"),
        "limitless": ("spatial manipulation", "control"),
        "six eyes": ("analysis", "perception"),
        "unlimited void": ("domain expansion", "information manipulation", "control"),
        "hollow purple": ("destruction", "offense"),
        "reverse cursed technique": ("regeneration", "healing"),
    }
    for phrase, mapped in aliases.items():
        if phrase in text:
            for item in mapped:
                if item not in found:
                    found.append(item)
    title = norm(char.title)
    medium = norm((char.canon or {}).get("medium", ""))
    source = norm((char.canon or {}).get("source", ""))
    supplemental = []
    if title == "rimuru tempest" and ("light novel" in medium or "light novel" in source):
        supplemental = ["analysis", "adaptation", "resistance", "regeneration", "immortality", "absorption", "spatial manipulation", "void manipulation", "information manipulation", "information existence", "barrier", "sealing", "destruction"]
    elif title == "akuto sai":
        supplemental = ["immortality", "regeneration"]
    elif title == "shibai otsutsuki":
        supplemental = ["reality warping", "reality manipulation", "creation", "metaphysical", "resistance"]
    elif title == "osamu dazai":
        supplemental = ["power nullification"]
    for item in supplemental:
        if item not in found:
            found.append(item)
    return found


def named_ability_terms(char: Character):
    text = clean_text(" ".join([
        char.stats.get("powers_and_abilities", ""),
        char.stats.get("powers_abilities", ""),
        char.stats.get("notable_attacks", ""),
        char.summary or "",
    ])).lower()
    names = []
    known = [
        ("ciel", "Ciel"), ("azathoth", "Azathoth"), ("turn null", "Turn Null"), ("imaginary space", "Imaginary Space"),
        ("beelzebuth", "Beelzebuth"), ("formless power", "Formless Power"), ("computer gods", "Computer Gods"),
        ("instant death", "Instant Death"), ("omnipotence", "Omnipotence"), ("shinjutsu", "Shinjutsu"), ("no longer human", "No Longer Human"), ("venu zdonoa", "Venuzdonoa"), ("venuzdonoa", "Venuzdonoa")
    ]
    for phrase, label in known:
        if phrase in text and label not in names:
            names.append(label)
    title = norm(char.title)
    medium = norm((char.canon or {}).get("medium", ""))
    source = norm((char.canon or {}).get("source", ""))
    if title == "rimuru tempest" and ("light novel" in medium or "light novel" in source):
        for label in ("Ciel", "Azathoth", "Turn Null", "Imaginary Space"):
            if label not in names:
                names.append(label)
    if title == "akuto sai":
        for label in ("Formless Power", "Computer Gods"):
            if label not in names:
                names.append(label)
    if title == "shibai otsutsuki":
        for label in ("Omnipotence", "Shinjutsu"):
            if label not in names:
                names.append(label)
    if title == "osamu dazai" and "No Longer Human" not in names:
        names.append("No Longer Human")
    return names


def ability_quality_summary(char: Character):
    profile = ability_profile(char)
    parts = []
    for label, key in (("offense", "offensive"), ("bypass", "bypass"), ("control", "control"), ("defense", "defensive")):
        count = len(profile[key])
        if count:
            parts.append(f"{count} {label}")
    names = named_ability_terms(char)
    if names:
        parts.append("named: " + ", ".join(names[:4]))
    return ", ".join(parts) if parts else "No clearly structured ability categories recognized"


def ability_profile(char: Character):
    terms = set(ability_terms(char))
    offensive = {"instant death", "death manipulation", "existence erasure", "soul manipulation", "conceptual", "conceptual manipulation", "conceptual destruction", "causality", "law manipulation", "mind manipulation", "sealing", "reality warping", "reality manipulation", "time stop", "nullification", "power nullification", "absorption", "void manipulation", "information manipulation", "fate manipulation"}
    defensive = {"regeneration", "immortality", "intangibility", "barrier", "forcefield", "resistance", "adaptation", "acausality", "nonexistent physiology", "higher-dimensional existence", "information existence"}
    control = {"time manipulation", "time stop", "space-time manipulation", "spatial manipulation", "probability", "law manipulation", "causality", "reality warping", "reality manipulation", "mind manipulation", "sealing", "fate manipulation", "narrative manipulation"}
    bypass = {"instant death", "death manipulation", "immortality negation", "regeneration negation", "resurrection negation", "existence erasure", "soul manipulation", "conceptual", "conceptual manipulation", "conceptual destruction", "nullification", "power nullification", "causality", "law manipulation", "information manipulation", "void manipulation"}
    utility = terms - offensive - defensive - control - bypass
    return {
        "terms": terms,
        "offensive": terms & offensive,
        "defensive": terms & defensive,
        "control": terms & control,
        "bypass": terms & bypass,
        "utility": utility,
    }


def resistance_profile(char: Character):
    text = clean_text(" ".join([
        char.stats.get("powers_and_abilities", ""),
        char.stats.get("powers_abilities", ""),
        char.stats.get("weaknesses", ""),
        char.summary or "",
    ])).lower()
    resisted = set()
    mapping = {
        "death": ("resistance to death", "death manipulation resistance", "immune to death", "immunity to death", "resistance to instant death"),
        "soul": ("resistance to soul", "soul manipulation resistance"),
        "mind": ("resistance to mind", "mind manipulation resistance"),
        "time": ("resistance to time", "time manipulation resistance", "time stop resistance"),
        "causality": ("resistance to causality", "causality manipulation resistance"),
        "concept": ("resistance to conceptual", "conceptual manipulation resistance", "resistance to conceptual destruction"),
        "existence": ("resistance to existence erasure", "existence erasure resistance"),
        "reality": ("resistance to reality warping", "reality warping resistance"),
        "information": ("resistance to information manipulation", "information manipulation resistance"),
        "fate": ("resistance to fate manipulation", "fate manipulation resistance"),
        "law": ("resistance to law manipulation", "law manipulation resistance"),
        "void": ("resistance to void manipulation", "void manipulation resistance"),
        "sealing": ("resistance to sealing", "sealing resistance"),
    }
    for key, phrases in mapping.items():
        if any(x in text for x in phrases):
            resisted.add(key)
    return resisted

def lethal_hax_profile(char: Character):
    text = clean_text(" ".join([
        char.title or "",
        char.query or "",
        char.stats.get("powers_and_abilities", ""),
        char.stats.get("notable_attacks", ""),
        char.stats.get("attack_potency", ""),
        char.summary or "",
    ])).lower()
    yogiri = "yogiri" in text or "takatou" in text or "takato" in text
    instant = "instant death" in text or "death manipulation" in text or yogiri
    immortality_bypass = any(x in text for x in ("immortality negation", "negate immortality", "resurrection negation", "regeneration negation", "already dead", "concept of death does not apply")) or yogiri
    conceptual = any(x in text for x in ("conceptual destruction", "conceptual", "existence erasure")) or yogiri
    remote = any(x in text for x in ("different plane", "true form", "avatar", "interdimensional", "complex multiversal")) or yogiri
    irreversible = any(x in text for x in ("irreversible", "time reversal", "cannot be revived", "permanent death")) or yogiri
    intent_reactive = any(x in text for x in ("killing intent", "danger", "automatically", "automatic", "without any sort of limitations")) or yogiri
    score = sum((instant, immortality_bypass, conceptual, remote, irreversible, intent_reactive))
    return {"instant": instant, "immortality_bypass": immortality_bypass, "conceptual": conceptual, "remote": remote, "irreversible": irreversible, "intent_reactive": intent_reactive, "score": score, "yogiri": yogiri}


def lethal_hax_resistance(char: Character):
    text = clean_text(" ".join([
        char.stats.get("powers_and_abilities", ""),
        char.stats.get("powers_abilities", ""),
        char.stats.get("weaknesses", ""),
        char.summary or "",
    ])).lower()
    keys = ("resistance to death manipulation", "resistance to instant death", "death manipulation resistance", "immune to instant death", "immunity to instant death", "resistance to conceptual destruction")
    return any(k in text for k in keys)


def raw_stat_text(text: str | None):
    if not text:
        return None
    value = clean_text(text)
    chunks = [p.strip() for p in re.split(r"\s*[|.;]\s*", value) if p.strip()]
    physical = []
    for chunk in chunks:
        low = chunk.lower()
        if "physically" in low:
            pos = low.index("physically") + len("physically")
            physical.append(chunk[:pos].strip(" ,;-"))
    if physical:
        return " | ".join(dict.fromkeys(x for x in physical if x)) or None
    kept = []
    blocker = r"(?:power|powers|abilities|ability|instant death|summoning|reality warping|existence erasure|conceptual manipulation|causality manipulation|law manipulation|death manipulation)"
    for chunk in chunks:
        low = chunk.lower()
        m = re.search(rf"\b(?:with|using|via|through)\s+(?:(?:his|her|their|the)\s+)?{blocker}\b", chunk, re.I)
        if m:
            prefix = chunk[:m.start()].strip(" ,;-")
            prefix = re.sub(r"(?:,?\s*(?:at least\s+|high\s+|low\s+)?\d-[A-C]\s*)$", "", prefix, flags=re.I).strip(" ,;-")
            if prefix:
                kept.append(prefix)
            continue
        if not re.search(r"\b(?:instant death|reality warping|existence erasure|conceptual manipulation|causality manipulation|law manipulation|death manipulation)\b", low, re.I):
            kept.append(chunk)
    result = " | ".join(dict.fromkeys(x for x in kept if x))
    return result or None


def stat_value(char: Character, key: str, mode: str):
    value = char.stats.get(key)
    if not usable_stat(key, value):
        return None
    if mode_has(mode, "no_hax") and key in {"tier", "attack_potency", "durability", "speed"}:
        return raw_stat_text(value) or value
    return value



def source_diversity_score(char: Character) -> float:
    sources = char.sources or []
    hosts = {clean_text(x.get("host", "")) for x in sources if clean_text(x.get("host", ""))}
    kinds = {clean_text(x.get("kind", "")) for x in sources if clean_text(x.get("kind", ""))}
    score = 0.0
    if len(hosts) >= 2:
        score += 0.035
    if "scaling" in kinds and ("lore" in kinds or "general" in kinds):
        score += 0.025
    return score

def compare_chars(a: Character, b: Character, mode: str = "all_fully_adapted"):
    axes = []
    score_a = score_b = 0.0
    reliable_wins = {"a": [], "b": []}
    uncertain_axes = []

    def add_axis(name, av, bv, sa=None, sb=None, weight=1.0, reliable=True):
        nonlocal score_a, score_b
        winner = "tie"
        if sa is not None and sb is not None:
            if sa > sb:
                winner = "a"
                score_a += weight
            elif sb > sa:
                winner = "b"
                score_b += weight
            else:
                score_a += weight / 2
                score_b += weight / 2
        if winner in {"a", "b"} and reliable:
            reliable_wins[winner].append(name)
        elif winner == "tie" and (sa is None or sb is None):
            uncertain_axes.append(name)
        axes.append({"name": name, "a": av or "Unknown", "b": bv or "Unknown", "winner": winner, "reliable": reliable})

    if not (mode_has(mode, "equal_stats") or mode_has(mode, "hax_only")):
        at, bt = stat_value(a, "tier", mode), stat_value(b, "tier", mode)
        aa_p, bb_p = stat_value(a, "attack_potency", mode), stat_value(b, "attack_potency", mode)
        ad, bd = stat_value(a, "durability", mode), stat_value(b, "durability", mode)
        tier_winner, tier_a, tier_b = tier_compare(at, bt)
        add_axis("Tier", at, bt, tier_a, tier_b, 2.5)
        add_axis("Attack Potency", aa_p, bb_p, tier_score(aa_p), tier_score(bb_p), 2.25)
        add_axis("Durability", ad, bd, tier_score(ad), tier_score(bd), 2.0)

    if not (mode_has(mode, "equal_speed") or mode_has(mode, "equal_stats") or mode_has(mode, "hax_only")):
        asp, bsp = stat_value(a, "speed", mode), stat_value(b, "speed", mode)
        speed_winner, a_speed, b_speed = compare_speed_text(asp, bsp)
        if speed_winner == "a":
            score_a += 1.35
            reliable_wins["a"].append("Speed")
        elif speed_winner == "b":
            score_b += 1.35
            reliable_wins["b"].append("Speed")
        else:
            uncertain_axes.append("Speed")
        axes.append({"name": "Speed", "a": asp or "Unknown", "b": bsp or "Unknown", "winner": speed_winner, "reliable": speed_winner != "tie", "components": {"a": a_speed, "b": b_speed}})
    elif mode_has(mode, "equal_speed"):
        axes.append({"name": "Speed", "a": "Equalized", "b": "Equalized", "winner": "tie", "reliable": True})

    skill_a, skill_b = combat_skill_score(a), combat_skill_score(b)
    if not mode_has(mode, "hax_only") and (skill_a > 0 or skill_b > 0):
        add_axis("Combat skill", a.stats.get("intelligence") or a.stats.get("powers_abilities") or a.stats.get("powers_and_abilities"), b.stats.get("intelligence") or b.stats.get("powers_abilities") or b.stats.get("powers_and_abilities"), skill_a, skill_b, 1.4, True)

    if not mode_has(mode, "hax_only"):
        sta, stb = stamina_score(a), stamina_score(b)
        if sta is not None and stb is not None and abs(sta - stb) >= 2:
            add_axis("Stamina / resources", a.stats.get("stamina"), b.stats.get("stamina"), sta, stb, 0.7, True)
        inta, intb = intelligence_score(a), intelligence_score(b)
        if inta is not None and intb is not None and abs(inta - intb) >= 2:
            add_axis("Intelligence / analysis", a.stats.get("intelligence"), b.stats.get("intelligence"), inta, intb, 0.65, True)
        rga, rgb = range_score(a), range_score(b)
        if rga is not None and rgb is not None and abs(rga - rgb) >= 2:
            add_axis("Range", a.stats.get("range"), b.stats.get("range"), rga, rgb, 0.55, True)
        sva, svb = survivability_score(a), survivability_score(b)
        if abs(sva - svb) >= 1.5:
            add_axis("Survivability", ", ".join(ability_terms(a)) or a.stats.get("durability"), ", ".join(ability_terms(b)) or b.stats.get("durability"), sva, svb, 0.75, True)

    aa, ab = ability_terms(a), ability_terms(b)
    prof_a, prof_b = ability_profile(a), ability_profile(b)
    lethal_a, lethal_b = lethal_hax_profile(a), lethal_hax_profile(b)
    lethal_winner = "tie"

    if not mode_has(mode, "no_hax"):
        quality_a = len(prof_a["offensive"]) * 1.0 + len(prof_a["bypass"]) * 1.15 + len(prof_a["control"]) * 0.7 + len(prof_a["defensive"]) * 0.35
        quality_b = len(prof_b["offensive"]) * 1.0 + len(prof_b["bypass"]) * 1.15 + len(prof_b["control"]) * 0.7 + len(prof_b["defensive"]) * 0.35
        ability_weight = 1.6 if (mode_has(mode, "equal_stats") or mode_has(mode, "hax_only")) else 0.65
        aw = "tie"
        if quality_a > quality_b + 1.0:
            score_a += ability_weight
            aw = "a"
        elif quality_b > quality_a + 1.0:
            score_b += ability_weight
            aw = "b"
        axes.append({"name": "Notable abilities", "a": ", ".join(aa) or a.stats.get("powers_and_abilities") or a.stats.get("powers_abilities", "Unknown")[:650], "b": ", ".join(ab) or b.stats.get("powers_and_abilities") or b.stats.get("powers_abilities", "Unknown")[:650], "winner": aw, "reliable": False})

        reality_authority_a = norm(a.title) == "shibai otsutsuki" and "Omnipotence" in named_ability_terms(a)
        reality_authority_b = norm(b.title) == "shibai otsutsuki" and "Omnipotence" in named_ability_terms(b)
        if reality_authority_a and not reality_authority_b:
            ta, tb = tier_score(stat_value(a, "tier", mode)), tier_score(stat_value(b, "tier", mode))
            resistance_b = set(ability_terms(b))
            explicit_answer = bool({"reality warping", "reality manipulation", "law manipulation", "causality", "metaphysical"} & resistance_b) and "resistance" in resistance_b
            if not explicit_answer and (ta is None or tb is None or ta >= tb):
                score_a += 3.6
                reliable_wins["a"].append("Reality authority / Omnipotence")
                axes.append({"name": "Reality authority", "a": "Omnipotence / godhood-level Shinjutsu: will-to-reality and world-creation authority recognized", "b": "No explicit resistance to Shibai's Omnipotence-level reality authority recognized", "winner": "a", "reliable": True})
        elif reality_authority_b and not reality_authority_a:
            ta, tb = tier_score(stat_value(a, "tier", mode)), tier_score(stat_value(b, "tier", mode))
            resistance_a = set(ability_terms(a))
            explicit_answer = bool({"reality warping", "reality manipulation", "law manipulation", "causality", "metaphysical"} & resistance_a) and "resistance" in resistance_a
            if not explicit_answer and (tb is None or ta is None or tb >= ta):
                score_b += 3.6
                reliable_wins["b"].append("Reality authority / Omnipotence")
                axes.append({"name": "Reality authority", "a": "No explicit resistance to Shibai's Omnipotence-level reality authority recognized", "b": "Omnipotence / godhood-level Shinjutsu: will-to-reality and world-creation authority recognized", "winner": "b", "reliable": True})

        if lethal_a["score"] >= 4 and lethal_a["score"] > lethal_b["score"] and not lethal_hax_resistance(b):
            score_a += 4.6
            lethal_winner = "a"
            reliable_wins["a"].append("Lethal hax / bypass")
        elif lethal_b["score"] >= 4 and lethal_b["score"] > lethal_a["score"] and not lethal_hax_resistance(a):
            score_b += 4.6
            lethal_winner = "b"
            reliable_wins["b"].append("Lethal hax / bypass")
        if lethal_a["score"] or lethal_b["score"]:
            axes.append({"name": "Lethal hax / bypass", "a": "Permanent or automatic bypass recognized" if lethal_a["score"] >= 4 else "No comparable permanent kill condition recognized", "b": "Permanent or automatic bypass recognized" if lethal_b["score"] >= 4 else "No comparable permanent kill condition recognized", "winner": lethal_winner, "reliable": lethal_winner != "tie"})

    conservative_score_a = score_a
    conservative_score_b = score_b
    conservative_wins_a = set(reliable_wins["a"])
    conservative_wins_b = set(reliable_wins["b"])
    conservative_winner = "Inconclusive"
    conservative_gap = conservative_score_a - conservative_score_b
    conservative_major_a = conservative_wins_a & {"Tier", "Attack Potency", "Durability", "Combat skill"}
    conservative_major_b = conservative_wins_b & {"Tier", "Attack Potency", "Durability", "Combat skill"}
    if abs(conservative_gap) >= 1.25:
        if conservative_gap > 0 and (len(conservative_wins_a) >= 2 or conservative_major_a):
            conservative_winner = a.title
        elif conservative_gap < 0 and (len(conservative_wins_b) >= 2 or conservative_major_b):
            conservative_winner = b.title

    interpretation_a = disputed_scaling_profile(a)
    interpretation_b = disputed_scaling_profile(b)
    interpretation_side = None
    interpretation_profile = None
    if not mode_has(mode, "no_hax") and lethal_winner == "tie":
        if interpretation_a and not interpretation_b:
            interpretation_side = "a"
            interpretation_profile = interpretation_a
        elif interpretation_b and not interpretation_a:
            interpretation_side = "b"
            interpretation_profile = interpretation_b
        if interpretation_side and interpretation_profile:
            weight = float(interpretation_profile.get("weight", 0) or 0)
            if interpretation_side == "a":
                score_a += weight
                reliable_wins["a"].append("Interpretation-sensitive metaphysical scaling")
            else:
                score_b += weight
                reliable_wins["b"].append("Interpretation-sensitive metaphysical scaling")
            axes.append({"name": "Interpretation / cosmology", "a": interpretation_profile.get("high_end_terms", "High-end interpretation") if interpretation_side == "a" else "No comparable disputed high-end cosmology profile recognized", "b": interpretation_profile.get("high_end_terms", "High-end interpretation") if interpretation_side == "b" else "No comparable disputed high-end cosmology profile recognized", "winner": interpretation_side, "reliable": False})

    raw_gap = score_a - score_b
    tier_axis = next((x for x in axes if x["name"] == "Tier"), None)
    ap_axis = next((x for x in axes if x["name"] == "Attack Potency"), None)
    dur_axis = next((x for x in axes if x["name"] == "Durability"), None)

    decisive_side = None
    decisive_basis = None
    if lethal_winner in {"a", "b"}:
        decisive_side = lethal_winner
        decisive_basis = "unanswered lethal bypass"
    elif "Reality authority / Omnipotence" in reliable_wins["a"]:
        decisive_side = "a"
        decisive_basis = "unanswered Omnipotence-level reality authority"
    elif "Reality authority / Omnipotence" in reliable_wins["b"]:
        decisive_side = "b"
        decisive_basis = "unanswered Omnipotence-level reality authority"
    else:
        for axis in (tier_axis, ap_axis):
            if not axis or axis.get("winner") not in {"a", "b"}:
                continue
            av, bv = tier_score(axis.get("a")), tier_score(axis.get("b"))
            if av is not None and bv is not None and abs(av - bv) >= 5:
                decisive_side = axis["winner"]
                decisive_basis = "major raw scaling gap"
                break

    interpretation_sensitive = False
    interpretation_note = None
    if decisive_side:
        winner = a.title if decisive_side == "a" else b.title
    elif interpretation_side in {"a", "b"} and interpretation_profile:
        interpretation_sensitive = True
        winner = a.title if interpretation_side == "a" else b.title
        interpretation_note = interpretation_profile.get("conservative_note")
    else:
        wins_a = set(reliable_wins["a"])
        wins_b = set(reliable_wins["b"])
        major_a = wins_a & {"Tier", "Attack Potency", "Durability", "Combat skill"}
        major_b = wins_b & {"Tier", "Attack Potency", "Durability", "Combat skill"}
        only_speed_a = wins_a and wins_a <= {"Speed"}
        only_speed_b = wins_b and wins_b <= {"Speed"}
        if only_speed_a or only_speed_b:
            winner = "Inconclusive"
        elif abs(raw_gap) < 1.25:
            winner = "Inconclusive"
        elif raw_gap > 0 and (len(wins_a) >= 2 or major_a):
            winner = a.title
        elif raw_gap < 0 and (len(wins_b) >= 2 or major_b):
            winner = b.title
        else:
            winner = "Inconclusive"

    known_a, total_a, _ = data_completeness(a, mode)
    known_b, total_b, _ = data_completeness(b, mode)
    coverage = ((known_a / max(1, total_a)) + (known_b / max(1, total_b))) / 2
    comparable = len(reliable_wins["a"]) + len(reliable_wins["b"])
    confidence = 0.36 + coverage * 0.32 + min(0.2, comparable * 0.035) + source_diversity_score(a) + source_diversity_score(b)
    if winner == "Inconclusive":
        confidence = min(confidence, 0.82)
    if interpretation_sensitive:
        confidence = min(confidence, 0.76)
    overwhelming = decisive_basis == "major raw scaling gap" and winner != "Inconclusive" and lethal_winner == "tie"
    if overwhelming:
        winner_side = "a" if winner == a.title else "b"
        loser_side = "b" if winner_side == "a" else "a"
        winner_major = set(reliable_wins[winner_side]) & {"Tier", "Attack Potency", "Durability"}
        loser_bypass = set(reliable_wins[loser_side]) & {"Lethal hax / bypass", "Reality authority / Omnipotence"}
        if len(winner_major) >= 1 and not loser_bypass and coverage >= 0.75:
            confidence = max(confidence, 0.99)
    confidence = min(0.99, max(0.35, confidence))

    return {
        "winner": winner,
        "score": {"a": round(score_a, 2), "b": round(score_b, 2)},
        "confidence": round(confidence, 2),
        "axes": axes,
        "abilities": {"a": aa, "b": ab},
        "reliable_wins": reliable_wins,
        "uncertain_axes": list(dict.fromkeys(uncertain_axes)),
        "decisive_basis": decisive_basis,
        "interpretation_sensitive": interpretation_sensitive,
        "interpretation_profile": interpretation_profile,
        "interpretation_note": interpretation_note,
        "conservative_winner": conservative_winner,
        "conservative_score": {"a": round(conservative_score_a, 2), "b": round(conservative_score_b, 2)},
    }

def compact(value: str | None, max_len=190):
    v = clean_text(value or "Unknown")
    v = re.sub(r"\s+", " ", v).strip()
    return v if len(v) <= max_len else v[:max_len-1].rstrip(" ,;|-") + "…"


def stat_summary(value: str | None, max_len=105):
    v = clean_text(value or "Unknown")
    if not v or v == "Unknown":
        return "Unknown"
    parts = [clean_text(x) for x in re.split(r"\s*\|\s*", v) if clean_text(x)]
    useful = []
    for part in parts:
        if part not in useful:
            useful.append(part)
        if len(useful) == 2:
            break
    result = " / ".join(useful) if useful else v
    return compact(result, max_len)


def axis_map(cmp: dict):
    return {x.get("name"): x for x in cmp.get("axes", [])}


def strongest_reasons(a: Character, b: Character, cmp: dict, mode: str):
    amap = axis_map(cmp)
    winner = cmp.get("winner")
    if winner == "Inconclusive":
        uncertain = cmp.get("uncertain_axes", [])
        reasons = ["The currently comparable evidence does not establish a decisive win condition for either side."]
        if uncertain:
            reasons.append(f"Important categories remain unresolved or non-comparable: {', '.join(uncertain[:4])}.")
        speed_axis = axis_map(cmp).get("Speed")
        if speed_axis and speed_axis.get("winner") in {"a", "b"}:
            faster = a.title if speed_axis.get("winner") == "a" else b.title
            reasons.append(f"{faster}'s speed edge is recognized, but a speed edge alone is not enough to force a verdict without a reliable finishing path.")
        return reasons
    side = "a" if winner == a.title else "b"
    other = "b" if side == "a" else "a"
    reasons = []
    for name in ("Lethal hax / bypass", "Interpretation / cosmology", "Tier", "Attack Potency", "Durability", "Speed", "Combat skill", "Notable abilities"):
        axis = amap.get(name)
        if not axis or axis.get("winner") != side:
            continue
        if name == "Lethal hax / bypass":
            reasons.append(f"{winner} has a recognized permanent kill/bypass condition that can decide the fight without relying on ordinary damage or conventional speed.")
        elif name == "Interpretation / cosmology":
            reasons.append(f"The higher-end cosmology interpretation gives {winner} a metaphysical scaling/authority advantage that the opponent's ordinary regeneration and conventional resistances do not clearly answer.")
        elif name == "Tier":
            reasons.append(f"Overall scaling favors {winner}: {stat_summary(axis.get(side), 135)} compared with {stat_summary(axis.get(other), 135)}.")
        elif name == "Attack Potency":
            reasons.append(f"Offensive output favors {winner}: {stat_summary(axis.get(side), 135)} compared with {stat_summary(axis.get(other), 135)}.")
        elif name == "Durability":
            reasons.append(f"Survivability favors {winner}: {stat_summary(axis.get(side), 135)} compared with {stat_summary(axis.get(other), 135)}.")
        elif name == "Speed":
            reasons.append(f"Initiative and reaction speed favor {winner}: {stat_summary(axis.get(side), 135)} compared with {stat_summary(axis.get(other), 135)}.")
        elif name == "Combat skill":
            reasons.append(f"Combat experience and technical skill favor {winner}; the sourced profile shows substantially more formal training and demonstrated fighting ability.")
        elif name == "Notable abilities" and not mode_has(mode, "no_hax"):
            reasons.append(f"The recognized ability set gives {winner} more non-statistical ways to control or end the fight.")
        if len(reasons) >= 4:
            break
    return reasons or [f"The combined scored categories favor {winner}, but some underlying profile fields are incomplete."]


def score_gap_label(cmp: dict):
    if cmp.get("winner") == "Inconclusive":
        return "Too close / insufficient data"
    if cmp.get("interpretation_sensitive"):
        return "Interpretation-dependent edge"
    scores = cmp.get("score", {})
    sa = float(scores.get("a", 0) or 0)
    sb = float(scores.get("b", 0) or 0)
    winner_side = "a" if sa > sb else "b"
    raw_gap = abs(sa - sb)
    tier_gaps = []
    speed_gaps = []
    won_axes = 0
    for axis in cmp.get("axes", []):
        if axis.get("winner") != winner_side:
            continue
        won_axes += 1
        name = axis.get("name")
        if name in {"Tier", "Attack Potency", "Durability"}:
            av = tier_score(axis.get("a"))
            bv = tier_score(axis.get("b"))
            if av is not None and bv is not None:
                tier_gaps.append(abs(av - bv))
        elif name == "Speed":
            av = speed_score(axis.get("a"))
            bv = speed_score(axis.get("b"))
            if av is not None and bv is not None:
                speed_gaps.append(abs(av - bv))
    tier_gap = max(tier_gaps, default=0)
    speed_gap = max(speed_gaps, default=0)
    if tier_gap >= 10 or raw_gap >= 5.0:
        return "Overwhelming edge"
    if tier_gap >= 6 or speed_gap >= 7 or raw_gap >= 3.0:
        return "Strong edge"
    if tier_gap >= 3 or speed_gap >= 4 or raw_gap >= 1.5 or won_axes >= 3:
        return "Clear edge"
    return "Narrow edge"


def numeric_gap(a_score, b_score):
    if a_score is None or b_score is None:
        return None
    return abs(a_score - b_score)


def tier_gap_text(a: Character, b: Character, mode: str):
    av, bv = stat_value(a, "tier", mode), stat_value(b, "tier", mode)
    sa, sb = tier_score(av), tier_score(bv)
    gap = numeric_gap(sa, sb)
    if gap is None:
        return "The tier gap cannot be quantified reliably from the available profile text."
    if gap == 0:
        return "Their recognized tier ranges overlap or resolve to the same broad scaling level."
    higher = a.title if sa > sb else b.title
    if gap >= 10:
        return f"{higher} has an enormous recognized tier gap; ordinary direct exchanges are unlikely to be competitive without a bypass ability."
    if gap >= 5:
        return f"{higher} has a major recognized tier advantage that heavily affects damage and survivability."
    if gap >= 2:
        return f"{higher} has a meaningful tier advantage, though abilities and matchup interactions can still matter."
    return f"{higher} has only a small tier edge, so abilities, speed, and specific win conditions matter more."


def speed_gap_text(a: Character, b: Character, mode: str):
    if mode_has(mode, "equal_speed") or mode_has(mode, "equal_stats") or mode_has(mode, "hax_only"):
        return "Speed is equalized or excluded by the selected rules."
    av, bv = stat_value(a, "speed", mode), stat_value(b, "speed", mode)
    winner, ac, bc = compare_speed_text(av, bv)
    if winner == "tie":
        if (ac.get("movement") is None and bc.get("movement") is None) and (ac.get("reaction") is None or bc.get("reaction") is None):
            return "The speed difference is uncertain because the profiles do not expose directly comparable speed components."
        if ac.get("mixed") or bc.get("mixed"):
            return "The speed profiles mix movement and reaction/perception values, so Versus does not treat either character as having a clean overall speed advantage."
        return "No reliable overall speed advantage is recognized from the comparable movement and reaction data."
    faster = a.title if winner == "a" else b.title
    a_overall, b_overall = ac.get("overall"), bc.get("overall")
    gap = numeric_gap(a_overall, b_overall)
    if gap is not None and gap >= 5:
        return f"{faster} has a very large recognized speed-class advantage and should usually control initiative unless a passive or automatic counter bypasses conventional reactions."
    if gap is not None and gap >= 2:
        return f"{faster} has a meaningful recognized speed advantage, but Versus still checks whether the opponent has passive, automatic, precognitive, or area-wide win conditions."
    return f"{faster} has a modest recognized speed edge, which is not enough by itself to decide the matchup."

def data_completeness(char: Character, mode: str):
    keys = ["tier", "attack_potency", "durability", "speed", "powers_and_abilities", "stamina", "range", "intelligence", "weaknesses"]
    if mode_has(mode, "equal_stats") or mode_has(mode, "hax_only"):
        keys = ["powers_and_abilities", "stamina", "range", "intelligence", "weaknesses"]
    def value_for(k):
        if k == "powers_and_abilities":
            return char.stats.get(k, "") or char.stats.get("powers_abilities", "")
        return char.stats.get(k, "")
    known = sum(1 for k in keys if usable_stat(k, value_for(k)))
    return known, len(keys), round(known / max(1, len(keys)) * 100)


def ability_set(char: Character):
    return set(ability_terms(char))


def nullification_profile(char: Character):
    title = norm(char.title)
    terms = ability_set(char)
    if title == "osamu dazai":
        return {"active": True, "contact_required": True, "cross_verse_universal": False, "name": "No Longer Human"}
    if "power nullification" in terms or "nullification" in terms:
        text = clean_text(" ".join([char.stats.get("powers_and_abilities", ""), char.stats.get("powers_abilities", ""), char.stats.get("notable_attacks", ""), char.summary or ""])).lower()
        contact = any(x in text for x in ("touch", "contact", "physical contact", "on contact"))
        universal = any(x in text for x in ("all powers", "any ability", "all abilities", "regardless of", "foreign power systems"))
        return {"active": True, "contact_required": contact, "cross_verse_universal": universal, "name": "Power nullification"}
    return {"active": False, "contact_required": False, "cross_verse_universal": False, "name": ""}


def ability_interactions(a: Character, b: Character, mode: str):
    if mode_has(mode, "no_hax"):
        return ["Special hax interactions are disabled by this mode."]
    aa, bb = ability_set(a), ability_set(b)
    results = []
    bypass = {"instant death", "death manipulation", "immortality negation", "regeneration negation", "resurrection negation", "existence erasure", "soul manipulation", "conceptual", "conceptual destruction", "sealing", "nullification", "law manipulation", "causality"}
    defense = {"regeneration", "immortality", "intangibility", "barrier", "forcefield", "resistance"}
    control = {"time manipulation", "time stop", "mind manipulation", "spatial manipulation", "probability", "reality warping"}
    for char, own, other_char, other in ((a, aa, b, bb), (b, bb, a, aa)):
        lethal = lethal_hax_profile(char)
        if lethal["score"] >= 4 and not lethal_hax_resistance(other_char):
            results.append(f"{char.title} has a recognized permanent instant-death/bypass condition that can negate ordinary immortality or resurrection-style survival; raw speed alone is not treated as a sufficient counter unless the opponent has an explicit resistance or a proven way to prevent activation.")
        own_bypass = sorted(own & bypass)
        other_def = sorted(other & defense)
        own_control = sorted(own & control)
        if own_bypass and other_def:
            results.append(f"{char.title}'s {', '.join(own_bypass[:3])} may provide ways around {other_char.title}'s defensive tools such as {', '.join(other_def[:3])}; the exact interaction still depends on the source mechanics.")
        if own_control:
            results.append(f"{char.title} has battlefield/control options ({', '.join(own_control[:3])}) that can matter even when raw stats are close.")
        null_profile = nullification_profile(char)
        if null_profile["active"] and other:
            if null_profile["contact_required"] and not null_profile["cross_verse_universal"]:
                results.append(f"{char.title}'s {null_profile['name']} is treated as a contact-based nullification win condition, not universal cross-verse negation. It can plausibly interfere with an equalized supernatural ability on contact, but Versus does not assume it erases {other_char.title}'s entire foreign power system, intrinsic existence, or every passive effect without explicit evidence.")
            else:
                results.append(f"{char.title}'s nullification is a potential answer to parts of {other_char.title}'s ability kit, but the engine does not assume universal nullification without explicit source support.")
        if "absorption" in own and ("energy manipulation" in other or "matter manipulation" in other):
            results.append(f"{char.title}'s absorption could reduce the effectiveness of some conventional projected attacks from {other_char.title}.")
        if "precognition" in own:
            results.append(f"{char.title}'s precognition can improve decision-making and reaction timing if the opponent cannot bypass or overwhelm it.")
        if "adaptation" in own:
            results.append(f"{char.title}'s adaptation becomes more valuable in a prolonged battle, making an early decisive finish more important for {other_char.title}.")
    da, db = disputed_scaling_profile(a), disputed_scaling_profile(b)
    if da and not db:
        results.append(f"{a.title}'s higher-end interpretation centers on metaphysical/cosmology-level authority rather than ordinary physical damage. {b.title}'s regeneration, adaptation, or analytical abilities matter only if the sourced mechanics show they can interact with that level of effect.")
    elif db and not da:
        results.append(f"{b.title}'s higher-end interpretation centers on metaphysical/cosmology-level authority rather than ordinary physical damage. {a.title}'s regeneration, adaptation, or analytical abilities matter only if the sourced mechanics show they can interact with that level of effect.")
    if not results:
        if aa or bb:
            return ["The profiles list special abilities, but no simple hard counter is safe to assume from keyword data alone."]
        return ["The available profiles do not expose enough structured ability data for a reliable counter analysis."]
    return list(dict.fromkeys(results))[:6]


def win_conditions(char: Character, other: Character, cmp: dict, side: str, mode: str):
    amap = axis_map(cmp)
    wins = []
    if amap.get("Lethal hax / bypass", {}).get("winner") == side:
        wins.append("Trigger the permanent instant-death/bypass condition before the opponent can establish a counter; ordinary immortality, regeneration, or resurrection is not treated as sufficient protection when the sourced ability explicitly negates those mechanics.")
    if amap.get("Speed", {}).get("winner") == side and amap.get("Lethal hax / bypass", {}).get("winner") != ("b" if side == "a" else "a"):
        wins.append("Use the speed/initiative edge to act first, avoid unfavorable exchanges, and force the fight onto favorable terms.")
    if amap.get("Interpretation / cosmology", {}).get("winner") == side:
        wins.append("Force the matchup onto the higher-order metaphysical/cosmology interaction where ordinary durability, regeneration, and conventional attack trading are not the deciding mechanics.")
    if amap.get("Attack Potency", {}).get("winner") == side or amap.get("Tier", {}).get("winner") == side:
        wins.append("Turn the raw scaling advantage into a decisive direct hit before the opponent can establish their special win condition.")
    if amap.get("Durability", {}).get("winner") == side:
        wins.append("Exploit the durability edge by surviving the opponent's normal offense and winning the longer exchange.")
    abilities = ability_set(char)
    null_profile = nullification_profile(char)
    if null_profile["active"] and null_profile["contact_required"] and not mode_has(mode, "no_hax"):
        wins.append(f"Get into physical contact and use {null_profile['name']} before the opponent can exploit superior range or statistics; cross-verse nullification is only credited to effects the sourced mechanics reasonably support.")
    if not mode_has(mode, "no_hax"):
        finishers = [x for x in ("instant death", "death manipulation", "immortality negation", "regeneration negation", "resurrection negation", "existence erasure", "soul manipulation", "conceptual", "conceptual destruction", "sealing", "time stop", "reality warping", "causality", "mind manipulation", "nullification") if x in abilities]
        if finishers:
            wins.append(f"Land or establish a special win condition such as {', '.join(finishers[:3])} instead of relying only on conventional damage.")
        if "regeneration" in abilities or "immortality" in abilities:
            wins.append("Drag the battle out and exploit superior recovery/survival if the opponent lacks a reliable permanent finishing method.")
    weaknesses = clean_text(char.stats.get("weaknesses", ""))
    if weaknesses and weaknesses.lower() not in {"unknown", "none", "n/a"}:
        wins.append(f"Avoid exposing the documented weakness profile: {stat_summary(weaknesses, 150)}.")
    return wins[:4] or ["Force a favorable exchange through the categories where this character scores best; the structured profile does not expose a more specific finishing route."]


def loser_comeback(a: Character, b: Character, cmp: dict, mode: str):
    winner = cmp.get("winner")
    if winner == "Inconclusive":
        return ["A clearer feat, source-specific resistance, or more complete speed/ability data could break the tie."]
    if cmp.get("interpretation_sensitive"):
        loser = b if winner == a.title else a
        return [f"{loser.title} can reverse the matchup if the higher-end disputed cosmology scaling is rejected and the fight is judged from conservative direct feats and explicitly demonstrated interactions.", f"{loser.title} needs a sourced resistance or interaction that clearly reaches the opponent's higher-order metaphysical authority rather than only surviving conventional damage."]
    loser = b if winner == a.title else a
    winner_char = a if winner == a.title else b
    loser_side = "b" if winner == a.title else "a"
    amap = axis_map(cmp)
    routes = []
    tier_winner = amap.get("Tier", {}).get("winner")
    ap_winner = amap.get("Attack Potency", {}).get("winner")
    winner_side = "a" if winner == a.title else "b"
    if (tier_winner == winner_side or ap_winner == winner_side) and not mode_has(mode, "hax_only"):
        routes.append(f"{loser.title} needs a demonstrated bypass or defensive answer to {winner_char.title}'s recognized raw scaling advantage rather than relying only on ordinary damage.")
    if amap.get("Speed", {}).get("winner") == winner_side and not (mode_has(mode, "equal_speed") or mode_has(mode, "equal_stats") or mode_has(mode, "hax_only")):
        routes.append(f"{loser.title} needs a passive, automatic, precognitive, or area-wide answer that does not depend on reacting faster than {winner_char.title}.")
    if ability_set(loser) and not mode_has(mode, "no_hax"):
        routes.append(f"The best upset path is for {loser.title}'s special abilities to bypass the winner's stronger scored categories before a direct exchange settles the fight.")
    if not routes:
        routes.append(f"{loser.title} would need stronger sourced feats or a matchup-specific counter that is not represented in the current structured profile data.")
    return routes[:3]


def secondary_profile(char: Character):
    items = []
    for label, key in (("Stamina", "stamina"), ("Range", "range"), ("Intelligence", "intelligence"), ("Equipment", "standard_equipment"), ("Weaknesses", "weaknesses")):
        value = clean_text(char.stats.get(key, ""))
        if value and value.lower() not in {"unknown", "n/a", "none"}:
            items.append((label, stat_summary(value, 165)))
    return items


def battle_flow(a: Character, b: Character, cmp: dict, mode: str):
    amap = axis_map(cmp)
    speed_side = amap.get("Speed", {}).get("winner")
    offense_side = amap.get("Attack Potency", {}).get("winner") or amap.get("Tier", {}).get("winner")
    winner = cmp.get("winner")
    opening = "Neither side has a clean recognized initiative advantage from the structured data."
    if speed_side == "a": opening = f"{a.title} is more likely to control the opening because the recognized speed category favors them."
    elif speed_side == "b": opening = f"{b.title} is more likely to control the opening because the recognized speed category favors them."
    mid = "The middle of the fight is likely decided by ability interaction and whether either side can force their preferred range or finishing mechanic."
    if offense_side == "a": mid = f"If the fight becomes a direct exchange, {a.title}'s recognized offensive scaling gives them the better trade."
    elif offense_side == "b": mid = f"If the fight becomes a direct exchange, {b.title}'s recognized offensive scaling gives them the better trade."
    lethal_side = amap.get("Lethal hax / bypass", {}).get("winner")
    if winner == "Inconclusive":
        finish = "The current evidence does not establish a dependable finishing sequence; unresolved scaling or ability interactions keep the result open."
    elif cmp.get("interpretation_sensitive"):
        finish = f"Under the higher-end interpretation, {winner} wins by forcing the fight into the disputed metaphysical/cosmology layer rather than by a simple speed or physical-stat advantage. Under a conservative interpretation, this finishing path is not assumed."
    elif lethal_side in {"a", "b"} and winner == (a.title if lethal_side == "a" else b.title):
        finish = f"The most likely finish is {winner} establishing the recognized permanent bypass condition before the opponent demonstrates a source-supported resistance or prevention mechanic."
    else:
        finish = f"The most likely finish is {winner} converting the strongest reliable matchup edge into a demonstrated finishing path rather than winning from a single category in isolation."
    return opening, mid, finish



def source_evidence_summary(char: Character) -> str:
    sources = char.sources or []
    if not sources:
        return "No linked source pages were retained for this profile."
    kinds = {}
    hosts = set()
    for item in sources:
        kind = clean_text(item.get("kind", "general")) or "general"
        kinds[kind] = kinds.get(kind, 0) + 1
        host = clean_text(item.get("host", ""))
        if host:
            hosts.add(host)
    mix = ", ".join(f"{count} {kind}" for kind, count in sorted(kinds.items()))
    return f"{len(sources)} linked source page(s) across {len(hosts) or len(sources)} site(s) ({mix})."

def local_answer(a: Character, b: Character, cmp: dict, question: str, mode: str = "all_fully_adapted", show_canon_verdict: bool = True) -> str:
    policy_a = a.canon or canon_policy_for(a.query, mode)
    policy_b = b.canon or canon_policy_for(b.query, mode)
    mode_info = mode_info_for(mode)
    canon_winner = cmp.get("canon_winner", cmp["winner"])
    verdict_winner = cmp.get("winner", canon_winner)
    confidence_pct = int(round(float(cmp.get("confidence", 0.5)) * 100))
    lines = [f"**{mode_info['label']}**", "", mode_info["description"], ""]

    if show_canon_verdict or not cmp.get("theories"):
        if canon_winner == "Inconclusive":
            lines += ["**Verdict: Inconclusive.** The currently sourced profile data does not create a dependable enough edge to call the fight.", ""]
        elif cmp.get("interpretation_sensitive"):
            lines += [f"**Verdict: {canon_winner} wins under the higher-end interpretation — Interpretation-dependent edge.**", f"**Estimated evidence confidence:** {confidence_pct}% for the available structured evidence, with a major cosmology-interpretation caveat.", ""]
            profile = cmp.get("interpretation_profile") or {}
            if profile.get("summary"):
                lines += [f"**Interpretation note:** {profile.get('summary')}", ""]
        else:
            lines += [f"**Verdict: {canon_winner} wins — {score_gap_label({**cmp, 'winner': canon_winner})}.**", f"**Estimated evidence confidence:** {confidence_pct}% based on the completeness and comparability of the structured profile fields.", ""]
            canon_cmp = dict(cmp)
            canon_cmp["winner"] = canon_winner
            lines.append("**Decisive reasons:**")
            for reason in strongest_reasons(a, b, canon_cmp, mode):
                lines.append(f"- {reason}")
            lines.append(f"- {tier_gap_text(a, b, mode)}")
            lines.append(f"- {speed_gap_text(a, b, mode)}")
            lines.append("")

    if cmp.get("theories"):
        if verdict_winner == "Inconclusive":
            lines += ["**With your theories: Inconclusive.** The supplied assumptions still do not create a decisive edge.", ""]
        elif cmp.get("theory_override"):
            lines += [f"**With your theories: {verdict_winner} wins.** An assumed-true outcome/world-obedience theory overrides ordinary stat comparisons under this ruleset.", ""]
        elif verdict_winner != canon_winner:
            lines += [f"**With your theories: {verdict_winner} wins.** Your hypothetical assumptions are strong enough to reverse the canon-only result.", ""]
        else:
            lines += [f"**With your theories: {verdict_winner} still wins.** The assumptions change parts of the matchup but not the final winner.", ""]

    if cmp.get("interpretation_sensitive"):
        high_end_winner = canon_winner
        conservative_winner = cmp.get("conservative_winner", "Inconclusive")
        lines += ["**Interpretation scenarios:**", f"- **Higher-end cosmology:** {high_end_winner} is favored if the disputed higher-order metaphysical scaling is accepted."]
        if conservative_winner == "Inconclusive":
            lines.append("- **Conservative / direct-evidence reading:** No dependable winner is established from the currently comparable structured evidence.")
        else:
            lines.append(f"- **Conservative / direct-evidence reading:** {conservative_winner} is favored when the disputed cosmology boost is removed and the matchup is judged from the remaining sourced categories.")
        if cmp.get("interpretation_note"):
            lines.append(f"- **Why it changes:** {cmp.get('interpretation_note')}")
        lines.append("")
    lines += ["**Versions used:**", f"- **{a.title}:** {policy_a.get('version')} — {policy_a.get('source')}.", f"- **{b.title}:** {policy_b.get('version')} — {policy_b.get('source')}.", ""]

    lines.append("**Score breakdown:**")
    for axis in cmp.get("axes", []):
        if axis.get("name") == "Notable abilities":
            continue
        edge = a.title if axis.get("winner") == "a" else b.title if axis.get("winner") == "b" else "No clear edge"
        lines.append(f"- **{axis.get('name')}:** {edge}. {a.title}: {stat_summary(axis.get('a'), 125)} | {b.title}: {stat_summary(axis.get('b'), 125)}")
    if not mode_has(mode, "no_hax"):
        ability_axis = axis_map(cmp).get("Notable abilities")
        if ability_axis:
            edge = a.title if ability_axis.get("winner") == "a" else b.title if ability_axis.get("winner") == "b" else "No clear overall edge"
            lines.append(f"- **Ability toolkit:** {edge}. {a.title}: {ability_quality_summary(a)} | {b.title}: {ability_quality_summary(b)}")
    lines.append("")

    aa, bb = ability_terms(a), ability_terms(b)
    lines.append("**Win conditions:**")
    for text in win_conditions(a, b, cmp, "a", mode):
        lines.append(f"- **{a.title}:** {text}")
    for text in win_conditions(b, a, cmp, "b", mode):
        lines.append(f"- **{b.title}:** {text}")
    lines.append("")

    lines.append("**Ability interactions and counters:**")
    for text in ability_interactions(a, b, mode):
        lines.append(f"- {text}")
    lines.append("")

    opening, middle, finish = battle_flow(a, b, cmp, mode)
    lines += ["**Likely battle flow:**", f"- **Opening:** {opening}", f"- **Mid-fight:** {middle}", f"- **Finish:** {finish}", ""]

    lines.append("**Secondary matchup factors:**")
    secondary_found = False
    for char in (a, b):
        profile = secondary_profile(char)
        if profile:
            secondary_found = True
            joined = "; ".join(f"{label}: {value}" for label, value in profile[:5])
            lines.append(f"- **{char.title}:** {joined}")
    if not secondary_found:
        lines.append("- The source profiles do not provide enough structured stamina, range, intelligence, equipment, or weakness data to use these factors reliably.")
    lines.append("")

    lines.append("**How the underdog can still win:**")
    for route in loser_comeback(a, b, cmp, mode):
        lines.append(f"- {route}")
    lines.append("")

    ka, ta, pa = data_completeness(a, mode)
    kb, tb, pb = data_completeness(b, mode)
    lines += ["**Data quality and uncertainty:**", f"- **{a.title}:** {ka}/{ta} major profile fields available ({pa}% coverage). {source_evidence_summary(a)}", f"- **{b.title}:** {kb}/{tb} major profile fields available ({pb}% coverage). {source_evidence_summary(b)}"]
    unknown_axes = [x["name"] for x in cmp.get("axes", []) if clean_text(str(x.get("a", ""))).lower() == "unknown" or clean_text(str(x.get("b", ""))).lower() == "unknown"]
    if unknown_axes:
        lines.append(f"- Missing or non-comparable data affects: {', '.join(unknown_axes)}.")
    lines.append("- Community wiki tier labels are treated as sourced scaling claims, not objective measurements; conflicting canon interpretations can change a close result.")

    if mode_has(mode, "no_hax"):
        lines += ["", "**Rule note:** Hax, reality/concept manipulation, instant-death effects, and similar special win conditions are excluded."]
    elif aa or bb:
        lines += ["", "**Recognized ability highlights:**"]
        named_a, named_b = named_ability_terms(a), named_ability_terms(b)
        if aa:
            prefix = (", ".join(named_a) + " — ") if named_a else ""
            lines.append(f"- **{a.title}:** {prefix}{', '.join(aa[:12])}")
        if bb:
            prefix = (", ".join(named_b) + " — ") if named_b else ""
            lines.append(f"- **{b.title}:** {prefix}{', '.join(bb[:12])}")

    if cmp.get("theories"):
        lines += ["", "**Your hypothetical assumptions:**"]
        for item in cmp["theories"]:
            target = a.title if item["target"] == "a" else b.title if item["target"] == "b" else "Both characters"
            applied = "ignored by this mode" if item["weight"] == 0 else item["strength_label"].lower()
            lines.append(f"- **{target}:** {item['claim']} — {item['effect_label']} ({applied}).")
        lines += ["", "Theories are isolated from canon data, so the canon-only verdict remains auditable."]
    else:
        lines += ["", "**Canon note:** Normal characters are not treated as non-canon composites unless you explicitly name that continuity or form."]
    lines += ["", "**Accuracy note:** Versus can be wrong or wiki data can conflict. Check the linked source pages before treating a result as definitive."]
    return "\n".join(lines)

OUTPUT_DETAILS = {"full", "detailed", "standard", "paragraph", "sentence", "verdict", "verdict_stats", "stats", "abilities", "reasons", "win_conditions", "sources", "theories"}

def normalize_output_detail(value):
    value = clean_text(value).lower().replace(" ", "_")
    aliases = {"one_sentence": "sentence", "verdict_only": "verdict", "verdict_and_stats": "verdict_stats", "stats_only": "stats", "abilities_only": "abilities", "reasons_only": "reasons", "win_conditions_only": "win_conditions", "wins": "win_conditions", "sources_only": "sources", "theory": "theories", "theory_only": "theories"}
    value = aliases.get(value, value)
    return value if value in OUTPUT_DETAILS else "full"

def verdict_text(a, b, cmp, theory=False):
    winner = cmp.get("winner") if theory else cmp.get("canon_winner", cmp.get("winner"))
    if winner == "Inconclusive":
        return "Inconclusive"
    return f"{winner} wins"

def theory_assumption_lines(a, b, cmp):
    lines = []
    for item in cmp.get("theories", []):
        target = a.title if item.get("target") == "a" else b.title if item.get("target") == "b" else "Both characters"
        applied = "ignored by the active rules" if item.get("weight") == 0 else item.get("strength_label", "Assume true").lower()
        lines.append(f"- **{target}:** {item.get('claim', '')} — {item.get('effect_label', 'Other')} ({applied}).")
    return lines

def one_sentence_reason(a, b, cmp, mode):
    winner = cmp.get("winner") or cmp.get("canon_winner")
    loser = b.title if winner == a.title else a.title
    label = score_gap_label(cmp)
    tier = tier_gap_text(a, b, mode)
    speed = speed_gap_text(a, b, mode)
    if "enormous recognized tier gap" in tier or "major recognized tier advantage" in tier:
        return f"{winner} has a {label.lower()} because the sourced profiles give them a much higher overall scaling level, and {loser} has no demonstrated counter in the currently indexed data that reliably closes that gap."
    if "very large recognized speed-class advantage" in speed or "meaningful speed advantage" in speed:
        return f"{winner} has a {label.lower()} because the sourced profiles favor them in overall matchup strength and initiative, giving {loser} too little room to establish a reliable win condition."
    reasons = strongest_reasons(a, b, cmp, mode)
    base = reasons[0] if reasons else "the combined sourced matchup categories favor them"
    return f"{winner} has a {label.lower()} because {base[:1].lower()+base[1:] if base else 'the combined sourced matchup categories favor them'}."

def compact_local_answer(a, b, cmp, mode, detail, show_canon_verdict=True):
    detail = normalize_output_detail(detail)
    if detail == "full":
        return None
    info = mode_info_for(mode)
    canon_winner = cmp.get("canon_winner", cmp.get("winner", "Inconclusive"))
    final_winner = cmp.get("winner", canon_winner)
    theories = cmp.get("theories") or []
    canon_cmp = dict(cmp); canon_cmp["winner"] = canon_winner
    final_cmp = dict(cmp); final_cmp["winner"] = final_winner
    reasons = strongest_reasons(a, b, final_cmp if theories else canon_cmp, mode)
    reason = reasons[0] if reasons else "The combined scored categories favor this result."
    if detail == "theories":
        if not theories:
            return "**No active theories for this chat.** Add theories in **Settings → Theories & hypotheticals**."
        lines = [f"**Theory-based verdict: {verdict_text(a, b, cmp, True)}.**"]
        if cmp.get("theory_override"):
            lines += ["", "The assumed outcome/world-obedience theory is treated as overriding ordinary matchup statistics under the current rules."]
        lines += ["", "**Applied theories:**"] + theory_assumption_lines(a, b, cmp)
        return "\n".join(lines)
    if detail == "verdict":
        if theories:
            return f"**With your theories: {verdict_text(a, b, cmp, True)}.**"
        return f"**Verdict: {verdict_text(a, b, cmp, False)}.**"
    if detail == "verdict_stats":
        chosen = final_cmp if theories else canon_cmp
        lines = [f"**Verdict: {verdict_text(a, b, chosen, True if theories else False)}.**", "", "**Core stats:**"]
        for label, key in (("Tier", "tier"), ("Attack potency", "attack_potency"), ("Durability", "durability"), ("Speed", "speed")):
            lines.append(f"- **{label}:** {a.title}: {stat_summary(stat_value(a, key, mode), 135)} | {b.title}: {stat_summary(stat_value(b, key, mode), 135)}")
        return "\n".join(lines)
    if detail == "stats":
        lines = ["**Stats only**", ""]
        for label, key in (("Tier", "tier"), ("Attack potency", "attack_potency"), ("Durability", "durability"), ("Speed", "speed"), ("Stamina", "stamina"), ("Range", "range"), ("Intelligence", "intelligence"), ("Equipment", "standard_equipment"), ("Weaknesses", "weaknesses")):
            lines.append(f"- **{label}:** {a.title}: {stat_summary(stat_value(a, key, mode), 150)} | {b.title}: {stat_summary(stat_value(b, key, mode), 150)}")
        return "\n".join(lines)
    if detail == "abilities":
        aa, bb = ability_terms(a), ability_terms(b)
        lines = ["**Abilities only**", "", f"- **{a.title}:** {', '.join(aa[:20]) if aa else stat_summary(stat_value(a, 'powers_and_abilities', mode), 500)}", f"- **{b.title}:** {', '.join(bb[:20]) if bb else stat_summary(stat_value(b, 'powers_and_abilities', mode), 500)}"]
        return "\n".join(lines)
    if detail == "reasons":
        chosen = final_cmp if theories else canon_cmp
        why = strongest_reasons(a, b, chosen, mode)
        lines = [f"**Reasons for {verdict_text(a, b, chosen, True if theories else False)}:**", ""]
        lines.extend(f"- {x}" for x in (why[:8] or ["The combined scored matchup categories favor this result."]))
        return "\n".join(lines)
    if detail == "win_conditions":
        lines = ["**Win conditions only**", ""]
        for text in win_conditions(a, b, final_cmp if theories else canon_cmp, "a", mode)[:5]: lines.append(f"- **{a.title}:** {text}")
        for text in win_conditions(b, a, final_cmp if theories else canon_cmp, "b", mode)[:5]: lines.append(f"- **{b.title}:** {text}")
        return "\n".join(lines)
    if detail == "sources":
        lines = ["**Sources only**", ""]
        for char in (a, b):
            names = [x.get("name", "Wiki") for x in (char.sources or [])]
            lines.append(f"- **{char.title}:** {', '.join(dict.fromkeys(names)) if names else 'No source cards available.'}")
        lines += ["", "Open the source cards below to check the underlying wiki pages."]
        return "\n".join(lines)
    if detail == "sentence":
        chosen = final_cmp if theories else canon_cmp
        sentence = one_sentence_reason(a, b, chosen, mode)
        prefix = "With your theories, " if theories else ""
        return f"**{prefix}{sentence}**"
    if detail == "paragraph":
        first = f"**{info['label']} — {verdict_text(a, b, cmp, True if theories else False)}.** {reason}"
        extra = []
        tg = tier_gap_text(a, b, mode); sg = speed_gap_text(a, b, mode)
        if tg: extra.append(tg)
        if sg: extra.append(sg)
        second = " ".join(extra[:2])
        if theories:
            second += (" " if second else "") + f"This result includes {len(theories)} user-supplied hypothetical assumption(s); the canon-only result is {verdict_text(a, b, cmp, False).lower()}."
        return first + ("\n\n" + second if second else "")
    lines = [f"**{info['label']}**", ""]
    if show_canon_verdict or not theories:
        lines += [f"**Canon verdict: {verdict_text(a, b, cmp, False)}.**" if theories else f"**Verdict: {verdict_text(a, b, cmp, False)}.**", ""]
    if theories:
        lines += [f"**With your theories: {verdict_text(a, b, cmp, True)}.**", ""]
    lines += ["**Why:**"]
    for item in reasons[:4 if detail == "detailed" else 3]:
        lines.append(f"- {item}")
    lines += ["", "**Key stats:**", f"- **Tier:** {a.title}: {stat_summary(stat_value(a, 'tier', mode), 110)} | {b.title}: {stat_summary(stat_value(b, 'tier', mode), 110)}", f"- **Speed:** {a.title}: {stat_summary(stat_value(a, 'speed', mode), 110)} | {b.title}: {stat_summary(stat_value(b, 'speed', mode), 110)}"]
    if detail == "detailed":
        lines += [f"- **Attack potency:** {a.title}: {stat_summary(stat_value(a, 'attack_potency', mode), 110)} | {b.title}: {stat_summary(stat_value(b, 'attack_potency', mode), 110)}", f"- **Durability:** {a.title}: {stat_summary(stat_value(a, 'durability', mode), 110)} | {b.title}: {stat_summary(stat_value(b, 'durability', mode), 110)}", "", "**Win conditions:**"]
        for text in win_conditions(a, b, cmp, "a", mode)[:2]: lines.append(f"- **{a.title}:** {text}")
        for text in win_conditions(b, a, cmp, "b", mode)[:2]: lines.append(f"- **{b.title}:** {text}")
    if theories:
        lines += ["", "**Applied theories:**"] + theory_assumption_lines(a, b, cmp)
    return "\n".join(lines)

def format_local_answer(a, b, cmp, question, mode, show_canon_verdict, detail):
    compact = compact_local_answer(a, b, cmp, mode, detail, show_canon_verdict)
    return compact if compact is not None else local_answer(a, b, cmp, question, mode, show_canon_verdict)

def theories_for_multi_pair(theories, i, j, a=None, b=None):
    mapped = []
    for item in sanitize_theories(theories):
        target = item.get("target", "a")
        if target == "name":
            if a is not None and b is not None:
                sides = theory_target_sides(item, a, b)
                if sides == {"a", "b"}:
                    copy = dict(item); copy["target"] = "both"; mapped.append(copy)
                elif "a" in sides:
                    copy = dict(item); copy["target"] = "a"; mapped.append(copy)
                elif "b" in sides:
                    copy = dict(item); copy["target"] = "b"; mapped.append(copy)
            continue
        if target == "both":
            copy = dict(item); copy["target"] = "both"; mapped.append(copy); continue
        global_index = 0 if target == "a" else 1
        if global_index == i:
            copy = dict(item); copy["target"] = "a"; mapped.append(copy)
        elif global_index == j:
            copy = dict(item); copy["target"] = "b"; mapped.append(copy)
    return mapped


@app.get("/")
def index():
    return send_from_directory(PUBLIC_DIR, "index.html")

@app.get("/verus.ico")
def favicon():
    return send_from_directory(PUBLIC_DIR, "verus.ico", mimetype="image/vnd.microsoft.icon")

@app.get("/api/health")
def health():
    return jsonify({"ok": True, "mode": "all_fully_adapted", "sources": len(WIKI_SOURCES) + 1 + len(UNIVERSAL_DISCOVERY), "engine": "identity-disambiguation-v18"})

@app.get("/api/modes")
def modes():
    return jsonify({"modes": [{"id": k, **v} for k, v in COMPARISON_MODES.items()]})

@app.get("/api/sources")
def sources():
    return jsonify({"sources": [{"name":s[0],"host":s[1],"kind":s[4]} for s in WIKI_SOURCES] + [{"name":ACDB_SOURCE[0],"host":ACDB_SOURCE[1],"kind":ACDB_SOURCE[4]}] + [{"name":"AniList","host":"graphql.anilist.co","kind":"identity"},{"name":"MyAnimeList via Jikan","host":"api.jikan.moe","kind":"identity"},{"name":"Wikidata","host":"www.wikidata.org","kind":"identity"},{"name":"PokéAPI","host":"pokeapi.co","kind":"identity"},{"name":"SWAPI","host":"swapi.dev","kind":"identity"},{"name":"Rick and Morty API","host":"rickandmortyapi.com","kind":"identity"}]})


def validate_custom_source_url(value):
    """Validate syntax only; never fetch or resolve user-controlled hosts here."""
    if not isinstance(value, str) or not 1 <= len(value) <= 2048:
        raise ValueError("Enter a valid HTTPS URL.")
    if any(ord(ch) <= 32 or ord(ch) >= 127 for ch in value) or "\\" in value:
        raise ValueError("URL contains unsupported characters.")
    try:
        parsed = urlparse(value)
        host = parsed.hostname or ""
        port = parsed.port
    except ValueError:
        raise ValueError("Invalid URL.") from None
    if parsed.scheme != "https" or parsed.username is not None or parsed.password is not None or port not in (None, 443):
        raise ValueError("Only HTTPS URLs without credentials or custom ports are supported.")
    host = host.lower().rstrip(".")
    # Reject all IP literals, numeric aliases, single-label and reserved names.
    labels = host.split(".")
    if len(host) > 253 or len(labels) < 2 or not re.fullmatch(r"[a-z]{2,63}", labels[-1]):
        raise ValueError("Use a public DNS hostname.")
    if any(not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label) for label in labels):
        raise ValueError("Invalid hostname.")
    if labels[-1] in {"local", "localhost", "internal", "lan", "home", "test", "invalid", "example", "onion", "arpa"} or "localhost" in labels:
        raise ValueError("Private or reserved hostnames are not supported.")
    return parsed._replace(netloc=host, fragment="").geturl()


class PinnedSourceConnection(http.client.HTTPSConnection):
    """Connect to the checked IP while verifying TLS for the original hostname."""
    def __init__(self, host, address):
        super().__init__(host, port=443, timeout=5, context=ssl.create_default_context())
        self.address = address

    def connect(self):
        raw = socket.create_connection((self.address, 443), timeout=self.timeout)
        try:
            self.sock = self._context.wrap_socket(raw, server_hostname=self.host)
        except BaseException:
            raw.close()
            raise


def fetch_custom_source(url):
    """Fetch bounded public HTTPS text, without proxies, cookies or credentials.

    Intended for internal research integration; not exposed as a public proxy.
    """
    deadline = time.monotonic() + 15
    for hop in range(4):
        url = validate_custom_source_url(url)
        parsed = urlparse(url)
        host = parsed.hostname
        records = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
        addresses = sorted({record[4][0] for record in records})
        if not addresses:
            raise ValueError("Source hostname has no addresses.")
        for address in addresses:
            ip = ipaddress.ip_address(address)
            if not ip.is_global or ip.is_multicast or ip.is_reserved or ip.is_loopback or ip.is_link_local or ip.is_unspecified or getattr(ip, "ipv4_mapped", None) is not None or getattr(ip, "sixtofour", None) is not None or getattr(ip, "teredo", None) is not None or (ip.version == 6 and ip not in ipaddress.ip_network("2000::/3")):
                raise ValueError("Source resolves to a prohibited network address.")
        if time.monotonic() >= deadline:
            raise TimeoutError("Source request timed out.")
        connection = PinnedSourceConnection(host, addresses[0])
        connection.timeout = min(5, max(0.1, deadline - time.monotonic()))
        try:
            target = parsed.path or "/"
            if parsed.params:
                target += ";" + parsed.params
            if parsed.query:
                target += "?" + parsed.query
            connection.request("GET", target, headers={"Host": host, "User-Agent": USER_AGENT, "Accept": "text/html,text/plain,application/json", "Accept-Encoding": "identity", "Connection": "close"})
            response = connection.getresponse()
            if response.status in (301, 302, 303, 307, 308):
                location = response.getheader("Location")
                if not location or hop == 3:
                    raise ValueError("Invalid or excessive source redirects.")
                url = urljoin(url, location)
                continue
            if response.status != 200:
                raise ValueError("Source returned an unsuccessful HTTP status.")
            content_type = response.getheader("Content-Type", "").split(";")[0].strip().lower()
            if content_type not in {"text/html", "text/plain", "application/json", "application/xhtml+xml"}:
                raise ValueError("Unsupported source content type.")
            if response.getheader("Content-Encoding", "identity").lower() != "identity":
                raise ValueError("Compressed source responses are not supported.")
            limit = 1024 * 1024
            length = response.getheader("Content-Length")
            if length is not None and (not length.isdecimal() or int(length) > limit):
                raise ValueError("Source response exceeds size limit.")
            chunks = []
            size = 0
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError("Source request timed out.")
                if connection.sock is not None:
                    connection.sock.settimeout(min(5, remaining))
                chunk = response.read1(min(65536, limit + 1 - size))
                if not chunk:
                    break
                size += len(chunk)
                if size > limit:
                    raise ValueError("Source response exceeds size limit.")
                chunks.append(chunk)
            return {"url": url, "content_type": content_type, "text": b"".join(chunks).decode("utf-8", errors="replace")}
        finally:
            connection.close()
    raise ValueError("Too many source redirects.")


def parse_custom_evidence(character_title, source, document):
    """Parse supplied text only. Claims remain unverified and separate from canon."""
    if not isinstance(character_title, str) or not norm(character_title):
        raise ValueError("A resolved character title is required.")
    if not isinstance(source, dict) or not isinstance(document, dict):
        raise ValueError("Invalid evidence input.")
    url = validate_custom_source_url(source.get("url"))
    name = source.get("name")
    if not isinstance(name, str) or not 1 <= len(name.strip()) <= 80:
        raise ValueError("Invalid source name.")
    text = document.get("text")
    if not isinstance(text, str) or len(text.encode("utf-8")) > 1024 * 1024:
        raise ValueError("Invalid or oversized evidence text.")
    kind = document.get("content_type")
    candidates = {}
    if kind in {"text/html", "application/xhtml+xml"}:
        soup = BeautifulSoup(text, "html.parser")
        for tag in soup.select("script,style,nav,footer,header,aside,iframe,template"):
            tag.decompose()
        headings = soup.find_all("h1")
        if len(headings) != 1:
            raise ValueError("Evidence must have one explicit character heading.")
        title = clean_text(headings[0].get_text(" ", strip=True))
        candidates = extract_stats(soup)
    elif kind == "text/plain":
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        if not lines or not lines[0].lower().startswith("character:"):
            raise ValueError("Plain text evidence must start with Character: NAME.")
        title = clean_text(lines[0].split(":", 1)[1])
        for line in lines[1:]:
            label, sep, value = line.partition(":")
            key = STAT_LABELS.get(clean_text(label).lower())
            if sep and key and key not in candidates:
                candidates[key] = clean_text(value)
    elif kind == "application/json":
        try:
            data = json.loads(text)
        except (ValueError, RecursionError):
            raise ValueError("Invalid evidence JSON.") from None
        if not isinstance(data, dict) or not isinstance(data.get("character"), str) or not isinstance(data.get("stats"), dict):
            raise ValueError("JSON evidence requires character and stats fields.")
        title = clean_text(data["character"])
        for label, value in data["stats"].items():
            key = STAT_LABELS.get(clean_text(label).lower().replace("_", " "))
            if key and isinstance(value, str) and key not in candidates:
                candidates[key] = clean_text(value)
    else:
        raise ValueError("Unsupported evidence format.")
    # Require an exact normalized resolved identity, not a fuzzy name match.
    if norm(title) != norm(character_title) or not identity_title_ok(character_title, title):
        raise ValueError("Evidence character identity does not match.")
    claims = {}
    for key, value in candidates.items():
        if isinstance(value, str) and 0 < len(value) <= 7000 and usable_stat(key, value):
            claims[key] = {"value": value, "source_url": url, "source_name": name.strip(), "verified": False}
    return {"character": title, "source": {"name": name.strip(), "url": url, "kind": "custom", "verified": False}, "claims": claims, "applied_to_comparison": False}


@app.post("/api/sources/validate")
def api_validate_custom_sources():
    # Stateless: the browser owns the source list; no shared server-side storage.
    if request.content_length is None or request.content_length > 131072:
        return jsonify({"error": "Source list is too large or missing."}), 413
    body = request.get_json(silent=True)
    items = body.get("sources") if isinstance(body, dict) else None
    if not isinstance(items, list) or len(items) > 50:
        return jsonify({"error": "Provide a list of up to 50 sources."}), 400
    validated = []
    seen = set()
    for index, item in enumerate(items):
        try:
            if not isinstance(item, dict):
                raise ValueError("Invalid source.")
            name = item.get("name")
            enabled = item.get("enabled", True)
            if not isinstance(name, str) or not 1 <= len(name.strip()) <= 80 or any(ord(ch) < 32 for ch in name):
                raise ValueError("Enter a source name of 1 to 80 characters.")
            if not isinstance(enabled, bool):
                raise ValueError("Enabled must be a boolean.")
            url = validate_custom_source_url(item.get("url"))
            if url in seen:
                raise ValueError("Duplicate source URL.")
            seen.add(url)
            validated.append({"name": name.strip(), "url": url, "enabled": enabled})
        except ValueError as exc:
            return jsonify({"error": str(exc), "index": index}), 400
    return jsonify({"sources": validated, "validation": "syntax_only", "research_enabled": True})


@app.post("/api/disambiguate")
def api_disambiguate():
    body = request.get_json(force=True) or {}
    q = clean_text(body.get("query", ""))
    if not q:
        return jsonify({"query": q, "ambiguous": False, "candidates": []})
    candidates = ambiguous_candidates(q)
    return jsonify({"query": q, "ambiguous": len(candidates) > 1, "candidates": candidates})

@app.post("/api/character")
def api_character():
    body = request.get_json(force=True) or {}
    q = clean_text(body.get("query", ""))
    ids, conflicts = validate_mode_combo(body.get("modes", body.get("mode", "all_fully_adapted")))
    if conflicts: return jsonify({"error": " ".join(conflicts)}), 400
    if not q: return jsonify({"error":"Enter a character name."}), 400
    try:
        result = asdict(research_character(q, research_mode_for(ids), sanitize_custom_sources(body.get("custom_sources"))))
        result["active_modes"] = ids
        return jsonify(result)
    except Exception as e: return jsonify({"error":str(e)}), 500

@app.post("/api/compare")
def api_compare():
    body = request.get_json(force=True) or {}
    a_name, b_name = clean_text(body.get("a", "")), clean_text(body.get("b", ""))
    question = clean_text(body.get("question", "Who wins and why?"))
    ids, conflicts = validate_mode_combo(body.get("modes", body.get("mode", "all_fully_adapted")))
    if conflicts: return jsonify({"error": " ".join(conflicts)}), 400
    mode = "+".join(ids)
    research_mode = research_mode_for(ids)
    if not a_name or not b_name: return jsonify({"error":"Provide two character names."}), 400
    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            fa, fb = pool.submit(research_character, a_name, research_mode, sanitize_custom_sources(body.get("custom_sources"))), pool.submit(research_character, b_name, research_mode, sanitize_custom_sources(body.get("custom_sources")))
            a, b = fa.result(), fb.result()
        theories = sanitize_theories(body.get("theories") or [])
        cmp = apply_theories(compare_chars(a, b, mode), a, b, theories, mode)
        show_canon_verdict = body.get("show_canon_verdict", True) is not False
        detail = normalize_output_detail(body.get("output_detail", "full"))
        info = mode_info_for(ids)
        answer = format_local_answer(a, b, cmp, question, mode, show_canon_verdict, detail)
        return jsonify({"a":asdict(a),"b":asdict(b),"comparison":cmp,"answer":answer,"mode":mode,"modes":ids,"mode_label":info["label"],"output_detail":detail,"theory_count":len(cmp.get("theories") or [])})
    except Exception as e:
        return jsonify({"error":str(e)}), 500

@app.post("/api/multi")
def api_multi():
    body = request.get_json(force=True) or {}
    names = [clean_text(x) for x in (body.get("characters") or []) if clean_text(x)]
    ids, conflicts = validate_mode_combo(body.get("modes", body.get("mode", "all_fully_adapted")))
    if conflicts: return jsonify({"error": " ".join(conflicts)}), 400
    mode = "+".join(ids)
    research_mode = research_mode_for(ids)
    if len(names) < 3:
        return jsonify({"error": "Provide at least three characters for a free-for-all."}), 400
    names = names[:8]
    try:
        chars = {}
        with ThreadPoolExecutor(max_workers=min(MAX_WORKERS, len(names))) as pool:
            futs = {pool.submit(research_character, n, research_mode, sanitize_custom_sources(body.get("custom_sources"))): n for n in names}
            for fut in as_completed(futs): chars[futs[fut]] = fut.result()
        ordered = [chars[n] for n in names]
        scores = {c.title: 0.0 for c in ordered}; wins = {c.title: 0 for c in ordered}; losses = {c.title: 0 for c in ordered}; draws = {c.title: 0 for c in ordered}
        pairings = []; theories = sanitize_theories(body.get("theories") or [])
        for i in range(len(ordered)):
            for j in range(i + 1, len(ordered)):
                a, b = ordered[i], ordered[j]
                pair_theories = theories_for_multi_pair(theories, i, j, a, b)
                cmp = apply_theories(compare_chars(a, b, mode), a, b, pair_theories, mode)
                winner = cmp.get("winner", "Inconclusive")
                if winner == a.title: wins[a.title] += 1; losses[b.title] += 1; scores[a.title] += 3
                elif winner == b.title: wins[b.title] += 1; losses[a.title] += 1; scores[b.title] += 3
                else: draws[a.title] += 1; draws[b.title] += 1; scores[a.title] += 1; scores[b.title] += 1
                pairings.append({"a": a.title, "b": b.title, "winner": winner, "comparison": cmp})
        ranking = sorted(ordered, key=lambda c: (scores[c.title], wins[c.title], -losses[c.title]), reverse=True)
        top = ranking[0]
        tied = len(ranking) > 1 and scores[ranking[0].title] == scores[ranking[1].title] and wins[ranking[0].title] == wins[ranking[1].title]
        info = mode_info_for(ids); mode_label = info["label"]
        lines = [f"**{mode_label}**", "", info["description"], ""]
        if tied:
            leaders = [c.title for c in ranking if scores[c.title] == scores[top.title] and wins[c.title] == wins[top.title]]
            lines.append(f"**Free-for-all verdict: inconclusive between {', '.join(leaders)}.**")
        else:
            lines.append(f"**Free-for-all verdict: {top.title} wins.**")
            top_pairings = [x for x in pairings if x["a"] == top.title or x["b"] == top.title]
            top_wins = [x for x in top_pairings if x["winner"] == top.title]
            if top_wins:
                lines += ["", "**Why the leader ranks first:**"]
                seen = []; lookup = {c.title: c for c in ordered}
                for item in top_wins:
                    other_name = item["b"] if item["a"] == top.title else item["a"]; other = lookup[other_name]
                    reasons = strongest_reasons(top, other, item["comparison"], mode) if item["a"] == top.title else strongest_reasons(other, top, item["comparison"], mode)
                    for reason in reasons[:2]:
                        if reason not in seen: seen.append(reason); lines.append(f"- {reason}")
                    if len(seen) >= 4: break
        lines += ["", "**Overall ranking:**"]
        for idx, c in enumerate(ranking, 1):
            record = f"{wins[c.title]}W-{losses[c.title]}L-{draws[c.title]}D"; known, total, coverage = data_completeness(c, mode)
            lines.append(f"- **#{idx} {c.title}:** {record}, {scores[c.title]:.0f} points, {coverage}% profile-field coverage.")
        lines += ["", "**Head-to-head breakdown:**"]; lookup = {c.title: c for c in ordered}
        for item in pairings:
            left, right = lookup[item["a"]], lookup[item["b"]]
            if item["winner"] == "Inconclusive": lines.append(f"- **{item['a']} vs {item['b']}:** Inconclusive — the scored categories are too close or incomplete.")
            else:
                reasons = strongest_reasons(left, right, item["comparison"], mode); short_reason = reasons[0] if reasons else "The combined scored categories favor the winner."
                lines.append(f"- **{item['a']} vs {item['b']}: {item['winner']} wins.** {short_reason}")
        lines += ["", "**Key scaling snapshot:**"]
        for c in ranking: lines.append(f"- **{c.title}:** Tier {stat_summary(stat_value(c, 'tier', mode), 90)}; AP {stat_summary(stat_value(c, 'attack_potency', mode), 90)}; Speed {stat_summary(stat_value(c, 'speed', mode), 90)}; Durability {stat_summary(stat_value(c, 'durability', mode), 90)}.")
        lines += ["", "**Versions used:**"]
        for c in ordered:
            canon = c.canon or {}; lines.append(f"- **{c.title}:** {canon.get('version', 'Canon version')} — {canon.get('source', 'canon source material')}.")
        lines += ["", "**Active rules:**", f"- {mode_label}.", "", "**Canon note:** Normal characters are not treated as non-canon composites unless that version is explicitly named."]
        detail = normalize_output_detail(body.get("output_detail", "full"))
        answer = "\n".join(lines)
        verdict = "Inconclusive" if tied else f"{top.title} wins"
        if detail == "verdict":
            answer = f"**Free-for-all verdict: {verdict}.**"
        elif detail == "sentence":
            answer = f"**Free-for-all verdict: {verdict}.** {top.title} finishes with {wins[top.title]} win(s), {losses[top.title]} loss(es), and {draws[top.title]} draw(s) across the head-to-head comparisons."
        elif detail == "paragraph":
            top_reason = ""
            for item in pairings:
                if item["winner"] == top.title:
                    left, right = lookup[item["a"]], lookup[item["b"]]
                    rr = strongest_reasons(left, right, item["comparison"], mode)
                    if rr: top_reason = rr[0]; break
            answer = f"**{mode_label} — Free-for-all verdict: {verdict}.** {top.title} ranks first with {wins[top.title]} win(s), {losses[top.title]} loss(es), and {draws[top.title]} draw(s). {top_reason or 'The combined head-to-head scoring places them first.'}"
        elif detail == "verdict_stats":
            out = [f"**Free-for-all verdict: {verdict}.**", "", "**Core stats:**"]
            for c in ranking:
                out.append(f"- **{c.title}:** Tier {stat_summary(stat_value(c, 'tier', mode), 90)}; AP {stat_summary(stat_value(c, 'attack_potency', mode), 90)}; Durability {stat_summary(stat_value(c, 'durability', mode), 90)}; Speed {stat_summary(stat_value(c, 'speed', mode), 90)}")
            answer = "\n".join(out)
        elif detail == "stats":
            out = ["**Stats only**", ""]
            for c in ordered:
                out.append(f"- **{c.title}:** Tier {stat_summary(stat_value(c, 'tier', mode), 90)}; AP {stat_summary(stat_value(c, 'attack_potency', mode), 90)}; Durability {stat_summary(stat_value(c, 'durability', mode), 90)}; Speed {stat_summary(stat_value(c, 'speed', mode), 90)}; Stamina {stat_summary(stat_value(c, 'stamina', mode), 80)}; Range {stat_summary(stat_value(c, 'range', mode), 80)}")
            answer = "\n".join(out)
        elif detail == "abilities":
            out = ["**Abilities only**", ""]
            for c in ordered:
                aa = ability_terms(c)
                out.append(f"- **{c.title}:** {', '.join(aa[:20]) if aa else stat_summary(stat_value(c, 'powers_and_abilities', mode), 420)}")
            answer = "\n".join(out)
        elif detail == "reasons":
            out = [f"**Why {verdict}:**", ""]
            for item in pairings:
                left, right = lookup[item["a"]], lookup[item["b"]]
                rr = strongest_reasons(left, right, item["comparison"], mode)
                out.append(f"- **{item['a']} vs {item['b']}:** {(rr[0] if rr else 'The combined scored categories determine this head-to-head result.')}")
            answer = "\n".join(out)
        elif detail == "win_conditions":
            out = ["**Win conditions only**", ""]
            for item in pairings:
                left, right = lookup[item["a"]], lookup[item["b"]]
                cmpx = item["comparison"]
                for x in win_conditions(left, right, cmpx, "a", mode)[:1]: out.append(f"- **{left.title} vs {right.title}:** {x}")
                for x in win_conditions(right, left, cmpx, "b", mode)[:1]: out.append(f"- **{right.title} vs {left.title}:** {x}")
            answer = "\n".join(out)
        elif detail == "sources":
            out = ["**Sources only**", ""]
            for c in ordered:
                sn = [x.get("name", "Wiki") for x in (c.sources or [])]
                out.append(f"- **{c.title}:** {', '.join(dict.fromkeys(sn)) if sn else 'No source cards available.'}")
            out += ["", "Open the source cards below to check the underlying wiki pages."]
            answer = "\n".join(out)
        elif detail == "theories":
            if not theories:
                answer = "**No active theories for this chat.** Add theories in **Settings → Theories & hypotheticals**."
            else:
                theory_lines = []
                for item in theories:
                    target = names[0] if item.get("target") == "a" else names[1] if item.get("target") == "b" and len(names) > 1 else "All participants"
                    labels = " + ".join(THEORY_EFFECT_LABELS.get(x, x) for x in item.get("effects", [item.get("effect", "other")]))
                    theory_lines.append(f"- **{target}:** {item.get('claim', '')} — {labels} ({THEORY_STRENGTHS[item.get('strength', 'assume_true')][0].lower()}).")
                answer = "\n".join([f"**Theory-based free-for-all verdict: {verdict}.**", "", "**Applied theories:**", *theory_lines])
        elif detail in {"standard", "detailed"}:
            short = [f"**{mode_label}**", "", f"**Free-for-all verdict: {verdict}.**", "", "**Ranking:**"]
            limit = len(ranking) if detail == "detailed" else min(5, len(ranking))
            for idx, c in enumerate(ranking[:limit], 1): short.append(f"- **#{idx} {c.title}:** {wins[c.title]}W-{losses[c.title]}L-{draws[c.title]}D")
            short += ["", "**Key head-to-head results:**"]
            for item in pairings[:8 if detail == "detailed" else 4]: short.append(f"- **{item['a']} vs {item['b']}:** {item['winner']}")
            if theories:
                short += ["", f"**Theories active:** {len(theories)} saved assumption(s) were applied where their target character participated."]
            answer = "\n".join(short)
        return jsonify({"characters": [asdict(c) for c in ordered], "ranking": [c.title for c in ranking], "pairings": pairings, "answer": answer, "mode": mode, "modes": ids, "mode_label": mode_label, "output_detail": detail, "theory_count": len(theories)})
    except Exception as e: return jsonify({"error": str(e)}), 500

@app.post("/api/gauntlet")
def api_gauntlet():
    body = request.get_json(force=True) or {}
    base_name = clean_text(body.get("base", "")); opponents = [clean_text(x) for x in (body.get("opponents") or []) if clean_text(x)]
    ids, conflicts = validate_mode_combo(body.get("modes", body.get("mode", "all_fully_adapted")))
    if conflicts: return jsonify({"error": " ".join(conflicts)}), 400
    mode = "+".join(ids); research_mode = research_mode_for(ids)
    if not base_name or not opponents: return jsonify({"error": "Provide a base character and at least one opponent."}), 400
    opponents = opponents[:10]
    try:
        names = [base_name] + opponents; chars = {}
        with ThreadPoolExecutor(max_workers=min(MAX_WORKERS, len(names))) as pool:
            futs = {pool.submit(research_character, n, research_mode, sanitize_custom_sources(body.get("custom_sources"))): n for n in names}
            for fut in as_completed(futs): chars[futs[fut]] = fut.result()
        base = chars[base_name]; theories = sanitize_theories(body.get("theories") or []); results = []
        for name in opponents:
            other = chars[name]; cmp = apply_theories(compare_chars(base, other, mode), base, other, theories, mode)
            verdict = "Inconclusive" if cmp["winner"] == "Inconclusive" else f"{cmp['winner']} wins"
            results.append({"opponent": asdict(other), "comparison": cmp, "verdict": verdict})
        info = mode_info_for(ids); intro = info["description"]
        lines = [f"**{info['label']}**", "", intro, "", f"**Gauntlet: {base.title} vs {len(results)} opponent(s)**", ""]
        base_wins = sum(1 for x in results if x["comparison"]["winner"] == base.title); base_losses = sum(1 for x in results if x["comparison"]["winner"] not in {base.title, "Inconclusive"}); draws = len(results)-base_wins-base_losses
        lines.append(f"**Overall record: {base_wins} win(s), {base_losses} loss(es), {draws} inconclusive.**")
        lines += ["", "**Match-by-match analysis:**"]
        for item in results:
            other = Character(**item["opponent"]); cmp = item["comparison"]
            if cmp["winner"] == "Inconclusive": lines.append(f"- **{base.title} vs {other.title}: Inconclusive.** The available scored categories do not create a reliable enough separation.")
            else:
                reasons = strongest_reasons(base, other, cmp, mode); reason = reasons[0] if reasons else "The combined scored categories favor the winner."
                lines.append(f"- **{base.title} vs {other.title}: {cmp['winner']} wins.** {reason}")
        lines += ["", "**Base character profile:**", f"- Tier: {stat_summary(stat_value(base, 'tier', mode), 120)}", f"- Attack potency: {stat_summary(stat_value(base, 'attack_potency', mode), 120)}", f"- Speed: {stat_summary(stat_value(base, 'speed', mode), 120)}", f"- Durability: {stat_summary(stat_value(base, 'durability', mode), 120)}"]
        abilities = ability_terms(base)
        if abilities and not mode_has(mode, "no_hax"): lines.append(f"- Recognized abilities: {', '.join(abilities[:10])}.")
        lines += ["", "**Active rules:**", f"- {info['label']}.", "", "**Canon note:** Each opponent is researched separately using the selected continuity/source rules."]
        detail = normalize_output_detail(body.get("output_detail", "full"))
        answer = "\n".join(lines)
        if detail == "verdict":
            answer = f"**Gauntlet result: {base.title} — {base_wins} win(s), {base_losses} loss(es), {draws} inconclusive.**"
        elif detail == "sentence":
            stop = next((x["opponent"]["title"] for x in results if x["comparison"]["winner"] not in {base.title, "Inconclusive"}), None)
            answer = f"**{base.title} finishes the gauntlet {base_wins}-{base_losses} with {draws} inconclusive result(s).**" + (f" The first clear loss is against {stop}." if stop else "")
        elif detail == "paragraph":
            result_text = ", ".join(f"{x['opponent']['title']}: {x['verdict']}" for x in results[:5])
            answer = f"**{info['label']} — {base.title} gauntlet: {base_wins} win(s), {base_losses} loss(es), {draws} inconclusive.** {result_text}."
        elif detail == "verdict_stats":
            out = [f"**Gauntlet result: {base.title} — {base_wins} win(s), {base_losses} loss(es), {draws} inconclusive.**", "", "**Core stats:**", f"- **{base.title}:** Tier {stat_summary(stat_value(base, 'tier', mode), 90)}; AP {stat_summary(stat_value(base, 'attack_potency', mode), 90)}; Durability {stat_summary(stat_value(base, 'durability', mode), 90)}; Speed {stat_summary(stat_value(base, 'speed', mode), 90)}"]
            for item in results:
                c = Character(**item["opponent"]); out.append(f"- **{c.title}:** Tier {stat_summary(stat_value(c, 'tier', mode), 90)}; AP {stat_summary(stat_value(c, 'attack_potency', mode), 90)}; Durability {stat_summary(stat_value(c, 'durability', mode), 90)}; Speed {stat_summary(stat_value(c, 'speed', mode), 90)}")
            answer = "\n".join(out)
        elif detail == "stats":
            out = ["**Stats only**", "", f"- **{base.title}:** Tier {stat_summary(stat_value(base, 'tier', mode), 90)}; AP {stat_summary(stat_value(base, 'attack_potency', mode), 90)}; Durability {stat_summary(stat_value(base, 'durability', mode), 90)}; Speed {stat_summary(stat_value(base, 'speed', mode), 90)}; Stamina {stat_summary(stat_value(base, 'stamina', mode), 80)}; Range {stat_summary(stat_value(base, 'range', mode), 80)}"]
            for item in results:
                c = Character(**item["opponent"]); out.append(f"- **{c.title}:** Tier {stat_summary(stat_value(c, 'tier', mode), 90)}; AP {stat_summary(stat_value(c, 'attack_potency', mode), 90)}; Durability {stat_summary(stat_value(c, 'durability', mode), 90)}; Speed {stat_summary(stat_value(c, 'speed', mode), 90)}; Stamina {stat_summary(stat_value(c, 'stamina', mode), 80)}; Range {stat_summary(stat_value(c, 'range', mode), 80)}")
            answer = "\n".join(out)
        elif detail == "abilities":
            out = ["**Abilities only**", ""]
            for c in [base] + [Character(**x["opponent"]) for x in results]:
                aa = ability_terms(c); out.append(f"- **{c.title}:** {', '.join(aa[:20]) if aa else stat_summary(stat_value(c, 'powers_and_abilities', mode), 420)}")
            answer = "\n".join(out)
        elif detail == "reasons":
            out = ["**Reasons only**", ""]
            for item in results:
                other = Character(**item["opponent"]); rr = strongest_reasons(base, other, item["comparison"], mode)
                out.append(f"- **{base.title} vs {other.title}:** {(rr[0] if rr else 'The combined scored categories determine this result.')}")
            answer = "\n".join(out)
        elif detail == "win_conditions":
            out = ["**Win conditions only**", ""]
            for item in results:
                other = Character(**item["opponent"]); cmpx = item["comparison"]
                for x in win_conditions(base, other, cmpx, "a", mode)[:1]: out.append(f"- **{base.title} vs {other.title}:** {x}")
                for x in win_conditions(other, base, cmpx, "b", mode)[:1]: out.append(f"- **{other.title} vs {base.title}:** {x}")
            answer = "\n".join(out)
        elif detail == "sources":
            out = ["**Sources only**", ""]
            for c in [base] + [Character(**x["opponent"]) for x in results]:
                sn = [x.get("name", "Wiki") for x in (c.sources or [])]; out.append(f"- **{c.title}:** {', '.join(dict.fromkeys(sn)) if sn else 'No source cards available.'}")
            out += ["", "Open the source cards below to check the underlying wiki pages."]
            answer = "\n".join(out)
        elif detail == "theories":
            if not theories:
                answer = "**No active theories for this chat.** Add theories in **Settings → Theories & hypotheticals**."
            else:
                theory_lines = []
                for item in theories:
                    target = base.title if item.get("target") == "a" else "Each opponent" if item.get("target") == "b" else "Both sides"
                    labels = " + ".join(THEORY_EFFECT_LABELS.get(x, x) for x in item.get("effects", [item.get("effect", "other")]))
                    theory_lines.append(f"- **{target}:** {item.get('claim', '')} — {labels} ({THEORY_STRENGTHS[item.get('strength', 'assume_true')][0].lower()}).")
                answer = "\n".join([f"**Theory-based gauntlet result: {base.title} — {base_wins} win(s), {base_losses} loss(es), {draws} inconclusive.**", "", "**Applied theories:**", *theory_lines])
        elif detail in {"standard", "detailed"}:
            short = [f"**{info['label']}**", "", f"**Gauntlet result: {base.title} — {base_wins} win(s), {base_losses} loss(es), {draws} inconclusive.**", "", "**Matchups:**"]
            for item in results[:10 if detail == "detailed" else 5]:
                short.append(f"- **vs {item['opponent']['title']}:** {item['verdict']}")
            if theories:
                short += ["", f"**Theories active:** {len(theories)} saved assumption(s) were applied to each applicable matchup."]
            answer = "\n".join(short)
        return jsonify({"base": asdict(base), "results": results, "intro": intro, "answer": answer, "mode": mode, "modes": ids, "mode_label": info["label"], "output_detail": detail, "theory_count": len(theories)})
    except Exception as e: return jsonify({"error": str(e)}), 500


def prepare_identification_image(file_storage):
    raw = file_storage.read()
    if not raw:
        raise ValueError("The uploaded image is empty.")
    if len(raw) > 10 * 1024 * 1024:
        raise ValueError("Images must be 10 MB or smaller.")
    try:
        image = Image.open(io.BytesIO(raw))
        image = ImageOps.exif_transpose(image)
        image.thumbnail((1600, 1600))
        if image.mode not in {"RGB", "L"}:
            canvas = Image.new("RGB", image.size, "white")
            if "A" in image.getbands():
                canvas.paste(image, mask=image.getchannel("A"))
            else:
                canvas.paste(image.convert("RGB"))
            image = canvas
        elif image.mode == "L":
            image = image.convert("RGB")
        out = io.BytesIO()
        image.save(out, format="JPEG", quality=90, optimize=True)
        return out.getvalue(), image.size
    except (UnidentifiedImageError, OSError, ValueError) as e:
        raise ValueError("Upload a valid PNG, JPG, WEBP, GIF, or other normal image file.") from e

def clean_candidate_name(value):
    text = clean_text(value)
    text = re.sub(r"\s*\([^)]*(?:series|character|anime|manga)[^)]*\)\s*", " ", text, flags=re.I)
    text = re.sub(r"\s+", " ", text).strip(" -_/|,;")
    if not text or len(text) < 2 or len(text) > 100:
        return ""
    if norm(text) in {"original", "original character", "unknown", "various", "multiple characters", "none"}:
        return ""
    return CHARACTER_ALIASES.get(norm(text), text)

def split_candidate_names(value):
    if isinstance(value, list):
        parts = value
    else:
        parts = re.split(r"\s*[,;/|]\s*|\s+&\s+|\s+and\s+", str(value or ""), flags=re.I)
    out = []
    seen = set()
    for part in parts:
        name = clean_candidate_name(part)
        key = norm(name) if name else ""
        if name and key not in seen:
            seen.add(key)
            out.append(name)
    return out

def saucenao_identify(image_bytes):
    params = {"output_type": 2, "db": 999, "numres": 8}
    key = os.getenv("SAUCENAO_API_KEY", "").strip()
    if key:
        params["api_key"] = key
    r = requests.post("https://saucenao.com/search.php", params=params, files={"file": ("verus-upload.jpg", image_bytes, "image/jpeg")}, headers={"User-Agent": USER_AGENT}, timeout=max(TIMEOUT, 20))
    r.raise_for_status()
    data = r.json()
    candidates = []
    matches = []
    for item in data.get("results") or []:
        header = item.get("header") or {}
        body = item.get("data") or {}
        try:
            similarity = max(0.0, min(1.0, float(header.get("similarity", 0)) / 100.0))
        except Exception:
            similarity = 0.0
        names = []
        for key_name in ("characters", "character"):
            names.extend(split_candidate_names(body.get(key_name)))
        source = clean_text(body.get("source") or body.get("title") or body.get("eng_name") or body.get("jp_name") or header.get("index_name") or "SauceNAO match")
        urls = body.get("ext_urls") or []
        if isinstance(urls, str):
            urls = [urls]
        match = {"source": source, "similarity": round(similarity, 4), "url": next((u for u in urls if isinstance(u, str) and u.startswith("http")), ""), "index": clean_text(header.get("index_name", ""))}
        matches.append(match)
        for name in names:
            candidates.append({"name": name, "confidence": round(similarity, 4), "method": "Source metadata", "source": source, "url": match["url"]})
    return candidates, matches[:6]

def trace_moe_identify(image_bytes):
    r = requests.post("https://api.trace.moe/search?anilistInfo", files={"image": ("verus-upload.jpg", image_bytes, "image/jpeg")}, headers={"User-Agent": USER_AGENT}, timeout=max(TIMEOUT, 25))
    r.raise_for_status()
    data = r.json()
    matches = []
    for item in (data.get("result") or [])[:5]:
        anilist = item.get("anilist") or {}
        titles = anilist.get("title") or {} if isinstance(anilist, dict) else {}
        title = titles.get("english") or titles.get("romaji") or titles.get("native") or str(anilist if not isinstance(anilist, dict) else "")
        try:
            similarity = max(0.0, min(1.0, float(item.get("similarity", 0))))
        except Exception:
            similarity = 0.0
        matches.append({"title": clean_text(title), "similarity": round(similarity, 4), "episode": item.get("episode"), "from": item.get("from"), "to": item.get("to"), "preview": item.get("image") or "", "anilist_id": anilist.get("id") if isinstance(anilist, dict) else None})
    return matches

def anilist_cast_candidates(media_id):
    if not media_id:
        return []
    gql = "query($id:Int){Media(id:$id){characters(sort:[ROLE,RELEVANCE,ID],perPage:20){edges{role node{id name{full} image{large}}}}}}"
    data = api_post("https://graphql.anilist.co", {"query": gql, "variables": {"id": int(media_id)}}).json().get("data", {}).get("Media", {})
    out = []
    for edge in (data.get("characters", {}) or {}).get("edges", []) or []:
        node = edge.get("node") or {}
        name = clean_candidate_name((node.get("name") or {}).get("full", ""))
        if name:
            out.append({"name": name, "role": clean_text(edge.get("role", "")), "image": ((node.get("image") or {}).get("large") or ""), "anilist_id": node.get("id")})
    return out[:20]


def merge_identification_candidates(candidates):
    merged = {}
    for item in candidates:
        name = clean_candidate_name(item.get("name"))
        if not name:
            continue
        key = norm(name)
        old = merged.get(key)
        if old is None or float(item.get("confidence", 0)) > float(old.get("confidence", 0)):
            merged[key] = {**item, "name": name}
    return sorted(merged.values(), key=lambda x: float(x.get("confidence", 0)), reverse=True)[:8]

@app.post("/api/identify-image")
def api_identify_image():
    file_storage = request.files.get("image")
    if not file_storage:
        return jsonify({"error": "Choose an image first."}), 400
    try:
        image_bytes, size = prepare_identification_image(file_storage)
        candidates = []
        sauce_matches = []
        anime_matches = []
        warnings = []
        with ThreadPoolExecutor(max_workers=2) as pool:
            jobs = {pool.submit(saucenao_identify, image_bytes): "sauce", pool.submit(trace_moe_identify, image_bytes): "trace"}
            for fut in as_completed(jobs):
                kind = jobs[fut]
                try:
                    result = fut.result()
                    if kind == "sauce":
                        sauce_candidates, sauce_matches = result
                        candidates.extend(sauce_candidates)
                    else:
                        anime_matches = result
                except Exception as e:
                    warnings.append(f"{kind}: {clean_text(str(e))[:180]}")
        candidates = merge_identification_candidates(candidates)
        candidates = [x for x in candidates if float(x.get("confidence", 0)) >= 0.55]
        strong_anime_matches = [x for x in anime_matches if float(x.get("similarity", 0)) >= 0.88]
        cast_candidates = []
        if strong_anime_matches and not candidates:
            try:
                cast_candidates = anilist_cast_candidates(strong_anime_matches[0].get("anilist_id"))
            except Exception:
                cast_candidates = []
        best = candidates[0] if candidates else None
        if best and best.get("confidence", 0) >= 0.72:
            status = "character_match"
        elif candidates:
            status = "possible_character"
        elif strong_anime_matches:
            status = "series_match"
        else:
            status = "uncertain"
        return jsonify({"status": status, "best": best, "candidates": candidates, "cast_candidates": cast_candidates, "anime_matches": strong_anime_matches[:5], "weak_anime_matches": anime_matches[:5], "source_matches": sauce_matches, "warnings": warnings, "image_size": {"width": size[0], "height": size[1]}, "privacy": "The image is processed in memory and sent to reverse-image matching services for identification. Versus does not save the upload to disk."})
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    except Exception as e:
        return jsonify({"error": clean_text(str(e)) or "Image identification failed."}), 500

def local_network_ip():
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("8.8.8.8", 80))
        return sock.getsockname()[0]
    except OSError:
        try:
            return socket.gethostbyname(socket.gethostname())
        except OSError:
            return "127.0.0.1"
    finally:
        sock.close()

@app.get("/api/network")
def network_info():
    port = int(os.getenv("PORT", "5001"))
    if os.getenv("VERCEL"):
        host = request.headers.get("x-forwarded-host") or request.host
        scheme = request.headers.get("x-forwarded-proto") or "https"
        return jsonify({"local": "Vercel deployment", "lan": "", "public": f"{scheme}://{host}", "ip": "", "port": port, "deployment": "vercel"})
    ip = local_network_ip()
    return jsonify({"local": f"http://127.0.0.1:{port}", "lan": f"http://{ip}:{port}", "public": "", "ip": ip, "port": port, "deployment": "local"})

@app.get("/<path:filename>")
def public_file(filename):
    path = PUBLIC_DIR / filename
    if path.is_file():
        return send_from_directory(PUBLIC_DIR, filename)
    return send_from_directory(PUBLIC_DIR, "index.html")

if __name__ == "__main__":
    app.run(host=os.getenv("HOST", "0.0.0.0"), port=int(os.getenv("PORT", "5001")), debug=os.getenv("DEBUG") == "1")
, value.strip()) or any(norm(value) == norm(c['query']) for group in AMBIGUOUS_CHARACTER_MAP.values() for c in group):
        return value
    choices = list(CHARACTER_ALIASES.keys())
    match = get_close_matches(raw, choices, n=1, cutoff=0.88)
    if match:
        return CHARACTER_ALIASES[match[0]]
    return value


def cache_key(text: str) -> str:
    return re.sub(r"[^a-zA-Z0-9_-]+", "_", text.lower()).strip("_")[:160]


def load_cache(key: str):
    path = CACHE_DIR / f"{cache_key(key)}.json"
    if not path.exists() or time.time() - path.stat().st_mtime > CACHE_TTL:
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None



def load_cache_stale(key: str):
    path = CACHE_DIR / f"{cache_key(key)}.json"
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None

def save_cache(key: str, value):
    (CACHE_DIR / f"{cache_key(key)}.json").write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def safe_get(url: str, *, params=None) -> requests.Response:
    host = (urlparse(url).hostname or "").lower()
    allowed = host in SOURCE_BY_HOST or host in EXTERNAL_API_HOSTS or host.endswith(".fandom.com") or host.endswith(".wikipedia.org")
    if not allowed:
        raise ValueError(f"Blocked host: {host}")
    r = session.get(url, params=params, timeout=TIMEOUT, allow_redirects=True)
    r.raise_for_status()
    return r


def api_url(host: str, api_path: str) -> str:
    return f"https://{host}{api_path}"


def search_wiki(host: str, api_path: str, query: str) -> list[dict]:
    params = {"action": "query", "list": "search", "srsearch": query, "srlimit": 8, "format": "json", "utf8": 1}
    data = safe_get(api_url(host, api_path), params=params).json()
    return data.get("query", {}).get("search", [])


KNOWN_PAGE_TITLES = {
    ("vsbattles.fandom.com", "saitama"): "Saitama",
    ("onepunchman.fandom.com", "saitama"): "Saitama",
    ("vsbattles.fandom.com", "mumen rider"): "Mumen Rider",
    ("onepunchman.fandom.com", "mumen rider"): "Mumen Rider",
    ("vsbattles.fandom.com", "cid kagenou"): "Cid Kagenou",
    ("the-eminence-in-shadow.fandom.com", "cid kagenou"): "Cid Kagenou",
    ("vsbattles.fandom.com", "shibai otsutsuki"): "Shibai Ōtsutsuki",
    ("naruto.fandom.com", "shibai otsutsuki"): "Shibai Ōtsutsuki",
    ("jujutsu-kaisen.fandom.com", "satoru gojo"): "Satoru Gojo",
    ("vsbattles.fandom.com", "xeno goku"): "Son Goku (Xeno)",
    ("dragonball.fandom.com", "xeno goku"): "Xeno Goku",
    ("vsbattles.fandom.com", "son goku"): "Son Goku (DBS Manga)",
    ("dragonball.fandom.com", "son goku"): "Goku",
    ("vsbattles.fandom.com", "doctor doom"): "Doctor Doom",
    ("vsbattles.fandom.com", "kishin asura"): "Kishin Asura",
    ("souleater.fandom.com", "kishin asura"): "Asura",
    ("marvel.fandom.com", "doctor doom"): "Victor von Doom (Earth-616)",
    ("vsbattles.fandom.com", "akuto sai"): "Akuto Sai",
    ("ichibanushiro.fandom.com", "akuto sai"): "Akuto Sai",
    ("vsbattles.fandom.com", "thanos"): "Thanos (Marvel Comics)",
    ("marvel.fandom.com", "thanos"): "Thanos (Earth-616)",
}

TITLE_QUALIFIER_HINTS = {
    "saitama": ("one punch man", "opm", "manga", "anime"),
    "mumen rider": ("one punch man", "opm", "manga", "anime"),
    "rimuru tempest": ("light novel", "web novel", "tensura", "tensei", "slime", "anime", "manga"),
    "cid kagenou": ("light novel", "web novel", "eminence", "shadow", "anime", "manga"),
    "shibai otsutsuki": ("naruto", "boruto", "otsutsuki"),
    "son goku": ("dragon ball", "dbs", "super", "manga", "anime", "xeno", "heroes"),
    "xeno goku": ("xeno", "dragon ball", "heroes"),
    "doctor doom": ("marvel", "earth 616", "victor von doom", "doctor doom"),
    "kishin asura": ("soul eater", "kishin", "madness", "vajra", "death"),
    "akuto sai": ("akuto", "demon king daimao", "ichiban ushio", "ichibanushiro"),
    "thanos": ("marvel", "earth 616", "marvel comics"),
}

def identity_title_ok(query: str, title: str) -> bool:
    qn = norm(query)
    tn = norm(title)
    equivalent = (qn == "doctor doom" and (tn == "victor von doom earth 616" or tn == "doctor doom" or tn.startswith("doctor doom "))) or (qn == "thanos" and (tn == "thanos earth 616" or tn == "thanos marvel comics" or tn == "thanos"))
    if not equivalent and not acceptable_title(query, title):
        return False
    if not re.search(r"\b(?:vs|versus)\b", qn) and re.search(r"\b(?:vs|versus)\b", tn):
        return False
    if any(x in tn for x in ("death battle", "fight history", "battle record", "matchup", "versus thread")):
        return False
    if "/" in title and re.search(r"/(?:user|sandbox|profile|zerotc|[a-z0-9_]{4,})", title, re.I):
        return False
    if re.search(r"\b(?:sandbox|user profile|fanon|oc)\b", tn):
        return False
    if qn == "son goku" and tn not in {"son goku", "goku"} and not tn.startswith("son goku "):
        return False
    if qn == "son goku" and tn.startswith("son goku ") and not tn.startswith("son goku ("):
        return False
    if qn == "xeno goku" and tn not in {"xeno goku", "son goku xeno"}:
        return False
    hints = TITLE_QUALIFIER_HINTS.get(qn)
    if not hints:
        return True
    m = re.search(r"\(([^)]{2,80})\)", title)
    if not m:
        return True
    qualifier = norm(m.group(1))
    return any(norm(h) in qualifier or qualifier in norm(h) for h in hints)

def title_score(query: str, title: str, snippet: str = "") -> float:
    qn, tn = norm(query), norm(title)
    if not tn:
        return -10000
    if qn == "doctor doom" and tn == "victor von doom earth 616":
        return 500
    if qn == "saitama" and tn == "saitama":
        return 600
    if qn == "mumen rider" and tn == "mumen rider":
        return 600
    if qn == "doctor doom" and (tn == "doctor doom" or tn.startswith("doctor doom ")):
        return 490
    if qn == "thanos" and tn in {"thanos earth 616", "thanos marvel comics", "thanos"}:
        return 500
    lower = title.lower()
    if any(lower.startswith(x) for x in ("user:", "user blog:", "forum:", "thread:", "category:", "template:", "file:")):
        return -900
    q_tokens = set(qn.split())
    t_tokens = set(tn.split())
    overlap_count = len(q_tokens & t_tokens)
    recall = overlap_count / max(1, len(q_tokens))
    precision = overlap_count / max(1, len(t_tokens))
    score = recall * 100 + precision * 45
    if tn == qn: score += 180
    if qn and (tn.startswith(qn + " ") or tn.startswith(qn + " (")): score += 95
    elif qn and qn in tn: score += 55
    if tn and tn in qn: score += 25
                                                                                       
    if len(q_tokens) >= 2 and recall < 0.5:
        score -= 160
    if "disambiguation" in (snippet or "").lower(): score -= 35
    if "/" in title: score -= 10
    if not re.search(r"\b(?:vs|versus)\b", qn) and re.search(r"\b(?:vs|versus)\b", tn): score -= 500
    if any(x in tn for x in ("death battle", "fight history", "battle record", "matchup", "versus thread")): score -= 350
    return score

def acceptable_title(query: str, title: str) -> bool:
    qn, tn = norm(query), norm(title)
    if not qn or not tn:
        return False
    if qn == tn or tn.startswith(qn + " ") or tn.startswith(qn + " ("):
        return True
    q = set(qn.split()); t = set(tn.split())
    overlap = len(q & t)
                                                                                                  
    if len(q) >= 2:
        return overlap >= max(2, len(q) - 1)
    return next(iter(q)) in t


def get_parsed_page(host: str, api_path: str, title: str) -> dict:
    params = {"action": "parse", "page": title, "prop": "text|displaytitle", "format": "json", "utf8": 1}
    data = safe_get(api_url(host, api_path), params=params).json()
    if "error" in data:
        raise LookupError(data["error"].get("info", "Page parse failed"))
    return data.get("parse", {})


def get_page_image(host: str, api_path: str, title: str) -> str | None:
    try:
        params = {"action": "query", "titles": title, "prop": "pageimages", "pithumbsize": 500, "format": "json"}
        data = safe_get(api_url(host, api_path), params=params).json()
        pages = data.get("query", {}).get("pages", {})
        page = next(iter(pages.values())) if pages else {}
        return page.get("thumbnail", {}).get("source")
    except Exception:
        return None


STAT_LABELS = {alias: key for key, aliases in STAT_ALIASES.items() for alias in aliases}
STAT_JUNK = {"", "unknown", "n/a", "na", "none", "not applicable", "not available",
             "not specified", "unrated", "tbd", "at least", "at most", "likely", "possibly",
             "varies", "higher", "lower", "up to"}
STAT_NAV = "#toc, .toc, .toclimit, .mw-table-of-contents, .navbox, .navigation-not-searchable, nav, [role=navigation]"
STAT_RATING = re.compile(
    r"\b(?:level|joules?|tons? of tnt|class [a-z0-9]+|boundless|(?:extra|outer|hyper|multi|uni)versal)\b",
    re.I,
)


def usable_stat(key: str, value: str) -> bool:
    value = clean_text(str(value or ""))
    if value.lower().strip(" .,:;!?–—-/|") in STAT_JUNK:
        return False
    # A stats label followed by a qualifier or an unknown isn't evidence.
    # Don't let later examples in a citation/rationale turn that into a known stat.
    head = re.split(r"\s*\(|\s*\|", value, maxsplit=1)[0].strip()
    if head.lower().strip(" .,:;!?–—-/|") in STAT_JUNK:
        # Some profiles use a first key of Unknown, with known later forms.
        parts = value.split("|")
        return len(parts) > 1 and any(usable_stat(key, part) for part in parts[1:])
    if key == "tier":
        return bool(re.search(r"(?<![\w-])(?:[0-9]{1,2}-[abc]|1-s|(?:tier\s+)?0)(?![\w.-])", head, re.I)
                    or re.search(r"\b(?:human|boundless|(?:extra|outer|hyper|multi|uni)versal)\b", head, re.I))
    if key in {"attack_potency", "durability", "striking_strength", "lifting_strength"}:
        return bool(STAT_RATING.search(head)
                    or re.match(r"^(?:(?:at (?:least|most)|possibly|likely)\s+)*(?:ordinary human|human striking power|superhuman|comparable to)\b", head, re.I)
                    or re.search(r"\b[0-9]{1,2}-[abc]\b", head, re.I))
    if key == "speed":
        return (speed_score(head) is not None
                or bool(re.search(r"\b(?:mach\s*[0-9]|[0-9][\d,.]*\s*(?:km/h|mph|m/s)|(?:human|light)[ -]+speed|human (?:movement|reactions))\b", head, re.I)))
    return True


def extract_stats(soup: BeautifulSoup) -> dict:
    stats: dict[str, str] = {}

    def record(key, value):
        value = clean_text(value)[:7000]
        if key and key not in stats and usable_stat(key, value):
            stats[key] = value

    def text_of(node):
        return node.get_text(" ", strip=True) if hasattr(node, "get_text") else str(node)

    def label_key(label):
        return STAT_LABELS.get(clean_text(label).lower())

    def excluded(tag):
        return id(tag) in navigation or any(id(p) in navigation for p in tag.parents)

    navigation = {id(tag) for tag in soup.select(STAT_NAV)}

    # Only extract values anchored to a field in the HTML, never adjacent
    # lines from the flattened document (which includes contents and nav lists).
    for item in soup.select(".portable-infobox .pi-data"):
        label = item.select_one(".pi-data-label")
        value = item.select_one(".pi-data-value")
        if label and value and not excluded(item):
            record(label_key(text_of(label)), text_of(value))
    for row in soup.find_all("tr"):
        cells = row.find_all(["th", "td"], recursive=False)
        if len(cells) == 2 and cells[0].name == "th" and not excluded(row):
            record(label_key(text_of(cells[0])), text_of(cells[1]))
    for label in soup.find_all("dt"):
        value = label.find_next_sibling()
        if value and value.name == "dd" and not excluded(label):
            record(label_key(text_of(label)), text_of(value))

    # Fandom often marks up the values in bold too. Stop at the next
    # actual field label, not the first bold value inside the current field.
    for bold in soup.find_all(["b", "strong"]):
        label = text_of(bold)
        key = label_key(label)
        block = bold.parent
        if not key or key in stats or excluded(bold):
            continue
        if block.name not in {"p", "li", "td", "div", "[document]"}:
            continue
        next_text = str(bold.next_sibling) if isinstance(bold.next_sibling, str) else ""
        # A bare emphasized word in a sentence is not a field label.
        if not label.rstrip().endswith(":") and not next_text.lstrip().startswith(":"):
            continue

        chunks = []
        for node in bold.next_siblings:
            name = getattr(node, "name", None)
            if name in {"p", "div", "ul", "ol", "dl", "table", "h1", "h2", "h3", "h4", "h5", "h6"}:
                break
            if name in {"b", "strong"} and label_key(text_of(node)):
                nxt = node.next_sibling
                if text_of(node).rstrip().endswith(":") or (isinstance(nxt, str) and nxt.lstrip().startswith(":")):
                    break
            chunks.append(text_of(node))
        value = clean_text(" ".join(chunks))
        if not value and block.name == "p":
            # Some profile sections use a standalone label followed by one
            # paragraph or a tabbed list of abilities. Stay in the same parent.
            sibling = block.find_next_sibling()
            if sibling and sibling.name in {"p", "div", "ul", "ol"} and not excluded(sibling):
                first = sibling.find(["b", "strong"])
                if not first or not label_key(text_of(first)):
                    value = text_of(sibling)
        record(key, value)

    # Plain labeled lines can be genuine fields. Require a separator and keep
    # each value in its own DOM block; a heading or link title alone is not data.
    for block in soup.find_all(["p", "li"]):
        if excluded(block) or block.find(["ul", "ol", "table", "div", "br"]):
            continue
        if any(label_key(text_of(tag)) for tag in block.find_all(["b", "strong"])):
            continue
        plain = text_of(block)
        m = re.fullmatch(r"\s*([^:]{1,48})\s*:\s*(.+)", plain, re.S)
        if m:
            record(label_key(m.group(1)), m.group(2))

    return stats

def parse_source_page(source, query: str, mode: str = "all_fully_adapted") -> SourcePage:
    site_name, host, path, priority, kind = source
    base_q = resolve_character_name(query)
    q = MODE_QUERY_OVERRIDES.get((norm(query), mode), base_q)
    search_variants = [q]
    for term in MODE_SEARCH_TERMS.get(mode, ()):
        search_variants.append(f"{q} {term}")
    if norm(q) != norm(query) and mode != "pre_reincarnation":
        search_variants.append(query)
    all_results = []
    seen = set()
    known_title = KNOWN_PAGE_TITLES.get((host, norm(q)))
    if known_title:
        all_results.append({"title": known_title, "snippet": ""})
        seen.add(known_title)
    for variant in search_variants:
        try:
            for item in search_wiki(host, path, variant):
                title = item.get("title", "")
                if title not in seen:
                    seen.add(title); all_results.append(item)
        except Exception:
            continue
    if not all_results:
        raise LookupError(f"No results on {host}")

    def ranked_score(item):
        value = title_score(q, item.get("title", ""), item.get("snippet", ""))
        blob = norm(item.get("title", "") + " " + BeautifulSoup(item.get("snippet", ""), "html.parser").get_text(" "))
        terms = MODE_SEARCH_TERMS.get(mode, ())
        if terms and any(norm(term) in blob for term in terms):
            value += 45
        return value
    ranked = sorted(all_results, key=ranked_score, reverse=True)
    best = ranked[0]
    best_score = title_score(q, best.get("title", ""), best.get("snippet", ""))
    if best_score < 70 or not identity_title_ok(q, best.get("title", "")):
        raise LookupError(f"No strong match on {host}")

    title = best["title"]
    parsed = get_parsed_page(host, path, title)
    html = parsed.get("text", {}).get("*", "")
    if not html:
        raise LookupError("Empty page")
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup.select("script,style,nav,noscript,.mw-editsection,.reference,.navbox"):
        tag.decompose()

    stats = extract_stats(soup)
    summary = ""
    for p in soup.find_all("p"):
        txt = clean_text(p.get_text(" ", strip=True))
        if len(txt) >= 70:
            summary = txt
            break
    if not summary:
        summary = clean_text(BeautifulSoup(best.get("snippet", ""), "html.parser").get_text(" "))

    image = None
    for img in soup.find_all("img"):
        src = img.get("data-src") or img.get("src")
        if src and not any(x in src.lower() for x in ("logo", "icon", "badge", "avatar")):
            image = "https:" + src if src.startswith("//") else src
            break
    image = image or get_page_image(host, path, title)

    url = f"https://{host}/wiki/{quote(title.replace(' ', '_'), safe='():,_-/') }"
    qscore = title_score(q, title, best.get("snippet", ""))
    stat_bonus = min(35, len(stats) * 3.5)
    quality = priority + min(40, qscore / 4) + stat_bonus
    return SourcePage(site_name, host, title, url, summary[:3000], stats, image, quality, kind)


def parse_acdb(query: str, mode: str = "all_fully_adapted") -> SourcePage:
    site_name, host, path, priority, kind = ACDB_SOURCE
    base_q = resolve_character_name(query)
    q = MODE_QUERY_OVERRIDES.get((norm(query), mode), base_q)
    variants = [q]
    if norm(q) != norm(query):
        variants.append(query)
    results = []
    seen = set()
    for variant in variants:
        try:
            data = safe_get(api_url(host, path), params={"character_q": variant}).json()
        except Exception:
            continue
        for item in data.get("search_results", []) if isinstance(data, dict) else []:
            cid = item.get("id")
            if cid in seen:
                continue
            seen.add(cid)
            results.append(item)
    if not results:
        raise LookupError("No ACDB results")
    def score(item):
        name = clean_text(item.get("name", ""))
        blob = clean_text(f"{item.get('anime_name','')} {item.get('desc','')}")
        value = title_score(q, name, blob)
        if identity_title_ok(q, name):
            value += 45
        return value
    ranked = sorted(results, key=score, reverse=True)
    best = ranked[0]
    name = clean_text(best.get("name", ""))
    if score(best) < 95 or not identity_title_ok(q, name):
        raise LookupError("No strong ACDB match")
    series = clean_text(best.get("anime_name", ""))
    desc = clean_text(best.get("desc", ""))
    if not desc and series:
        desc = f"{name} is a character from {series}."
    cid = best.get("id")
    url = f"https://{host}/characters.php?id={quote(str(cid))}"
    image = best.get("character_image") or None
    quality = priority + min(42, score(best) / 5)
    return SourcePage(site_name, host, name, url, desc[:3000], {}, image, quality, kind)


def api_post(url: str, payload: dict) -> requests.Response:
    host = (urlparse(url).hostname or "").lower()
    if host not in EXTERNAL_API_HOSTS:
        raise ValueError(f"Blocked host: {host}")
    r = session.post(url, json=payload, timeout=TIMEOUT)
    r.raise_for_status()
    return r


def parse_anilist(query: str, mode: str = "all_fully_adapted") -> SourcePage:
    q = MODE_QUERY_OVERRIDES.get((norm(query), mode), resolve_character_name(query))
    gql = "query($search:String){Character(search:$search){id name{full native alternative} description(asHtml:false) image{large} media(perPage:5){nodes{id title{romaji english} type format}}}}"
    data = api_post("https://graphql.anilist.co", {"query": gql, "variables": {"search": q}}).json().get("data", {}).get("Character")
    if not data:
        raise LookupError("No AniList character")
    names = [clean_text(data.get("name", {}).get("full", ""))] + [clean_text(x) for x in data.get("name", {}).get("alternative", []) if clean_text(x)]
    best_name = names[0] if names else ""
    if not best_name or max([title_score(q, n) for n in names] or [-999]) < 70:
        raise LookupError("Weak AniList identity")
    media = []
    for item in data.get("media", {}).get("nodes", []) or []:
        title = clean_text(item.get("title", {}).get("english") or item.get("title", {}).get("romaji") or "")
        if title:
            media.append(title)
    desc = clean_text(re.sub(r"<[^>]+>", " ", data.get("description") or ""))
    if media and len(desc) < 80:
        desc = f"{best_name} is a character associated with {', '.join(media[:3])}."
    cid = data.get("id")
    return SourcePage("AniList", "graphql.anilist.co", best_name, f"https://anilist.co/character/{cid}", desc[:3000], {"franchise": ", ".join(media[:5]), "media_type": "anime/manga"}, data.get("image", {}).get("large"), 86.0, "identity")


def parse_jikan(query: str, mode: str = "all_fully_adapted") -> SourcePage:
    q = MODE_QUERY_OVERRIDES.get((norm(query), mode), resolve_character_name(query))
    data = safe_get("https://api.jikan.moe/v4/characters", params={"q": q, "limit": 8, "order_by": "favorites", "sort": "desc"}).json().get("data", [])
    if not data:
        raise LookupError("No Jikan character")
    ranked = sorted(data, key=lambda x: title_score(q, clean_text(x.get("name", ""))), reverse=True)
    best = ranked[0]
    name = clean_text(best.get("name", ""))
    if title_score(q, name) < 70:
        raise LookupError("Weak Jikan identity")
    about = clean_text(best.get("about", ""))
    image = (((best.get("images") or {}).get("jpg") or {}).get("image_url"))
    return SourcePage("MyAnimeList via Jikan", "api.jikan.moe", name, clean_text(best.get("url", "")), about[:3000], {"media_type": "anime/manga"}, image, 82.0, "identity")


def parse_wikidata(query: str, mode: str = "all_fully_adapted") -> SourcePage:
    q = MODE_QUERY_OVERRIDES.get((norm(query), mode), resolve_character_name(query))
    data = safe_get("https://www.wikidata.org/w/api.php", params={"action": "wbsearchentities", "search": q, "language": "en", "uselang": "en", "type": "item", "limit": 10, "format": "json"}).json().get("search", [])
    if not data:
        raise LookupError("No Wikidata entity")
    def score(x):
        label = clean_text(x.get("label", ""))
        desc = clean_text(x.get("description", ""))
        s = title_score(q, label, desc)
        if any(k in desc.lower() for k in ("fictional", "character", "protagonist", "antagonist", "superhero", "supervillain")):
            s += 55
        return s
    best = max(data, key=score)
    label = clean_text(best.get("label", ""))
    if score(best) < 90:
        raise LookupError("Weak Wikidata identity")
    desc = clean_text(best.get("description", ""))
    qid = clean_text(best.get("id", ""))
    return SourcePage("Wikidata", "www.wikidata.org", label, f"https://www.wikidata.org/wiki/{qid}", desc, {"media_type": "fiction"}, None, 73.0, "identity")


def parse_pokeapi(query: str, mode: str = "all_fully_adapted") -> SourcePage:
    q = norm(resolve_character_name(query)).replace(" ", "-")
    data = safe_get(f"https://pokeapi.co/api/v2/pokemon/{quote(q)}").json()
    name = clean_text(data.get("name", "")).replace("-", " ").title()
    if not name:
        raise LookupError("No Pokemon")
    abilities = [clean_text(x.get("ability", {}).get("name", "")).replace("-", " ") for x in data.get("abilities", [])]
    types = [clean_text(x.get("type", {}).get("name", "")) for x in data.get("types", [])]
    stats = {"powers_abilities": ", ".join(x for x in abilities if x), "franchise": "Pokémon", "media_type": "game/anime"}
    if types:
        stats["type"] = ", ".join(types)
    image = (((data.get("sprites") or {}).get("other") or {}).get("official-artwork") or {}).get("front_default") or (data.get("sprites") or {}).get("front_default")
    return SourcePage("PokéAPI", "pokeapi.co", name, f"https://pokeapi.co/api/v2/pokemon/{q}", f"{name} is a Pokémon. Indexed types: {', '.join(types) if types else 'unknown'}.", stats, image, 84.0, "identity")


def parse_swapi(query: str, mode: str = "all_fully_adapted") -> SourcePage:
    q = resolve_character_name(query)
    data = safe_get("https://swapi.dev/api/people/", params={"search": q}).json().get("results", [])
    if not data:
        raise LookupError("No SWAPI character")
    best = max(data, key=lambda x: title_score(q, clean_text(x.get("name", ""))))
    name = clean_text(best.get("name", ""))
    if title_score(q, name) < 70:
        raise LookupError("Weak SWAPI identity")
    stats = {"franchise": "Star Wars", "media_type": "movie/TV/game", "height": clean_text(best.get("height", "")), "mass": clean_text(best.get("mass", ""))}
    return SourcePage("SWAPI", "swapi.dev", name, clean_text(best.get("url", "")), f"{name} is a Star Wars character indexed by SWAPI.", stats, None, 76.0, "identity")


def parse_rickmorty(query: str, mode: str = "all_fully_adapted") -> SourcePage:
    q = resolve_character_name(query)
    data = safe_get("https://rickandmortyapi.com/api/character/", params={"name": q}).json().get("results", [])
    if not data:
        raise LookupError("No Rick and Morty character")
    best = max(data, key=lambda x: title_score(q, clean_text(x.get("name", ""))))
    name = clean_text(best.get("name", ""))
    if title_score(q, name) < 70:
        raise LookupError("Weak Rick and Morty identity")
    stats = {"franchise": "Rick and Morty", "media_type": "TV series", "species": clean_text(best.get("species", "")), "status": clean_text(best.get("status", ""))}
    return SourcePage("Rick and Morty API", "rickandmortyapi.com", name, clean_text(best.get("url", "")), f"{name} is a {clean_text(best.get('species', 'character'))} from Rick and Morty.", stats, clean_text(best.get("image", "")), 78.0, "identity")


UNIVERSAL_DISCOVERY = [parse_wikidata, parse_anilist, parse_jikan, parse_pokeapi, parse_swapi, parse_rickmorty]


def discover_character_sources(query: str, mode: str) -> list[SourcePage]:
    pages = []
    with ThreadPoolExecutor(max_workers=min(6, len(UNIVERSAL_DISCOVERY))) as pool:
        futures = [pool.submit(fn, query, mode) for fn in UNIVERSAL_DISCOVERY]
        for fut in as_completed(futures):
            try:
                page = fut.result()
                if page and identity_title_ok(resolve_character_name(query), page.title):
                    pages.append(page)
            except Exception:
                pass
    return pages


def merge_identity_metadata(stats: dict, pages: list[SourcePage]) -> dict:
    out = dict(stats or {})
    values = {}
    for page in pages:
        if page.kind != "identity":
            continue
        for key in ("franchise", "media_type", "species", "type"):
            value = clean_text(str(page.stats.get(key, "")))
            if value:
                values.setdefault(key, []).append(value)
    for key, vals in values.items():
        unique = []
        seen = set()
        for value in vals:
            low = value.lower()
            if low not in seen:
                seen.add(low); unique.append(value)
        if unique and key not in out:
            out[key] = " / ".join(unique[:4])
    return out


def rank_secondary_sources(query: str, pages: list[SourcePage], sources: list) -> list:
    identity_blob = " ".join(clean_text(str(p.stats.get("franchise", ""))) + " " + clean_text(p.summary) for p in pages if p.kind == "identity")
    blob = norm(query + " " + identity_blob)
    tokens = {x for x in blob.split() if len(x) >= 4}
    def score(source):
        name, host, path, priority, kind = source
        source_blob = norm(name + " " + host)
        overlap = len(tokens & set(source_blob.split()))
        value = priority + overlap * 35
        if kind == "scaling":
            value += 85
        if host == "en.wikipedia.org":
            value += 55
        if kind == "general":
            value += 20
        return value
    ranked = sorted(sources, key=score, reverse=True)
    must = [x for x in ranked if x[4] == "scaling" or x[1] == "en.wikipedia.org"]
    selected = []
    seen = set()
    for source in must + ranked:
        if source[1] in seen:
            continue
        seen.add(source[1]); selected.append(source)
        if len(selected) >= 24:
            break
    return selected


def candidate_sources(query: str) -> tuple[list, list]:
    query = resolve_character_name(query)
    raw = norm(query)
    canonical = norm(resolve_character_name(query))
    qn = canonical + " " + raw
    first_hosts = {"vsbattles.fandom.com", "character-stats-and-profiles.fandom.com", "hero.fandom.com", "en.wikipedia.org"}
    if canonical == "cid kagenou":
        first_hosts.add("the-eminence-in-shadow.fandom.com")
    else:
        for key, hosts in ROUTE_HINTS.items():
            if key in qn:
                first_hosts.update(hosts)
    first = [s for s in WIKI_SOURCES if s[1] in first_hosts]
    second = [s for s in WIKI_SOURCES if s[1] not in first_hosts]
    return first, second


def infer_ordinary_human_baseline(query: str, summary: str, stats: dict) -> dict:
    out = dict(stats or {})
    combat_keys = ("tier", "attack_potency", "durability", "speed", "powers_abilities", "powers_and_abilities")
    present = sum(1 for key in combat_keys if clean_text(str(out.get(key, ""))).lower() not in {"", "unknown", "n/a", "none", "at least"})
    if present >= 2:
        return out
    blob = norm((summary or "") + " " + str(out.get("franchise", "")) + " " + str(out.get("media_type", "")))
    ordinary_context = any(x in blob for x in ("college student", "university student", "high school student", "ordinary student", "romantic comedy", "romance", "slice of life"))
    powered_context = any(x in blob for x in ("superhuman", "sorcerer", "magic", "demon", "god", "mutant", "superhero", "ability user", "psychic", "ninja", "shinobi", "vampire", "alien", "cyborg"))
    if ordinary_context and not powered_context:
        out.setdefault("tier", "10-B, ordinary human")
        out.setdefault("attack_potency", "Ordinary human level")
        out.setdefault("durability", "Ordinary human level")
        out.setdefault("speed", "Average human movement and reactions")
        out.setdefault("stamina", "Ordinary human stamina")
        out.setdefault("range", "Standard melee range")
        out.setdefault("powers_abilities", "No demonstrated supernatural combat abilities in the available canon identity/lore evidence")
        out.setdefault("weaknesses", "Normal human physiology")
    return out


# Browser-scoped custom sources. No global registry changes or shared cache writes.
MAX_CUSTOM_SOURCES = 6
def parse_custom_source_evidence(source, document, character):
    """Parse an already supplied document; never perform network requests.

    Custom claims remain separate from canonical stats until explicitly reviewed.
    """
    if not isinstance(source, dict) or not isinstance(document, dict):
        raise ValueError("Invalid custom evidence input.")
    if source.get("enabled", True) is not True:
        raise ValueError("Custom source is disabled.")
    original_url = validate_custom_source_url(source.get("url"))
    final_url = validate_custom_source_url(document.get("url", original_url))
    name = source.get("name")
    if not isinstance(name, str) or not 1 <= len(name.strip()) <= 80:
        raise ValueError("Invalid source name.")
    raw = document.get("text")
    if not isinstance(raw, str) or len(raw.encode("utf-8")) > 1024 * 1024:
        raise ValueError("Invalid or oversized evidence document.")
    if document.get("content_type") not in {"text/html", "application/xhtml+xml"}:
        raise ValueError("Only structured HTML character evidence is supported.")
    soup = BeautifulSoup(raw, "html.parser")
    for tag in soup.select("script,style,template,noscript,nav,footer,header,aside"):
        tag.decompose()
    headings = soup.select("h1")
    if len(headings) != 1:
        raise ValueError("Evidence requires one unambiguous character heading.")
    title = clean_text(headings[0].get_text(" ", strip=True))
    expected = norm(character.title)
    # Conservative exact canonical-title match; no substring or fuzzy matches.
    if not expected or norm(title) != expected:
        raise ValueError("Source heading does not match the canonical character.")
    stats = extract_stats(soup)
    if not stats:
        raise ValueError("No structured character statistics found.")
    return {
        "character": character.title,
        "source": {"name": name.strip(), "url": final_url, "requested_url": original_url,
                   "title": title, "kind": "custom", "host": urlparse(final_url).hostname},
        "claims": [{"stat": key, "value": value, "status": "unverified",
                    "source_url": final_url} for key, value in stats.items()],
        "identity_match": "exact_normalized_heading",
        "applied_to_canonical_stats": False,
    }


def collect_custom_source_evidence(character, documents):
    """Collect isolated evidence from preloaded documents, without touching caches."""
    if not isinstance(documents, list) or len(documents) > 10:
        raise ValueError("Provide up to ten preloaded custom documents.")
    evidence, rejected = [], []
    seen = set()
    for index, item in enumerate(documents):
        try:
            if not isinstance(item, dict):
                raise ValueError("Invalid evidence entry.")
            result = parse_custom_source_evidence(item.get("source"), item.get("document"), character)
            url = result["source"]["url"]
            if url in seen:
                raise ValueError("Duplicate evidence URL.")
            seen.add(url)
            evidence.append(result)
        except ValueError as exc:
            rejected.append({"index": index, "reason": str(exc)})
    return {"evidence": evidence, "rejected": rejected, "network_fetching_enabled": False}


def validate_custom_url(value):
    normalized = validate_custom_source_url(value)
    parsed = urlparse(normalized)
    return parsed, parsed.hostname

def custom_get(url, params=None):
    parsed, host = validate_custom_url(url)
    if params:
        query = "&".join(x for x in (parsed.query, urlencode(params)) if x)
        parsed = parsed._replace(query=query)
    return fetch_custom_source(parsed.geturl())["text"]

def sanitize_custom_sources(raw):
    result=[]
    for item in (raw[:50] if isinstance(raw,list) else []):
        if not isinstance(item,dict) or item.get("enabled") is False:
            continue
        try:
            url=validate_custom_source_url(item.get("url","")); u,host=validate_custom_url(url)
            kind=item.get("kind","lore"); source_type=item.get("type","page")
            target=str(item.get("character") or "").strip()[:120]
            mode=item.get("mode","all_fully_adapted")
            if kind not in ("scaling","lore") or source_type not in ("wiki","page") or (source_type=="page" and not target) or (source_type=="wiki" and u.query) or mode not in COMPARISON_MODES:
                continue
            result.append({"name":str(item.get("name") or host)[:80],"url":url,"type":source_type,"kind":kind,"character":target,"mode":mode,"priority":max(40,min(110,int(item.get("priority",85))))})
        except (ValueError,TypeError,UnicodeError):
            continue
    return result[:MAX_CUSTOM_SOURCES]

def relevant_custom_sources(custom,query,mode):
    return [s for s in custom if s["mode"]==mode and (not s["character"] or norm(resolve_character_name(s["character"]))==norm(resolve_character_name(query)))]

def parse_custom_source(source,query,mode):
    url=source["url"]; u,host=validate_custom_url(url)
    if source["type"]=="wiki":
        data=json.loads(custom_get(url,{"action":"query","list":"search","srsearch":query,"srlimit":8,"format":"json"}))
        candidates=[x for x in data.get("query",{}).get("search",[]) if identity_title_ok(query,x.get("title",""))]
        if not candidates:
            raise LookupError("No matching character page.")
        title=max(candidates,key=lambda x:title_score(query,x["title"],x.get("snippet","")))["title"]
        if norm(title) != norm(query):
            raise LookupError("No exact matching character page.")
        data=json.loads(custom_get(url,{"action":"parse","page":title,"prop":"text","format":"json"}))
        html=data.get("parse",{}).get("text",{}).get("*","")
        page_url=url+"?"+urlencode({"action":"parse","page":title})
    else:
        html=custom_get(url); title=query; page_url=url
    soup=BeautifulSoup(html,"html.parser")
    for tag in soup.select("script,style,nav,noscript,.mw-editsection,.reference,.navbox"):
        tag.decompose()
    if source["type"]=="page":
        heading=soup.find("h1") or soup.title
        if not heading or norm(clean_text(heading.get_text(" ",strip=True))) != norm(query):
            raise LookupError("Page heading does not match the selected character.")
    stats=extract_stats(soup)
    summary=next((clean_text(p.get_text(" ",strip=True)) for p in soup.find_all("p") if len(clean_text(p.get_text(" ",strip=True)))>=70),"")
    if not stats and not summary:
        raise LookupError("No usable structured stats or description found.")
    return SourcePage(source["name"]+" (custom)",host,title,page_url,summary[:3000],stats,None,source["priority"]+min(35,len(stats)*3.5)+40,source["kind"])

def research_character(query: str, mode: str = "all_fully_adapted", custom_sources=None) -> Character:
    query = resolve_character_name(query)
    mode = mode if mode in COMPARISON_MODES else "all_fully_adapted"
    custom = relevant_custom_sources(custom_sources or [], query, mode)
    cache_id = f"{PROFILE_CACHE_VERSION}:{mode}:{query}"
    cached = None if custom else load_cache(cache_id)
    if cached:
        return Character(**cached)
    if mode == "pre_reincarnation" and not custom:
        pre = builtin_character(query, mode)
        if pre and norm(pre.title) in PRE_REINCARNATION_FALLBACKS:
            save_cache(f"{PROFILE_CACHE_VERSION}:{mode}:{query}", asdict(pre))
            return pre

    found: list[SourcePage] = []
    first, second = candidate_sources(query)

    def run_batch(sources):
        pages = []
        with ThreadPoolExecutor(max_workers=min(MAX_WORKERS, len(sources) or 1)) as pool:
            futures = {pool.submit(parse_source_page, s, query, mode): s for s in sources}
            for fut in as_completed(futures):
                try:
                    pages.append(fut.result())
                except Exception:
                    pass
        return pages

    custom_warnings=[]
    if custom:
        with ThreadPoolExecutor(max_workers=min(3,len(custom))) as pool:
            jobs={pool.submit(parse_custom_source,src,query,mode):src for src in custom}
            for future in as_completed(jobs):
                try:
                    found.append(future.result())
                except Exception as exc:
                    custom_warnings.append(f"{jobs[future]['name']}: {str(exc)[:160]}")
    found.extend(run_batch(first))
    try:
        found.append(parse_acdb(query, mode))
    except Exception:
        pass
    found.extend(discover_character_sources(query, mode))
                                                                                  
    has_scaling = any(p.kind == "scaling" and len(p.stats) >= 3 for p in found)
    has_lore = any(p.kind in ("lore", "general") and len(p.summary) > 80 for p in found)
    if not found or not (has_scaling and has_lore):
        found.extend(run_batch(rank_secondary_sources(query, found, second)))

                                                               
    unique = {}
    for p in found:
        if p.url not in unique or p.quality > unique[p.url].quality:
            unique[p.url] = p
    found = sorted(unique.values(), key=lambda p: p.quality, reverse=True)
    if not found:
        stale = None if custom else load_cache_stale(cache_id)
        if stale:
            return Character(**stale)
        canonical = resolve_character_name(query)
        if norm(canonical) != norm(query):
            stale = None if custom else load_cache_stale(f"{PROFILE_CACHE_VERSION}:{mode}:{canonical}")
            if stale:
                stale["query"] = query
                return Character(**stale)
        fallback = builtin_character(query, mode)
        if fallback:
            fallback.source_warnings=custom_warnings
            return fallback
        raise LookupError(f"I couldn't find a usable public wiki page for '{query}'. " + " ".join(custom_warnings))

                                                                                                  
    canonical_q = MODE_QUERY_OVERRIDES.get((norm(query), mode), resolve_character_name(query))
    identity_pages = [p for p in found if identity_title_ok(canonical_q, p.title)]
    routed_hosts = set(candidate_sources(query)[0][i][1] for i in range(len(candidate_sources(query)[0])))
    primary = max(identity_pages or found, key=lambda p: (p.host in routed_hosts and p.kind == "lore", title_score(canonical_q, p.title), p.quality))

    merged = {}
                                                                                      
    ordered = sorted([p for p in found if identity_title_ok(canonical_q, p.title)], key=lambda p: (p.kind == "scaling", p.quality), reverse=True)
    for p in ordered:
        for k, v in p.stats.items():
            if k not in merged and usable_stat(k, v):
                merged[k] = v

    fallback_profile = builtin_character(query, mode)
    if fallback_profile:
        for key, value in fallback_profile.stats.items():
            current = clean_text(merged.get(key, ""))
            low = current.lower().strip(" .,:;-/")
            weak = not current or low in {"unknown", "at least", "varies", "n/a", "none"} or len(current) < 5
            if weak and clean_text(value):
                merged[key] = value

    merged = merge_identity_metadata(merged, found)
    summary_page = next((p for p in found if p.kind == "lore" and len(p.summary) > 100), next((p for p in found if len(p.summary) > 80), primary))
    merged = infer_ordinary_human_baseline(query, summary_page.summary, merged)
    image_page = next((p for p in found if p.image), primary)
    sources = [
        {"name": p.site_name, "host": p.host, "title": p.title, "url": p.url, "kind": p.kind}
        for p in sorted(found,key=lambda p:p.site_name.endswith(" (custom)"),reverse=True)[:8]
    ]
    display_title = canonical_q if mode == "pre_reincarnation" and MODE_QUERY_OVERRIDES.get((norm(query), mode)) else primary.title
    canonical_norm = norm(CHARACTER_ALIASES.get(norm(query), query))
    if canonical_norm in {"satoru gojo", "kazuya kinoshita"}:
        fallback = KNOWN_CHARACTER_FALLBACKS.get(canonical_norm)
        if fallback:
            for k, v in fallback.get("stats", {}).items():
                current = clean_text(str(merged.get(k, "")))
                weak = not current or current.lower().strip(" .,:;-/") in {"unknown", "at least", "n/a", "none"} or len(current) < 5
                if weak or k in {"powers_abilities", "notable_attacks"}:
                    if v:
                        merged[k] = v if weak else clean_text(current + " / " + v)
            if canonical_norm == "kazuya kinoshita":
                display_title = "Kazuya Kinoshita"
    if mode in {"all_fully_adapted", "current_canon", "peak_canon", "strongest_form"} and canonical_norm in {"saitama", "mumen rider"}:
        fallback = KNOWN_CHARACTER_FALLBACKS.get(canonical_norm)
        if fallback:
            bad_title = canonical_norm == "mumen rider" and norm(primary.title) != "mumen rider"
            malformed = tier_score(merged.get("tier")) is None
            early_saitama = canonical_norm == "saitama" and (tier_score(merged.get("tier")) or -1) < (tier_score("4-A") or 0)
            if bad_title or malformed or early_saitama:
                for k, v in fallback.get("stats", {}).items():
                    if v:
                        merged[k] = v
                display_title = fallback["title"]
                existing = {(x.get("host"), x.get("title")) for x in sources}
                for src in fallback.get("sources", []):
                    if (src.get("host"), src.get("title")) not in existing:
                        sources.insert(0, src)
                if fallback.get("summary"):
                    summary_page.summary = fallback["summary"]
    char = Character(
        query=query,
        title=display_title,
        summary=summary_page.summary,
        image=image_page.image,
        stats=merged,
        sources=sources,
        scraped_at=int(time.time()),
        canon=canon_policy_for(query, mode),
        source_warnings=custom_warnings,
    )
    if not custom:
        save_cache(cache_id, asdict(char))
    return char



PRE_REINCARNATION_FALLBACKS = {
    "minoru kageno": {
        "title": "Minoru Kageno",
        "summary": "Minoru Kageno is Cid Kagenou's original human identity on Earth. Before reincarnation he spent years training his body and studying numerous martial arts and sword disciplines while hiding his real ability behind an ordinary-student facade.",
        "stats": {
            "tier": "Human level physically, but exceptionally trained for an ordinary human combatant",
            "attack_potency": "Human striking power enhanced by extensive martial-arts training and use of improvised weapons",
            "durability": "Human level with unusually high pain tolerance and conditioning",
            "speed": "Athletic human reactions and combat movement supported by years of martial-arts practice",
            "stamina": "Highly trained human stamina and conditioning",
            "range": "Standard melee range; extended melee range with improvised weapons",
            "intelligence": "Highly skilled combatant with years of training across karate, mixed martial arts, wrestling, grappling, fencing, kendo and other disciplines",
            "powers_abilities": "Martial arts, swordsmanship, grappling, wrestling, fencing, kendo, weapon improvisation, combat analysis and physical conditioning",
            "notable_attacks": "Demonstrated real-world combat skill while rescuing Akane Nishino from kidnappers",
            "equipment": "Improvised weapons such as crowbars when available",
            "weaknesses": "Still limited by normal human physiology and has no magic in this state"
        },
        "sources": [
            {"name": "The Eminence in Shadow Wiki", "host": "the-eminence-in-shadow.fandom.com", "title": "Cid Kagenou — Pre-Reincarnation", "url": "https://the-eminence-in-shadow.fandom.com/wiki/Cid_Kagenou", "kind": "lore"},
            {"name": "The Eminence in Shadow Wiki", "host": "the-eminence-in-shadow.fandom.com", "title": "Cid Kagenou — Chronology", "url": "https://the-eminence-in-shadow.fandom.com/wiki/Cid_Kagenou/Chronology", "kind": "lore"}
        ]
    },
    "satoru mikami": {
        "title": "Satoru Mikami",
        "summary": "Satoru Mikami is Rimuru Tempest's original human identity before reincarnation. He was an adult office worker with no consistently documented superhuman powers or comparable formal combat background before his death.",
        "stats": {
            "tier": "Ordinary human",
            "attack_potency": "Ordinary human",
            "durability": "Ordinary human",
            "speed": "Ordinary human reactions and movement",
            "stamina": "Ordinary adult human",
            "range": "Standard melee range",
            "intelligence": "Competent adult professional with normal practical reasoning",
            "powers_abilities": "No demonstrated supernatural abilities before reincarnation",
            "weaknesses": "Normal human physiology"
        },
        "sources": [
            {"name": "Tensei Shitara Slime Datta Ken Wiki", "host": "tensura.fandom.com", "title": "Satoru Mikami", "url": "https://tensura.fandom.com/wiki/Satoru_Mikami", "kind": "lore"}
        ]
    }
}

KNOWN_CHARACTER_FALLBACKS = {
    "kazuya kinoshita": {
        "title": "Kazuya Kinoshita",
        "summary": "Kazuya Kinoshita is the ordinary college-student protagonist of Rent-A-Girlfriend. He has no demonstrated supernatural combat system, superhuman transformation, or repeatable combat ability that would place him near powered battle-series characters.",
        "stats": {
            "tier": "10-B, ordinary human",
            "attack_potency": "Ordinary human level",
            "durability": "Ordinary human level",
            "speed": "Average human movement and reactions",
            "stamina": "Ordinary young adult human",
            "range": "Standard melee range",
            "intelligence": "Ordinary college-student intelligence with practical planning and social problem-solving",
            "powers_abilities": "No demonstrated supernatural combat abilities",
            "weaknesses": "Normal human physiology"
        },
        "sources": [
            {"name": "Rent-A-Girlfriend Wiki", "host": "kanojo-okarishimasu.fandom.com", "title": "Kazuya Kinoshita", "url": "https://kanojo-okarishimasu.fandom.com/wiki/Kazuya_Kinoshita", "kind": "lore"},
            {"name": "Wikipedia", "host": "en.wikipedia.org", "title": "Rent-A-Girlfriend", "url": "https://en.wikipedia.org/wiki/Rent-A-Girlfriend", "kind": "general"}
        ]
    },
    "saitama": {
        "title": "Saitama",
        "summary": "Saitama is the protagonist of One-Punch Man. For current-canon comparisons, Versus uses his strongest demonstrated manga feats rather than early-training or childhood keys.",
        "stats": {
            "tier": "At least 4-A at current demonstrated manga peak for community scaling purposes",
            "attack_potency": "Multi-Solar System level or higher at current demonstrated manga peak in community scaling profiles",
            "durability": "Comparable to his current demonstrated attack-power scaling",
            "speed": "Massively FTL+ reactions and combat speed at current demonstrated manga peak in community scaling profiles",
            "stamina": "Extremely high",
            "range": "Standard melee physically; vastly extended through shockwaves and high-end attacks",
            "intelligence": "Simple fighting style but exceptional combat instincts and adaptation",
            "powers_abilities": "Extreme physical statistics, accelerated growth during intense combat, shockwave generation and extraordinary resistance through raw durability",
            "weaknesses": "Often holds back and rarely begins fights at full effort"
        },
        "sources": [
            {"name": "One-Punch Man Wiki", "host": "onepunchman.fandom.com", "title": "Saitama", "url": "https://onepunchman.fandom.com/wiki/Saitama", "kind": "lore"},
            {"name": "VS Battles Wiki", "host": "vsbattles.fandom.com", "title": "Saitama", "url": "https://vsbattles.fandom.com/wiki/Saitama", "kind": "scaling"}
        ]
    },
    "mumen rider": {
        "title": "Mumen Rider",
        "summary": "Mumen Rider is the C-Class Rank 1 hero from One-Punch Man, known for courage and endurance rather than high-end destructive power.",
        "stats": {
            "tier": "9-B",
            "attack_potency": "Wall level at most in ordinary direct-combat scaling",
            "durability": "Wall level; exceptionally persistent but still a low-tier human hero by One-Punch Man standards",
            "speed": "Superhuman movement and reactions",
            "stamina": "Superhuman endurance and determination",
            "range": "Standard melee; several meters with bicycle-based attacks",
            "intelligence": "Average combat intelligence with strong hero instincts",
            "powers_abilities": "Skilled bicycle use, high pain tolerance, strong determination and basic hand-to-hand combat",
            "weaknesses": "Frequently challenges opponents far beyond his physical capabilities"
        },
        "sources": [
            {"name": "One-Punch Man Wiki", "host": "onepunchman.fandom.com", "title": "Mumen Rider", "url": "https://onepunchman.fandom.com/wiki/Mumen_Rider", "kind": "lore"},
            {"name": "VS Battles Wiki", "host": "vsbattles.fandom.com", "title": "Mumen Rider", "url": "https://vsbattles.fandom.com/wiki/Mumen_Rider", "kind": "scaling"}
        ]
    },
    "shibai otsutsuki": {
        "title": "Shibai Ōtsutsuki",
        "summary": "Shibai Ōtsutsuki is an Ōtsutsuki who repeatedly evolved through chakra fruits and eventually attained godhood, abandoning his physical body. His canon portrayal centers on Shinjutsu and the godhood-level Omnipotence attributed to an Ōtsutsuki of that state.",
        "stats": {
            "tier": "4-B; up to Low 2-C with Omnipotence depending on the sourced profile key",
            "attack_potency": "Solar System level physically by sourced scaling; potentially far higher through godhood-level Shinjutsu and Omnipotence depending on the profile key",
            "durability": "Solar System level by sourced physical scaling; physical-body durability is less central after godhood/transcendence",
            "stamina": "Superhuman to effectively irrelevant for godhood-level Shinjutsu depending on the state considered",
            "range": "Standard melee physically; potentially universal/reality-scale with Omnipotence depending on the sourced interpretation",
            "intelligence": "Extraordinary Genius with vast accumulated Ōtsutsuki knowledge and evolution",
            "powers_abilities": "Shinjutsu, Omnipotence, reality manipulation, creation, weather manipulation, divine techniques, resistance, higher-order existence interaction",
            "weaknesses": "Specific Shinjutsu may have activation or interaction conditions; do not automatically transfer every derivative cyborg ability to Shibai without source support"
        },
        "sources": [
            {"name": "Naruto Official", "host": "naruto-official.com", "title": "Boruto Database: Omnipotence", "url": "https://naruto-official.com/en/news/01_1691", "kind": "lore"},
            {"name": "Narutopedia", "host": "naruto.fandom.com", "title": "Shibai Ōtsutsuki", "url": "https://naruto.fandom.com/wiki/Shibai_%C5%8Ctsutsuki", "kind": "lore"},
            {"name": "VS Battles Wiki", "host": "vsbattles.fandom.com", "title": "Shibai Ōtsutsuki", "url": "https://vsbattles.fandom.com/wiki/Shibai_%C5%8Ctsutsuki", "kind": "scaling"}
        ]
    },
    "kishin asura": {
        "title": "Kishin Asura",
        "summary": "Asura is the Kishin and a major antagonist of Soul Eater. He is associated with madness, fear, soul-based abilities and overwhelming supernatural power within the Soul Eater setting.",
        "stats": {
            "tier": "Varies by sourced Soul Eater scaling and continuity interpretation",
            "attack_potency": "High-end supernatural scaling through the Soul Eater setting; use retrieved profile evidence when available",
            "durability": "High supernatural durability with soul-based and Kishin traits",
            "speed": "Superhuman to much higher combat/reaction speed depending on sourced profile",
            "stamina": "Extremely high supernatural stamina",
            "range": "Melee to large-scale supernatural range through madness and soul-based effects",
            "intelligence": "Experienced combatant and highly dangerous manipulator of fear and madness",
            "powers_abilities": "Madness manipulation, fear manipulation, soul manipulation, energy projection, flight, regeneration, supernatural perception, Kishin physiology and Vajra-related combat abilities depending on source",
            "weaknesses": "Profile details depend on manga/anime continuity and sourced interpretation"
        },
        "sources": [
            {"name": "Soul Eater Wiki", "host": "souleater.fandom.com", "title": "Asura", "url": "https://souleater.fandom.com/wiki/Asura", "kind": "lore"},
            {"name": "VS Battles Wiki", "host": "vsbattles.fandom.com", "title": "Kishin Asura", "url": "https://vsbattles.fandom.com/wiki/Kishin_Asura", "kind": "scaling"}
        ]
    },
    "akuto sai": {
        "title": "Akuto Sai",
        "summary": "Akuto Sai is the protagonist of Demon King Daimao. His strongest-version scaling is highly interpretation-sensitive because source discussions connect him to the Computer Gods, Formless Power, and higher metaphysical layers of the setting.",
        "stats": {
            "tier": "Interpretation-sensitive: conservative profile values vary; high-end cosmology arguments place Akuto far above conventional universal scaling",
            "attack_potency": "Interpretation-sensitive metaphysical and reality-affecting power at the high end; conservative direct-feat readings are substantially lower",
            "durability": "Extremely difficult to evaluate from a single tier line because immortality, regeneration, metaphysical existence and higher-order effects vary by interpretation",
            "speed": "Hypersonic and higher depending on state and source; speed is not treated as the core reason for a high-end Akuto verdict",
            "stamina": "Superhuman to potentially effectively inexhaustible depending on mana state and source interpretation",
            "range": "Melee to large-scale and metaphysical/reality-affecting ranges depending on the demonstrated ability and interpretation",
            "intelligence": "Gifted combatant and magic user with strong adaptive and strategic capability",
            "powers_abilities": "Magic, immortality, regeneration, reality warping, law manipulation, causality-related effects, metaphysical interaction, higher-order existence interaction and other supernatural abilities depending on the sourced interpretation",
            "weaknesses": "Scaling is highly interpretation-dependent; conservative and high-end readings can produce radically different matchup outcomes"
        },
        "sources": [
            {"name": "VS Battles Wiki", "host": "vsbattles.fandom.com", "title": "Akuto Sai", "url": "https://vsbattles.fandom.com/wiki/Akuto_Sai", "kind": "scaling"},
            {"name": "Demon King Daimao Wiki", "host": "ichibanushiro.fandom.com", "title": "Akuto Sai", "url": "https://ichibanushiro.fandom.com/wiki/Akuto_Sai", "kind": "lore"}
        ]
    },
    "cid kagenou": {
        "title": "Cid Kagenou",
        "summary": "Cid Kagenou, also known as Shadow, is the protagonist of The Eminence in Shadow. He reincarnates into a fantasy world and secretly builds Shadow Garden while pursuing his ideal of acting as an unseen power behind events.",
        "stats": {
            "tier": "9-B without magic; much higher with magic depending on the demonstrated form and source profile",
            "speed": "Superhuman combat ability without magic; substantially faster with magic depending on the demonstrated form and source profile",
            "stamina": "Superhuman",
            "range": "Melee to extended ranges with magic and sword techniques",
            "intelligence": "Highly skilled combatant with exceptional learning, analysis, and martial-arts ability",
            "powers_abilities": "Magic control, swordsmanship, martial arts, slime-body equipment manipulation, power mimicry/copying, healing and other techniques depending on the source profile",
            "weaknesses": "No major consistently documented weakness in the built-in fallback profile"
        },
        "sources": [
            {"name": "The Eminence in Shadow Wiki", "host": "the-eminence-in-shadow.fandom.com", "title": "Cid Kagenou", "url": "https://the-eminence-in-shadow.fandom.com/wiki/Cid_Kagenou", "kind": "lore"},
            {"name": "VS Battles Wiki", "host": "vsbattles.fandom.com", "title": "Cid Kagenou", "url": "https://vsbattles.fandom.com/wiki/Cid_Kagenou", "kind": "scaling"}
        ]
    },
    "rimuru tempest": {
        "title": "Rimuru Tempest",
        "summary": "Rimuru Tempest is the reincarnated protagonist of That Time I Got Reincarnated as a Slime, formerly the human Satoru Mikami. Rimuru develops from a slime into an increasingly powerful ruler and spiritual life-form across the story.",
        "stats": {
            "powers_abilities": "Absorption, analysis, regeneration, barriers, magic, resistances, spatial abilities and many additional skills depending on story progression",
            "intelligence": "Highly capable strategist supported by advanced analytical skills",
            "stamina": "Extremely high; slime physiology and later evolutions greatly reduce ordinary fatigue limitations"
        },
        "sources": [{"name": "Tensei Shitara Slime Datta Ken Wiki", "host": "tensura.fandom.com", "title": "Rimuru Tempest", "url": "https://tensura.fandom.com/wiki/Rimuru_Tempest", "kind": "lore"}]
    },
    "satoru gojo": {
        "title": "Satoru Gojo",
        "summary": "Satoru Gojo is a special-grade jujutsu sorcerer from Jujutsu Kaisen. His combat kit centers on Limitless and the Six Eyes, including the passive spatial defense Infinity, Cursed Technique Lapse: Blue, Cursed Technique Reversal: Red, Hollow Technique: Purple, Reverse Cursed Technique, and Domain Expansion: Unlimited Void.",
        "stats": {
            "tier": "At least High 7-C with Cursed Technique Reversal: Red; substantially higher with Hollow Technique: Purple depending on the sourced profile",
            "attack_potency": "Large Town level or higher with advanced Limitless techniques depending on the sourced profile",
            "durability": "Superhuman durability reinforced by cursed energy, Reverse Cursed Technique healing, and Infinity preventing ordinary contact-based attacks from reaching him",
            "speed": "Extremely high combat and reaction speed for the Jujutsu Kaisen setting; exact tier depends on the sourced profile",
            "stamina": "Superhuman, with exceptional cursed-energy efficiency due to the Six Eyes",
            "range": "Melee to hundreds of meters with Limitless and Domain Expansion depending on technique",
            "intelligence": "Genius sorcerer with exceptional combat analysis, technique mastery, improvisation, and domain expertise",
            "powers_abilities": "Limitless, Infinity, Six Eyes, Cursed Technique Lapse: Blue, Cursed Technique Reversal: Red, Hollow Technique: Purple, Reverse Cursed Technique, teleportation/spatial manipulation, barrier techniques, Domain Expansion: Unlimited Void",
            "notable_attacks": "Infinity, Blue, Red, Hollow Purple, Unlimited Void",
            "weaknesses": "Domain Expansion and extreme Reverse Cursed Technique use can create temporary technique burnout or resource pressure in specific circumstances"
        },
        "sources": [{"name": "Jujutsu Kaisen Wiki", "host": "jujutsu-kaisen.fandom.com", "title": "Satoru Gojo", "url": "https://jujutsu-kaisen.fandom.com/wiki/Satoru_Gojo", "kind": "lore"}]
    },
    "thanos": {
        "title": "Thanos",
        "summary": "Thanos is the Mad Titan of Marvel's mainline Earth-616 continuity, an Eternal mutant known for immense physical power, cosmic-energy manipulation, durability, intelligence and repeated quests for greater cosmic power.",
        "stats": {
            "tier": "Extremely high cosmic-level scaling in mainline Marvel profiles; special artifacts such as the Infinity Gauntlet are separate loadouts",
            "attack_potency": "Cosmic-class physical and energy attacks depending on the sourced era and profile",
            "durability": "Extremely high cosmic durability and resistance",
            "speed": "Superhuman to cosmic combat and reaction scaling depending on the source profile",
            "stamina": "Extremely high",
            "range": "Melee to long-range cosmic energy projection",
            "intelligence": "Genius strategist, scientist and experienced cosmic combatant",
            "powers_abilities": "Titanian Eternal physiology, cosmic energy manipulation, telepathy, force fields, matter/energy effects, resistances and advanced technology depending on source",
            "weaknesses": "Special artifacts and temporary empowered states are not part of standard equipment unless explicitly selected"
        },
        "sources": [
            {"name": "Marvel Database", "host": "marvel.fandom.com", "title": "Thanos (Earth-616)", "url": "https://marvel.fandom.com/wiki/Thanos_(Earth-616)", "kind": "lore"},
            {"name": "VS Battles Wiki", "host": "vsbattles.fandom.com", "title": "Thanos (Marvel Comics)", "url": "https://vsbattles.fandom.com/wiki/Thanos_(Marvel_Comics)", "kind": "scaling"}
        ]
    },
    "osamu dazai": {
        "title": "Osamu Dazai",
        "summary": "Osamu Dazai is a Bungo Stray Dogs character whose signature ability, No Longer Human, nullifies supernatural Abilities through physical contact. In cross-verse matchups Versus treats that nullification as conditional rather than automatically universal.",
        "stats": {
            "tier": "9-B / 7-C depending on sourced profile key or equipment",
            "speed": "Hypersonic combat/reaction scaling depending on sourced profile",
            "range": "Standard melee range normally; extended range with conventional weapons when equipped",
            "intelligence": "Genius strategist and manipulator",
            "powers_and_abilities": "No Longer Human, power nullification by physical contact, high intelligence and conventional combat skills",
            "weaknesses": "No Longer Human requires physical contact with the ability or ability user; cross-verse power-system equivalence is not assumed automatically"
        },
        "sources": [
            {"name": "VS Battles Wiki", "host": "vsbattles.fandom.com", "title": "Osamu Dazai", "url": "https://vsbattles.fandom.com/wiki/Osamu_Dazai", "kind": "scaling"}
        ]
    },
    "doctor doom": {
        "title": "Doctor Doom",
        "summary": "Doctor Doom, Victor von Doom, is Marvel's ruler of Latveria and one of its foremost scientific and mystical geniuses. His standard matchup profile combines powered armor, advanced technology, sorcery, strategy and numerous contingency tools.",
        "stats": {
            "tier": "Varies heavily with armor, magic, preparation and temporary power sources; standard Doom is kept separate from special godlike forms",
            "attack_potency": "High-end armor, technology and sorcery provide many offensive options depending on the sourced profile",
            "durability": "Powered armor, force fields and magic provide substantial protection",
            "speed": "Enhanced reactions and combat performance through armor, magic and technology",
            "stamina": "High with armor and mystical support",
            "range": "Melee to long-range through energy weapons, magic and technology",
            "intelligence": "Extraordinary scientific and magical genius, strategist and inventor",
            "powers_abilities": "Powered armor, force fields, energy manipulation, sorcery, teleportation, time technology, power absorption or mimicry in some situations, mind-affecting technology and extensive preparation options",
            "weaknesses": "Power varies strongly by equipment, preparation and temporary stolen or granted powers"
        },
        "sources": [
            {"name": "Marvel Database", "host": "marvel.fandom.com", "title": "Victor von Doom (Earth-616)", "url": "https://marvel.fandom.com/wiki/Victor_von_Doom_(Earth-616)", "kind": "lore"},
            {"name": "VS Battles Wiki", "host": "vsbattles.fandom.com", "title": "Doctor Doom", "url": "https://vsbattles.fandom.com/wiki/Doctor_Doom", "kind": "scaling"}
        ]
    },
    "anos voldigoad": {
        "title": "Anos Voldigoad",
        "summary": "Anos Voldigoad is the reincarnated Demon King of Tyranny and protagonist of The Misfit of Demon King Academy. His abilities center on exceptionally powerful magic, resurrection, destruction, source-related techniques and specialized magical eyes and weapons.",
        "stats": {"powers_abilities": "High-level magic, resurrection, destruction, source manipulation, magical eyes and Venuzdonoa depending on version/source"},
        "sources": [{"name": "The Misfit of Demon King Academy Wiki", "host": "maou-gakuin.fandom.com", "title": "Anos Voldigoad", "url": "https://maou-gakuin.fandom.com/wiki/Anos_Voldigoad", "kind": "lore"}]
    }
}

def builtin_character(query: str, mode: str = "all_fully_adapted"):
    query = resolve_character_name(query)
    raw = norm(query)
    canonical_name = resolve_character_name(query)
    if mode == "pre_reincarnation":
        pre_name = MODE_QUERY_OVERRIDES.get((norm(canonical_name), mode), MODE_QUERY_OVERRIDES.get((raw, mode), canonical_name))
        pre_data = PRE_REINCARNATION_FALLBACKS.get(norm(pre_name))
        if pre_data:
            return Character(query=query, title=pre_data["title"], summary=pre_data.get("summary", ""), image=None, stats=dict(pre_data.get("stats", {})), sources=list(pre_data.get("sources", [])), scraped_at=int(time.time()), canon=canon_policy_for(query, mode))
    canonical = norm(canonical_name)
    data = KNOWN_CHARACTER_FALLBACKS.get(canonical)
    if not data:
        return None
    return Character(query=query, title=data["title"], summary=data.get("summary", ""), image=None, stats=dict(data.get("stats", {})), sources=list(data.get("sources", [])), scraped_at=int(time.time()), canon=canon_policy_for(query, mode))


THEORY_EFFECT_LABELS = {
    "auto": "Auto-detected",
    "resources": "Unlimited resources / stamina",
    "reality": "Reality / world influence",
    "outcome": "Outcome / world-obedience control",
    "power": "Raw power",
    "speed": "Speed",
    "durability": "Durability / defense",
    "hax": "Special ability / hax",
    "immortality": "Immortality / survival",
    "fate": "Fate / probability / narrative influence",
    "broad": "Broad power amplification",
    "other": "Other matchup advantage",
}

THEORY_STRENGTHS = {
    "possible": ("Possible", 0.55),
    "likely": ("Likely", 0.9),
    "assume_true": ("Assume true", 1.45),
    "decisive": ("Decisive if relevant", 3.25),
}

THEORY_PATTERNS = [
    ("resources", ("unlimited mana", "infinite mana", "endless mana", "limitless mana", "unlimited energy", "infinite energy", "endless stamina", "unlimited stamina")),
    ("outcome", ("world bends to his will", "world bends to her will", "world bends to their will", "world bends to his favor", "world bends to her favor", "world bends to their favor", "reality bends to his will", "reality bends to her will", "reality bends to their will", "reality favors him", "reality favors her", "reality favors them", "whatever he wants happens", "whatever she wants happens", "whatever they want happens", "the world obeys him", "the world obeys her", "the world obeys them")),
    ("reality", ("reality bends", "world bends", "reality warp", "reality warping", "bend reality", "will becomes reality", "world obeys", "reality obeys")),
    ("speed", ("infinite speed", "immeasurable speed", "irrelevant speed", "unlimited speed")),
    ("power", ("infinite power", "unlimited power", "limitless power", "infinite attack", "boundless strength")),
    ("durability", ("invulnerable", "indestructible", "infinite durability", "cannot be harmed")),
    ("immortality", ("immortal", "immortality", "cannot die", "always revives", "resurrect")),
    ("fate", ("fate", "probability", "plot armor", "narrative", "destiny", "luck", "story bends")),
    ("hax", ("concept", "instant death", "existence erasure", "causality", "time stop", "law manipulation", "soul manipulation", "mind control")),
    ("broad", ("omnipotent", "boundless", "no limits", "limitless", "all powerful")),
]

def classify_theory_effects(claim: str, effect: str = "auto") -> list[str]:
    t = norm(claim)
    found = []
    if effect in THEORY_EFFECT_LABELS and effect != "auto":
        found.append(effect)
    for kind, words in THEORY_PATTERNS:
        if any(w in t for w in words) and kind not in found:
            found.append(kind)
    return found or ["other"]

def classify_theory(claim: str, effect: str = "auto") -> str:
    return classify_theory_effects(claim, effect)[0]

def sanitize_theories(items):
    out = []
    for item in items or []:
        if not isinstance(item, dict):
            continue
        claim = clean_text(item.get("claim", ""))[:500]
        if not claim:
            continue
        target = item.get("target", "a")
        target_name = clean_text(item.get("target_name", ""))[:160]
        if isinstance(target, str) and target.startswith("name:"):
            target_name = clean_text(target[5:])[:160]
            target = "name"
        if target not in {"a", "b", "both", "name"}:
            target = "name" if target_name else "a"
        strength = item.get("strength", "assume_true")
        if strength not in THEORY_STRENGTHS:
            strength = "assume_true"
        requested_effect = item.get("effect", "auto")
        effects = classify_theory_effects(claim, requested_effect)
        out.append({"target": target, "target_name": target_name, "claim": claim, "effect": effects[0], "effects": effects, "strength": strength})
    return out[:12]

def theory_name_matches(target_name: str, char: Character) -> bool:
    wanted = norm(target_name)
    if not wanted:
        return False
    candidates = [char.title, char.query, char.canon.get("version", "") if isinstance(char.canon, dict) else ""]
    for candidate in candidates:
        value = norm(candidate)
        if not value:
            continue
        if wanted == value or wanted in value or value in wanted:
            return True
        wanted_tokens = {x for x in wanted.split() if len(x) > 2}
        value_tokens = {x for x in value.split() if len(x) > 2}
        if wanted_tokens and len(wanted_tokens & value_tokens) >= min(2, len(wanted_tokens)):
            return True
    return False

def theory_target_sides(item: dict, a: Character, b: Character) -> set[str]:
    target = item.get("target", "a")
    if target == "both":
        return {"a", "b"}
    if target in {"a", "b"}:
        return {target}
    if target == "name":
        sides = set()
        name = item.get("target_name", "")
        if theory_name_matches(name, a):
            sides.add("a")
        if theory_name_matches(name, b):
            sides.add("b")
        return sides
    return set()

def theory_weight(effect: str, strength: str, mode: str) -> float:
    base = {"resources": .7, "reality": 1.8, "outcome": 4.5, "power": 1.2, "speed": 1.0, "durability": 1.0, "hax": 1.3, "immortality": 1.05, "fate": 1.2, "broad": 1.7, "other": .5}.get(effect, .5)
    mult = THEORY_STRENGTHS.get(strength, THEORY_STRENGTHS["assume_true"])[1]
    if mode_has(mode, "no_hax") and effect in {"reality", "outcome", "hax", "immortality", "fate", "broad"}:
        return 0.0
    if mode_has(mode, "equal_stats") and effect in {"power", "speed", "durability"}:
        return 0.0
    if mode_has(mode, "equal_speed") and effect == "speed":
        return 0.0
    if mode_has(mode, "hax_only") and effect in {"resources", "power", "speed", "durability"}:
        return 0.0
    return round(base * mult, 3)

def apply_theories(base_cmp: dict, a: Character, b: Character, theories, mode: str):
    theories = sanitize_theories(theories)
    result = dict(base_cmp)
    result["canon_winner"] = base_cmp["winner"]
    result["canon_score"] = dict(base_cmp["score"])
    result["theories"] = []
    result["theory_override"] = None
    if not theories:
        return result
    sa = float(base_cmp["score"]["a"])
    sb = float(base_cmp["score"]["b"])
    overrides = []
    for item in theories:
        effects = item.get("effects") or [item.get("effect", "other")]
        total = 0.0
        for effect in effects:
            total += theory_weight(effect, item["strength"], mode)
        sides = theory_target_sides(item, a, b)
        if "a" in sides:
            sa += total
        if "b" in sides:
            sb += total
        active_outcome = "outcome" in effects and theory_weight("outcome", item["strength"], mode) > 0
        if active_outcome and item["strength"] in {"assume_true", "decisive"} and len(sides) == 1:
            overrides.append(next(iter(sides)))
        labels = [THEORY_EFFECT_LABELS.get(e, e) for e in effects]
        result["theories"].append({**item, "weight": round(total, 3), "effect_label": " + ".join(labels), "strength_label": THEORY_STRENGTHS[item["strength"]][0]})
    unique_overrides = set(overrides)
    if len(unique_overrides) == 1:
        side = next(iter(unique_overrides))
        winner = a.title if side == "a" else b.title
        result["theory_override"] = {"side": side, "winner": winner, "reason": "An assumed-true outcome/world-obedience theory says the matchup itself bends to that character's will."}
    elif abs(sa - sb) < .75:
        winner = "Inconclusive"
    else:
        winner = a.title if sa > sb else b.title
    result["winner"] = winner
    result["score"] = {"a": round(sa, 2), "b": round(sb, 2)}
    result["theory_changed_verdict"] = winner != base_cmp["winner"]
    return result


def disputed_scaling_profile(char: Character):
    keys = [norm(char.title), norm(char.query)]
    for key in keys:
        canonical = norm(CHARACTER_ALIASES.get(key, key))
        if canonical in DISPUTED_SCALING_PROFILES:
            return DISPUTED_SCALING_PROFILES[canonical]
    return None

def tier_score(text: str | None):
    if not text:
        return None
    value = clean_text(text).lower().replace("possibly", "").replace("likely", "")
    if "1-s" in value or "extraversal" in value:
        return len(TIER_ORDER) + 2
    if "high outerversal" in value:
        return len(TIER_ORDER) + 1
    if "outerversal" in value:
        return len(TIER_ORDER)
    matches = []
    for index, tier in sorted(enumerate(TIER_ORDER), key=lambda item: len(item[1]), reverse=True):
        pattern = rf"(?<![\w-]){re.escape(tier)}(?![\w-])"
        for hit in re.finditer(pattern, value):
            prefix = value[max(0, hit.start() - 5):hit.start()]
            if not tier.startswith("low ") and prefix.endswith("low "):
                continue
            if not tier.startswith("high ") and prefix.endswith("high "):
                continue
            matches.append(index)
    return max(matches) if matches else None


def tier_compare(a_text: str | None, b_text: str | None):
    a_score = tier_score(a_text)
    b_score = tier_score(b_text)
    if a_score is None or b_score is None:
        return "tie", a_score, b_score
    if a_score > b_score:
        return "a", a_score, b_score
    if b_score > a_score:
        return "b", a_score, b_score
    return "tie", a_score, b_score


assert tier_score("3-A") > tier_score("6-A") > tier_score("7-B") > tier_score("7-C") > tier_score("9-B")
assert tier_compare("7-B / At least 6-A, 3-A", "9-B / 7-C")[0] == "a"


def speed_components(text: str | None):
    if not text:
        return {"movement": None, "reaction": None, "overall": None, "mixed": False}
    levels = ["immobile", "below average human", "average human", "athletic human", "peak human", "superhuman", "subsonic", "transonic", "supersonic", "hypersonic", "massively hypersonic", "relativistic", "lightspeed", "speed of light", "faster than light", "ftl", "massively ftl", "infinite", "immeasurable", "irrelevant"]
    s = clean_text(text).lower()
    hits = []
    for i, label in enumerate(levels):
        for m in re.finditer(rf"(?<![\w-]){re.escape(label)}(?![\w-])", s):
            hits.append((m.start(), i, label))
    hits.sort()
    if not hits:
        return {"movement": None, "reaction": None, "overall": None, "mixed": False}
    reaction_words = ("reaction", "reactions", "perception", "perceive", "thought", "processing", "attack speed")
    reaction_hits = []
    movement_hits = []
    for pos, score, label in hits:
        window = s[max(0, pos - 55):min(len(s), pos + len(label) + 55)]
        if any(word in window for word in reaction_words):
            reaction_hits.append(score)
        else:
            movement_hits.append(score)
    movement = movement_hits[0] if movement_hits else None
    reaction = max(reaction_hits) if reaction_hits else None
    overall = max(x for x in [movement, reaction] if x is not None)
    mixed = movement is not None and reaction is not None and movement != reaction
    return {"movement": movement, "reaction": reaction, "overall": overall, "mixed": mixed}


def speed_score(text: str | None):
    return speed_components(text).get("overall")


def compare_speed_text(a_text: str | None, b_text: str | None):
    a = speed_components(a_text)
    b = speed_components(b_text)
    votes = []
    for key in ("movement", "reaction"):
        av, bv = a.get(key), b.get(key)
        if av is None or bv is None or av == bv:
            continue
        votes.append("a" if av > bv else "b")
    if votes and all(v == votes[0] for v in votes):
        return votes[0], a, b
    if len(votes) == 1:
        key = "movement" if a.get("movement") is not None and b.get("movement") is not None else "reaction"
        av, bv = a.get(key), b.get(key)
        if av is not None and bv is not None and abs(av - bv) >= 2:
            return votes[0], a, b
    return "tie", a, b

def combat_skill_score(char: Character):
    text = " ".join(str(char.stats.get(k, "")) for k in ("intelligence", "powers_abilities", "powers_and_abilities", "notable_attacks", "equipment", "stamina")).lower()
    score = 0.0
    strong = ("multiple martial arts", "numerous martial arts", "years of training", "years of martial", "highly skilled combatant", "exceptional learning", "combat analysis")
    styles = ("karate", "mixed martial arts", "wrestling", "grappling", "fencing", "kendo", "boxing", "judo", "jujutsu", "swordsmanship")
    for phrase in strong:
        if phrase in text:
            score += 1.25
    style_hits = sum(1 for x in styles if x in text)
    score += min(4.0, style_hits * 0.65)
    if "ordinary adult" in text or "normal practical reasoning" in text:
        score += 0.1
    if "no demonstrated" in text and "combat" in text:
        score -= 0.5
    return round(max(0.0, score), 2)

def ordinal_text_score(value, groups):
    text = clean_text(str(value or "")).lower()
    if not text:
        return None
    best = None
    for score, phrases in groups:
        if any(p in text for p in phrases):
            best = score if best is None else max(best, score)
    return best


def stamina_score(char: Character):
    return ordinal_text_score(char.stats.get("stamina"), [
        (7, ("infinite", "limitless", "never tires", "doesn't get tired", "does not get tired")),
        (6, ("extremely high", "immense", "vast stamina")),
        (5, ("superhuman", "very high", "enhanced")),
        (3, ("athletic", "trained human", "high human")),
        (2, ("average", "normal human", "ordinary")),
        (1, ("below average", "poor stamina", "limited stamina")),
    ])


def intelligence_score(char: Character):
    return ordinal_text_score(char.stats.get("intelligence"), [
        (8, ("nigh-omniscient", "omniscient")),
        (7, ("extraordinary genius", "supergenius", "super genius")),
        (6, ("genius", "master strategist", "mastermind")),
        (5, ("gifted", "highly intelligent", "highly skilled")),
        (4, ("above average", "experienced strategist", "combat analysis")),
        (2, ("average", "normal intelligence", "ordinary")),
        (1, ("below average", "low intelligence")),
    ])


def range_score(char: Character):
    return ordinal_text_score(char.stats.get("range"), [
        (10, ("outerversal", "hyperversal", "complex multiversal", "multiversal", "interdimensional")),
        (9, ("universal", "galactic", "stellar")),
        (8, ("planetary", "planet level")),
        (7, ("thousands of kilometers", "thousands of kilometres")),
        (6, ("hundreds of kilometers", "hundreds of kilometres")),
        (5, ("tens of kilometers", "tens of kilometres", "kilometers", "kilometres")),
        (4, ("hundreds of meters", "hundreds of metres")),
        (3, ("meters", "metres", "several meters", "several metres")),
        (1, ("melee", "standard melee")),
    ])


def survivability_score(char: Character):
    text = clean_text(" ".join([char.stats.get("powers_abilities", ""), char.stats.get("powers_and_abilities", ""), char.stats.get("durability", ""), char.stats.get("stamina", ""), char.summary or ""])).lower()
    score = 0.0
    for phrase, value in (("nonexistent physiology", 3.0), ("information existence", 2.8), ("higher-dimensional existence", 2.5), ("immortality", 2.0), ("resurrection", 1.8), ("regeneration", 1.5), ("adaptation", 1.0), ("intangibility", 0.8), ("forcefield", 0.6), ("barrier", 0.6)):
        if phrase in text:
            score += value
    return round(score, 2)


def ability_terms(char: Character):
    text = clean_text(" ".join([
        char.stats.get("powers_and_abilities", ""),
        char.stats.get("powers_abilities", ""),
        char.stats.get("notable_attacks", ""),
        char.stats.get("standard_equipment", ""),
        char.stats.get("weaknesses", ""),
        char.summary or "",
    ])).lower()
    found = [p for p in POWER_TERMS if p in text]
    aliases = {
        "ciel": ("analysis", "adaptation", "resistance"),
        "azathoth": ("absorption", "spatial manipulation", "void manipulation"),
        "turn null": ("energy manipulation", "void manipulation", "destruction"),
        "imaginary space": ("spatial manipulation", "absorption", "sealing"),
        "information particle": ("information manipulation", "information existence"),
        "digital nature": ("information existence", "information manipulation"),
        "digital lifeform": ("information existence", "information manipulation"),
        "beelzebuth": ("absorption", "analysis"),
        "formless power": ("metaphysical", "reality warping", "law manipulation"),
        "computer gods": ("metaphysical", "law manipulation", "reality warping"),
        "formless": ("metaphysical",),
        "omnipotence": ("reality warping", "reality manipulation", "creation", "metaphysical"),
        "shinjutsu": ("reality manipulation", "metaphysical"),
        "infinity": ("barrier", "spatial manipulation", "defense"),
        "limitless": ("spatial manipulation", "control"),
        "six eyes": ("analysis", "perception"),
        "unlimited void": ("domain expansion", "information manipulation", "control"),
        "hollow purple": ("destruction", "offense"),
        "reverse cursed technique": ("regeneration", "healing"),
    }
    for phrase, mapped in aliases.items():
        if phrase in text:
            for item in mapped:
                if item not in found:
                    found.append(item)
    title = norm(char.title)
    medium = norm((char.canon or {}).get("medium", ""))
    source = norm((char.canon or {}).get("source", ""))
    supplemental = []
    if title == "rimuru tempest" and ("light novel" in medium or "light novel" in source):
        supplemental = ["analysis", "adaptation", "resistance", "regeneration", "immortality", "absorption", "spatial manipulation", "void manipulation", "information manipulation", "information existence", "barrier", "sealing", "destruction"]
    elif title == "akuto sai":
        supplemental = ["immortality", "regeneration"]
    elif title == "shibai otsutsuki":
        supplemental = ["reality warping", "reality manipulation", "creation", "metaphysical", "resistance"]
    elif title == "osamu dazai":
        supplemental = ["power nullification"]
    for item in supplemental:
        if item not in found:
            found.append(item)
    return found


def named_ability_terms(char: Character):
    text = clean_text(" ".join([
        char.stats.get("powers_and_abilities", ""),
        char.stats.get("powers_abilities", ""),
        char.stats.get("notable_attacks", ""),
        char.summary or "",
    ])).lower()
    names = []
    known = [
        ("ciel", "Ciel"), ("azathoth", "Azathoth"), ("turn null", "Turn Null"), ("imaginary space", "Imaginary Space"),
        ("beelzebuth", "Beelzebuth"), ("formless power", "Formless Power"), ("computer gods", "Computer Gods"),
        ("instant death", "Instant Death"), ("omnipotence", "Omnipotence"), ("shinjutsu", "Shinjutsu"), ("no longer human", "No Longer Human"), ("venu zdonoa", "Venuzdonoa"), ("venuzdonoa", "Venuzdonoa")
    ]
    for phrase, label in known:
        if phrase in text and label not in names:
            names.append(label)
    title = norm(char.title)
    medium = norm((char.canon or {}).get("medium", ""))
    source = norm((char.canon or {}).get("source", ""))
    if title == "rimuru tempest" and ("light novel" in medium or "light novel" in source):
        for label in ("Ciel", "Azathoth", "Turn Null", "Imaginary Space"):
            if label not in names:
                names.append(label)
    if title == "akuto sai":
        for label in ("Formless Power", "Computer Gods"):
            if label not in names:
                names.append(label)
    if title == "shibai otsutsuki":
        for label in ("Omnipotence", "Shinjutsu"):
            if label not in names:
                names.append(label)
    if title == "osamu dazai" and "No Longer Human" not in names:
        names.append("No Longer Human")
    return names


def ability_quality_summary(char: Character):
    profile = ability_profile(char)
    parts = []
    for label, key in (("offense", "offensive"), ("bypass", "bypass"), ("control", "control"), ("defense", "defensive")):
        count = len(profile[key])
        if count:
            parts.append(f"{count} {label}")
    names = named_ability_terms(char)
    if names:
        parts.append("named: " + ", ".join(names[:4]))
    return ", ".join(parts) if parts else "No clearly structured ability categories recognized"


def ability_profile(char: Character):
    terms = set(ability_terms(char))
    offensive = {"instant death", "death manipulation", "existence erasure", "soul manipulation", "conceptual", "conceptual manipulation", "conceptual destruction", "causality", "law manipulation", "mind manipulation", "sealing", "reality warping", "reality manipulation", "time stop", "nullification", "power nullification", "absorption", "void manipulation", "information manipulation", "fate manipulation"}
    defensive = {"regeneration", "immortality", "intangibility", "barrier", "forcefield", "resistance", "adaptation", "acausality", "nonexistent physiology", "higher-dimensional existence", "information existence"}
    control = {"time manipulation", "time stop", "space-time manipulation", "spatial manipulation", "probability", "law manipulation", "causality", "reality warping", "reality manipulation", "mind manipulation", "sealing", "fate manipulation", "narrative manipulation"}
    bypass = {"instant death", "death manipulation", "immortality negation", "regeneration negation", "resurrection negation", "existence erasure", "soul manipulation", "conceptual", "conceptual manipulation", "conceptual destruction", "nullification", "power nullification", "causality", "law manipulation", "information manipulation", "void manipulation"}
    utility = terms - offensive - defensive - control - bypass
    return {
        "terms": terms,
        "offensive": terms & offensive,
        "defensive": terms & defensive,
        "control": terms & control,
        "bypass": terms & bypass,
        "utility": utility,
    }


def resistance_profile(char: Character):
    text = clean_text(" ".join([
        char.stats.get("powers_and_abilities", ""),
        char.stats.get("powers_abilities", ""),
        char.stats.get("weaknesses", ""),
        char.summary or "",
    ])).lower()
    resisted = set()
    mapping = {
        "death": ("resistance to death", "death manipulation resistance", "immune to death", "immunity to death", "resistance to instant death"),
        "soul": ("resistance to soul", "soul manipulation resistance"),
        "mind": ("resistance to mind", "mind manipulation resistance"),
        "time": ("resistance to time", "time manipulation resistance", "time stop resistance"),
        "causality": ("resistance to causality", "causality manipulation resistance"),
        "concept": ("resistance to conceptual", "conceptual manipulation resistance", "resistance to conceptual destruction"),
        "existence": ("resistance to existence erasure", "existence erasure resistance"),
        "reality": ("resistance to reality warping", "reality warping resistance"),
        "information": ("resistance to information manipulation", "information manipulation resistance"),
        "fate": ("resistance to fate manipulation", "fate manipulation resistance"),
        "law": ("resistance to law manipulation", "law manipulation resistance"),
        "void": ("resistance to void manipulation", "void manipulation resistance"),
        "sealing": ("resistance to sealing", "sealing resistance"),
    }
    for key, phrases in mapping.items():
        if any(x in text for x in phrases):
            resisted.add(key)
    return resisted

def lethal_hax_profile(char: Character):
    text = clean_text(" ".join([
        char.title or "",
        char.query or "",
        char.stats.get("powers_and_abilities", ""),
        char.stats.get("notable_attacks", ""),
        char.stats.get("attack_potency", ""),
        char.summary or "",
    ])).lower()
    yogiri = "yogiri" in text or "takatou" in text or "takato" in text
    instant = "instant death" in text or "death manipulation" in text or yogiri
    immortality_bypass = any(x in text for x in ("immortality negation", "negate immortality", "resurrection negation", "regeneration negation", "already dead", "concept of death does not apply")) or yogiri
    conceptual = any(x in text for x in ("conceptual destruction", "conceptual", "existence erasure")) or yogiri
    remote = any(x in text for x in ("different plane", "true form", "avatar", "interdimensional", "complex multiversal")) or yogiri
    irreversible = any(x in text for x in ("irreversible", "time reversal", "cannot be revived", "permanent death")) or yogiri
    intent_reactive = any(x in text for x in ("killing intent", "danger", "automatically", "automatic", "without any sort of limitations")) or yogiri
    score = sum((instant, immortality_bypass, conceptual, remote, irreversible, intent_reactive))
    return {"instant": instant, "immortality_bypass": immortality_bypass, "conceptual": conceptual, "remote": remote, "irreversible": irreversible, "intent_reactive": intent_reactive, "score": score, "yogiri": yogiri}


def lethal_hax_resistance(char: Character):
    text = clean_text(" ".join([
        char.stats.get("powers_and_abilities", ""),
        char.stats.get("powers_abilities", ""),
        char.stats.get("weaknesses", ""),
        char.summary or "",
    ])).lower()
    keys = ("resistance to death manipulation", "resistance to instant death", "death manipulation resistance", "immune to instant death", "immunity to instant death", "resistance to conceptual destruction")
    return any(k in text for k in keys)


def raw_stat_text(text: str | None):
    if not text:
        return None
    value = clean_text(text)
    chunks = [p.strip() for p in re.split(r"\s*[|.;]\s*", value) if p.strip()]
    physical = []
    for chunk in chunks:
        low = chunk.lower()
        if "physically" in low:
            pos = low.index("physically") + len("physically")
            physical.append(chunk[:pos].strip(" ,;-"))
    if physical:
        return " | ".join(dict.fromkeys(x for x in physical if x)) or None
    kept = []
    blocker = r"(?:power|powers|abilities|ability|instant death|summoning|reality warping|existence erasure|conceptual manipulation|causality manipulation|law manipulation|death manipulation)"
    for chunk in chunks:
        low = chunk.lower()
        m = re.search(rf"\b(?:with|using|via|through)\s+(?:(?:his|her|their|the)\s+)?{blocker}\b", chunk, re.I)
        if m:
            prefix = chunk[:m.start()].strip(" ,;-")
            prefix = re.sub(r"(?:,?\s*(?:at least\s+|high\s+|low\s+)?\d-[A-C]\s*)$", "", prefix, flags=re.I).strip(" ,;-")
            if prefix:
                kept.append(prefix)
            continue
        if not re.search(r"\b(?:instant death|reality warping|existence erasure|conceptual manipulation|causality manipulation|law manipulation|death manipulation)\b", low, re.I):
            kept.append(chunk)
    result = " | ".join(dict.fromkeys(x for x in kept if x))
    return result or None


def stat_value(char: Character, key: str, mode: str):
    value = char.stats.get(key)
    if not usable_stat(key, value):
        return None
    if mode_has(mode, "no_hax") and key in {"tier", "attack_potency", "durability", "speed"}:
        return raw_stat_text(value) or value
    return value



def source_diversity_score(char: Character) -> float:
    sources = char.sources or []
    hosts = {clean_text(x.get("host", "")) for x in sources if clean_text(x.get("host", ""))}
    kinds = {clean_text(x.get("kind", "")) for x in sources if clean_text(x.get("kind", ""))}
    score = 0.0
    if len(hosts) >= 2:
        score += 0.035
    if "scaling" in kinds and ("lore" in kinds or "general" in kinds):
        score += 0.025
    return score

def compare_chars(a: Character, b: Character, mode: str = "all_fully_adapted"):
    axes = []
    score_a = score_b = 0.0
    reliable_wins = {"a": [], "b": []}
    uncertain_axes = []

    def add_axis(name, av, bv, sa=None, sb=None, weight=1.0, reliable=True):
        nonlocal score_a, score_b
        winner = "tie"
        if sa is not None and sb is not None:
            if sa > sb:
                winner = "a"
                score_a += weight
            elif sb > sa:
                winner = "b"
                score_b += weight
            else:
                score_a += weight / 2
                score_b += weight / 2
        if winner in {"a", "b"} and reliable:
            reliable_wins[winner].append(name)
        elif winner == "tie" and (sa is None or sb is None):
            uncertain_axes.append(name)
        axes.append({"name": name, "a": av or "Unknown", "b": bv or "Unknown", "winner": winner, "reliable": reliable})

    if not (mode_has(mode, "equal_stats") or mode_has(mode, "hax_only")):
        at, bt = stat_value(a, "tier", mode), stat_value(b, "tier", mode)
        aa_p, bb_p = stat_value(a, "attack_potency", mode), stat_value(b, "attack_potency", mode)
        ad, bd = stat_value(a, "durability", mode), stat_value(b, "durability", mode)
        tier_winner, tier_a, tier_b = tier_compare(at, bt)
        add_axis("Tier", at, bt, tier_a, tier_b, 2.5)
        add_axis("Attack Potency", aa_p, bb_p, tier_score(aa_p), tier_score(bb_p), 2.25)
        add_axis("Durability", ad, bd, tier_score(ad), tier_score(bd), 2.0)

    if not (mode_has(mode, "equal_speed") or mode_has(mode, "equal_stats") or mode_has(mode, "hax_only")):
        asp, bsp = stat_value(a, "speed", mode), stat_value(b, "speed", mode)
        speed_winner, a_speed, b_speed = compare_speed_text(asp, bsp)
        if speed_winner == "a":
            score_a += 1.35
            reliable_wins["a"].append("Speed")
        elif speed_winner == "b":
            score_b += 1.35
            reliable_wins["b"].append("Speed")
        else:
            uncertain_axes.append("Speed")
        axes.append({"name": "Speed", "a": asp or "Unknown", "b": bsp or "Unknown", "winner": speed_winner, "reliable": speed_winner != "tie", "components": {"a": a_speed, "b": b_speed}})
    elif mode_has(mode, "equal_speed"):
        axes.append({"name": "Speed", "a": "Equalized", "b": "Equalized", "winner": "tie", "reliable": True})

    skill_a, skill_b = combat_skill_score(a), combat_skill_score(b)
    if not mode_has(mode, "hax_only") and (skill_a > 0 or skill_b > 0):
        add_axis("Combat skill", a.stats.get("intelligence") or a.stats.get("powers_abilities") or a.stats.get("powers_and_abilities"), b.stats.get("intelligence") or b.stats.get("powers_abilities") or b.stats.get("powers_and_abilities"), skill_a, skill_b, 1.4, True)

    if not mode_has(mode, "hax_only"):
        sta, stb = stamina_score(a), stamina_score(b)
        if sta is not None and stb is not None and abs(sta - stb) >= 2:
            add_axis("Stamina / resources", a.stats.get("stamina"), b.stats.get("stamina"), sta, stb, 0.7, True)
        inta, intb = intelligence_score(a), intelligence_score(b)
        if inta is not None and intb is not None and abs(inta - intb) >= 2:
            add_axis("Intelligence / analysis", a.stats.get("intelligence"), b.stats.get("intelligence"), inta, intb, 0.65, True)
        rga, rgb = range_score(a), range_score(b)
        if rga is not None and rgb is not None and abs(rga - rgb) >= 2:
            add_axis("Range", a.stats.get("range"), b.stats.get("range"), rga, rgb, 0.55, True)
        sva, svb = survivability_score(a), survivability_score(b)
        if abs(sva - svb) >= 1.5:
            add_axis("Survivability", ", ".join(ability_terms(a)) or a.stats.get("durability"), ", ".join(ability_terms(b)) or b.stats.get("durability"), sva, svb, 0.75, True)

    aa, ab = ability_terms(a), ability_terms(b)
    prof_a, prof_b = ability_profile(a), ability_profile(b)
    lethal_a, lethal_b = lethal_hax_profile(a), lethal_hax_profile(b)
    lethal_winner = "tie"

    if not mode_has(mode, "no_hax"):
        quality_a = len(prof_a["offensive"]) * 1.0 + len(prof_a["bypass"]) * 1.15 + len(prof_a["control"]) * 0.7 + len(prof_a["defensive"]) * 0.35
        quality_b = len(prof_b["offensive"]) * 1.0 + len(prof_b["bypass"]) * 1.15 + len(prof_b["control"]) * 0.7 + len(prof_b["defensive"]) * 0.35
        ability_weight = 1.6 if (mode_has(mode, "equal_stats") or mode_has(mode, "hax_only")) else 0.65
        aw = "tie"
        if quality_a > quality_b + 1.0:
            score_a += ability_weight
            aw = "a"
        elif quality_b > quality_a + 1.0:
            score_b += ability_weight
            aw = "b"
        axes.append({"name": "Notable abilities", "a": ", ".join(aa) or a.stats.get("powers_and_abilities") or a.stats.get("powers_abilities", "Unknown")[:650], "b": ", ".join(ab) or b.stats.get("powers_and_abilities") or b.stats.get("powers_abilities", "Unknown")[:650], "winner": aw, "reliable": False})

        reality_authority_a = norm(a.title) == "shibai otsutsuki" and "Omnipotence" in named_ability_terms(a)
        reality_authority_b = norm(b.title) == "shibai otsutsuki" and "Omnipotence" in named_ability_terms(b)
        if reality_authority_a and not reality_authority_b:
            ta, tb = tier_score(stat_value(a, "tier", mode)), tier_score(stat_value(b, "tier", mode))
            resistance_b = set(ability_terms(b))
            explicit_answer = bool({"reality warping", "reality manipulation", "law manipulation", "causality", "metaphysical"} & resistance_b) and "resistance" in resistance_b
            if not explicit_answer and (ta is None or tb is None or ta >= tb):
                score_a += 3.6
                reliable_wins["a"].append("Reality authority / Omnipotence")
                axes.append({"name": "Reality authority", "a": "Omnipotence / godhood-level Shinjutsu: will-to-reality and world-creation authority recognized", "b": "No explicit resistance to Shibai's Omnipotence-level reality authority recognized", "winner": "a", "reliable": True})
        elif reality_authority_b and not reality_authority_a:
            ta, tb = tier_score(stat_value(a, "tier", mode)), tier_score(stat_value(b, "tier", mode))
            resistance_a = set(ability_terms(a))
            explicit_answer = bool({"reality warping", "reality manipulation", "law manipulation", "causality", "metaphysical"} & resistance_a) and "resistance" in resistance_a
            if not explicit_answer and (tb is None or ta is None or tb >= ta):
                score_b += 3.6
                reliable_wins["b"].append("Reality authority / Omnipotence")
                axes.append({"name": "Reality authority", "a": "No explicit resistance to Shibai's Omnipotence-level reality authority recognized", "b": "Omnipotence / godhood-level Shinjutsu: will-to-reality and world-creation authority recognized", "winner": "b", "reliable": True})

        if lethal_a["score"] >= 4 and lethal_a["score"] > lethal_b["score"] and not lethal_hax_resistance(b):
            score_a += 4.6
            lethal_winner = "a"
            reliable_wins["a"].append("Lethal hax / bypass")
        elif lethal_b["score"] >= 4 and lethal_b["score"] > lethal_a["score"] and not lethal_hax_resistance(a):
            score_b += 4.6
            lethal_winner = "b"
            reliable_wins["b"].append("Lethal hax / bypass")
        if lethal_a["score"] or lethal_b["score"]:
            axes.append({"name": "Lethal hax / bypass", "a": "Permanent or automatic bypass recognized" if lethal_a["score"] >= 4 else "No comparable permanent kill condition recognized", "b": "Permanent or automatic bypass recognized" if lethal_b["score"] >= 4 else "No comparable permanent kill condition recognized", "winner": lethal_winner, "reliable": lethal_winner != "tie"})

    conservative_score_a = score_a
    conservative_score_b = score_b
    conservative_wins_a = set(reliable_wins["a"])
    conservative_wins_b = set(reliable_wins["b"])
    conservative_winner = "Inconclusive"
    conservative_gap = conservative_score_a - conservative_score_b
    conservative_major_a = conservative_wins_a & {"Tier", "Attack Potency", "Durability", "Combat skill"}
    conservative_major_b = conservative_wins_b & {"Tier", "Attack Potency", "Durability", "Combat skill"}
    if abs(conservative_gap) >= 1.25:
        if conservative_gap > 0 and (len(conservative_wins_a) >= 2 or conservative_major_a):
            conservative_winner = a.title
        elif conservative_gap < 0 and (len(conservative_wins_b) >= 2 or conservative_major_b):
            conservative_winner = b.title

    interpretation_a = disputed_scaling_profile(a)
    interpretation_b = disputed_scaling_profile(b)
    interpretation_side = None
    interpretation_profile = None
    if not mode_has(mode, "no_hax") and lethal_winner == "tie":
        if interpretation_a and not interpretation_b:
            interpretation_side = "a"
            interpretation_profile = interpretation_a
        elif interpretation_b and not interpretation_a:
            interpretation_side = "b"
            interpretation_profile = interpretation_b
        if interpretation_side and interpretation_profile:
            weight = float(interpretation_profile.get("weight", 0) or 0)
            if interpretation_side == "a":
                score_a += weight
                reliable_wins["a"].append("Interpretation-sensitive metaphysical scaling")
            else:
                score_b += weight
                reliable_wins["b"].append("Interpretation-sensitive metaphysical scaling")
            axes.append({"name": "Interpretation / cosmology", "a": interpretation_profile.get("high_end_terms", "High-end interpretation") if interpretation_side == "a" else "No comparable disputed high-end cosmology profile recognized", "b": interpretation_profile.get("high_end_terms", "High-end interpretation") if interpretation_side == "b" else "No comparable disputed high-end cosmology profile recognized", "winner": interpretation_side, "reliable": False})

    raw_gap = score_a - score_b
    tier_axis = next((x for x in axes if x["name"] == "Tier"), None)
    ap_axis = next((x for x in axes if x["name"] == "Attack Potency"), None)
    dur_axis = next((x for x in axes if x["name"] == "Durability"), None)

    decisive_side = None
    decisive_basis = None
    if lethal_winner in {"a", "b"}:
        decisive_side = lethal_winner
        decisive_basis = "unanswered lethal bypass"
    elif "Reality authority / Omnipotence" in reliable_wins["a"]:
        decisive_side = "a"
        decisive_basis = "unanswered Omnipotence-level reality authority"
    elif "Reality authority / Omnipotence" in reliable_wins["b"]:
        decisive_side = "b"
        decisive_basis = "unanswered Omnipotence-level reality authority"
    else:
        for axis in (tier_axis, ap_axis):
            if not axis or axis.get("winner") not in {"a", "b"}:
                continue
            av, bv = tier_score(axis.get("a")), tier_score(axis.get("b"))
            if av is not None and bv is not None and abs(av - bv) >= 5:
                decisive_side = axis["winner"]
                decisive_basis = "major raw scaling gap"
                break

    interpretation_sensitive = False
    interpretation_note = None
    if decisive_side:
        winner = a.title if decisive_side == "a" else b.title
    elif interpretation_side in {"a", "b"} and interpretation_profile:
        interpretation_sensitive = True
        winner = a.title if interpretation_side == "a" else b.title
        interpretation_note = interpretation_profile.get("conservative_note")
    else:
        wins_a = set(reliable_wins["a"])
        wins_b = set(reliable_wins["b"])
        major_a = wins_a & {"Tier", "Attack Potency", "Durability", "Combat skill"}
        major_b = wins_b & {"Tier", "Attack Potency", "Durability", "Combat skill"}
        only_speed_a = wins_a and wins_a <= {"Speed"}
        only_speed_b = wins_b and wins_b <= {"Speed"}
        if only_speed_a or only_speed_b:
            winner = "Inconclusive"
        elif abs(raw_gap) < 1.25:
            winner = "Inconclusive"
        elif raw_gap > 0 and (len(wins_a) >= 2 or major_a):
            winner = a.title
        elif raw_gap < 0 and (len(wins_b) >= 2 or major_b):
            winner = b.title
        else:
            winner = "Inconclusive"

    known_a, total_a, _ = data_completeness(a, mode)
    known_b, total_b, _ = data_completeness(b, mode)
    coverage = ((known_a / max(1, total_a)) + (known_b / max(1, total_b))) / 2
    comparable = len(reliable_wins["a"]) + len(reliable_wins["b"])
    confidence = 0.36 + coverage * 0.32 + min(0.2, comparable * 0.035) + source_diversity_score(a) + source_diversity_score(b)
    if winner == "Inconclusive":
        confidence = min(confidence, 0.82)
    if interpretation_sensitive:
        confidence = min(confidence, 0.76)
    overwhelming = decisive_basis == "major raw scaling gap" and winner != "Inconclusive" and lethal_winner == "tie"
    if overwhelming:
        winner_side = "a" if winner == a.title else "b"
        loser_side = "b" if winner_side == "a" else "a"
        winner_major = set(reliable_wins[winner_side]) & {"Tier", "Attack Potency", "Durability"}
        loser_bypass = set(reliable_wins[loser_side]) & {"Lethal hax / bypass", "Reality authority / Omnipotence"}
        if len(winner_major) >= 1 and not loser_bypass and coverage >= 0.75:
            confidence = max(confidence, 0.99)
    confidence = min(0.99, max(0.35, confidence))

    return {
        "winner": winner,
        "score": {"a": round(score_a, 2), "b": round(score_b, 2)},
        "confidence": round(confidence, 2),
        "axes": axes,
        "abilities": {"a": aa, "b": ab},
        "reliable_wins": reliable_wins,
        "uncertain_axes": list(dict.fromkeys(uncertain_axes)),
        "decisive_basis": decisive_basis,
        "interpretation_sensitive": interpretation_sensitive,
        "interpretation_profile": interpretation_profile,
        "interpretation_note": interpretation_note,
        "conservative_winner": conservative_winner,
        "conservative_score": {"a": round(conservative_score_a, 2), "b": round(conservative_score_b, 2)},
    }

def compact(value: str | None, max_len=190):
    v = clean_text(value or "Unknown")
    v = re.sub(r"\s+", " ", v).strip()
    return v if len(v) <= max_len else v[:max_len-1].rstrip(" ,;|-") + "…"


def stat_summary(value: str | None, max_len=105):
    v = clean_text(value or "Unknown")
    if not v or v == "Unknown":
        return "Unknown"
    parts = [clean_text(x) for x in re.split(r"\s*\|\s*", v) if clean_text(x)]
    useful = []
    for part in parts:
        if part not in useful:
            useful.append(part)
        if len(useful) == 2:
            break
    result = " / ".join(useful) if useful else v
    return compact(result, max_len)


def axis_map(cmp: dict):
    return {x.get("name"): x for x in cmp.get("axes", [])}


def strongest_reasons(a: Character, b: Character, cmp: dict, mode: str):
    amap = axis_map(cmp)
    winner = cmp.get("winner")
    if winner == "Inconclusive":
        uncertain = cmp.get("uncertain_axes", [])
        reasons = ["The currently comparable evidence does not establish a decisive win condition for either side."]
        if uncertain:
            reasons.append(f"Important categories remain unresolved or non-comparable: {', '.join(uncertain[:4])}.")
        speed_axis = axis_map(cmp).get("Speed")
        if speed_axis and speed_axis.get("winner") in {"a", "b"}:
            faster = a.title if speed_axis.get("winner") == "a" else b.title
            reasons.append(f"{faster}'s speed edge is recognized, but a speed edge alone is not enough to force a verdict without a reliable finishing path.")
        return reasons
    side = "a" if winner == a.title else "b"
    other = "b" if side == "a" else "a"
    reasons = []
    for name in ("Lethal hax / bypass", "Interpretation / cosmology", "Tier", "Attack Potency", "Durability", "Speed", "Combat skill", "Notable abilities"):
        axis = amap.get(name)
        if not axis or axis.get("winner") != side:
            continue
        if name == "Lethal hax / bypass":
            reasons.append(f"{winner} has a recognized permanent kill/bypass condition that can decide the fight without relying on ordinary damage or conventional speed.")
        elif name == "Interpretation / cosmology":
            reasons.append(f"The higher-end cosmology interpretation gives {winner} a metaphysical scaling/authority advantage that the opponent's ordinary regeneration and conventional resistances do not clearly answer.")
        elif name == "Tier":
            reasons.append(f"Overall scaling favors {winner}: {stat_summary(axis.get(side), 135)} compared with {stat_summary(axis.get(other), 135)}.")
        elif name == "Attack Potency":
            reasons.append(f"Offensive output favors {winner}: {stat_summary(axis.get(side), 135)} compared with {stat_summary(axis.get(other), 135)}.")
        elif name == "Durability":
            reasons.append(f"Survivability favors {winner}: {stat_summary(axis.get(side), 135)} compared with {stat_summary(axis.get(other), 135)}.")
        elif name == "Speed":
            reasons.append(f"Initiative and reaction speed favor {winner}: {stat_summary(axis.get(side), 135)} compared with {stat_summary(axis.get(other), 135)}.")
        elif name == "Combat skill":
            reasons.append(f"Combat experience and technical skill favor {winner}; the sourced profile shows substantially more formal training and demonstrated fighting ability.")
        elif name == "Notable abilities" and not mode_has(mode, "no_hax"):
            reasons.append(f"The recognized ability set gives {winner} more non-statistical ways to control or end the fight.")
        if len(reasons) >= 4:
            break
    return reasons or [f"The combined scored categories favor {winner}, but some underlying profile fields are incomplete."]


def score_gap_label(cmp: dict):
    if cmp.get("winner") == "Inconclusive":
        return "Too close / insufficient data"
    if cmp.get("interpretation_sensitive"):
        return "Interpretation-dependent edge"
    scores = cmp.get("score", {})
    sa = float(scores.get("a", 0) or 0)
    sb = float(scores.get("b", 0) or 0)
    winner_side = "a" if sa > sb else "b"
    raw_gap = abs(sa - sb)
    tier_gaps = []
    speed_gaps = []
    won_axes = 0
    for axis in cmp.get("axes", []):
        if axis.get("winner") != winner_side:
            continue
        won_axes += 1
        name = axis.get("name")
        if name in {"Tier", "Attack Potency", "Durability"}:
            av = tier_score(axis.get("a"))
            bv = tier_score(axis.get("b"))
            if av is not None and bv is not None:
                tier_gaps.append(abs(av - bv))
        elif name == "Speed":
            av = speed_score(axis.get("a"))
            bv = speed_score(axis.get("b"))
            if av is not None and bv is not None:
                speed_gaps.append(abs(av - bv))
    tier_gap = max(tier_gaps, default=0)
    speed_gap = max(speed_gaps, default=0)
    if tier_gap >= 10 or raw_gap >= 5.0:
        return "Overwhelming edge"
    if tier_gap >= 6 or speed_gap >= 7 or raw_gap >= 3.0:
        return "Strong edge"
    if tier_gap >= 3 or speed_gap >= 4 or raw_gap >= 1.5 or won_axes >= 3:
        return "Clear edge"
    return "Narrow edge"


def numeric_gap(a_score, b_score):
    if a_score is None or b_score is None:
        return None
    return abs(a_score - b_score)


def tier_gap_text(a: Character, b: Character, mode: str):
    av, bv = stat_value(a, "tier", mode), stat_value(b, "tier", mode)
    sa, sb = tier_score(av), tier_score(bv)
    gap = numeric_gap(sa, sb)
    if gap is None:
        return "The tier gap cannot be quantified reliably from the available profile text."
    if gap == 0:
        return "Their recognized tier ranges overlap or resolve to the same broad scaling level."
    higher = a.title if sa > sb else b.title
    if gap >= 10:
        return f"{higher} has an enormous recognized tier gap; ordinary direct exchanges are unlikely to be competitive without a bypass ability."
    if gap >= 5:
        return f"{higher} has a major recognized tier advantage that heavily affects damage and survivability."
    if gap >= 2:
        return f"{higher} has a meaningful tier advantage, though abilities and matchup interactions can still matter."
    return f"{higher} has only a small tier edge, so abilities, speed, and specific win conditions matter more."


def speed_gap_text(a: Character, b: Character, mode: str):
    if mode_has(mode, "equal_speed") or mode_has(mode, "equal_stats") or mode_has(mode, "hax_only"):
        return "Speed is equalized or excluded by the selected rules."
    av, bv = stat_value(a, "speed", mode), stat_value(b, "speed", mode)
    winner, ac, bc = compare_speed_text(av, bv)
    if winner == "tie":
        if (ac.get("movement") is None and bc.get("movement") is None) and (ac.get("reaction") is None or bc.get("reaction") is None):
            return "The speed difference is uncertain because the profiles do not expose directly comparable speed components."
        if ac.get("mixed") or bc.get("mixed"):
            return "The speed profiles mix movement and reaction/perception values, so Versus does not treat either character as having a clean overall speed advantage."
        return "No reliable overall speed advantage is recognized from the comparable movement and reaction data."
    faster = a.title if winner == "a" else b.title
    a_overall, b_overall = ac.get("overall"), bc.get("overall")
    gap = numeric_gap(a_overall, b_overall)
    if gap is not None and gap >= 5:
        return f"{faster} has a very large recognized speed-class advantage and should usually control initiative unless a passive or automatic counter bypasses conventional reactions."
    if gap is not None and gap >= 2:
        return f"{faster} has a meaningful recognized speed advantage, but Versus still checks whether the opponent has passive, automatic, precognitive, or area-wide win conditions."
    return f"{faster} has a modest recognized speed edge, which is not enough by itself to decide the matchup."

def data_completeness(char: Character, mode: str):
    keys = ["tier", "attack_potency", "durability", "speed", "powers_and_abilities", "stamina", "range", "intelligence", "weaknesses"]
    if mode_has(mode, "equal_stats") or mode_has(mode, "hax_only"):
        keys = ["powers_and_abilities", "stamina", "range", "intelligence", "weaknesses"]
    def value_for(k):
        if k == "powers_and_abilities":
            return char.stats.get(k, "") or char.stats.get("powers_abilities", "")
        return char.stats.get(k, "")
    known = sum(1 for k in keys if usable_stat(k, value_for(k)))
    return known, len(keys), round(known / max(1, len(keys)) * 100)


def ability_set(char: Character):
    return set(ability_terms(char))


def nullification_profile(char: Character):
    title = norm(char.title)
    terms = ability_set(char)
    if title == "osamu dazai":
        return {"active": True, "contact_required": True, "cross_verse_universal": False, "name": "No Longer Human"}
    if "power nullification" in terms or "nullification" in terms:
        text = clean_text(" ".join([char.stats.get("powers_and_abilities", ""), char.stats.get("powers_abilities", ""), char.stats.get("notable_attacks", ""), char.summary or ""])).lower()
        contact = any(x in text for x in ("touch", "contact", "physical contact", "on contact"))
        universal = any(x in text for x in ("all powers", "any ability", "all abilities", "regardless of", "foreign power systems"))
        return {"active": True, "contact_required": contact, "cross_verse_universal": universal, "name": "Power nullification"}
    return {"active": False, "contact_required": False, "cross_verse_universal": False, "name": ""}


def ability_interactions(a: Character, b: Character, mode: str):
    if mode_has(mode, "no_hax"):
        return ["Special hax interactions are disabled by this mode."]
    aa, bb = ability_set(a), ability_set(b)
    results = []
    bypass = {"instant death", "death manipulation", "immortality negation", "regeneration negation", "resurrection negation", "existence erasure", "soul manipulation", "conceptual", "conceptual destruction", "sealing", "nullification", "law manipulation", "causality"}
    defense = {"regeneration", "immortality", "intangibility", "barrier", "forcefield", "resistance"}
    control = {"time manipulation", "time stop", "mind manipulation", "spatial manipulation", "probability", "reality warping"}
    for char, own, other_char, other in ((a, aa, b, bb), (b, bb, a, aa)):
        lethal = lethal_hax_profile(char)
        if lethal["score"] >= 4 and not lethal_hax_resistance(other_char):
            results.append(f"{char.title} has a recognized permanent instant-death/bypass condition that can negate ordinary immortality or resurrection-style survival; raw speed alone is not treated as a sufficient counter unless the opponent has an explicit resistance or a proven way to prevent activation.")
        own_bypass = sorted(own & bypass)
        other_def = sorted(other & defense)
        own_control = sorted(own & control)
        if own_bypass and other_def:
            results.append(f"{char.title}'s {', '.join(own_bypass[:3])} may provide ways around {other_char.title}'s defensive tools such as {', '.join(other_def[:3])}; the exact interaction still depends on the source mechanics.")
        if own_control:
            results.append(f"{char.title} has battlefield/control options ({', '.join(own_control[:3])}) that can matter even when raw stats are close.")
        null_profile = nullification_profile(char)
        if null_profile["active"] and other:
            if null_profile["contact_required"] and not null_profile["cross_verse_universal"]:
                results.append(f"{char.title}'s {null_profile['name']} is treated as a contact-based nullification win condition, not universal cross-verse negation. It can plausibly interfere with an equalized supernatural ability on contact, but Versus does not assume it erases {other_char.title}'s entire foreign power system, intrinsic existence, or every passive effect without explicit evidence.")
            else:
                results.append(f"{char.title}'s nullification is a potential answer to parts of {other_char.title}'s ability kit, but the engine does not assume universal nullification without explicit source support.")
        if "absorption" in own and ("energy manipulation" in other or "matter manipulation" in other):
            results.append(f"{char.title}'s absorption could reduce the effectiveness of some conventional projected attacks from {other_char.title}.")
        if "precognition" in own:
            results.append(f"{char.title}'s precognition can improve decision-making and reaction timing if the opponent cannot bypass or overwhelm it.")
        if "adaptation" in own:
            results.append(f"{char.title}'s adaptation becomes more valuable in a prolonged battle, making an early decisive finish more important for {other_char.title}.")
    da, db = disputed_scaling_profile(a), disputed_scaling_profile(b)
    if da and not db:
        results.append(f"{a.title}'s higher-end interpretation centers on metaphysical/cosmology-level authority rather than ordinary physical damage. {b.title}'s regeneration, adaptation, or analytical abilities matter only if the sourced mechanics show they can interact with that level of effect.")
    elif db and not da:
        results.append(f"{b.title}'s higher-end interpretation centers on metaphysical/cosmology-level authority rather than ordinary physical damage. {a.title}'s regeneration, adaptation, or analytical abilities matter only if the sourced mechanics show they can interact with that level of effect.")
    if not results:
        if aa or bb:
            return ["The profiles list special abilities, but no simple hard counter is safe to assume from keyword data alone."]
        return ["The available profiles do not expose enough structured ability data for a reliable counter analysis."]
    return list(dict.fromkeys(results))[:6]


def win_conditions(char: Character, other: Character, cmp: dict, side: str, mode: str):
    amap = axis_map(cmp)
    wins = []
    if amap.get("Lethal hax / bypass", {}).get("winner") == side:
        wins.append("Trigger the permanent instant-death/bypass condition before the opponent can establish a counter; ordinary immortality, regeneration, or resurrection is not treated as sufficient protection when the sourced ability explicitly negates those mechanics.")
    if amap.get("Speed", {}).get("winner") == side and amap.get("Lethal hax / bypass", {}).get("winner") != ("b" if side == "a" else "a"):
        wins.append("Use the speed/initiative edge to act first, avoid unfavorable exchanges, and force the fight onto favorable terms.")
    if amap.get("Interpretation / cosmology", {}).get("winner") == side:
        wins.append("Force the matchup onto the higher-order metaphysical/cosmology interaction where ordinary durability, regeneration, and conventional attack trading are not the deciding mechanics.")
    if amap.get("Attack Potency", {}).get("winner") == side or amap.get("Tier", {}).get("winner") == side:
        wins.append("Turn the raw scaling advantage into a decisive direct hit before the opponent can establish their special win condition.")
    if amap.get("Durability", {}).get("winner") == side:
        wins.append("Exploit the durability edge by surviving the opponent's normal offense and winning the longer exchange.")
    abilities = ability_set(char)
    null_profile = nullification_profile(char)
    if null_profile["active"] and null_profile["contact_required"] and not mode_has(mode, "no_hax"):
        wins.append(f"Get into physical contact and use {null_profile['name']} before the opponent can exploit superior range or statistics; cross-verse nullification is only credited to effects the sourced mechanics reasonably support.")
    if not mode_has(mode, "no_hax"):
        finishers = [x for x in ("instant death", "death manipulation", "immortality negation", "regeneration negation", "resurrection negation", "existence erasure", "soul manipulation", "conceptual", "conceptual destruction", "sealing", "time stop", "reality warping", "causality", "mind manipulation", "nullification") if x in abilities]
        if finishers:
            wins.append(f"Land or establish a special win condition such as {', '.join(finishers[:3])} instead of relying only on conventional damage.")
        if "regeneration" in abilities or "immortality" in abilities:
            wins.append("Drag the battle out and exploit superior recovery/survival if the opponent lacks a reliable permanent finishing method.")
    weaknesses = clean_text(char.stats.get("weaknesses", ""))
    if weaknesses and weaknesses.lower() not in {"unknown", "none", "n/a"}:
        wins.append(f"Avoid exposing the documented weakness profile: {stat_summary(weaknesses, 150)}.")
    return wins[:4] or ["Force a favorable exchange through the categories where this character scores best; the structured profile does not expose a more specific finishing route."]


def loser_comeback(a: Character, b: Character, cmp: dict, mode: str):
    winner = cmp.get("winner")
    if winner == "Inconclusive":
        return ["A clearer feat, source-specific resistance, or more complete speed/ability data could break the tie."]
    if cmp.get("interpretation_sensitive"):
        loser = b if winner == a.title else a
        return [f"{loser.title} can reverse the matchup if the higher-end disputed cosmology scaling is rejected and the fight is judged from conservative direct feats and explicitly demonstrated interactions.", f"{loser.title} needs a sourced resistance or interaction that clearly reaches the opponent's higher-order metaphysical authority rather than only surviving conventional damage."]
    loser = b if winner == a.title else a
    winner_char = a if winner == a.title else b
    loser_side = "b" if winner == a.title else "a"
    amap = axis_map(cmp)
    routes = []
    tier_winner = amap.get("Tier", {}).get("winner")
    ap_winner = amap.get("Attack Potency", {}).get("winner")
    winner_side = "a" if winner == a.title else "b"
    if (tier_winner == winner_side or ap_winner == winner_side) and not mode_has(mode, "hax_only"):
        routes.append(f"{loser.title} needs a demonstrated bypass or defensive answer to {winner_char.title}'s recognized raw scaling advantage rather than relying only on ordinary damage.")
    if amap.get("Speed", {}).get("winner") == winner_side and not (mode_has(mode, "equal_speed") or mode_has(mode, "equal_stats") or mode_has(mode, "hax_only")):
        routes.append(f"{loser.title} needs a passive, automatic, precognitive, or area-wide answer that does not depend on reacting faster than {winner_char.title}.")
    if ability_set(loser) and not mode_has(mode, "no_hax"):
        routes.append(f"The best upset path is for {loser.title}'s special abilities to bypass the winner's stronger scored categories before a direct exchange settles the fight.")
    if not routes:
        routes.append(f"{loser.title} would need stronger sourced feats or a matchup-specific counter that is not represented in the current structured profile data.")
    return routes[:3]


def secondary_profile(char: Character):
    items = []
    for label, key in (("Stamina", "stamina"), ("Range", "range"), ("Intelligence", "intelligence"), ("Equipment", "standard_equipment"), ("Weaknesses", "weaknesses")):
        value = clean_text(char.stats.get(key, ""))
        if value and value.lower() not in {"unknown", "n/a", "none"}:
            items.append((label, stat_summary(value, 165)))
    return items


def battle_flow(a: Character, b: Character, cmp: dict, mode: str):
    amap = axis_map(cmp)
    speed_side = amap.get("Speed", {}).get("winner")
    offense_side = amap.get("Attack Potency", {}).get("winner") or amap.get("Tier", {}).get("winner")
    winner = cmp.get("winner")
    opening = "Neither side has a clean recognized initiative advantage from the structured data."
    if speed_side == "a": opening = f"{a.title} is more likely to control the opening because the recognized speed category favors them."
    elif speed_side == "b": opening = f"{b.title} is more likely to control the opening because the recognized speed category favors them."
    mid = "The middle of the fight is likely decided by ability interaction and whether either side can force their preferred range or finishing mechanic."
    if offense_side == "a": mid = f"If the fight becomes a direct exchange, {a.title}'s recognized offensive scaling gives them the better trade."
    elif offense_side == "b": mid = f"If the fight becomes a direct exchange, {b.title}'s recognized offensive scaling gives them the better trade."
    lethal_side = amap.get("Lethal hax / bypass", {}).get("winner")
    if winner == "Inconclusive":
        finish = "The current evidence does not establish a dependable finishing sequence; unresolved scaling or ability interactions keep the result open."
    elif cmp.get("interpretation_sensitive"):
        finish = f"Under the higher-end interpretation, {winner} wins by forcing the fight into the disputed metaphysical/cosmology layer rather than by a simple speed or physical-stat advantage. Under a conservative interpretation, this finishing path is not assumed."
    elif lethal_side in {"a", "b"} and winner == (a.title if lethal_side == "a" else b.title):
        finish = f"The most likely finish is {winner} establishing the recognized permanent bypass condition before the opponent demonstrates a source-supported resistance or prevention mechanic."
    else:
        finish = f"The most likely finish is {winner} converting the strongest reliable matchup edge into a demonstrated finishing path rather than winning from a single category in isolation."
    return opening, mid, finish



def source_evidence_summary(char: Character) -> str:
    sources = char.sources or []
    if not sources:
        return "No linked source pages were retained for this profile."
    kinds = {}
    hosts = set()
    for item in sources:
        kind = clean_text(item.get("kind", "general")) or "general"
        kinds[kind] = kinds.get(kind, 0) + 1
        host = clean_text(item.get("host", ""))
        if host:
            hosts.add(host)
    mix = ", ".join(f"{count} {kind}" for kind, count in sorted(kinds.items()))
    return f"{len(sources)} linked source page(s) across {len(hosts) or len(sources)} site(s) ({mix})."

def local_answer(a: Character, b: Character, cmp: dict, question: str, mode: str = "all_fully_adapted", show_canon_verdict: bool = True) -> str:
    policy_a = a.canon or canon_policy_for(a.query, mode)
    policy_b = b.canon or canon_policy_for(b.query, mode)
    mode_info = mode_info_for(mode)
    canon_winner = cmp.get("canon_winner", cmp["winner"])
    verdict_winner = cmp.get("winner", canon_winner)
    confidence_pct = int(round(float(cmp.get("confidence", 0.5)) * 100))
    lines = [f"**{mode_info['label']}**", "", mode_info["description"], ""]

    if show_canon_verdict or not cmp.get("theories"):
        if canon_winner == "Inconclusive":
            lines += ["**Verdict: Inconclusive.** The currently sourced profile data does not create a dependable enough edge to call the fight.", ""]
        elif cmp.get("interpretation_sensitive"):
            lines += [f"**Verdict: {canon_winner} wins under the higher-end interpretation — Interpretation-dependent edge.**", f"**Estimated evidence confidence:** {confidence_pct}% for the available structured evidence, with a major cosmology-interpretation caveat.", ""]
            profile = cmp.get("interpretation_profile") or {}
            if profile.get("summary"):
                lines += [f"**Interpretation note:** {profile.get('summary')}", ""]
        else:
            lines += [f"**Verdict: {canon_winner} wins — {score_gap_label({**cmp, 'winner': canon_winner})}.**", f"**Estimated evidence confidence:** {confidence_pct}% based on the completeness and comparability of the structured profile fields.", ""]
            canon_cmp = dict(cmp)
            canon_cmp["winner"] = canon_winner
            lines.append("**Decisive reasons:**")
            for reason in strongest_reasons(a, b, canon_cmp, mode):
                lines.append(f"- {reason}")
            lines.append(f"- {tier_gap_text(a, b, mode)}")
            lines.append(f"- {speed_gap_text(a, b, mode)}")
            lines.append("")

    if cmp.get("theories"):
        if verdict_winner == "Inconclusive":
            lines += ["**With your theories: Inconclusive.** The supplied assumptions still do not create a decisive edge.", ""]
        elif cmp.get("theory_override"):
            lines += [f"**With your theories: {verdict_winner} wins.** An assumed-true outcome/world-obedience theory overrides ordinary stat comparisons under this ruleset.", ""]
        elif verdict_winner != canon_winner:
            lines += [f"**With your theories: {verdict_winner} wins.** Your hypothetical assumptions are strong enough to reverse the canon-only result.", ""]
        else:
            lines += [f"**With your theories: {verdict_winner} still wins.** The assumptions change parts of the matchup but not the final winner.", ""]

    if cmp.get("interpretation_sensitive"):
        high_end_winner = canon_winner
        conservative_winner = cmp.get("conservative_winner", "Inconclusive")
        lines += ["**Interpretation scenarios:**", f"- **Higher-end cosmology:** {high_end_winner} is favored if the disputed higher-order metaphysical scaling is accepted."]
        if conservative_winner == "Inconclusive":
            lines.append("- **Conservative / direct-evidence reading:** No dependable winner is established from the currently comparable structured evidence.")
        else:
            lines.append(f"- **Conservative / direct-evidence reading:** {conservative_winner} is favored when the disputed cosmology boost is removed and the matchup is judged from the remaining sourced categories.")
        if cmp.get("interpretation_note"):
            lines.append(f"- **Why it changes:** {cmp.get('interpretation_note')}")
        lines.append("")
    lines += ["**Versions used:**", f"- **{a.title}:** {policy_a.get('version')} — {policy_a.get('source')}.", f"- **{b.title}:** {policy_b.get('version')} — {policy_b.get('source')}.", ""]

    lines.append("**Score breakdown:**")
    for axis in cmp.get("axes", []):
        if axis.get("name") == "Notable abilities":
            continue
        edge = a.title if axis.get("winner") == "a" else b.title if axis.get("winner") == "b" else "No clear edge"
        lines.append(f"- **{axis.get('name')}:** {edge}. {a.title}: {stat_summary(axis.get('a'), 125)} | {b.title}: {stat_summary(axis.get('b'), 125)}")
    if not mode_has(mode, "no_hax"):
        ability_axis = axis_map(cmp).get("Notable abilities")
        if ability_axis:
            edge = a.title if ability_axis.get("winner") == "a" else b.title if ability_axis.get("winner") == "b" else "No clear overall edge"
            lines.append(f"- **Ability toolkit:** {edge}. {a.title}: {ability_quality_summary(a)} | {b.title}: {ability_quality_summary(b)}")
    lines.append("")

    aa, bb = ability_terms(a), ability_terms(b)
    lines.append("**Win conditions:**")
    for text in win_conditions(a, b, cmp, "a", mode):
        lines.append(f"- **{a.title}:** {text}")
    for text in win_conditions(b, a, cmp, "b", mode):
        lines.append(f"- **{b.title}:** {text}")
    lines.append("")

    lines.append("**Ability interactions and counters:**")
    for text in ability_interactions(a, b, mode):
        lines.append(f"- {text}")
    lines.append("")

    opening, middle, finish = battle_flow(a, b, cmp, mode)
    lines += ["**Likely battle flow:**", f"- **Opening:** {opening}", f"- **Mid-fight:** {middle}", f"- **Finish:** {finish}", ""]

    lines.append("**Secondary matchup factors:**")
    secondary_found = False
    for char in (a, b):
        profile = secondary_profile(char)
        if profile:
            secondary_found = True
            joined = "; ".join(f"{label}: {value}" for label, value in profile[:5])
            lines.append(f"- **{char.title}:** {joined}")
    if not secondary_found:
        lines.append("- The source profiles do not provide enough structured stamina, range, intelligence, equipment, or weakness data to use these factors reliably.")
    lines.append("")

    lines.append("**How the underdog can still win:**")
    for route in loser_comeback(a, b, cmp, mode):
        lines.append(f"- {route}")
    lines.append("")

    ka, ta, pa = data_completeness(a, mode)
    kb, tb, pb = data_completeness(b, mode)
    lines += ["**Data quality and uncertainty:**", f"- **{a.title}:** {ka}/{ta} major profile fields available ({pa}% coverage). {source_evidence_summary(a)}", f"- **{b.title}:** {kb}/{tb} major profile fields available ({pb}% coverage). {source_evidence_summary(b)}"]
    unknown_axes = [x["name"] for x in cmp.get("axes", []) if clean_text(str(x.get("a", ""))).lower() == "unknown" or clean_text(str(x.get("b", ""))).lower() == "unknown"]
    if unknown_axes:
        lines.append(f"- Missing or non-comparable data affects: {', '.join(unknown_axes)}.")
    lines.append("- Community wiki tier labels are treated as sourced scaling claims, not objective measurements; conflicting canon interpretations can change a close result.")

    if mode_has(mode, "no_hax"):
        lines += ["", "**Rule note:** Hax, reality/concept manipulation, instant-death effects, and similar special win conditions are excluded."]
    elif aa or bb:
        lines += ["", "**Recognized ability highlights:**"]
        named_a, named_b = named_ability_terms(a), named_ability_terms(b)
        if aa:
            prefix = (", ".join(named_a) + " — ") if named_a else ""
            lines.append(f"- **{a.title}:** {prefix}{', '.join(aa[:12])}")
        if bb:
            prefix = (", ".join(named_b) + " — ") if named_b else ""
            lines.append(f"- **{b.title}:** {prefix}{', '.join(bb[:12])}")

    if cmp.get("theories"):
        lines += ["", "**Your hypothetical assumptions:**"]
        for item in cmp["theories"]:
            target = a.title if item["target"] == "a" else b.title if item["target"] == "b" else "Both characters"
            applied = "ignored by this mode" if item["weight"] == 0 else item["strength_label"].lower()
            lines.append(f"- **{target}:** {item['claim']} — {item['effect_label']} ({applied}).")
        lines += ["", "Theories are isolated from canon data, so the canon-only verdict remains auditable."]
    else:
        lines += ["", "**Canon note:** Normal characters are not treated as non-canon composites unless you explicitly name that continuity or form."]
    lines += ["", "**Accuracy note:** Versus can be wrong or wiki data can conflict. Check the linked source pages before treating a result as definitive."]
    return "\n".join(lines)

OUTPUT_DETAILS = {"full", "detailed", "standard", "paragraph", "sentence", "verdict", "verdict_stats", "stats", "abilities", "reasons", "win_conditions", "sources", "theories"}

def normalize_output_detail(value):
    value = clean_text(value).lower().replace(" ", "_")
    aliases = {"one_sentence": "sentence", "verdict_only": "verdict", "verdict_and_stats": "verdict_stats", "stats_only": "stats", "abilities_only": "abilities", "reasons_only": "reasons", "win_conditions_only": "win_conditions", "wins": "win_conditions", "sources_only": "sources", "theory": "theories", "theory_only": "theories"}
    value = aliases.get(value, value)
    return value if value in OUTPUT_DETAILS else "full"

def verdict_text(a, b, cmp, theory=False):
    winner = cmp.get("winner") if theory else cmp.get("canon_winner", cmp.get("winner"))
    if winner == "Inconclusive":
        return "Inconclusive"
    return f"{winner} wins"

def theory_assumption_lines(a, b, cmp):
    lines = []
    for item in cmp.get("theories", []):
        target = a.title if item.get("target") == "a" else b.title if item.get("target") == "b" else "Both characters"
        applied = "ignored by the active rules" if item.get("weight") == 0 else item.get("strength_label", "Assume true").lower()
        lines.append(f"- **{target}:** {item.get('claim', '')} — {item.get('effect_label', 'Other')} ({applied}).")
    return lines

def one_sentence_reason(a, b, cmp, mode):
    winner = cmp.get("winner") or cmp.get("canon_winner")
    loser = b.title if winner == a.title else a.title
    label = score_gap_label(cmp)
    tier = tier_gap_text(a, b, mode)
    speed = speed_gap_text(a, b, mode)
    if "enormous recognized tier gap" in tier or "major recognized tier advantage" in tier:
        return f"{winner} has a {label.lower()} because the sourced profiles give them a much higher overall scaling level, and {loser} has no demonstrated counter in the currently indexed data that reliably closes that gap."
    if "very large recognized speed-class advantage" in speed or "meaningful speed advantage" in speed:
        return f"{winner} has a {label.lower()} because the sourced profiles favor them in overall matchup strength and initiative, giving {loser} too little room to establish a reliable win condition."
    reasons = strongest_reasons(a, b, cmp, mode)
    base = reasons[0] if reasons else "the combined sourced matchup categories favor them"
    return f"{winner} has a {label.lower()} because {base[:1].lower()+base[1:] if base else 'the combined sourced matchup categories favor them'}."

def compact_local_answer(a, b, cmp, mode, detail, show_canon_verdict=True):
    detail = normalize_output_detail(detail)
    if detail == "full":
        return None
    info = mode_info_for(mode)
    canon_winner = cmp.get("canon_winner", cmp.get("winner", "Inconclusive"))
    final_winner = cmp.get("winner", canon_winner)
    theories = cmp.get("theories") or []
    canon_cmp = dict(cmp); canon_cmp["winner"] = canon_winner
    final_cmp = dict(cmp); final_cmp["winner"] = final_winner
    reasons = strongest_reasons(a, b, final_cmp if theories else canon_cmp, mode)
    reason = reasons[0] if reasons else "The combined scored categories favor this result."
    if detail == "theories":
        if not theories:
            return "**No active theories for this chat.** Add theories in **Settings → Theories & hypotheticals**."
        lines = [f"**Theory-based verdict: {verdict_text(a, b, cmp, True)}.**"]
        if cmp.get("theory_override"):
            lines += ["", "The assumed outcome/world-obedience theory is treated as overriding ordinary matchup statistics under the current rules."]
        lines += ["", "**Applied theories:**"] + theory_assumption_lines(a, b, cmp)
        return "\n".join(lines)
    if detail == "verdict":
        if theories:
            return f"**With your theories: {verdict_text(a, b, cmp, True)}.**"
        return f"**Verdict: {verdict_text(a, b, cmp, False)}.**"
    if detail == "verdict_stats":
        chosen = final_cmp if theories else canon_cmp
        lines = [f"**Verdict: {verdict_text(a, b, chosen, True if theories else False)}.**", "", "**Core stats:**"]
        for label, key in (("Tier", "tier"), ("Attack potency", "attack_potency"), ("Durability", "durability"), ("Speed", "speed")):
            lines.append(f"- **{label}:** {a.title}: {stat_summary(stat_value(a, key, mode), 135)} | {b.title}: {stat_summary(stat_value(b, key, mode), 135)}")
        return "\n".join(lines)
    if detail == "stats":
        lines = ["**Stats only**", ""]
        for label, key in (("Tier", "tier"), ("Attack potency", "attack_potency"), ("Durability", "durability"), ("Speed", "speed"), ("Stamina", "stamina"), ("Range", "range"), ("Intelligence", "intelligence"), ("Equipment", "standard_equipment"), ("Weaknesses", "weaknesses")):
            lines.append(f"- **{label}:** {a.title}: {stat_summary(stat_value(a, key, mode), 150)} | {b.title}: {stat_summary(stat_value(b, key, mode), 150)}")
        return "\n".join(lines)
    if detail == "abilities":
        aa, bb = ability_terms(a), ability_terms(b)
        lines = ["**Abilities only**", "", f"- **{a.title}:** {', '.join(aa[:20]) if aa else stat_summary(stat_value(a, 'powers_and_abilities', mode), 500)}", f"- **{b.title}:** {', '.join(bb[:20]) if bb else stat_summary(stat_value(b, 'powers_and_abilities', mode), 500)}"]
        return "\n".join(lines)
    if detail == "reasons":
        chosen = final_cmp if theories else canon_cmp
        why = strongest_reasons(a, b, chosen, mode)
        lines = [f"**Reasons for {verdict_text(a, b, chosen, True if theories else False)}:**", ""]
        lines.extend(f"- {x}" for x in (why[:8] or ["The combined scored matchup categories favor this result."]))
        return "\n".join(lines)
    if detail == "win_conditions":
        lines = ["**Win conditions only**", ""]
        for text in win_conditions(a, b, final_cmp if theories else canon_cmp, "a", mode)[:5]: lines.append(f"- **{a.title}:** {text}")
        for text in win_conditions(b, a, final_cmp if theories else canon_cmp, "b", mode)[:5]: lines.append(f"- **{b.title}:** {text}")
        return "\n".join(lines)
    if detail == "sources":
        lines = ["**Sources only**", ""]
        for char in (a, b):
            names = [x.get("name", "Wiki") for x in (char.sources or [])]
            lines.append(f"- **{char.title}:** {', '.join(dict.fromkeys(names)) if names else 'No source cards available.'}")
        lines += ["", "Open the source cards below to check the underlying wiki pages."]
        return "\n".join(lines)
    if detail == "sentence":
        chosen = final_cmp if theories else canon_cmp
        sentence = one_sentence_reason(a, b, chosen, mode)
        prefix = "With your theories, " if theories else ""
        return f"**{prefix}{sentence}**"
    if detail == "paragraph":
        first = f"**{info['label']} — {verdict_text(a, b, cmp, True if theories else False)}.** {reason}"
        extra = []
        tg = tier_gap_text(a, b, mode); sg = speed_gap_text(a, b, mode)
        if tg: extra.append(tg)
        if sg: extra.append(sg)
        second = " ".join(extra[:2])
        if theories:
            second += (" " if second else "") + f"This result includes {len(theories)} user-supplied hypothetical assumption(s); the canon-only result is {verdict_text(a, b, cmp, False).lower()}."
        return first + ("\n\n" + second if second else "")
    lines = [f"**{info['label']}**", ""]
    if show_canon_verdict or not theories:
        lines += [f"**Canon verdict: {verdict_text(a, b, cmp, False)}.**" if theories else f"**Verdict: {verdict_text(a, b, cmp, False)}.**", ""]
    if theories:
        lines += [f"**With your theories: {verdict_text(a, b, cmp, True)}.**", ""]
    lines += ["**Why:**"]
    for item in reasons[:4 if detail == "detailed" else 3]:
        lines.append(f"- {item}")
    lines += ["", "**Key stats:**", f"- **Tier:** {a.title}: {stat_summary(stat_value(a, 'tier', mode), 110)} | {b.title}: {stat_summary(stat_value(b, 'tier', mode), 110)}", f"- **Speed:** {a.title}: {stat_summary(stat_value(a, 'speed', mode), 110)} | {b.title}: {stat_summary(stat_value(b, 'speed', mode), 110)}"]
    if detail == "detailed":
        lines += [f"- **Attack potency:** {a.title}: {stat_summary(stat_value(a, 'attack_potency', mode), 110)} | {b.title}: {stat_summary(stat_value(b, 'attack_potency', mode), 110)}", f"- **Durability:** {a.title}: {stat_summary(stat_value(a, 'durability', mode), 110)} | {b.title}: {stat_summary(stat_value(b, 'durability', mode), 110)}", "", "**Win conditions:**"]
        for text in win_conditions(a, b, cmp, "a", mode)[:2]: lines.append(f"- **{a.title}:** {text}")
        for text in win_conditions(b, a, cmp, "b", mode)[:2]: lines.append(f"- **{b.title}:** {text}")
    if theories:
        lines += ["", "**Applied theories:**"] + theory_assumption_lines(a, b, cmp)
    return "\n".join(lines)

def format_local_answer(a, b, cmp, question, mode, show_canon_verdict, detail):
    compact = compact_local_answer(a, b, cmp, mode, detail, show_canon_verdict)
    return compact if compact is not None else local_answer(a, b, cmp, question, mode, show_canon_verdict)

def theories_for_multi_pair(theories, i, j, a=None, b=None):
    mapped = []
    for item in sanitize_theories(theories):
        target = item.get("target", "a")
        if target == "name":
            if a is not None and b is not None:
                sides = theory_target_sides(item, a, b)
                if sides == {"a", "b"}:
                    copy = dict(item); copy["target"] = "both"; mapped.append(copy)
                elif "a" in sides:
                    copy = dict(item); copy["target"] = "a"; mapped.append(copy)
                elif "b" in sides:
                    copy = dict(item); copy["target"] = "b"; mapped.append(copy)
            continue
        if target == "both":
            copy = dict(item); copy["target"] = "both"; mapped.append(copy); continue
        global_index = 0 if target == "a" else 1
        if global_index == i:
            copy = dict(item); copy["target"] = "a"; mapped.append(copy)
        elif global_index == j:
            copy = dict(item); copy["target"] = "b"; mapped.append(copy)
    return mapped


@app.get("/")
def index():
    return send_from_directory(PUBLIC_DIR, "index.html")

@app.get("/verus.ico")
def favicon():
    return send_from_directory(PUBLIC_DIR, "verus.ico", mimetype="image/vnd.microsoft.icon")

@app.get("/api/health")
def health():
    return jsonify({"ok": True, "mode": "all_fully_adapted", "sources": len(WIKI_SOURCES) + 1 + len(UNIVERSAL_DISCOVERY), "engine": "identity-disambiguation-v18"})

@app.get("/api/modes")
def modes():
    return jsonify({"modes": [{"id": k, **v} for k, v in COMPARISON_MODES.items()]})

@app.get("/api/sources")
def sources():
    return jsonify({"sources": [{"name":s[0],"host":s[1],"kind":s[4]} for s in WIKI_SOURCES] + [{"name":ACDB_SOURCE[0],"host":ACDB_SOURCE[1],"kind":ACDB_SOURCE[4]}] + [{"name":"AniList","host":"graphql.anilist.co","kind":"identity"},{"name":"MyAnimeList via Jikan","host":"api.jikan.moe","kind":"identity"},{"name":"Wikidata","host":"www.wikidata.org","kind":"identity"},{"name":"PokéAPI","host":"pokeapi.co","kind":"identity"},{"name":"SWAPI","host":"swapi.dev","kind":"identity"},{"name":"Rick and Morty API","host":"rickandmortyapi.com","kind":"identity"}]})


def validate_custom_source_url(value):
    """Validate syntax only; never fetch or resolve user-controlled hosts here."""
    if not isinstance(value, str) or not 1 <= len(value) <= 2048:
        raise ValueError("Enter a valid HTTPS URL.")
    if any(ord(ch) <= 32 or ord(ch) >= 127 for ch in value) or "\\" in value:
        raise ValueError("URL contains unsupported characters.")
    try:
        parsed = urlparse(value)
        host = parsed.hostname or ""
        port = parsed.port
    except ValueError:
        raise ValueError("Invalid URL.") from None
    if parsed.scheme != "https" or parsed.username is not None or parsed.password is not None or port not in (None, 443):
        raise ValueError("Only HTTPS URLs without credentials or custom ports are supported.")
    host = host.lower().rstrip(".")
    # Reject all IP literals, numeric aliases, single-label and reserved names.
    labels = host.split(".")
    if len(host) > 253 or len(labels) < 2 or not re.fullmatch(r"[a-z]{2,63}", labels[-1]):
        raise ValueError("Use a public DNS hostname.")
    if any(not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label) for label in labels):
        raise ValueError("Invalid hostname.")
    if labels[-1] in {"local", "localhost", "internal", "lan", "home", "test", "invalid", "example", "onion", "arpa"} or "localhost" in labels:
        raise ValueError("Private or reserved hostnames are not supported.")
    return parsed._replace(netloc=host, fragment="").geturl()


class PinnedSourceConnection(http.client.HTTPSConnection):
    """Connect to the checked IP while verifying TLS for the original hostname."""
    def __init__(self, host, address):
        super().__init__(host, port=443, timeout=5, context=ssl.create_default_context())
        self.address = address

    def connect(self):
        raw = socket.create_connection((self.address, 443), timeout=self.timeout)
        try:
            self.sock = self._context.wrap_socket(raw, server_hostname=self.host)
        except BaseException:
            raw.close()
            raise


def fetch_custom_source(url):
    """Fetch bounded public HTTPS text, without proxies, cookies or credentials.

    Intended for internal research integration; not exposed as a public proxy.
    """
    deadline = time.monotonic() + 15
    for hop in range(4):
        url = validate_custom_source_url(url)
        parsed = urlparse(url)
        host = parsed.hostname
        records = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
        addresses = sorted({record[4][0] for record in records})
        if not addresses:
            raise ValueError("Source hostname has no addresses.")
        for address in addresses:
            ip = ipaddress.ip_address(address)
            if not ip.is_global or ip.is_multicast or ip.is_reserved or ip.is_loopback or ip.is_link_local or ip.is_unspecified or getattr(ip, "ipv4_mapped", None) is not None or getattr(ip, "sixtofour", None) is not None or getattr(ip, "teredo", None) is not None or (ip.version == 6 and ip not in ipaddress.ip_network("2000::/3")):
                raise ValueError("Source resolves to a prohibited network address.")
        if time.monotonic() >= deadline:
            raise TimeoutError("Source request timed out.")
        connection = PinnedSourceConnection(host, addresses[0])
        connection.timeout = min(5, max(0.1, deadline - time.monotonic()))
        try:
            target = parsed.path or "/"
            if parsed.params:
                target += ";" + parsed.params
            if parsed.query:
                target += "?" + parsed.query
            connection.request("GET", target, headers={"Host": host, "User-Agent": USER_AGENT, "Accept": "text/html,text/plain,application/json", "Accept-Encoding": "identity", "Connection": "close"})
            response = connection.getresponse()
            if response.status in (301, 302, 303, 307, 308):
                location = response.getheader("Location")
                if not location or hop == 3:
                    raise ValueError("Invalid or excessive source redirects.")
                url = urljoin(url, location)
                continue
            if response.status != 200:
                raise ValueError("Source returned an unsuccessful HTTP status.")
            content_type = response.getheader("Content-Type", "").split(";")[0].strip().lower()
            if content_type not in {"text/html", "text/plain", "application/json", "application/xhtml+xml"}:
                raise ValueError("Unsupported source content type.")
            if response.getheader("Content-Encoding", "identity").lower() != "identity":
                raise ValueError("Compressed source responses are not supported.")
            limit = 1024 * 1024
            length = response.getheader("Content-Length")
            if length is not None and (not length.isdecimal() or int(length) > limit):
                raise ValueError("Source response exceeds size limit.")
            chunks = []
            size = 0
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError("Source request timed out.")
                if connection.sock is not None:
                    connection.sock.settimeout(min(5, remaining))
                chunk = response.read1(min(65536, limit + 1 - size))
                if not chunk:
                    break
                size += len(chunk)
                if size > limit:
                    raise ValueError("Source response exceeds size limit.")
                chunks.append(chunk)
            return {"url": url, "content_type": content_type, "text": b"".join(chunks).decode("utf-8", errors="replace")}
        finally:
            connection.close()
    raise ValueError("Too many source redirects.")


def parse_custom_evidence(character_title, source, document):
    """Parse supplied text only. Claims remain unverified and separate from canon."""
    if not isinstance(character_title, str) or not norm(character_title):
        raise ValueError("A resolved character title is required.")
    if not isinstance(source, dict) or not isinstance(document, dict):
        raise ValueError("Invalid evidence input.")
    url = validate_custom_source_url(source.get("url"))
    name = source.get("name")
    if not isinstance(name, str) or not 1 <= len(name.strip()) <= 80:
        raise ValueError("Invalid source name.")
    text = document.get("text")
    if not isinstance(text, str) or len(text.encode("utf-8")) > 1024 * 1024:
        raise ValueError("Invalid or oversized evidence text.")
    kind = document.get("content_type")
    candidates = {}
    if kind in {"text/html", "application/xhtml+xml"}:
        soup = BeautifulSoup(text, "html.parser")
        for tag in soup.select("script,style,nav,footer,header,aside,iframe,template"):
            tag.decompose()
        headings = soup.find_all("h1")
        if len(headings) != 1:
            raise ValueError("Evidence must have one explicit character heading.")
        title = clean_text(headings[0].get_text(" ", strip=True))
        candidates = extract_stats(soup)
    elif kind == "text/plain":
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        if not lines or not lines[0].lower().startswith("character:"):
            raise ValueError("Plain text evidence must start with Character: NAME.")
        title = clean_text(lines[0].split(":", 1)[1])
        for line in lines[1:]:
            label, sep, value = line.partition(":")
            key = STAT_LABELS.get(clean_text(label).lower())
            if sep and key and key not in candidates:
                candidates[key] = clean_text(value)
    elif kind == "application/json":
        try:
            data = json.loads(text)
        except (ValueError, RecursionError):
            raise ValueError("Invalid evidence JSON.") from None
        if not isinstance(data, dict) or not isinstance(data.get("character"), str) or not isinstance(data.get("stats"), dict):
            raise ValueError("JSON evidence requires character and stats fields.")
        title = clean_text(data["character"])
        for label, value in data["stats"].items():
            key = STAT_LABELS.get(clean_text(label).lower().replace("_", " "))
            if key and isinstance(value, str) and key not in candidates:
                candidates[key] = clean_text(value)
    else:
        raise ValueError("Unsupported evidence format.")
    # Require an exact normalized resolved identity, not a fuzzy name match.
    if norm(title) != norm(character_title) or not identity_title_ok(character_title, title):
        raise ValueError("Evidence character identity does not match.")
    claims = {}
    for key, value in candidates.items():
        if isinstance(value, str) and 0 < len(value) <= 7000 and usable_stat(key, value):
            claims[key] = {"value": value, "source_url": url, "source_name": name.strip(), "verified": False}
    return {"character": title, "source": {"name": name.strip(), "url": url, "kind": "custom", "verified": False}, "claims": claims, "applied_to_comparison": False}


@app.post("/api/sources/validate")
def api_validate_custom_sources():
    # Stateless: the browser owns the source list; no shared server-side storage.
    if request.content_length is None or request.content_length > 131072:
        return jsonify({"error": "Source list is too large or missing."}), 413
    body = request.get_json(silent=True)
    items = body.get("sources") if isinstance(body, dict) else None
    if not isinstance(items, list) or len(items) > 50:
        return jsonify({"error": "Provide a list of up to 50 sources."}), 400
    validated = []
    seen = set()
    for index, item in enumerate(items):
        try:
            if not isinstance(item, dict):
                raise ValueError("Invalid source.")
            name = item.get("name")
            enabled = item.get("enabled", True)
            if not isinstance(name, str) or not 1 <= len(name.strip()) <= 80 or any(ord(ch) < 32 for ch in name):
                raise ValueError("Enter a source name of 1 to 80 characters.")
            if not isinstance(enabled, bool):
                raise ValueError("Enabled must be a boolean.")
            url = validate_custom_source_url(item.get("url"))
            if url in seen:
                raise ValueError("Duplicate source URL.")
            seen.add(url)
            validated.append({"name": name.strip(), "url": url, "enabled": enabled})
        except ValueError as exc:
            return jsonify({"error": str(exc), "index": index}), 400
    return jsonify({"sources": validated, "validation": "syntax_only", "research_enabled": True})


@app.post("/api/disambiguate")
def api_disambiguate():
    body = request.get_json(force=True) or {}
    q = clean_text(body.get("query", ""))
    if not q:
        return jsonify({"query": q, "ambiguous": False, "candidates": []})
    candidates = ambiguous_candidates(q)
    return jsonify({"query": q, "ambiguous": len(candidates) > 1, "candidates": candidates})

@app.post("/api/character")
def api_character():
    body = request.get_json(force=True) or {}
    q = clean_text(body.get("query", ""))
    ids, conflicts = validate_mode_combo(body.get("modes", body.get("mode", "all_fully_adapted")))
    if conflicts: return jsonify({"error": " ".join(conflicts)}), 400
    if not q: return jsonify({"error":"Enter a character name."}), 400
    try:
        result = asdict(research_character(q, research_mode_for(ids), sanitize_custom_sources(body.get("custom_sources"))))
        result["active_modes"] = ids
        return jsonify(result)
    except Exception as e: return jsonify({"error":str(e)}), 500

@app.post("/api/compare")
def api_compare():
    body = request.get_json(force=True) or {}
    a_name, b_name = clean_text(body.get("a", "")), clean_text(body.get("b", ""))
    question = clean_text(body.get("question", "Who wins and why?"))
    ids, conflicts = validate_mode_combo(body.get("modes", body.get("mode", "all_fully_adapted")))
    if conflicts: return jsonify({"error": " ".join(conflicts)}), 400
    mode = "+".join(ids)
    research_mode = research_mode_for(ids)
    if not a_name or not b_name: return jsonify({"error":"Provide two character names."}), 400
    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            fa, fb = pool.submit(research_character, a_name, research_mode, sanitize_custom_sources(body.get("custom_sources"))), pool.submit(research_character, b_name, research_mode, sanitize_custom_sources(body.get("custom_sources")))
            a, b = fa.result(), fb.result()
        theories = sanitize_theories(body.get("theories") or [])
        cmp = apply_theories(compare_chars(a, b, mode), a, b, theories, mode)
        show_canon_verdict = body.get("show_canon_verdict", True) is not False
        detail = normalize_output_detail(body.get("output_detail", "full"))
        info = mode_info_for(ids)
        answer = format_local_answer(a, b, cmp, question, mode, show_canon_verdict, detail)
        return jsonify({"a":asdict(a),"b":asdict(b),"comparison":cmp,"answer":answer,"mode":mode,"modes":ids,"mode_label":info["label"],"output_detail":detail,"theory_count":len(cmp.get("theories") or [])})
    except Exception as e:
        return jsonify({"error":str(e)}), 500

@app.post("/api/multi")
def api_multi():
    body = request.get_json(force=True) or {}
    names = [clean_text(x) for x in (body.get("characters") or []) if clean_text(x)]
    ids, conflicts = validate_mode_combo(body.get("modes", body.get("mode", "all_fully_adapted")))
    if conflicts: return jsonify({"error": " ".join(conflicts)}), 400
    mode = "+".join(ids)
    research_mode = research_mode_for(ids)
    if len(names) < 3:
        return jsonify({"error": "Provide at least three characters for a free-for-all."}), 400
    names = names[:8]
    try:
        chars = {}
        with ThreadPoolExecutor(max_workers=min(MAX_WORKERS, len(names))) as pool:
            futs = {pool.submit(research_character, n, research_mode, sanitize_custom_sources(body.get("custom_sources"))): n for n in names}
            for fut in as_completed(futs): chars[futs[fut]] = fut.result()
        ordered = [chars[n] for n in names]
        scores = {c.title: 0.0 for c in ordered}; wins = {c.title: 0 for c in ordered}; losses = {c.title: 0 for c in ordered}; draws = {c.title: 0 for c in ordered}
        pairings = []; theories = sanitize_theories(body.get("theories") or [])
        for i in range(len(ordered)):
            for j in range(i + 1, len(ordered)):
                a, b = ordered[i], ordered[j]
                pair_theories = theories_for_multi_pair(theories, i, j, a, b)
                cmp = apply_theories(compare_chars(a, b, mode), a, b, pair_theories, mode)
                winner = cmp.get("winner", "Inconclusive")
                if winner == a.title: wins[a.title] += 1; losses[b.title] += 1; scores[a.title] += 3
                elif winner == b.title: wins[b.title] += 1; losses[a.title] += 1; scores[b.title] += 3
                else: draws[a.title] += 1; draws[b.title] += 1; scores[a.title] += 1; scores[b.title] += 1
                pairings.append({"a": a.title, "b": b.title, "winner": winner, "comparison": cmp})
        ranking = sorted(ordered, key=lambda c: (scores[c.title], wins[c.title], -losses[c.title]), reverse=True)
        top = ranking[0]
        tied = len(ranking) > 1 and scores[ranking[0].title] == scores[ranking[1].title] and wins[ranking[0].title] == wins[ranking[1].title]
        info = mode_info_for(ids); mode_label = info["label"]
        lines = [f"**{mode_label}**", "", info["description"], ""]
        if tied:
            leaders = [c.title for c in ranking if scores[c.title] == scores[top.title] and wins[c.title] == wins[top.title]]
            lines.append(f"**Free-for-all verdict: inconclusive between {', '.join(leaders)}.**")
        else:
            lines.append(f"**Free-for-all verdict: {top.title} wins.**")
            top_pairings = [x for x in pairings if x["a"] == top.title or x["b"] == top.title]
            top_wins = [x for x in top_pairings if x["winner"] == top.title]
            if top_wins:
                lines += ["", "**Why the leader ranks first:**"]
                seen = []; lookup = {c.title: c for c in ordered}
                for item in top_wins:
                    other_name = item["b"] if item["a"] == top.title else item["a"]; other = lookup[other_name]
                    reasons = strongest_reasons(top, other, item["comparison"], mode) if item["a"] == top.title else strongest_reasons(other, top, item["comparison"], mode)
                    for reason in reasons[:2]:
                        if reason not in seen: seen.append(reason); lines.append(f"- {reason}")
                    if len(seen) >= 4: break
        lines += ["", "**Overall ranking:**"]
        for idx, c in enumerate(ranking, 1):
            record = f"{wins[c.title]}W-{losses[c.title]}L-{draws[c.title]}D"; known, total, coverage = data_completeness(c, mode)
            lines.append(f"- **#{idx} {c.title}:** {record}, {scores[c.title]:.0f} points, {coverage}% profile-field coverage.")
        lines += ["", "**Head-to-head breakdown:**"]; lookup = {c.title: c for c in ordered}
        for item in pairings:
            left, right = lookup[item["a"]], lookup[item["b"]]
            if item["winner"] == "Inconclusive": lines.append(f"- **{item['a']} vs {item['b']}:** Inconclusive — the scored categories are too close or incomplete.")
            else:
                reasons = strongest_reasons(left, right, item["comparison"], mode); short_reason = reasons[0] if reasons else "The combined scored categories favor the winner."
                lines.append(f"- **{item['a']} vs {item['b']}: {item['winner']} wins.** {short_reason}")
        lines += ["", "**Key scaling snapshot:**"]
        for c in ranking: lines.append(f"- **{c.title}:** Tier {stat_summary(stat_value(c, 'tier', mode), 90)}; AP {stat_summary(stat_value(c, 'attack_potency', mode), 90)}; Speed {stat_summary(stat_value(c, 'speed', mode), 90)}; Durability {stat_summary(stat_value(c, 'durability', mode), 90)}.")
        lines += ["", "**Versions used:**"]
        for c in ordered:
            canon = c.canon or {}; lines.append(f"- **{c.title}:** {canon.get('version', 'Canon version')} — {canon.get('source', 'canon source material')}.")
        lines += ["", "**Active rules:**", f"- {mode_label}.", "", "**Canon note:** Normal characters are not treated as non-canon composites unless that version is explicitly named."]
        detail = normalize_output_detail(body.get("output_detail", "full"))
        answer = "\n".join(lines)
        verdict = "Inconclusive" if tied else f"{top.title} wins"
        if detail == "verdict":
            answer = f"**Free-for-all verdict: {verdict}.**"
        elif detail == "sentence":
            answer = f"**Free-for-all verdict: {verdict}.** {top.title} finishes with {wins[top.title]} win(s), {losses[top.title]} loss(es), and {draws[top.title]} draw(s) across the head-to-head comparisons."
        elif detail == "paragraph":
            top_reason = ""
            for item in pairings:
                if item["winner"] == top.title:
                    left, right = lookup[item["a"]], lookup[item["b"]]
                    rr = strongest_reasons(left, right, item["comparison"], mode)
                    if rr: top_reason = rr[0]; break
            answer = f"**{mode_label} — Free-for-all verdict: {verdict}.** {top.title} ranks first with {wins[top.title]} win(s), {losses[top.title]} loss(es), and {draws[top.title]} draw(s). {top_reason or 'The combined head-to-head scoring places them first.'}"
        elif detail == "verdict_stats":
            out = [f"**Free-for-all verdict: {verdict}.**", "", "**Core stats:**"]
            for c in ranking:
                out.append(f"- **{c.title}:** Tier {stat_summary(stat_value(c, 'tier', mode), 90)}; AP {stat_summary(stat_value(c, 'attack_potency', mode), 90)}; Durability {stat_summary(stat_value(c, 'durability', mode), 90)}; Speed {stat_summary(stat_value(c, 'speed', mode), 90)}")
            answer = "\n".join(out)
        elif detail == "stats":
            out = ["**Stats only**", ""]
            for c in ordered:
                out.append(f"- **{c.title}:** Tier {stat_summary(stat_value(c, 'tier', mode), 90)}; AP {stat_summary(stat_value(c, 'attack_potency', mode), 90)}; Durability {stat_summary(stat_value(c, 'durability', mode), 90)}; Speed {stat_summary(stat_value(c, 'speed', mode), 90)}; Stamina {stat_summary(stat_value(c, 'stamina', mode), 80)}; Range {stat_summary(stat_value(c, 'range', mode), 80)}")
            answer = "\n".join(out)
        elif detail == "abilities":
            out = ["**Abilities only**", ""]
            for c in ordered:
                aa = ability_terms(c)
                out.append(f"- **{c.title}:** {', '.join(aa[:20]) if aa else stat_summary(stat_value(c, 'powers_and_abilities', mode), 420)}")
            answer = "\n".join(out)
        elif detail == "reasons":
            out = [f"**Why {verdict}:**", ""]
            for item in pairings:
                left, right = lookup[item["a"]], lookup[item["b"]]
                rr = strongest_reasons(left, right, item["comparison"], mode)
                out.append(f"- **{item['a']} vs {item['b']}:** {(rr[0] if rr else 'The combined scored categories determine this head-to-head result.')}")
            answer = "\n".join(out)
        elif detail == "win_conditions":
            out = ["**Win conditions only**", ""]
            for item in pairings:
                left, right = lookup[item["a"]], lookup[item["b"]]
                cmpx = item["comparison"]
                for x in win_conditions(left, right, cmpx, "a", mode)[:1]: out.append(f"- **{left.title} vs {right.title}:** {x}")
                for x in win_conditions(right, left, cmpx, "b", mode)[:1]: out.append(f"- **{right.title} vs {left.title}:** {x}")
            answer = "\n".join(out)
        elif detail == "sources":
            out = ["**Sources only**", ""]
            for c in ordered:
                sn = [x.get("name", "Wiki") for x in (c.sources or [])]
                out.append(f"- **{c.title}:** {', '.join(dict.fromkeys(sn)) if sn else 'No source cards available.'}")
            out += ["", "Open the source cards below to check the underlying wiki pages."]
            answer = "\n".join(out)
        elif detail == "theories":
            if not theories:
                answer = "**No active theories for this chat.** Add theories in **Settings → Theories & hypotheticals**."
            else:
                theory_lines = []
                for item in theories:
                    target = names[0] if item.get("target") == "a" else names[1] if item.get("target") == "b" and len(names) > 1 else "All participants"
                    labels = " + ".join(THEORY_EFFECT_LABELS.get(x, x) for x in item.get("effects", [item.get("effect", "other")]))
                    theory_lines.append(f"- **{target}:** {item.get('claim', '')} — {labels} ({THEORY_STRENGTHS[item.get('strength', 'assume_true')][0].lower()}).")
                answer = "\n".join([f"**Theory-based free-for-all verdict: {verdict}.**", "", "**Applied theories:**", *theory_lines])
        elif detail in {"standard", "detailed"}:
            short = [f"**{mode_label}**", "", f"**Free-for-all verdict: {verdict}.**", "", "**Ranking:**"]
            limit = len(ranking) if detail == "detailed" else min(5, len(ranking))
            for idx, c in enumerate(ranking[:limit], 1): short.append(f"- **#{idx} {c.title}:** {wins[c.title]}W-{losses[c.title]}L-{draws[c.title]}D")
            short += ["", "**Key head-to-head results:**"]
            for item in pairings[:8 if detail == "detailed" else 4]: short.append(f"- **{item['a']} vs {item['b']}:** {item['winner']}")
            if theories:
                short += ["", f"**Theories active:** {len(theories)} saved assumption(s) were applied where their target character participated."]
            answer = "\n".join(short)
        return jsonify({"characters": [asdict(c) for c in ordered], "ranking": [c.title for c in ranking], "pairings": pairings, "answer": answer, "mode": mode, "modes": ids, "mode_label": mode_label, "output_detail": detail, "theory_count": len(theories)})
    except Exception as e: return jsonify({"error": str(e)}), 500

@app.post("/api/gauntlet")
def api_gauntlet():
    body = request.get_json(force=True) or {}
    base_name = clean_text(body.get("base", "")); opponents = [clean_text(x) for x in (body.get("opponents") or []) if clean_text(x)]
    ids, conflicts = validate_mode_combo(body.get("modes", body.get("mode", "all_fully_adapted")))
    if conflicts: return jsonify({"error": " ".join(conflicts)}), 400
    mode = "+".join(ids); research_mode = research_mode_for(ids)
    if not base_name or not opponents: return jsonify({"error": "Provide a base character and at least one opponent."}), 400
    opponents = opponents[:10]
    try:
        names = [base_name] + opponents; chars = {}
        with ThreadPoolExecutor(max_workers=min(MAX_WORKERS, len(names))) as pool:
            futs = {pool.submit(research_character, n, research_mode, sanitize_custom_sources(body.get("custom_sources"))): n for n in names}
            for fut in as_completed(futs): chars[futs[fut]] = fut.result()
        base = chars[base_name]; theories = sanitize_theories(body.get("theories") or []); results = []
        for name in opponents:
            other = chars[name]; cmp = apply_theories(compare_chars(base, other, mode), base, other, theories, mode)
            verdict = "Inconclusive" if cmp["winner"] == "Inconclusive" else f"{cmp['winner']} wins"
            results.append({"opponent": asdict(other), "comparison": cmp, "verdict": verdict})
        info = mode_info_for(ids); intro = info["description"]
        lines = [f"**{info['label']}**", "", intro, "", f"**Gauntlet: {base.title} vs {len(results)} opponent(s)**", ""]
        base_wins = sum(1 for x in results if x["comparison"]["winner"] == base.title); base_losses = sum(1 for x in results if x["comparison"]["winner"] not in {base.title, "Inconclusive"}); draws = len(results)-base_wins-base_losses
        lines.append(f"**Overall record: {base_wins} win(s), {base_losses} loss(es), {draws} inconclusive.**")
        lines += ["", "**Match-by-match analysis:**"]
        for item in results:
            other = Character(**item["opponent"]); cmp = item["comparison"]
            if cmp["winner"] == "Inconclusive": lines.append(f"- **{base.title} vs {other.title}: Inconclusive.** The available scored categories do not create a reliable enough separation.")
            else:
                reasons = strongest_reasons(base, other, cmp, mode); reason = reasons[0] if reasons else "The combined scored categories favor the winner."
                lines.append(f"- **{base.title} vs {other.title}: {cmp['winner']} wins.** {reason}")
        lines += ["", "**Base character profile:**", f"- Tier: {stat_summary(stat_value(base, 'tier', mode), 120)}", f"- Attack potency: {stat_summary(stat_value(base, 'attack_potency', mode), 120)}", f"- Speed: {stat_summary(stat_value(base, 'speed', mode), 120)}", f"- Durability: {stat_summary(stat_value(base, 'durability', mode), 120)}"]
        abilities = ability_terms(base)
        if abilities and not mode_has(mode, "no_hax"): lines.append(f"- Recognized abilities: {', '.join(abilities[:10])}.")
        lines += ["", "**Active rules:**", f"- {info['label']}.", "", "**Canon note:** Each opponent is researched separately using the selected continuity/source rules."]
        detail = normalize_output_detail(body.get("output_detail", "full"))
        answer = "\n".join(lines)
        if detail == "verdict":
            answer = f"**Gauntlet result: {base.title} — {base_wins} win(s), {base_losses} loss(es), {draws} inconclusive.**"
        elif detail == "sentence":
            stop = next((x["opponent"]["title"] for x in results if x["comparison"]["winner"] not in {base.title, "Inconclusive"}), None)
            answer = f"**{base.title} finishes the gauntlet {base_wins}-{base_losses} with {draws} inconclusive result(s).**" + (f" The first clear loss is against {stop}." if stop else "")
        elif detail == "paragraph":
            result_text = ", ".join(f"{x['opponent']['title']}: {x['verdict']}" for x in results[:5])
            answer = f"**{info['label']} — {base.title} gauntlet: {base_wins} win(s), {base_losses} loss(es), {draws} inconclusive.** {result_text}."
        elif detail == "verdict_stats":
            out = [f"**Gauntlet result: {base.title} — {base_wins} win(s), {base_losses} loss(es), {draws} inconclusive.**", "", "**Core stats:**", f"- **{base.title}:** Tier {stat_summary(stat_value(base, 'tier', mode), 90)}; AP {stat_summary(stat_value(base, 'attack_potency', mode), 90)}; Durability {stat_summary(stat_value(base, 'durability', mode), 90)}; Speed {stat_summary(stat_value(base, 'speed', mode), 90)}"]
            for item in results:
                c = Character(**item["opponent"]); out.append(f"- **{c.title}:** Tier {stat_summary(stat_value(c, 'tier', mode), 90)}; AP {stat_summary(stat_value(c, 'attack_potency', mode), 90)}; Durability {stat_summary(stat_value(c, 'durability', mode), 90)}; Speed {stat_summary(stat_value(c, 'speed', mode), 90)}")
            answer = "\n".join(out)
        elif detail == "stats":
            out = ["**Stats only**", "", f"- **{base.title}:** Tier {stat_summary(stat_value(base, 'tier', mode), 90)}; AP {stat_summary(stat_value(base, 'attack_potency', mode), 90)}; Durability {stat_summary(stat_value(base, 'durability', mode), 90)}; Speed {stat_summary(stat_value(base, 'speed', mode), 90)}; Stamina {stat_summary(stat_value(base, 'stamina', mode), 80)}; Range {stat_summary(stat_value(base, 'range', mode), 80)}"]
            for item in results:
                c = Character(**item["opponent"]); out.append(f"- **{c.title}:** Tier {stat_summary(stat_value(c, 'tier', mode), 90)}; AP {stat_summary(stat_value(c, 'attack_potency', mode), 90)}; Durability {stat_summary(stat_value(c, 'durability', mode), 90)}; Speed {stat_summary(stat_value(c, 'speed', mode), 90)}; Stamina {stat_summary(stat_value(c, 'stamina', mode), 80)}; Range {stat_summary(stat_value(c, 'range', mode), 80)}")
            answer = "\n".join(out)
        elif detail == "abilities":
            out = ["**Abilities only**", ""]
            for c in [base] + [Character(**x["opponent"]) for x in results]:
                aa = ability_terms(c); out.append(f"- **{c.title}:** {', '.join(aa[:20]) if aa else stat_summary(stat_value(c, 'powers_and_abilities', mode), 420)}")
            answer = "\n".join(out)
        elif detail == "reasons":
            out = ["**Reasons only**", ""]
            for item in results:
                other = Character(**item["opponent"]); rr = strongest_reasons(base, other, item["comparison"], mode)
                out.append(f"- **{base.title} vs {other.title}:** {(rr[0] if rr else 'The combined scored categories determine this result.')}")
            answer = "\n".join(out)
        elif detail == "win_conditions":
            out = ["**Win conditions only**", ""]
            for item in results:
                other = Character(**item["opponent"]); cmpx = item["comparison"]
                for x in win_conditions(base, other, cmpx, "a", mode)[:1]: out.append(f"- **{base.title} vs {other.title}:** {x}")
                for x in win_conditions(other, base, cmpx, "b", mode)[:1]: out.append(f"- **{other.title} vs {base.title}:** {x}")
            answer = "\n".join(out)
        elif detail == "sources":
            out = ["**Sources only**", ""]
            for c in [base] + [Character(**x["opponent"]) for x in results]:
                sn = [x.get("name", "Wiki") for x in (c.sources or [])]; out.append(f"- **{c.title}:** {', '.join(dict.fromkeys(sn)) if sn else 'No source cards available.'}")
            out += ["", "Open the source cards below to check the underlying wiki pages."]
            answer = "\n".join(out)
        elif detail == "theories":
            if not theories:
                answer = "**No active theories for this chat.** Add theories in **Settings → Theories & hypotheticals**."
            else:
                theory_lines = []
                for item in theories:
                    target = base.title if item.get("target") == "a" else "Each opponent" if item.get("target") == "b" else "Both sides"
                    labels = " + ".join(THEORY_EFFECT_LABELS.get(x, x) for x in item.get("effects", [item.get("effect", "other")]))
                    theory_lines.append(f"- **{target}:** {item.get('claim', '')} — {labels} ({THEORY_STRENGTHS[item.get('strength', 'assume_true')][0].lower()}).")
                answer = "\n".join([f"**Theory-based gauntlet result: {base.title} — {base_wins} win(s), {base_losses} loss(es), {draws} inconclusive.**", "", "**Applied theories:**", *theory_lines])
        elif detail in {"standard", "detailed"}:
            short = [f"**{info['label']}**", "", f"**Gauntlet result: {base.title} — {base_wins} win(s), {base_losses} loss(es), {draws} inconclusive.**", "", "**Matchups:**"]
            for item in results[:10 if detail == "detailed" else 5]:
                short.append(f"- **vs {item['opponent']['title']}:** {item['verdict']}")
            if theories:
                short += ["", f"**Theories active:** {len(theories)} saved assumption(s) were applied to each applicable matchup."]
            answer = "\n".join(short)
        return jsonify({"base": asdict(base), "results": results, "intro": intro, "answer": answer, "mode": mode, "modes": ids, "mode_label": info["label"], "output_detail": detail, "theory_count": len(theories)})
    except Exception as e: return jsonify({"error": str(e)}), 500


def prepare_identification_image(file_storage):
    raw = file_storage.read()
    if not raw:
        raise ValueError("The uploaded image is empty.")
    if len(raw) > 10 * 1024 * 1024:
        raise ValueError("Images must be 10 MB or smaller.")
    try:
        image = Image.open(io.BytesIO(raw))
        image = ImageOps.exif_transpose(image)
        image.thumbnail((1600, 1600))
        if image.mode not in {"RGB", "L"}:
            canvas = Image.new("RGB", image.size, "white")
            if "A" in image.getbands():
                canvas.paste(image, mask=image.getchannel("A"))
            else:
                canvas.paste(image.convert("RGB"))
            image = canvas
        elif image.mode == "L":
            image = image.convert("RGB")
        out = io.BytesIO()
        image.save(out, format="JPEG", quality=90, optimize=True)
        return out.getvalue(), image.size
    except (UnidentifiedImageError, OSError, ValueError) as e:
        raise ValueError("Upload a valid PNG, JPG, WEBP, GIF, or other normal image file.") from e

def clean_candidate_name(value):
    text = clean_text(value)
    text = re.sub(r"\s*\([^)]*(?:series|character|anime|manga)[^)]*\)\s*", " ", text, flags=re.I)
    text = re.sub(r"\s+", " ", text).strip(" -_/|,;")
    if not text or len(text) < 2 or len(text) > 100:
        return ""
    if norm(text) in {"original", "original character", "unknown", "various", "multiple characters", "none"}:
        return ""
    return CHARACTER_ALIASES.get(norm(text), text)

def split_candidate_names(value):
    if isinstance(value, list):
        parts = value
    else:
        parts = re.split(r"\s*[,;/|]\s*|\s+&\s+|\s+and\s+", str(value or ""), flags=re.I)
    out = []
    seen = set()
    for part in parts:
        name = clean_candidate_name(part)
        key = norm(name) if name else ""
        if name and key not in seen:
            seen.add(key)
            out.append(name)
    return out

def saucenao_identify(image_bytes):
    params = {"output_type": 2, "db": 999, "numres": 8}
    key = os.getenv("SAUCENAO_API_KEY", "").strip()
    if key:
        params["api_key"] = key
    r = requests.post("https://saucenao.com/search.php", params=params, files={"file": ("verus-upload.jpg", image_bytes, "image/jpeg")}, headers={"User-Agent": USER_AGENT}, timeout=max(TIMEOUT, 20))
    r.raise_for_status()
    data = r.json()
    candidates = []
    matches = []
    for item in data.get("results") or []:
        header = item.get("header") or {}
        body = item.get("data") or {}
        try:
            similarity = max(0.0, min(1.0, float(header.get("similarity", 0)) / 100.0))
        except Exception:
            similarity = 0.0
        names = []
        for key_name in ("characters", "character"):
            names.extend(split_candidate_names(body.get(key_name)))
        source = clean_text(body.get("source") or body.get("title") or body.get("eng_name") or body.get("jp_name") or header.get("index_name") or "SauceNAO match")
        urls = body.get("ext_urls") or []
        if isinstance(urls, str):
            urls = [urls]
        match = {"source": source, "similarity": round(similarity, 4), "url": next((u for u in urls if isinstance(u, str) and u.startswith("http")), ""), "index": clean_text(header.get("index_name", ""))}
        matches.append(match)
        for name in names:
            candidates.append({"name": name, "confidence": round(similarity, 4), "method": "Source metadata", "source": source, "url": match["url"]})
    return candidates, matches[:6]

def trace_moe_identify(image_bytes):
    r = requests.post("https://api.trace.moe/search?anilistInfo", files={"image": ("verus-upload.jpg", image_bytes, "image/jpeg")}, headers={"User-Agent": USER_AGENT}, timeout=max(TIMEOUT, 25))
    r.raise_for_status()
    data = r.json()
    matches = []
    for item in (data.get("result") or [])[:5]:
        anilist = item.get("anilist") or {}
        titles = anilist.get("title") or {} if isinstance(anilist, dict) else {}
        title = titles.get("english") or titles.get("romaji") or titles.get("native") or str(anilist if not isinstance(anilist, dict) else "")
        try:
            similarity = max(0.0, min(1.0, float(item.get("similarity", 0))))
        except Exception:
            similarity = 0.0
        matches.append({"title": clean_text(title), "similarity": round(similarity, 4), "episode": item.get("episode"), "from": item.get("from"), "to": item.get("to"), "preview": item.get("image") or "", "anilist_id": anilist.get("id") if isinstance(anilist, dict) else None})
    return matches

def anilist_cast_candidates(media_id):
    if not media_id:
        return []
    gql = "query($id:Int){Media(id:$id){characters(sort:[ROLE,RELEVANCE,ID],perPage:20){edges{role node{id name{full} image{large}}}}}}"
    data = api_post("https://graphql.anilist.co", {"query": gql, "variables": {"id": int(media_id)}}).json().get("data", {}).get("Media", {})
    out = []
    for edge in (data.get("characters", {}) or {}).get("edges", []) or []:
        node = edge.get("node") or {}
        name = clean_candidate_name((node.get("name") or {}).get("full", ""))
        if name:
            out.append({"name": name, "role": clean_text(edge.get("role", "")), "image": ((node.get("image") or {}).get("large") or ""), "anilist_id": node.get("id")})
    return out[:20]


def merge_identification_candidates(candidates):
    merged = {}
    for item in candidates:
        name = clean_candidate_name(item.get("name"))
        if not name:
            continue
        key = norm(name)
        old = merged.get(key)
        if old is None or float(item.get("confidence", 0)) > float(old.get("confidence", 0)):
            merged[key] = {**item, "name": name}
    return sorted(merged.values(), key=lambda x: float(x.get("confidence", 0)), reverse=True)[:8]

@app.post("/api/identify-image")
def api_identify_image():
    file_storage = request.files.get("image")
    if not file_storage:
        return jsonify({"error": "Choose an image first."}), 400
    try:
        image_bytes, size = prepare_identification_image(file_storage)
        candidates = []
        sauce_matches = []
        anime_matches = []
        warnings = []
        with ThreadPoolExecutor(max_workers=2) as pool:
            jobs = {pool.submit(saucenao_identify, image_bytes): "sauce", pool.submit(trace_moe_identify, image_bytes): "trace"}
            for fut in as_completed(jobs):
                kind = jobs[fut]
                try:
                    result = fut.result()
                    if kind == "sauce":
                        sauce_candidates, sauce_matches = result
                        candidates.extend(sauce_candidates)
                    else:
                        anime_matches = result
                except Exception as e:
                    warnings.append(f"{kind}: {clean_text(str(e))[:180]}")
        candidates = merge_identification_candidates(candidates)
        candidates = [x for x in candidates if float(x.get("confidence", 0)) >= 0.55]
        strong_anime_matches = [x for x in anime_matches if float(x.get("similarity", 0)) >= 0.88]
        cast_candidates = []
        if strong_anime_matches and not candidates:
            try:
                cast_candidates = anilist_cast_candidates(strong_anime_matches[0].get("anilist_id"))
            except Exception:
                cast_candidates = []
        best = candidates[0] if candidates else None
        if best and best.get("confidence", 0) >= 0.72:
            status = "character_match"
        elif candidates:
            status = "possible_character"
        elif strong_anime_matches:
            status = "series_match"
        else:
            status = "uncertain"
        return jsonify({"status": status, "best": best, "candidates": candidates, "cast_candidates": cast_candidates, "anime_matches": strong_anime_matches[:5], "weak_anime_matches": anime_matches[:5], "source_matches": sauce_matches, "warnings": warnings, "image_size": {"width": size[0], "height": size[1]}, "privacy": "The image is processed in memory and sent to reverse-image matching services for identification. Versus does not save the upload to disk."})
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    except Exception as e:
        return jsonify({"error": clean_text(str(e)) or "Image identification failed."}), 500

def local_network_ip():
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("8.8.8.8", 80))
        return sock.getsockname()[0]
    except OSError:
        try:
            return socket.gethostbyname(socket.gethostname())
        except OSError:
            return "127.0.0.1"
    finally:
        sock.close()

@app.get("/api/network")
def network_info():
    port = int(os.getenv("PORT", "5001"))
    if os.getenv("VERCEL"):
        host = request.headers.get("x-forwarded-host") or request.host
        scheme = request.headers.get("x-forwarded-proto") or "https"
        return jsonify({"local": "Vercel deployment", "lan": "", "public": f"{scheme}://{host}", "ip": "", "port": port, "deployment": "vercel"})
    ip = local_network_ip()
    return jsonify({"local": f"http://127.0.0.1:{port}", "lan": f"http://{ip}:{port}", "public": "", "ip": ip, "port": port, "deployment": "local"})

@app.get("/<path:filename>")
def public_file(filename):
    path = PUBLIC_DIR / filename
    if path.is_file():
        return send_from_directory(PUBLIC_DIR, filename)
    return send_from_directory(PUBLIC_DIR, "index.html")

if __name__ == "__main__":
    app.run(host=os.getenv("HOST", "0.0.0.0"), port=int(os.getenv("PORT", "5001")), debug=os.getenv("DEBUG") == "1")
