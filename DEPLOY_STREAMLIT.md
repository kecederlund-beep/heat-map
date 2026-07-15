# Deploy till Streamlit Community Cloud

Det här är enklaste sättet att låta kollegor använda appen även när din dator är avstängd.
Appen körs då hos Streamlit och får en publik länk, till exempel `https://heatmap-lulea.streamlit.app`.

## 1. Lägg koden på GitHub

Om GitHub CLI inte är installerat kan du skapa repot i webbläsaren på GitHub och sedan köra:

```bash
cd "/Users/emil/Documents/Heat Map"
git remote add origin https://github.com/<DITT-GITHUB-NAMN>/heat-map.git
git push -u origin main
```

Byt `<DITT-GITHUB-NAMN>` och repo-namnet om du väljer ett annat namn.

## 2. Deploya i Streamlit Cloud

1. Gå till https://share.streamlit.io eller https://streamlit.io/cloud.
2. Logga in med GitHub.
3. Välj `Create app`.
4. Välj GitHub-repot.
5. Sätt entrypoint/main file till `app.py`.
6. Klicka `Deploy`.

## 3. Dela länken

När deployen är klar får du en publik `streamlit.app`-länk som du kan skicka till kollegor.

## Viktigt

- `requirements.txt` styr vilka Python-paket Streamlit installerar.
- Appen behöver inga hemligheter för normal shotplot/heatmap/momentum-export.
- Lägg inte matchdata som är känslig direkt i GitHub-repot. Kollegorna laddar upp CSV/XLSX i appen istället.
