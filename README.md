# BioStar 2 Monitor

Python darbvirsmas lietotne BioStar 2 ierīču un piekļuves notikumu apskatei. Mērķa versija ir BioStar 2.9.10. Saskarne ir latviešu valodā.

## Palaišana Windows

Atver PowerShell projekta mapē, kur ir `main.py`. Izmanto Python 3.10 vai jaunāku.

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

1. Lai apskatītu saskarni ar parauga datiem, izvēlies **Demonstrācija**.
2. Lai pieslēgtos, ievadi BioStar **servera** HTTPS adresi, piemēram, `https://biostar.example`. Ja serveris izmanto citu portu, pievieno to adresei.
3. Ievadi BioStar konta lietotājvārdu un paroli. Kontam vajadzīgas ierīču un notikumu skatīšanas tiesības.
4. Ja servera sertifikātu izdevis uzņēmuma iekšējais CA, izvēlies uzticamu CA ķēdi PEM formātā. Adresei jāsakrīt ar sertifikātā norādīto. Lai atiestatītu izvēli, atkārtoti atver sertifikāta dialogu un atcel to.

Parole un sesijas identifikators netiek ierakstīti failos. Žurnāls ielādē līdz 200 jaunākajiem notikumiem no pēdējām 24 stundām, rāda laiku datora laika joslā un saglabā BioStar notikuma kodu. Kamēr savienojums ir aktīvs, dati atjaunojas ik pēc 30 sekundēm. Poga **Atvienot** iztīra vietējo sesiju un pārskatu.

## Savienojuma tests bez sertifikāta pārbaudes

Atver lietotni kā parasti. Pieslēgšanās panelī atzīmē **Tests bez sertifikāta pārbaudes**, ievadi testa servera HTTPS adresi un spied **Pieslēgties**.

Šajā režīmā HTTPS savienojums izlaiž sertifikāta un servera nosaukuma pārbaudi. Izmanto to tikai ar testa serveri un testa kontu. Kamēr režīms ir ieslēgts, tas redzams loga virsrakstā. Lai atjaunotu sertifikāta pārbaudi, atvienojies un noņem atzīmi.

## Kartes ID notikumu žurnālā

Kolonnā **Kartes ID** redzama vērtība no konkrētā notikuma, ja serveris atgriež `card_id`. Programma saglabā kartes numura sākuma nulles, ja API to atgriež kā tekstu. Simbols **—** nozīmē, ka notikumā kartes ID nav pieejams. No lietotāja piesaistīto karšu saraksta vien nevar noteikt, kura karte tika izmantota. Suprema ierīču SDK dokumentācijā norādīts, ka veiksmīgai autentifikācijai ierīce var atgriezt tikai lietotāja ID.

Demonstrācijas režīmā vienam lietotājam pirmajās divās rindās redzami parauga karšu ID `00042000` un `00042001`. Trešajā rindā redzams **—**, jo notikumam kartes ID nav pieejams. Uz sava BioStar 2.9.10 servera secīgi pieliec abas vienam testa lietotājam piešķirtās kartes pie viena lasītāja un nospied **Atjaunot**. Salīdzini abu notikumu `card_id` no `/api/events/search` ar tabulā redzamo. Ja lauka nav vai tas ir tukšs, tabulā jābūt **—**. Demonstrācijas dati neapstiprina konkrētā servera atbildes formātu.

[Suprema ierīču SDK žurnāla dokumentācija](https://docs.supremainc.com/en/developer/biostar_sdk/log_management_api/)

## Kartes ID imports no ārēja avota

Pēc pieslēgšanās spied **Importēt karšu ID…** un izvēlies JSON failu (līdz 1 MiB) no tā paša BioStar servera integrācijas. Faila formāts ar izdomātiem datiem:

```json
[
  {"device_id": "11001", "event_id": "501", "card_id": "00042000"},
  {"device_id": "11001", "event_id": "502", "card_id": "00042001"}
]
```

Integrācijai jānorāda BioStar notikuma `id` laukā `event_id` un notikuma ierīces ID laukā `device_id`. Kartes numuru norādi kā tekstu, lai saglabātu sākuma nulles. Monitor izmanto importu tikai tad, ja sakrīt abi identifikatori un BioStar rindā kartes ID nav pieejams. Atkārtots imports aizstāj iepriekšējo, un atvienošanās to izdzēš no atmiņas.

Importam vajadzīgs ārējs avots, kas reģistrē kartes nolasījumu un zina tam atbilstošo BioStar notikuma ID. Rosslare, XPass, DM-20 un CS-40 tiešā nolasīšana šajā importā nav iekļauta.

## Faili

| Fails | Uzdevums |
| --- | --- |
| `main.py` | Programmas palaišana |
| `biostar/api.py` | HTTPS, autentifikācija un BioStar Local API |
| `biostar/window.py` | Pieslēgšanās forma, paneļi, tabulas un animācijas |
| `biostar/jobs.py` | API izsaukumi fona pavedienā |
| `biostar/theme.py` | Saskarnes vizuālais stils |
| `biostar/demo.py` | Bezsaistes parauga dati |

[Suprema BioStar 2 API dokumentācija](https://bs2api.biostar2.com/)
