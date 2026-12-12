# Blokering af browseren i Messenger (trin 5)

Messenger har sin egen indbyggede browser. Man kan trykke på et link eller en Reel og
ende på Facebook eller i en uendelig strøm af videoer, selvom Chrome er skjult. Denne
funktion lukker Messengers browser automatisk.

Funktionen gælder **kun Messenger** og er ikke en generel del af programmet. Skal
andre apps have noget lignende senere, laver vi det sammen.

## Sådan virker det

- Telefon-appen får en **tilgængelighedstjeneste**. Den holder kun øje med Messenger
  og trykker automatisk *tilbage*, når Messengers browser dukker op. Den læser ikke,
  hvad der står på skærmen.
- Tjenesten slås **til og fra fra pc'en**, aldrig på telefonen.
- **Hvis tjenesten bliver slået fra på telefonen** (fx for at omgå blokeringen), skjuler
  appen automatisk Messenger, indtil tjenesten slås til igen fra pc'en.
- Reglerne for, hvad der blokeres, ligger i appen og kan opdateres fra pc'en, hvis
  Messenger ændrer sig.

## Slå blokering til

1. Åbn pc-programmet (`desktop\start.cmd`), og forbind telefonen.
2. Find **Messenger** i listen. I kolonnen **Ekstra** står *Bloker browser: Nej*. Klik
   på teksten.

Der står nu *Bloker browser: Ja*, og telefonens statusskærm viser, at browseren i
Messenger er blokeret.

Første gang kan Android spærre for tjenesten ("begrænsede indstillinger"). Så skriver
pc-programmet, at du skal slå **DumbSmartPhone (Messenger-blokering)** til én gang i
*Indstillinger > Tilgængelighed* på telefonen og trykke *Tillad*. Derefter klarer pc'en
det selv.

Prøv at åbne et link i Messenger. Skærmen skal lukke sig selv igen med det samme.

> **Bemærk:** Omkring et døgn efter, at tjenesten er slået til første gang, viser Android
> måske en besked om, at appen "kan se og styre din skærm". Det er normalt og forventet.

## Reels i Messenger

Reglen rammer Messengers browser, og det dækker som regel også Facebook og Reels, der
åbnes den vej. Hvis Reels afspilles på en anden måde inde i Messenger, kan jeg lave en
præcis regel. Det kræver et billede af skærmen:

1. Slå blokering til (så tjenesten kører).
2. Åbn en Reel inde i Messenger.
3. Gå tilbage til pc-programmet, og vælg *Avanceret > Gem Messengers skærm (til nye
   blokeringsregler)* i menuen.
4. Programmet gemmer en fil (`desktop\data\skaerm-dump.txt`). Send den til mig, så laver
   jeg en regel, som pc'en kan sende til telefonen.

Filen indeholder kun tekniske navne på elementerne på skærmen, ikke dine beskeder.

## Slå blokering fra

Klik på *Bloker browser: Ja* ud for Messenger i pc-programmet. Tjenesten slås fra, og
Messenger er ikke længere skjult af blokeringen.

## Hvis Messenger pludselig er skjult

Står der *Bloker browser: Ja (slået fra på telefonen)* ud for Messenger, er tjenesten
blevet slået fra på telefonen. Messenger er skjult, indtil den slås til igen. Klik på
teksten for at slå den til igen.

## Begrænsninger

- En skærm kan nå at blinke kort, før den lukkes igen. Det er normalt for denne måde at
  blokere på.
- Blokeringen gælder kun Messenger. Andre apps med indbygget browser er ikke blokeret.
- Mens tjenesten er slået til, kan nogle bankapps nægte at starte, fordi de ikke vil
  køre, når en tilgængelighedstjeneste er aktiv.
- Når Messenger bliver opdateret, kan navnene ændre sig, så en regel skal opdateres. Den
  generelle browser-regel er lavet, så den holder på tværs af de fleste opdateringer.
