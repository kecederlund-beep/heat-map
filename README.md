# Hockey Shotplot / Heatmap Generator

Python-baserad generator för hockeydata där flera CSV-rader kan beskriva samma skott. Versionen använder ett konsekvent rink-koordinatsystem: skott, heatmap, blålinjer, rödlinje, målburar, tekningscirklar och debug-grid går genom samma transformfunktion.

## Installation

```bash
cd "/Users/emil/Documents/New project 4"
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Starta lokal app

```bash
cd "/Users/emil/Documents/New project 4"
source .venv/bin/activate
streamlit run app.py
```

Öppna sedan Streamlit-länken som visas i terminalen, normalt:

```text
http://localhost:8501
```

I appen kan du:

- dra in CSV-fil
- välja lag
- välja spelare
- välja eventtyper
- växla mellan shotplot och heatmap
- visa/dölja rinklinjer
- visa/dölja heatmap-lager
- visa/dölja skottpunkter
- visa/dölja målmarkörer
- visa/dölja målskytt och målposition
- visa/dölja isbakgrund
- välja transparent export
- visa/dölja legend/labels
- normalisera anfallsriktning per lag
- slå på kalibreringsläge med grid och koordinatlabels
- exportera aktuell vy
- exportera PNG-varianter som zip
- exportera endast heat-layer med transparent bakgrund

Exportvarianterna är:

- `shotplot_with_rink.png`
- `shotplot_without_rink.png`
- `heatmap_with_rink.png`
- `heatmap_without_rink.png`
- `heat_layer_only.png`

## CSV-format

```text
ID,start,end,duration,pos_x,pos_y,player,team,action,half
1,80,92,12,48.78,8.57,Ostlund Julia,Brynas IF,Shots,1
2,80,92,12,48.78,8.57,Ostlund Julia,Brynas IF,Shots on goal,1
```

## Photoshop-script

`photoshop_shotplot.jsx` kan köras direkt i Photoshop via `File > Scripts > Browse...`.
Öppna PSD-mallen först, kör scriptet och välj en CSV eller `.xlsx` med
skottkoordinater.
Scriptet ritar alla deduplicerade skott på ett rasterlager med namnet
`SHOTPLOT_SHOTS`, lägger en viktad heatmap under på `SHOTPLOT_HEATMAP` och
skapar en momentumgraf på `MOMENTUM_GRAPH`.

`photoshop_matchstats.jsx` uppdaterar matchstatistik-textlager i Photoshop och
kan läsa både semikolonseparerad CSV och `.xlsx`. Vid `.xlsx` används
`xlsx_to_matchstats_csv.py` för att skapa en temporär CSV från första bladet.
Högst upp i scriptet kan `UPDATE_TEXT_LAYERS` och `UPDATE_BAR_LAYERS` slås av
eller på separat.

Skapa ett gemensamt max-lager i Photoshop:

```text
BAR_ALL_MAX
```

`BAR_ALL_MAX` anger den fulla stapelbredden för alla rader, så varje stapel blir
exakt lika lång. Lägg det där du vill att staplarna ska börja och sluta.

För varje bar-stat behövs sedan två färglager:

```text
BAR_<STAT>_HOME
BAR_<STAT>_AWAY
```

`BAR_<STAT>_HOME` fyller från vänster och `BAR_<STAT>_AWAY` fyller från höger.
Scriptet räknar varje lag som andel av totalen för raden, så färgerna möts utan
luft i mitten. Om `BAR_ALL_MAX` saknas faller scriptet tillbaka till
`BAR_<STAT>_MAX`.

Bar-statnamnen som scriptet stödjer är:

```text
GOALS
SHOTS
SOG
HITS
FACEOFFS
FACEOFF_PCT
XG
CORSI
SCORING_CHANCES
POWERPLAY_PCT
POWERPLAY
POWERPLAYTID
PASSES_SLOT
OFFPLAY
DEFENSIVE_PLAY
```

`Headtohead.jsx` skapar en head-to-head-grafik från flera matcher. Scriptet
läser `.xlsx` eller CSV, använder raderna där kolumn B är `Average per game`
eller `Total`, tar raden med `LH` som hemmalag och raden med `OPP` som
motståndarsnitt. Antal matcher räknas från matchraderna ovanför summary-raderna.

Head-to-head använder dessa textlager:

```text
TXT_H2H_TEAM_HOME
TXT_H2H_TEAM_AWAY
TXT_H2H_MATCHUP
```

För varje stat kan du skapa tre textlager:

```text
TXT_H2H_<STAT>_LABEL
TXT_H2H_<STAT>_HOME
TXT_H2H_<STAT>_AWAY
```

Statnamnen är:

```text
GAMES
GOALS
SHOTS
SOG
POWERPLAY
POWERPLAY_TIME
SCORING_CHANCES
CORSI
XG
OFFPLAY
DEFPLAY
HITS
FACEOFF_PCT
```

Vill du ha bars i head-to-head-grafiken skapar du:

```text
H2H_BAR_ALL_MAX
H2H_BAR_<STAT>_HOME
H2H_BAR_<STAT>_AWAY
```

Vill du att scriptet placerar loggor, skapa gärna bounds-lager:

```text
H2H_LOGO_HOME_BOUNDS
H2H_LOGO_AWAY_BOUNDS
```

CSV:n behöver minst koordinatkolumner, helst `pos_x` och `pos_y`. Om det finns
`start`, `end`, `player`, `team` och `action` används samma deduplicering och
eventprioritet som Python-renderingen:

1. `Goals`
2. `Shots on goal`
3. `Missed shots`
4. `Blocked shots`
5. `Power play shots`
6. `Short-handed shots`
7. `Shots`

Scriptet använder samma standardlayout som projektet: rink `60 x 30`, bild
`1200 x 800`, marginal `60`, och koordinater `0-60 / 0-30`. Om PSD-mallen har
ett lager eller en grupp som heter `SHOTPLOT_RINK_BOUNDS` eller `RINK_BOUNDS`
används dess bounds som rinkens yta. Det gör det lätt att passa in plotten även
om mallen inte är exakt `1200 x 800`.

Heatmapen skapas med `photoshop_heatmap_export.py` som en separat transparent
PNG bredvid vald CSV, med suffixet `_heatmap_layer.png`. Den använder Gaussian
density smoothing från deduplicerade skott på mål, alltså `Shots on goal` och
`Goals`. Missade, blockerade och generiska `Shots` ingår inte i heatmap-densityn.

Momentumgrafen skapas med `photoshop_momentum_export.py` som en separat
transparent PNG bredvid vald fil, med suffixet `_momentum_graph.png`. Samma
script skriver även `*_momentum_data.csv` med två kolumner: `Minute` och
`Momentum Score`. Grafen använder en trailing 4-minuters window per minut:
`Goals = 5`, `Shots on goal = 2`, `Missed shots = 1`, `Blocked shots = 1`.
Luleå Hockey räknas alltid som positivt/uppåt. Om PSD:n har ett lager eller en
grupp som heter `MOMENTUM_BOUNDS` eller `MOMENTUM_GRAPH_BOUNDS` används dess
bounds som placering för grafen.

- `Goals`: `3`
- `Shots on goal`: `2`

När `NORMALIZE_ATTACK_DIRECTION` är `true` visas lagen åt varsitt håll, oavsett
period: `LEFT_GOAL_TEAM` renderas mot vänster mål och `RIGHT_GOAL_TEAM` mot
höger mål. Om båda är tomma används de två första lagen i CSV:n i den ordningen.
Målskott markeras som svart prick ovanpå heatmapen. Som default ritar
`SHOTPLOT_SHOTS` bara samma event som heatmapen använder; sätt
`SHOT_MARKERS_ONLY_HEATMAP_EVENTS` till `false` om du vill visa alla skotttyper
som markörer ovanpå heatmapen.
När målskytt visas på shotplot/heatmap flyttas namnet automatiskt till en ledig
position runt målmarkören för att undvika överlapp mellan täta mål.

Scriptet identifierar också hemmalag och bortalag från CSV:ns lagkoder. I en
matchstats-CSV används den första kända lagkoden under rubriken som hemmalag och
den andra som bortalag, t.ex. `LH` följt av `DI`. Koderna översätts via
`TEAM_CODE_MAP` i `photoshop_shotplot.jsx`, logotyper hämtas från
`/Users/emil/Documents/Heat Map/Logos`, och placeras på `TEAM_LOGO_HOME`
vänster respektive `TEAM_LOGO_AWAY` höger. Om PSD:n har bounds-lager med namn
som `TEAM_LOGO_HOME_BOUNDS` och `TEAM_LOGO_AWAY_BOUNDS` används de som
placeringsytor.

Justerbara värden ligger högst upp i scriptet, bland annat `LEFT_GOAL_TEAM`,
`RIGHT_GOAL_TEAM`, `TEAM_FILTER`, koordinatkalibrering, `MARKER_SCALE`,
`HEATMAP_BANDWIDTH_METERS`, `HEATMAP_CONTOUR_LEVELS`, `HEATMAP_OPACITY` och
`HEATMAP_PALETTE`.

För Photoshop-momentum kan färgerna styras högst upp i `photoshop_shotplot.jsx`.
Använd `MOMENTUM_LULEA_COLOR_MODE` och `MOMENTUM_OPPONENT_COLOR_MODE` med
värdena `home`, `away` eller `custom`. När läget är `custom` används
`MOMENTUM_LULEA_COLOR` respektive `MOMENTUM_OPPONENT_COLOR`.

## Deduplicering

Samma skott matchas på:

- `start`
- `end`
- `pos_x`
- `pos_y`
- `player`
- `team`

Om flera rader matchar samma skott behålls en rad, med mest specifika klassificering:

1. `Goals`
2. `Shots on goal`
3. `Missed shots`
4. `Blocked shots`
5. `Power play shots`
6. `Short-handed shots`
7. `Shots`

Special teams sparas separat i `strength_state`, så ett powerplaymål blir:

- `event_type = Goals`
- `strength_state = powerplay`

## Koordinatsystem

Standardkonfigurationen finns i `rink_config.py`:

```python
RINK_LENGTH = 60
RINK_WIDTH = 30
IMAGE_WIDTH = 1200
IMAGE_HEIGHT = 800
MARGIN = 60

COORD_X_MIN = 0
COORD_X_MAX = 60
COORD_Y_MIN = 0
COORD_Y_MAX = 30
FLIP_X = False
FLIP_Y = False
NORMALIZE_ATTACK_DIRECTION = True
```

Rinklayouten använder IIHF/Svenska grundmått:

- blålinje: `22.86 m` från kortsarg
- mållinje: `4.0 m` från kortsarg
- offensiv tekningspunkt: `6.0 m` från mållinjen
- tekningscirklar centreras runt tekningspunkterna
- röda tekningspunkter i mittzon ritas inte

Alla koordinater projiceras med samma funktion i `coordinates.py`:

```python
rink_to_image(x, y, config)
```

Skalningen är alltid proportionerlig:

```python
scale = min(
    drawable_width / RINK_LENGTH,
    drawable_height / RINK_WIDTH,
)
```

Rinken centreras i bilden. Om originaldatan inte matchar `0-60 / 0-30` kan du ändra `COORD_X_MIN`, `COORD_X_MAX`, `COORD_Y_MIN`, `COORD_Y_MAX`, `FLIP_X` och `FLIP_Y` i appens sidopanel.

## Anfallsriktning

Pipeline:

```text
read CSV -> deduplicate shots -> normalize attack direction -> filter -> render
```

I appen kan du slå på/av normalisering och välja:

- lag som ska visas mot vänster mål
- lag som ska visas mot höger mål

När ett skott vänds speglas både x och y:

```python
x_norm = RINK_LENGTH - x
y_norm = RINK_WIDTH - y
```

`clean_shots.csv` sparar:

- `pos_x_original`
- `pos_y_original`
- `pos_x_norm`
- `pos_y_norm`
- `was_flipped`

All rendering använder `pos_x_norm` / `pos_y_norm` när normalisering är aktiv.

## Målmarkörer

Mål hämtas från deduplicerad data där `event_type = Goals`. Mål ingår i heatmap-densityn och kan dessutom ritas ovanpå heatmap eller shotplot.

Målmarkörer:

- `star`
- `circle_g`
- `ring`
- `puck`

Målskytt-texten använder Prohibition-fonten från Cloudinary och cachas lokalt i `.cache/fonts/Prohibition-Regular.ttf` vid första renderingen:

```css
@font-face {
  font-family: "Prohibition";
  src: url("https://res.cloudinary.com/dyswnxhhh/raw/upload/v1776922291/Prohibition-Regular_nhz5pf.ttf") format("truetype");
}
```

Broadcast-layouten prioriterar texten:

- mål-ikon default: `18px`
- målskytt-text default: `30px`
- ikon och text är vertikalt centrerade
- text flyttas/krymps vid behov för att inte kapas

Det går att visa målskytt, endast efternamn, fullständigt namn och målposition. Textposition kan vara `right`, `left`, `above`, `below` eller `auto`.

## CLI-export

```bash
python main.py "/Users/emil/Downloads/shots.csv" \
  --out outputs \
  --left-goal-team "Lulea Hockey" \
  --right-goal-team "Brynas IF"
```

Det skapar:

- `outputs/clean_shots.csv`
- `outputs/shotplot_with_rink.png`
- `outputs/shotplot_without_rink.png`
- `outputs/heatmap_with_rink.png`
- `outputs/heatmap_without_rink.png`
- `outputs/heat_layer_only.png`

Lägg till `--momentum` för att även skapa:

- `outputs/momentum_graph.png`
- `outputs/momentum_data.csv`

Exempel:

```bash
python main.py "/Users/emil/Downloads/shots.xlsx" \
  --out outputs \
  --momentum \
  --home-team "Lulea Hockey" \
  --away-team "Skelleftea"
```

Momentumgrafen använder samma 4-minuters trailing window som Photoshop-scriptet.
Luleå Hockey är alltid positivt/uppåt. Standard är:

- Luleå: `home`
- Motståndare: `away`, alltså inverterad/bortafärg enligt samma logik som lagspidern

I Streamlit-vyn `momentum` kan du också styra färgerna direkt, visa målskytt vid målmarkeringarna,
och slå på `Rullande medelvärde momentum` om grafen ska bli mjukare. Periodstrecken ritas vid
20-minutersgränser, alltså 20 och 40 minuter i en vanlig 60-minutersmatch.

Om CSV-filen innehåller övertid eller längre tidslinje än 60 minuter förlängs
momentumgrafen automatiskt så att mål efter ordinarie tid också markeras.
När periodkolumnen finns normaliseras tidsaxeln till lika långa 20-minutersperioder,
så periodstrecken får samma avstånd även om råtiderna innehåller pauser/stopp.
Målskyttsetiketter staplas automatiskt i flera nivåer när mål kommer tätt.
Om sista perioden är sudden death slutar grafen vid sista eventet, så ett
avgörande mål inte följs av momentum efter matchslut.

Färgexempel:

```bash
python main.py shots.csv \
  --out outputs \
  --momentum \
  --momentum-lulea-color-mode home \
  --momentum-opponent-color-mode away
```

Custom färger:

```bash
python main.py shots.csv \
  --out outputs \
  --momentum \
  --momentum-lulea-color-mode custom \
  --momentum-lulea-color "#e30613" \
  --momentum-opponent-color-mode custom \
  --momentum-opponent-color "#00ffcc"
```

Mjukare momentum + målskytt vid mål:

```bash
python main.py shots.csv \
  --out outputs \
  --momentum \
  --momentum-smooth-minutes 3 \
  --momentum-show-goal-scorer \
  --momentum-goal-text-size 24 \
  --momentum-goal-text-color "#ffffff"
```

Placering/storlek kan styras manuellt:

```bash
python main.py shots.csv \
  --out outputs \
  --momentum \
  --momentum-image-width 1200 \
  --momentum-image-height 800 \
  --momentum-graph-left 80 \
  --momentum-graph-top 520 \
  --momentum-graph-width 1040 \
  --momentum-graph-height 220
```

Med debug-grid:

```bash
python main.py shots.csv --out outputs --debug
```

Exempel på kalibrering:

```bash
python main.py shots.csv \
  --coord-x-min 0 --coord-x-max 60 \
  --coord-y-min 0 --coord-y-max 30 \
  --image-width 1200 --image-height 800 \
  --margin 60
```

Om y-led behöver vändas:

```bash
python main.py shots.csv --flip-y
```

Om du vill stänga av riktningsnormalisering:

```bash
python main.py shots.csv --no-normalize-attack-direction
```

Exempel med mål ovanpå heatmap:

```bash
python main.py shots.csv \
  --show-goals-on-heatmap \
  --show-goal-scorer \
  --goal-marker star
```

Exempel där både shotplot och heatmap får målmarkörer:

```bash
python main.py shots.csv \
  --show-goal-markers \
  --show-goal-position \
  --goal-marker circle_g
```

## Heatmap-inställningar

Presets:

- `subtle`
- `standard`
- `strong`
- `social_media`

`social_media` är default och är högkontrast med hög saturation, stark glow-effekt, mindre blur och skarpare hotspots.

Heatmapen använder en custom sport-analytics colormap:

```text
transparent / mycket ljus blå -> ljusblå -> cyan -> grön -> gul -> orange -> röd -> mörkröd
```

Den använder en egen gradient, inte Matplotlibs standard-rainbow.

CLI-exempel:

```bash
python main.py shots.csv --heatmap-preset social_media
```

Manuella overrides:

```bash
python main.py shots.csv \
  --heatmap-preset strong \
  --heatmap-opacity 1.0 \
  --heatmap-sigma 2.5 \
  --heatmap-gamma 0.65 \
  --heatmap-hotspot-boost 2.2 \
  --heatmap-blur-falloff 1.05 \
  --heatmap-cmap-preset social_media
```

Custom färgkartor:

- `sport`
- `sport_bold`
- `social_media`
- `deep_red`

## Modulstruktur

- `rink_config.py` central config för rinkmått, kalibrering, exportstorlek och färger.
- `coordinates.py` gemensam transform från rink/source-koordinater till bildpixlar.
- `parser.py` läser och validerar CSV.
- `dedupe.py` deduplicerar skott och behåller bästa klassificering.
- `rink.py` ritar rink och normaliserar attackriktning.
- `goal_markers.py` ritar målmarkörer och målskytt/position.
- `render_shotmap.py` exporterar shotplots.
- `render_heatmap.py` exporterar heatmaps.
- `app.py` är lokal Streamlit-app.
- `main.py` är CLI för batch-export.
