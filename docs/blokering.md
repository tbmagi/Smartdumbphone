# Blokering af browseren i Messenger (trin 5)

Messenger har sin egen indbyggede browser. Man kan trykke på et link eller en Reel og
ende på Facebook eller i en uendelig strøm af videoer, selvom Chrome er skjult. Denne
funktion lukker Messengers browser automatisk.

Funktionen gælder **kun Messenger** og er ikke en generel del af programmet. Skal
andre apps have noget lignende senere, laver vi det sammen.

## Sådan virker det

- Telefon-appen har en **tilgængelighedstjeneste**, som trykker automatisk *tilbage*,
  når Messengers browser dukker op. Den læser ikke, hvad der står på skærmen.
- **Tjenesten er kun tændt, mens Messenger er åben.** Mange bankapps (og MitID) nægter at
  starte, hvis en tilgængelighedstjeneste er tændt. Derfor tænder appen den først, når du
  åbner Messenger, og slukker den med det samme, når du forlader Messenger. Det gælder
  også, hvis du trækker notifikationerne ned og trykker på en notifikation fra banken.
- For at vide, hvornår Messenger er åben, tjekker appen én gang i sekundet, hvilken app
  der er åben. Den kan se app-navnet, men ikke hvad der står på skærmen. Det sker kun,
  mens skærmen er tændt, og bruger meget lidt strøm.
- Så længe blokeringen er slået til, står der en diskret notifikation: *Messenger-blokering
  er klar*. Den viser, at appen kører.
- Tjenesten slås **til og fra fra pc'en**, aldrig på telefonen.
- **Hvis en af appens tilladelser bliver fjernet på telefonen** (fx for at omgå
  blokeringen), skjuler appen automatisk Messenger, indtil blokeringen slås til igen fra
  pc'en.
- Reglerne for, hvad der blokeres, ligger i appen og kan opdateres fra pc'en, hvis
  Messenger ændrer sig.

## Slå blokering til

1. Åbn pc-programmet (`desktop\start.cmd`), og forbind telefonen.
2. Find **Messenger** i listen. Under navnet er der en knap: *Bloker browser: Nej*.
   Klik på den.

Pc'en giver nu telefon-appen to tilladelser: lov til selv at tænde og slukke tjenesten
og adgang til at se, hvilken app der er åben. Derefter står der *Bloker browser: Ja*.

**Står der en besked om "tilladelsesovervågning"**, ville telefonen ikke give tilladelsen.
Så skal du én gang slå *Deaktiver tilladelsesovervågning* til (på engelsk *Disable
permission monitoring*) under *Indstillinger > Systemindstillinger >
Udviklerindstillinger* og klikke på *Bloker browser* igen. Indtil da er blokeringen
altid tændt (den gamle måde), og nogle bankapps vil ikke starte.

**Har du brugt blokeringen før denne opdatering**, står der med orange *Gammel måde. Klik
for at opdatere.* under knappen. Klik på knappen, og vælg **Ja** for at gøre den
bankvenlig.

Prøv så:

1. Åbn et link i Messenger. Det skal lukke sig selv igen med det samme.
2. Gå ud af Messenger, og åbn din bankapp og MitID. De skal virke.
3. Åbn Messenger, træk notifikationerne ned, og åbn banken derfra. Den skal også virke.

## Reels i Messenger

Reglen rammer Messengers browser, og det dækker som regel også Facebook og Reels, der
åbnes den vej. Hvis Reels afspilles på en anden måde inde i Messenger, kan jeg lave en
præcis regel. Det kræver et billede af skærmen:

1. Slå blokering til (så tjenesten kører).
2. Åbn en Reel inde i Messenger.
3. Gå tilbage til pc-programmet, klik på de tre prikker øverst til højre, og vælg *Gem
   Messengers skærm (til nye blokeringsregler)*.
4. Programmet gemmer en fil (`desktop\data\skaerm-dump.txt`). Send den til mig, så laver
   jeg en regel, som pc'en kan sende til telefonen.

Filen indeholder kun tekniske navne på elementerne på skærmen, ikke dine beskeder.

## Slå blokering fra

Klik på *Bloker browser: Ja* ud for Messenger i pc-programmet. Tjenesten og
notifikationen forsvinder, og Messenger er ikke længere skjult af blokeringen.

## Hvis Messenger pludselig er skjult

Står der *Slået fra på telefonen* under knappen ved Messenger, er blokeringen eller en af
dens tilladelser blevet slået fra på telefonen. Messenger er skjult, indtil den slås til
igen. Klik på knappen for at slå den til igen.

## Hvis blokeringen ikke tænder

Står der *Virkede ikke sidst* under knappen ved Messenger, kunne tjenesten ikke tændes, sidst
Messenger var åben. Det sker typisk, hvis telefonen har lukket appen for at spare strøm:

1. Hold fingeren på DumbSmartPhone-ikonet på telefonen, og vælg *Appinfo* (eller find
   appen under *Indstillinger > Apps*).
2. Vælg *Batteriforbrug*, og sæt den til **Ubegrænset** (eller slå *Tillad
   baggrundsaktivitet* til).
3. Klik på *Bloker browser* ved Messenger i pc-programmet to gange (fra og til igen).

## Begrænsninger

- En skærm kan nå at blinke kort, før den lukkes igen. Det er normalt for denne måde at
  blokere på.
- Blokeringen gælder kun Messenger. Andre apps med indbygget browser er ikke blokeret.
- Åbner du banken meget hurtigt direkte fra Messenger (fx via en deling), kan banken nå
  at se tjenesten i et øjeblik. Gå i så fald ud af Messenger først.
- En skærm kan nå at være åben i op til et par sekunder, hvis den åbnes lige efter, at du
  har trukket notifikationerne ned i Messenger.
- Når Messenger bliver opdateret, kan navnene ændre sig, så en regel skal opdateres. Den
  generelle browser-regel er lavet, så den holder på tværs af de fleste opdateringer.
