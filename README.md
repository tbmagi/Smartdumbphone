# DumbSmartPhone

Styr fra din pc, hvilke apps der findes på din OnePlus. Formålet er, at man ikke kan
hente Play Butik eller en browser frem og installere apps igen i et svagt øjeblik, når
man kun har telefonen i hånden.

## Sådan virker det

- **På telefonen** ligger en lille app uden knapper eller indstillinger. Den er sat
  som *device owner*, den rolle firmaer bruger til at styre arbejdstelefoner. Den gør
  kun, hvad pc'en beder om over USB-kablet:
  - låser telefonen: de apps, du har markeret, skjules, og intet kan installeres eller
    opdateres
  - åbner telefonen igen: de markerede apps kommer frem, og der kan installeres
  - spærrer for APK-filer, nye brugere og gæster, sikker tilstand og nulstilling via
    Indstillinger
  - blokerer browseren inde i Messenger, så man ikke kan surfe eller se Reels den vej.
    Blokeringen er kun tændt, mens Messenger er åben, så bankapps ikke ser den

  Android husker selv alle indstillingerne. Kun når Messenger-blokeringen er slået til,
  kører appen i baggrunden og tjekker én gang i sekundet (mens skærmen er tændt), om
  Messenger er åben.
- **På pc'en** styrer du det hele fra et lille program med et vindue
  (`desktop\start.cmd`), der ligner en app: en rund lås, der låser og åbner telefonen,
  og en liste over apps, hvor du slår kontakten til ved dem, der skal skjules, når
  telefonen er låst. Det taler med telefonen via adb over USB-kablet.

## Status

| Trin | Indhold | Status |
|---|---|---|
| 1 | Telefon-app + opsætningsguide | Klar til test: følg [docs/opsaetning.md](docs/opsaetning.md) |
| 2 | Pc-program med en rund lås/åbn-knap og en kontakt ved de apps, der skal skjules | Klar til test: følg [docs/pc-program.md](docs/pc-program.md) |
| 5 | Blokering af browseren og Reels i Messenger | Klar til test: følg [docs/blokering.md](docs/blokering.md) |

## Mapper

| Mappe | Indhold |
|---|---|
| `android/` | Telefon-appen (Kotlin, Android Studio-projekt) |
| `desktop/` | Pc-programmet (Python): start med `start.cmd`. `sdp.cmd` er den lille kommandohjælper fra trin 1 |
| `docs/` | Guides på dansk |

## Det dækker løsningen ikke

- **Indbyggede browsere:** Kun browseren i Messenger kan blokeres (se
  [docs/blokering.md](docs/blokering.md)). Andre apps med indbygget browser kan stadig
  bruges til at surfe, men aldrig til at installere apps.
- **Andre computere:** Enhver pc med adb, som du godkender på telefonen, kan styre
  den. I praksis er din pc og USB-kablet nøglen.
- **adb-apps på telefonen:** En adb-app på telefonen selv, fx Shizuku, LADB eller
  Termux, kan via "Trådløs fejlretning" gøre det samme som pc'en. Den kan også fjerne
  testversionen. Den slags apps skal derfor være markeret. Pc-programmet viser dem med
  rødt, så længe de ikke er det.
- **Opdateringer:** Mens telefonen er låst, opdateres intet: hverken WebView,
  Google Play-tjenester, MitID eller bankapps. Åbn telefonen og opdatér hver eller hver
  anden uge. Hav MitID-kodeviser, kodeoplæser eller chip som reserve.
- **Fabriksnulstilling:** En nulstilling via gendannelsestilstand (knapperne ved
  opstart) fjerner det hele.

## Vigtigt

- **Signeringsnøglen:** Appen bygges og signeres på din egen pc. Tag en kopi af
  `C:\Users\<dit navn>\.android\debug.keystore`. Uden den kan appen ikke opdateres
  (se guiden).
- **Ingen nøgler på GitHub:** Nøgler må aldrig lægges på GitHub. `.gitignore`
  udelukker dem.
- **Pakkenavnet:** Appens pakkenavn `io.github.tbmagi.smartdumbphone` må aldrig
  ændres. Derfor hedder pakken, mappen `C:\Smartdumbphone` og GitHub-projektet stadig
  Smartdumbphone, selvom programmet nu hedder DumbSmartPhone.
