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

## Durvju vadība

Pēc pieslēgšanās vai demonstrācijas palaišanas nospied **Durvis…**. Ievadi durvju ID vai nosaukuma daļu un izvēlies durvis no saraksta.

- **Atbloķēt** nosūta BioStar durvju atvēršanas komandu. **Bloķēt** nosūta slēdzenes bloķēšanas komandu. Fiziski atvērtu vai aizvērtu vērtni rāda atsevišķs sensora statuss.
- **Dzēst trauksmi** nosūta izvēlēto durvju trauksmes dzēšanas komandu.
- **Durvju sensors** rāda atvērtu vai aizvērtu stāvokli, ja API atgriež atpazītu `sensor_status` vērtību. Ja datu nav vai formāts nav atpazīts, redzams **nav datu**.

Komandu veikšanai BioStar kontam vajag attiecīgās durvju vadības tiesības. Demonstrācija izmanto parauga durvis un komandas apstrādā lokāli. Reālās komandas un sensora lauka formāts jāpārbauda konkrētajā BioStar 2.9.10 serverī.

## Apsardzes pārskats

Ar pogu **Apsardze…** atver atsevišķu logu. Tajā redzamas izvēlētās durvis un pēdējais zināmais sensora stāvoklis. Ja atvēršanas vai aizvēršanas notikumu nav, redzams **Nav datu**.

Ar **Izvēlēties durvis…** meklē pēc nosaukuma vai ID un atzīmē uzraugāmās durvis. Iezīmējot rindu, vari norādīt atrašanās vietu un izvēlēties paziņojumu veidus. Nospied **Lietot**, lai apstiprinātu. Iestatījumi ir spēkā līdz atvienošanās brīdim.

Katrai durvij laukā **Sirēnas izeja** vari norādīt kontrolierī konfigurēto izeju, piemēram, `OUT1` vai `DM-20 / OUT1`. Monitor rāda šo apzīmējumu tabulā un trauksmes paziņojumā. Fiziskās izejas piesaisti un darbību konfigurē BioStar kontrolierī.

Jauna trauksme izceļ skaitītāju ar īsu animāciju un parāda paziņojumu ar laiku, durvju ID, nosaukumu un norādīto atrašanās vietu. Logā redzami līdz trīs jaunākajiem neapstiprinātajiem paziņojumiem. **Apstiprināt** tos noņem no Monitor ekrāna. Ar **Trauksmes skaņa** vari pārslēgt sistēmas skaņas signālu. Ja apsardzes logs ir aizvērts vai minimizēts, Monitor to parāda automātiski, tiklīdz saņem jaunu trauksmi, kurai ieslēgti paziņojumi.

Kad BioStar reģistrē pilnīgu durvju aizvēršanu, Monitor automātiski noņem šo durvju aktīvās trauksmes un paziņojumus. Sākotnējie notikumi paliek BioStar žurnālā. Vietējās sirēnas izslēgšanu vada kontroliera iestatījumi.

Lai manuāli atiestatītu trauksmi, izvēlies vienu durvju rindu apsardzes logā un nospied **Atiestatīt trauksmi…**. Pēc apstiprināšanas Monitor nosūta BioStar durvju trauksmes atiestatīšanas komandu un atjauno notikumus. Fiziskās sirēnas darbība ir atkarīga no BioStar un kontroliera konfigurācijas.

Demonstrācijā redzami abi trauksmju veidi un vienas aizvērtas durvis. Reālajā sistēmā trauksmes notikumu kodi un durvju ID jāpārbauda uz vienas testa durvīm. Pārskats balstās uz līdz 200 jaunākajiem notikumiem 24 stundu laikā un atjaunojas ik pēc 30 sekundēm. Durvju vadības dialogā periodiskā atjaunošana ir apturēta līdz dialoga aizvēršanai.

Iestati 30–60 sekunžu aizturi un vietējās sirēnas vadību BioStar un durvju kontrolierī. Pārbaudi, ka aizture sākas pēc faktiskas atvēršanas un vietējā sirēna izslēdzas pēc pilnīgas aizvēršanas. Monitor ir papildu apsardzes ekrāns.

[Suprema notikumu kodu dokumentācija](https://docs.supremainc.com/en/developer/biostar_sdk/log_management_api/)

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
