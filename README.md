# SR Stiri - sistem de recomandare de stiri cu Recombee

Proiect la Sisteme de Recomandare, Etapa a II-a. Recomandam stiri cititorilor, in trei locuri dintr-un site:

- **Pentru tine** - pagina principala, dupa ce a citit utilizatorul pana acum;
- **Stiri similare** - sub un articol, stiri pe acelasi subiect;
- **Top azi** - pentru cititori noi, cele mai citite stiri din categoriile alese.

Am ales varianta **b)** din enunt: algoritmii ruleaza in **Recombee**, iar codul nostru pregateste datele, trimite interactiunile si cere recomandarile.

Echipa SR Stiri: Stoica Mihai-Bogdan, Andrei Ispasoiu

## Cum functioneaza

```
MIND-small (news.tsv, behaviors.tsv) --\
xMIND (titluri in romana, optional) ----+--> load.py --> Recombee --> demo.py / app.py
Guardian API (stiri de azi, optional) --> guardian.py -->/              (3 recomandari)
```

Recombee combina singur mai multe metode: ce au citit cititorii asemanatori (colaborativ), categoria si textul stirii (continut) si popularitatea. Nu vedem formulele exacte, deci noi controlam:

1. **ce date trimitem** (stiri cu proprietati, click-uri ca vizualizari);
2. **ce cerem** (utilizator -> stiri, stire -> stiri similare);
3. **ce reguli punem** (filtre si logica din scenariile Recombee).

Pentru "Pentru tine", folosim si un booster bazat pe click-urile utilizatorului pe categorii:
factorul este 1 daca nu a dat click in categorie, 1.4 pentru 1-2 click-uri, 1.7 pentru 3-4 si 2 pentru cel putin 5.
Dupa recomandare, lista este diversificata: maximum 3 stiri din aceeasi categorie. Prospetimea (cat de noua e stirea) o folosim doar in "Top azi", ca filtru pe data publicarii.

Pseudocod:

```
incarcare (load.py):
    pentru fiecare stire aleasa:  SetItemValues(id, categorie, subcategorie, titlu, titlu_ro, published)
    pentru fiecare click:         AddDetailView(utilizator, stire, timestamp)
    # afisarile ignorate (-0) NU se trimit, raman pentru evaluare

pentru-tine(utilizator):
    recomandari = Recombee.RecommendItemsToUser(utilizator, 50, booster = category_booster())
    return primele 10, cu maximum 3 stiri din aceeasi categorie

stiri-similare(stire, utilizator):
    return Recombee.RecommendItemsToItem(stire, utilizator, 5)

top-azi(categorii, azi_real, azi_simulat):
    1. filtru = categoria IN categorii SI published IN ultimele 24h reale
    2. cat timp sunt mai putin de 10 stiri: aceeasi cerere pentru ziua simulata
       (14 nov 2019), apoi 13 nov, 12 nov, ... pana la 9 nov
    3. daca tot sunt putine: doar filtrul pe categorii, fara data
    return Recombee.RecommendItemsToUser(utilizator, 10, logica = popular, filtru)
```

## Date

| Sursa | Ce contine | Link |
|---|---|---|
| MIND-small | stiri si click-uri reale de pe Microsoft News (2019) | https://msnews.github.io |
| xMIND (romana) | aceleasi stiri, traduse automat, cu aceleasi ID-uri | https://github.com/andreeaiana/xMIND |
| Guardian API | stiri de azi (sectiune, titlu, data), optional | https://open-platform.theguardian.com |

**MIND-small** are 65.238 de stiri unice (train + dev) si doua fisiere principale, fara header:

- `news.tsv` - ID, categorie, subcategorie, titlu, rezumat, URL, entitati;
- `behaviors.tsv` - ID afisare, utilizator, ora, istoric de click-uri, stirile afisate. In ultima coloana, `N4-1` inseamna click, iar `N156-0` inseamna ca stirea a fost afisata si ignorata.

**Cate date incarcam in Recombee.** Planul gratuit are sub 20.000 de iteme in catalog (conform paginii de preturi), deci incarcam un subset. In rularea noastra:

```
17500 stiri, 5000 utilizatori, 186167 vizualizari
```

**Cazuri particulare din date:**

- **Stiri noi, fara niciun click.** 13.956 din cele 42.416 stiri din setul dev (33%) nu apar in train. Exemplu: `N24681` (Johnson si Brexit).
- **Utilizator cu istoric.** `U13740` are un istoric de stiri citite, folosit in demo.
- **Utilizator nou.** Un nume nou in site nu are niciun click.
- **Stiri fara data publicarii.** MIND nu are data publicarii. O estimam cu prima afisare a stirii in log. Stirile care apar doar in dev nu au deci data, nu pot aparea in "Top azi", dar merg in "Stiri similare".

## Modelul utilizatorului

Ce retinem despre un utilizator si unde:

| Ce | Cum | Unde |
|---|---|---|
| ID-ul utilizatorului | numele de la login, sau un ID din MIND (ex. `U13740`) | Recombee (user) |
| Categorii preferate | alese la onboarding, proprietatea `categories` (set) | Recombee (`SetUserValues`) |
| Click-uri pe categorii | contoare `clicks_<categorie>`, incrementate la accesarea unei stiri | Recombee (`SetUserValues`) |
| Stirile citite | fiecare click = o vizualizare cu timestamp (`AddDetailView`) | Recombee |

Site-ul nu salveaza nimic local. In cookie-ul de sesiune Flask ramane doar numele utilizatorului. Login-ul nu are parola, e doar pentru demo.

## Configurare Recombee

### 1. Credentiale

Din contul Recombee (Settings -> API ID & Tokens). Tokenul **nu** se pune in cod si nu se urca pe GitHub:

```
export RECOMBEE_DB=id-baza-de-date
export RECOMBEE_TOKEN=token-privat
export RECOMBEE_REGION=EU_WEST    # sau US_WEST, AP_SE, CA_EAST
export GUARDIAN_KEY=cheia_ta      # doar pentru guardian.py
```

### 2. Scenariile (se creeaza manual)

Fara ele, orice cerere da `403: Scenario does not exist`, pentru ca scenariile nu se pot crea din API. In Admin UI (https://admin.recombee.com -> baza de date -> Scenarios -> Create Scenario) creati patru scenarii, tip **Ranked List**:

| Scenario ID | Endpoint | Folosit de |
|---|---|---|
| `pentru-tine` | Items to User | demo.py, app.py |
| `stiri-similare` | Items to Item | demo.py, app.py, guardian.py |
| `top-azi` | Items to User | demo.py, app.py |
| `evaluare` | Items to User | evaluate.py |

Celelalte setari raman cele implicite. Filtrul si logica pentru "Top azi" sunt trimise din cod (`common.py`), nu din interfata.

### 3. Proprietati

Se creeaza automat din cod:

- stiri: `category`, `subcategory`, `title`, `title_ro`, `published` (timestamp);
- utilizatori: `categories` (set), creata de `app.py`.

## Instalare

```
pip install pandas recombee-api-client flask
```

## Date (nu sunt in repo)

Datele nu se urca pe GitHub: sunt mari si au licente proprii. Descarcati-le de la linkurile de mai sus si puneti-le asa:

```
data/MINDsmall_train/news.tsv
data/MINDsmall_train/behaviors.tsv
data/MINDsmall_dev/news.tsv
data/MINDsmall_dev/behaviors.tsv
data/xMIND/news.tsv          (optional, titluri in romana)
```

## Rulare, pas cu pas

**1. Verificari locale** (fara Recombee):

```
python3 test_sr.py
python3 test_app.py
```

**2. Dry run** - doar numara, nu trimite nimic. Primul numar (stiri) trebuie sa fie sub 18.000:

```
python3 load.py --news data/MINDsmall_train/news.tsv data/MINDsmall_dev/news.tsv \
                --behaviors data/MINDsmall_train/behaviors.tsv --max-users 5000 --dry-run
```

**3. Incarcarea in Recombee** (o singura data):

```
python3 load.py --news data/MINDsmall_train/news.tsv data/MINDsmall_dev/news.tsv \
                --behaviors data/MINDsmall_train/behaviors.tsv --max-users 5000
```

Optiuni utile:

- `--news-ro data/xMIND/news.tsv` - adauga titlurile in romana;
- `--max-items 18000` - cate stiri incarcam, cel mult (implicit 18.000);
- `--skip-items` - sare peste stiri si trimite doar vizualizarile (pentru reluare dupa o eroare).

Dupa incarcare, comparam numerele din Admin UI (iteme si interactiuni) cu cele afisate de script.

**4. Demo in terminal** (3 recomandari). Un utilizator incarcat e primul din fisier:

```
head -1 data/MINDsmall_train/behaviors.tsv | cut -f2
python3 demo.py --user U13740 --item N24681 --categories sports news
```

`--now` seteaza ziua simulata pentru "Top azi" (implicit `2019-11-15`), pentru ca datele sunt din 2019.

**5. Site-ul**:

```
flask --app app run
```

Deschideti http://127.0.0.1:5000. Ziua simulata se poate schimba cu `SIM_NOW=2019-11-15`.

**6. Evaluare** (optional) - AUC si nDCG@10, Recombee fata de "cele mai citite". Foloseste doar utilizatorii si stirile incarcate (acelasi `--max-users` ca la incarcare):

```
python3 evaluate.py --train data/MINDsmall_train/behaviors.tsv \
                    --dev data/MINDsmall_dev/behaviors.tsv --max-users 5000 --n 2000
```

**7. Guardian** (optional) - aduce stiri de azi si le recomanda ca stiri noi:

```
python3 guardian.py --section sport --user U13740
```

Total incarcat pe Recombee: 17500 stiri, 5000 utilizatori, 186167 vizualizari

## Flow-uri demonstrate

### Flow 1 - utilizator cu istoric (`U13740`)

A citit despre seria Yankees - Astros din ALCS, necrologuri de oameni celebri (Robert Evans, Kay Hagan), TV si celebritati, o arestare la aeroportul din Miami. "Pentru tine" ii recomanda stiri de acelasi fel: doua rezumate de meci din ALCS (`N9080`, `N19269`), decesul lui Rip Taylor (`N53585`), stiri despre arestari (`N51706`) si alta stire despre Kay Hagan (`N12212`). Nu toate se potrivesc: Recombee se bazeaza pe cititori asemanatori, nu doar pe subiecte.

### Flow 2 - utilizator nou

1. Login cu un nume nou (de ex. `ana`). Nu are istoric.
2. Alege categoriile (de ex. sport). Apare "Top azi" din acele categorii, ca filtru + popularitate.
3. Da click pe cateva stiri despre NFL. Click-urile ajung in Recombee imediat.
4. Intoarcere pe pagina principala: "Pentru tine" urmeaza acum NFL-ul. Un alt utilizator (de ex. `mihai`, cu "finante") vede liste diferite.

### Flow 3 - stire noua, fara click-uri (`N24681`)

`N24681` apare doar in setul dev, deci nu are niciun click in Recombee. Cu toate astea, "Stiri similare" intoarce cinci stiri despre Brexit si Boris Johnson (`N10286`, `N61103`, `N58783`, `N39926`, `N5031`). Recombee le leaga dupa categorie si text, nu dupa click-uri.

### Flow 4 (optional) - stire de azi din Guardian

`guardian.py` aduce articole noi, le adauga ca iteme (cu categorie mapata la cele din MIND si data publicarii) si afiseaza stirile similare. Arata cum intra o stire reala in sistem fara istoric.

## Cold start si long tail

- **Utilizator nou:** categorii alese la onboarding, apoi "Top azi" (popular + filtre), iar dupa fiecare click Recombee il cunoaste mai bine.
- **Stire noua:** recomandata dupa continut (categorie, text), ca in Flow 3.
- **Long tail:** incarcam toate stirile clicuite cel putin o data de cei 5.000 de utilizatori, deci si stirile rar clicuite sunt in catalog, plus stiri fara click-uri si `N24681`, pentru demo-ul de cold start. Limita de 20.000 de iteme nu a taiat nicio stire clicuita; ce am limitat a fost numarul de utilizatori (5.000), din cauza limitei de vizualizari.

## Testare

Automat, fara Recombee:

- `test_sr.py` verifica: parsarea afisarilor (`N4-1 N34-0`), estimarea datei publicarii, ce click-uri se trimit si calculul AUC / nDCG;
- `test_app.py` ruleaza site-ul cu un Recombee fals: login, alegerea categoriilor, pagina principala si click pe o stire.

Manual, cu Recombee (checklist):

1. `--dry-run`: stiri sub 18.000, vizualizari in limita planului;
2. dupa incarcare, numerele din Admin UI se potrivesc cu cele din script;
3. `demo.py`: apar cele 3 liste, iar "Stiri similare" pentru `N24681` e despre Brexit;
4. site: utilizator nou -> categorii -> click-uri -> "Pentru tine" se schimba; `U13740` are liste diferite.

## Probleme intalnite

- **`403 Scenario does not exist`** - scenariile nu au fost create in Admin UI (vezi mai sus).
- **`502 Bad Gateway`** la incarcarea vizualizarilor - Batch-urile mari (10.000 de cereri) au cazut. `load.py` trimite acum cate 1.000 si reincearca. Pentru reluare: `--skip-items`. Vizualizarile deja incarcate sunt ignorate de Recombee, pentru ca tripla (utilizator, stire, timp) trebuie sa fie unica.
- **"Top azi" gol** - ziua simulata nu se potriveste cu datele. Folositi `--now` (la `demo.py`) sau `SIM_NOW` (la site) cu o zi dupa ultima data din `behaviors.tsv`.
- **`KeyError: 'RECOMBEE_DB'`** - variabilele de mediu nu sunt setate in terminalul curent.
- **`flask: Could not import '...app'`** - posibil sa existe un `__init__.py` in folderul proiectului. Daca e gol si nu il folositi, stergeti-l.

## Limitari

- Datele sunt din 2019, deci "azi" e o data simulata.
- Login fara parola: e doar un demo local, nu un site public.
- Recombee e o "cutie neagra": nu controlam formulele, doar datele, scenariile si filtrele.
- Planul gratuit limiteaza catalogul la sub 20.000 de iteme. Limita de interactiuni nu am putut-o confirma pe pagina oficiala, deci am ramas sub 100.000 de vizualizari.
- Titlurile in romana (xMIND) sunt traduse automat si acopera doar stirile din fisierul pe care il dati la `--news-ro`.

## Structura proiectului

```
common.py      citire MIND, conexiune Recombee, cererea "Top azi"
load.py        stiri -> iteme, click-uri -> vizualizari (subset, in bucati)
demo.py        cele 3 recomandari in terminal
app.py         site-ul demo (Flask): login, categorii, recomandari
evaluate.py    AUC si nDCG@10, Recombee vs. cele mai citite
guardian.py    stiri de azi ca stiri noi (optional)
test_sr.py     verificari fara Recombee
test_app.py    verificari pentru site, cu Recombee fals
data/          datele (nu sunt in repo)
```

## Surse si licente

- **MIND** - Microsoft Research License, pentru cercetare: https://github.com/msnews/MIND/blob/master/MSR%20License_Data.pdf
- **xMIND** - CC BY-NC-SA 4.0, folosire necomerciala: https://github.com/andreeaiana/xMIND
- **Guardian Open Platform** - cheie gratuita, cu termenii lor de folosire: https://open-platform.theguardian.com
- **Recombee** - documentatie: https://docs.recombee.com
