# Djedov sportski raspored

Program svaki dan skine TV vodič, izdvoji sport i napravi stranicu s velikim slovima.

## 1. Probaj na svom računalu

1. Instaliraj Python s python.org (na Windowsu označi "Add Python to PATH").
2. Otvori ovu mapu, u njoj terminal, i upiši `python raspored.py` (na Macu `python3 raspored.py`).
3. Otvori `stranica/index.html`. To je raspored za ekran. Raspored za ispis je `stranica/papir.html`.
4. Otvori `stranica/provjera.html`. Tu piše što je prikazano, što je preskočeno i zašto.

## 2. Upiši brojeve kanala

Otvori `kanali.csv` u Excelu ili Notepadu i u prvi stupac upiši broj s djedovog daljinskog.

- Prazno: kanal se prikazuje bez broja.
- `x`: kanal se ne prikazuje (djed ga nema).
- Stupac `oznaka` ne diraj.

## 3. Neka se osvježava samo (besplatno, računalo može biti ugašeno)

1. Otvori račun na github.com i napravi novi **javni** repozitorij, npr. `sport`.
2. U repozitoriju: **Settings > Pages > Source: GitHub Actions**.
3. **Add file > Upload files** i dovuci sve iz ove mape, i mapu `.github`
   (na Macu je skrivena, prikaže se s Cmd+Shift+točka). Potvrdi s **Commit changes**.
4. Na kartici **Actions** pričekaj zelenu kvačicu.
   Ako je crvena jer Pages nije bio uključen, uključi ga i klikni **Re-run jobs**.
5. Stranica je na `https://TVOJE-IME.github.io/sport/`, a provjera na `.../sport/provjera.html`.

Osvježava se dvaput dnevno. Stranica je javna, zato u nju ne upisuj osobne podatke.

## 4. Kod djeda: tablet kraj televizora

Djed pritisne tipku na tabletu, ekran se upali i raspored je tu. Pritisne opet i ekran se ugasi.

1. Spoji tablet na djedov Wi-Fi i otvori adresu stranice u Chromeu.
2. Izbornik preglednika > **Dodaj na početni zaslon**. Makni ostale ikone s tog zaslona.
3. Postavke > Zaključani zaslon > Vrsta zaključavanja > **Ništa** (None).
4. Postavke > Zaslon > gašenje zaslona: 10 minuta ili najdulje što nudi.
5. Postavke > Wi-Fi > Napredno > Wi-Fi uključen tijekom mirovanja: **Uvijek**.
6. Otvori stranicu i ugasi ekran kratkim pritiskom. Tablet se ne gasi do kraja, samo spava.

Tablet puni kao i svaki drugi. Ako se isprazni ili ugasi do kraja, treba ga upaliti i dodirnuti ikonu.

## Dobro je znati

- MAXSporta nema u ovom izvoru, pa se njegovi prijenosi ne prikazuju.
- Izvor je besplatan i nije službeni. Ako prestane raditi, na stranici će pisati da raspored nije osvježen.
- Sportovi se sakrivaju na vrhu datoteke `raspored.py`, u `SAKRIJ_SPORTOVE`. Golf je već sakriven.
