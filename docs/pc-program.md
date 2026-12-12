# Pc-programmet DumbSmartPhone (trin 2)

Pc-programmet er et vindue, hvor du styrer telefonen uden kommandoer:

- **Én stor knap**, der låser og åbner telefonen
- **En liste over telefonens apps.** Sæt flueben ved de apps, der skal være skjult, når
  telefonen er låst.

Telefon-appen skal være sat op som device owner først (se
[opsaetning.md](opsaetning.md), trin 1-9, især test 3 med MitID og banken). Ellers
viser programmet *Appen styrer ikke telefonen*.

## 1. Installer Python (kun første gang)

Gå til <https://www.python.org/downloads/>. Siden ser lidt forskellig ud, alt efter
hvornår du kommer forbi:

- **Står der et link med "standalone installer"** under den gule knap, så brug det.
  Kør filen, sæt flueben i **Add python.exe to PATH** nederst, og tryk *Install Now*.
- **Ellers** henter den gule knap *Python install manager*. Kør filen, og tryk
  *Install*. Åbn derefter Terminal (eller PowerShell), skriv `py install default`, og
  svar ja (`y`) til spørgsmålene.

Tjek bagefter i Terminal, at det virker:

```powershell
py -c "import tkinter; print('OK')"
```

Der skal stå `OK`. Du skal ikke installere andet. Programmet bruger kun det, der følger
med Python.

## 2. Hent den nyeste kode

Åbn GitHub Desktop, og tjek, at *Current branch* er `claude/new-session-6zewu1`. Tryk
*Fetch origin* og derefter *Pull origin*, hvis knappen er der.

## 3. Start programmet

1. Sæt telefonen til pc'en med USB-kablet. USB-fejlretning skal være slået til.
2. Åbn mappen `C:\Smartdumbphone\desktop` i Stifinder, og dobbeltklik på **`start.cmd`**.

Der kommer kort et sort vindue, og så åbner programmet. Første gang kan det tage lidt
tid, hvis Python skal hente noget. Programmet finder selv adb fra Android Studio og
forbinder til telefonen. Øverst står der, om telefonen er forbundet, og om den er
**LÅST** eller **ÅBEN**.

Lukker du vinduet, mens telefonen er åben, spørger programmet, om du vil låse den
først.

## 4. Sådan bruger du det

**Den store knap**

Knappen øverst til højre skifter mellem de to tilstande:

- **Låst (grøn):** De apps, du har sat flueben ved, er skjult, og der kan hverken
  installeres eller opdateres apps. Knappen hedder **Åbn telefonen**.
- **Åben (orange):** De apps, du har sat flueben ved, er synlige igen, og du kan
  installere og opdatere apps fra Play Butik. Knappen hedder **Lås telefonen**. Husk at
  låse igen bagefter.

**Listen over apps**

- **Skjul når låst:** Klik på fluebenet for at sætte eller fjerne det. Ændringen sendes
  til telefonen med det samme. Er telefonen låst, skjules appen også med det samme, og
  fjerner du fluebenet, kommer den frem igen. Du kan også vælge flere apps (hold Ctrl
  nede) og trykke på mellemrumstasten.
- Apps **uden flueben** er altid synlige.
- **Røde** linjer er apps uden flueben, som kan bruges til at komme uden om låsen, fx
  browsere eller apps, der kan styre telefonen. Over listen står et rødt tip, så længe
  der er sådan en app. Sæt flueben ved dem.
- **Grå** linjer uden afkrydsningsfelt (*Kan ikke skjules*) er dele, telefonen skal
  bruge.
- **Bemærkning** fortæller fx, om appen er en browser, eller om den er skjult lige nu.
- **Ekstra** bruges kun ved **Messenger**: *Bloker browser: Ja/Nej*. Klik på teksten
  for at slå blokeringen af Messengers indbyggede browser til eller fra. Blokeringen er
  kun tændt, mens Messenger er åben, så bankapps ikke ser den (se
  [blokering.md](blokering.md)).
- Skriv i **Søg** for at finde en app ud fra navn eller pakkenavn. **Opdater** henter
  listen igen fra telefonen.

## 5. Sådan bruger du det til daglig

**Første gang**

1. Har du lavet test 3 i opsaetning.md (MitID og banken)? Virkede *Log på med MitID*
   kun, når Chrome var synlig, så sæt ikke flueben ved Chrome endnu, og skriv til mig.
   Virkede MitID kun med Play Butik synlig, så sæt ikke flueben ved Play Butik.
2. Sæt flueben ved **Google Play Butik**, **Chrome** og **Google** (Google-appen). Har
   du **Gemini** eller **Google Lens**, så sæt også flueben ved dem.
3. Står der et rødt tip over listen, så sæt flueben ved de apps, det nævner.
4. Tryk **Lås telefonen**.

**Når du vil installere eller opdatere apps**, fx hver eller hver anden uge:

1. Tryk **Åbn telefonen**. Play Butik og de andre apps med flueben kommer frem.
2. Åbn Play Butik på telefonen, og vælg *Profil > Administrer apps og enhed > Opdater
   alle*. Vent, til alle apps er opdaterede.
3. Tryk **Lås telefonen**. Tjek, at der ikke står et rødt tip over listen.

## Nødudgang

Vælg *Avanceret > Nødudgang: fjern det hele fra telefonen* i menuen. Det viser alle
skjulte apps igen, fjerner alle spærringer og afinstallerer telefon-appen. Telefonen er
derefter helt almindelig igen.

Svarer telefon-appen slet ikke, så brug den manuelle nødudgang i
[opsaetning.md](opsaetning.md#nødudgang-fjern-det-hele-igen).

## Hvis noget går galt

| Programmet skriver | Hvad du gør |
|---|---|
| *adb blev ikke fundet* | Android Studio skal være installeret (det følger med). Du kan også lægge mappen `platform-tools` i `C:\Smartdumbphone\desktop`. Tryk derefter **Opdater**. |
| *adb kunne ikke starte* | Genstart pc'en. Hjælper det ikke, så send mig beskeden. |
| *Ingen telefon fundet* | Sæt kablet i, og tjek, at USB-fejlretning er slået til. Programmet prøver selv igen hvert 5. sekund. |
| *Telefonen har ikke godkendt pc'en* | Lås telefonen op, og tryk Tillad i beskeden om USB-fejlretning. |
| *Appen på telefonen svarer ikke* | Lås telefonen op. Er appen installeret (opsaetning.md, trin 4)? |
| *Appen styrer ikke telefonen* | Appen er ikke device owner endnu. Følg opsaetning.md, trin 5-8. |
| *Telefon-appen skal opdateres* | Pc-programmet er nyere end appen på telefonen. Byg og installer den nye app (opsaetning.md, afsnittet *Opdatering af telefon-appen*). |
| *... Tryk Åbn telefonen først.* | Telefonen er låst, og det, du prøvede, kræver, at den er åben. |
| *... kan ikke skjules ...* | Appen er en del af systemet og har intet afkrydsningsfelt. Det er en sikring, så telefonen ikke går i stykker. |
| Et vindue med *Programmet stoppede med en fejl* eller *Programmet fik en fejl* | Tag et skærmbillede, og send det til mig. |
| Der sker ingenting, når du dobbeltklikker på `start.cmd` | Åbn PowerShell, skriv `cd C:\Smartdumbphone\desktop` og derefter `py -3 main.py`. Send mig det, der står. |

Kommandoerne med `desktop\sdp` fra opsaetning.md virker stadig, hvis du får brug for dem.
