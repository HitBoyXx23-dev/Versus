# Versus

A local Python character comparison web app with automatic public wiki research, deterministic matchup rules, source-aware canon modes, theories/hypotheticals, multi-character free-for-alls, and gauntlets.

## Windows

Run `start.bat`, then `start.bat`.

Open `http://127.0.0.1:5001`.

## Linux/macOS

Run:

```bash
chmod +x start.sh
./start.sh
```

## Output analysis

1v1 results include the verdict, verdict strength, evidence confidence, decisive reasons, stat-gap analysis, category scoring, win conditions for both characters, ability interactions and counters, likely battle flow, secondary factors, underdog comeback paths, data-quality coverage, theories, canon versions, and sources.

Free-for-alls include overall ranking, records, head-to-head reasoning, scaling snapshots, ability variables, and data-quality context.

Gauntlets include the overall run record, first stopping opponent, match-by-match reasons, base-character scaling, and the variables that determine the run.

No AI model or API key is required.

## Chat commands

- `#settings` opens Settings.
- `#sources` opens the automatic source list.
- `#theories` opens the current chat theory manager.
- `#modes` opens the current chat multi-mode selector.
- `#new` starts a new chat.
- `#help` shows the command list.
- `#detail full`, `#detail detailed`, `#detail standard`, `#detail paragraph`, `#detail sentence`, `#detail verdict`, and `#detail theories` change response detail quickly.

## Response detail

Settings includes Full analysis, Detailed, Standard, Paragraph, One sentence, Verdict only, and Theories only. The selected detail level applies to 1v1 comparisons, free-for-alls, and gauntlets.

## Theory behavior

Theory assumptions are stored per chat and sent through the comparison pipeline for 1v1s, gauntlets, and free-for-alls. Multi-effect claims can activate more than one hypothetical category. Outcome/world-obedience assumptions set to Assume true or Decisive can override ordinary stat scoring unless the active battle rules disable that type of effect.

Response views include Full analysis, Detailed, Standard, Paragraph, One sentence, Verdict only, Verdict + stats, Stats only, Abilities only, Reasons only, Win conditions only, Sources only, and Theories only.

## Image character identification

Use the + button beside the chat composer to upload an image, drag an image onto the composer, paste an image from the clipboard, or type `#image`.

Versus checks reverse-image metadata for character-name matches and also checks anime screenshot matches. High-confidence character candidates can be inserted directly into the current matchup with the Use button. If only the anime or episode can be matched, Versus reports the series match and asks for a clearer character crop rather than inventing an identity.

Uploaded images are processed in memory and are not saved to disk by Versus. Image matching sends the upload to third-party reverse-image services, so do not upload private images. Fan art, edited images, heavy crops, and screenshots containing several characters can produce incorrect results.

## Rules-based chat

Versus supports normal conversational messages without an LLM, including greetings, help questions, character profile questions, and matchup follow-ups such as `why?`, `show stats`, `show abilities`, and `show sources`.

## Image matching

Low-confidence scene matches are hidden instead of being presented as likely identifications. Character matches require stronger reverse-image metadata confidence, and series-only results require a stronger trace similarity threshold.


Versus can research characters from anime, manga, light novels, web novels, comics, movies, games, and mixed fictional franchises through its configured public sources and any user-added sources.


Branding uses the supplied Versus V logo at static/verus-logo.png. The same mark is used for favicons and application icons.


## Same-network access

Versus listens on port 5001. Run `start.bat`; the terminal prints the LAN address to open on another device connected to the same Wi-Fi or LAN. The same address is also shown in Settings under Network access. If Windows Firewall prompts, allow Python on Private networks.


## Vercel

Deploy the project root directly to Vercel. The frontend lives in `public/`, while `app.py` provides the Flask API. Vercel serves files in `public/` through its CDN and runs the Flask backend with the Python runtime.


## Matchup engine v11

Versus now separates movement speed from reaction/perception statements, refuses to force a verdict from a single weak category, scores ability quality instead of raw keyword count, checks permanent bypasses against explicit resistances, distinguishes reliable from unresolved comparison axes, and reduces confidence when major evidence remains non-comparable. Old profile caches use a new version key so previous verdicts are not reused.


Universal discovery engine v14

Versus is a non-LLM fictional-character research and matchup engine. It can research anime, manga, light novels, web novels, games, movies, TV series, comics, and other fictional media.

Discovery sources include configured MediaWiki/Fandom communities, VS Battles Wiki, Character Stats and Profiles, Wikipedia, Anime Characters Database, AniList, MyAnimeList through Jikan, Wikidata, PokéAPI, SWAPI, and the Rick and Morty API. Dedicated franchise wikis remain preferred for lore when a strong match exists. Scaling-community claims are treated as sourced claims rather than objective facts.

The v14 engine separates raw scaling, attack potency, durability, movement/reaction speed, combat skill, stamina/resources, intelligence/analysis, range, survivability, offensive hax, defensive hax, control abilities, lethal bypasses, resistances, disputed cosmology interpretations, and explicit matchup counters. Weak secondary categories cannot override a strong contradictory win condition by themselves.

Image identification uses reverse-image matching first. If a high-confidence anime scene identifies the series but not the character, Versus can retrieve the AniList cast as clearly labeled candidates.


Versus v15 improves interpretation-sensitive matchups by separating higher-end cosmology scenarios from conservative direct-evidence scenarios. It also recognizes named endgame abilities for supported canon versions and reports ability toolkit quality instead of using a raw ability-count sentence.

## Custom research sources

Open Sources or Settings > Custom research sources. Save up to 50 public HTTPS character page URLs or MediaWiki API endpoints. Enable up to six at once. Select the character, canon mode, evidence type and priority. Edit, disable or remove sources. Sources are browser-local and sent with character research, 1v1 comparisons, multi-character battles and gauntlets. Custom page headings must match the character; only recognized structured stats affect scoring. Custom research bypasses shared caches. Errors appear on source cards. Redirects are bounded and every destination is revalidated. Credentials, private network addresses and oversized responses are blocked.

## Conversational follow-ups

Try "Why did they win?", "Who is faster?", "How could the loser win?", "Show sources", "Summarize", or "What if speed was equal?". Supported questions use the current matchup context, with hypothetical rules applied temporarily. No AI model is called. Unknown questions may need rephrasing.

Settings > Typewriter response animation reveals new assistant replies progressively, with Slow, Normal, and Fast speeds. It is enabled by default; saved chat history loads instantly. Settings > Use em dashes controls assistant reply punctuation, including historical replies. It is disabled by default. Original saved messages and user text are preserved.

Settings > Typewriter output progressively reveals new assistant replies character by character. It is enabled by default and can be switched off at any time. Previously saved messages are not replayed.
